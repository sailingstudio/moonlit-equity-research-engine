"""Frozen synthetic findings follow-up: correct current reading, preserve old audit."""
from copy import deepcopy
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.entry_context import compute_entry_context
from src.market_hours import _calendar
from src.risk_reconciliation import risk_grade_reconciliation
from src.risk_intelligence import historical_reference, REFERENCE_SHA256
from src.research_evidence import build_evidence
from src.market_evidence import (
    compute_market, observed_risk_grade, RISK_VERSION, LIVE_RISK_VERSION,
    historical_risk_compatible, RISK_BAND_EPSILON,
)

def fixture(end=90.):
    idx=_calendar("XNYS").sessions_in_range("2024-01-02","2026-12-24")
    p=np.repeat(100.,len(idx))
    p[-20:]=np.linspace(100.,end,20)
    a=pd.DataFrame({k:p.copy() for k in ("Open","High","Low","Close","Adj Close")},index=idx)
    a["Volume"]=1e6;a.attrs["adjusted_close_source"]="provider"
    x=np.arange(len(idx))
    m=pd.DataFrame({"Close":100*np.exp(.0003*x+.005*np.sin(x/10))},index=idx)
    m.attrs["price_kind"]="adjusted_close"
    spine={"completed_market_date":"2026-12-24","expected_completed_date":"2026-12-24",
        "market_status":"current","calendar":"XNYS","history_integrity":{"status":"verified","completed_rows_checked":252}}
    return a,m,spine

def market(a,m,s):
    return compute_market(a,{"SPY":m},s,instrument_scope="full_equity",currency="USD")

def entry(a,s):
    return compute_entry_context(a,s,ticker="TEST",instrument_scope="full_equity",currency="USD")

def payload(a,m,s):
    e=entry(a,s)
    return {"ticker":"TEST","quote_currency":"USD","instrument_scope":"full_equity","fetched_at":"2026-12-25T10:00:00+00:00",
        "data_spine":s,"second_gate_market":market(a,m,s),"risk_reconciliation":risk_grade_reconciliation(s,e),
        "financial_health":{"status":"limited","scope":"operating_company","financial_currency":"USD","checks_available":2,"checks_total":8},
        "valuation_target":{"status":"unavailable"}}

@pytest.mark.parametrize("end,corrected,legacy",[(90.,"R3","R2"),(80.,"R4","R3")])
def test_exact_inclusive_boundary_corrected_without_rewriting_history(end,corrected,legacy):
    a,m,s=fixture(end)
    p=payload(a,m,s)
    risk=p["second_gate_market"]["current"]["risk"]
    assert risk["grade"]==corrected and risk["legacy_grade"]==legacy
    assert risk["grade_version"]==LIVE_RISK_VERSION and risk["legacy_grade_version"]==RISK_VERSION
    assert risk["historical_grade_compatible"] is False
    # Independent old rubric remains unchanged, even though corrected live grade differs.
    assert p["risk_reconciliation"]["risk"]["grade"]==legacy
    e=build_evidence(p,detail_requested=True)
    assert e["market"]["current"]["risk"]["grade"]==corrected
    assert "boundary correction" in e["market"]["current"]["risk"]["grade_reconciliation"]
    assert e["historical_risk"]["status"]=="unavailable" and "v1" in e["historical_risk"]["reason"]
    ri=e["risk_intelligence"]
    assert ri["status"]=="unavailable" and ri["current"]["grade"]==corrected
    assert ri["current"]["historical_grade_compatible"] is False
    assert not ri["historical_grade"] and not ri["comparison"]
    assert any(o["id"]=="historical_grade_withheld" for o in e["observations"])

@pytest.mark.parametrize("end,grade",[(90.00001,"R2"),(89.99999,"R3")])
def test_nonboundary_keeps_compatible_frozen_grade_and_reference(end,grade):
    p=payload(*fixture(end))
    e=build_evidence(p)
    r=e["market"]["current"]["risk"]
    assert r["grade"]==r["legacy_grade"]==grade and r["historical_grade_compatible"] is True
    assert historical_risk_compatible(e["market"])
    assert e["historical_risk"]["status"]=="unavailable"
    assert e["risk_intelligence"]["status"]=="unavailable"
    assert not e["risk_intelligence"]["historical_grade"]


