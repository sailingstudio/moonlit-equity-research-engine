from copy import deepcopy
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.risk_intelligence import historical_reference, risk_intelligence_context, REFERENCE_SHA256
from src.market_evidence import VERSION, RISK_VERSION, LIVE_RISK_VERSION, risk_metrics
from src.risk_reconciliation import VERSION as RATING_VERSION


def market_payload(day="2026-12-24"):
    close=pd.Series(np.repeat(100.,127));close.iloc[-1]=89.5
    spy=pd.Series(np.linspace(100,109,127))
    risk=risk_metrics(close,spy);assert risk["grade"]=="R3"
    market={"version":VERSION,"risk_version":LIVE_RISK_VERSION,"historical_risk_version":RISK_VERSION,"status":"observed","as_of":day,
            "current":{"as_of":day,"risk":risk}}
    payload={"ticker":"SYNTHETIC","instrument_scope":"full_equity","quote_currency":"USD","fetched_at":"2026-12-25T10:00:00+00:00",
             "data_spine":{"market_status":"current","expected_completed_date":day,"completed_market_date":day,"history_integrity":{"status":"verified"}},
             "risk_reconciliation":{"version":RATING_VERSION,"risk":{"grade":"R3"}}}
    return market,payload


def test_public_reference_absent_and_not_inferred():
    path=Path(__file__).resolve().parents[1]/"src/risk_intelligence_context.json"
    assert not path.exists()
    ref=historical_reference(as_of="2026-12-24",horizon=63,phase="2023-26",grade="R3")
    assert ref["status"]=="unavailable" and "not included" in ref["reason"]
    assert historical_reference(as_of="2026-12-23")["status"]=="unavailable"
    with pytest.raises(ValueError): historical_reference(as_of="2027-01-01",grade="R5")
    with pytest.raises(ValueError): historical_reference(as_of="2027-01-01",horizon=100)
    m,p=market_payload()
    e=risk_intelligence_context(m,p)
    assert e["status"]=="unavailable" and e["current"]["grade"]=="R3"
    assert not e["historical_grade"] and not e["comparison"] and not e["calibration"]
    assert not e["model_deployed"]

@pytest.mark.parametrize("kind",["stale","grade","rating_version","market_version","risk_version","other_instrument","cur_date","old_date","grade_inputs","early_generation","unknown_generation"])
def test_ambiguity_withholds_reference(kind):
    m,p=market_payload("2024-12-31" if kind=="old_date" else "2026-12-24")
    if kind=="stale":p["data_spine"]["market_status"]="stale"
    if kind=="grade":p["risk_reconciliation"]["risk"]["grade"]="R4"
    if kind=="rating_version":p["risk_reconciliation"]["version"]="unknown"
    if kind=="market_version":m["version"]="unknown"
    if kind=="risk_version":m["risk_version"]=RISK_VERSION
    if kind=="other_instrument":p["instrument_scope"]="fund"
    if kind=="cur_date":m["current"]["as_of"]="2026-12-23"
    if kind=="grade_inputs":m["current"]["risk"]["drawdown20"]=0.01; m["current"]["risk"]["downside20"]=0.1
    if kind=="early_generation":p["fetched_at"]="2026-12-24T23:59:59+00:00"
    if kind=="unknown_generation":p.pop("fetched_at")
    e=risk_intelligence_context(m,p)
    assert e["status"]=="unavailable" and not e["historical_grade"] and not e["comparison"]
    assert "reason" in e


def test_reference_failure_no_imputation(monkeypatch):
    import src.risk_intelligence as mod
    def corrupt():raise ValueError("bad digest")
    monkeypatch.setattr(mod,"_receipt",corrupt)
    m,p=market_payload();e=mod.risk_intelligence_context(m,p)
    assert e["status"]=="unavailable" and e["current"]["grade"]=="R3"
    assert not e["historical_grade"]