def test_band_tolerance_is_only_inclusive_binary_boundary():
    for threshold,expected in [(0.05,"R2"),(0.10,"R3"),(0.20,"R4")]:
        assert observed_risk_grade(threshold-.25*RISK_BAND_EPSILON,0,corrected=True)==expected
        assert observed_risk_grade(threshold-10*RISK_BAND_EPSILON,0,corrected=True)!=expected
    for threshold,expected in [(0.15,"R2"),(0.30,"R3"),(0.50,"R4")]:
        assert observed_risk_grade(0,threshold-.25*RISK_BAND_EPSILON,corrected=True)==expected
        assert observed_risk_grade(0,threshold-10*RISK_BAND_EPSILON,corrected=True)!=expected

def test_forged_compatibility_and_incumbent_mismatch_withhold_grade():
    a,m,s=fixture(90.)
    p=payload(a,m,s)
    p["second_gate_market"]["current"]["risk"]["historical_grade_compatible"]=True
    assert not historical_risk_compatible(p["second_gate_market"])
    e=build_evidence(p,detail_requested=True)
    assert e["market"]["current"]["risk"]["grade"] is None
    assert e["historical_risk"]["status"]=="unavailable"
    p=payload(a,m,s);p["risk_reconciliation"]["risk"]["grade"]="R4"
    e=build_evidence(p,detail_requested=True)
    assert e["market"]["current"]["risk"]["grade"] is None

def test_same_grade_requires_matching_frozen_version_receipts():
    p=payload(*fixture(89.99999))
    for mutation in (
        lambda m:m.update(historical_risk_version="unknown"),
        lambda m:m["current"]["risk"].update(legacy_grade_version="unknown"),
        lambda m:m["current"]["risk"].update(legacy_grade="R4"),
        lambda m:m["current"]["risk"].update(historical_grade_compatible=False),
    ):
        q=deepcopy(p);mutation(q["second_gate_market"])
        assert not historical_risk_compatible(q["second_gate_market"])
        assert build_evidence(q)["historical_risk"]["status"]=="unavailable"

def _append_rows(frame,dates):
    future=pd.concat([frame.tail(1)]*len(dates))
    future.index=pd.DatetimeIndex(dates)
    # Wild future values demonstrate numerical isolation.
    future.iloc[:,:]=123456.
    g=pd.concat([frame,future]);g.attrs.update(frame.attrs)
    return g

def test_future_duplicate_rows_and_disorder_do_not_change_completed_market_or_entry():
    a,m,s=fixture(89.99999)
    base=market(a,m,s);e=entry(a,s)
    g=_append_rows(a,["2026-12-31","2026-12-28","2026-12-28"])
    b=_append_rows(m,["2026-12-31","2026-12-28","2026-12-28"])
    assert market(g,b,s)==base
    assert entry(g,s)==e
    assert build_evidence(payload(g,b,s))==build_evidence(payload(a,m,s))

def test_completed_duplicates_and_unclassifiable_dates_still_fail_closed():
    a,m,s=fixture(89.99999)
    old=_append_rows(a,[a.index[-3]])
    assert market(old,m,s)["current"] is None
    assert entry(old,s)["status"]=="unavailable"
    reference_dup=_append_rows(m,[m.index[-3]])
    result=market(a,reference_dup,s)["current"]
    assert result["risk"]["vol63"] is not None
    assert result["risk"]["beta126"] is None and result["spy_excess20"] is None
    g=a.copy();idx=list(g.index);idx[-7]=pd.NaT;g.index=idx
    assert market(g,m,s)["current"] is None
    assert entry(g,s)["status"]=="unavailable"
    b=_append_rows(m,[pd.NaT])
    assert market(a,b,s)["current"]["risk"]["beta126"] is None

def test_public_historical_artifact_not_distributed():
    p=Path(__file__).resolve().parents[1]/"src/risk_intelligence_context.json"
    assert not p.exists()
    assert historical_reference(as_of="2026-12-24",horizon=63,phase="2023-26",grade="R3")["status"]=="unavailable"
