import json
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from src.market_hours import _calendar
from src.market_evidence import compute_market,replay_lifecycle,lifecycle_features,risk_metrics
from src.research_evidence import build_evidence,brief,CONTEXTS
from src.evidence_registry import registry
from src.entry_context import compute_entry_context
from src.relative_evidence import VERSION as RELATIVE_VERSION
from src.risk_reconciliation import risk_grade_reconciliation
from server.moonlit_main import app
import server.research_evidence_service as service

@pytest.fixture
def bars():
    idx=_calendar("XNYS").sessions_in_range("2024-01-02","2026-12-24")
    x=np.arange(len(idx)); p=100*np.exp(.0002*x+.01*np.sin(x/6))
    p[-45:-15]=np.linspace(p[-46],p[-46]*.72,30)
    p[-15:]=np.linspace(p[-46]*.72,p[-46]*.82,15)
    a=pd.DataFrame({k:p for k in ["Open","High","Low","Close","Adj Close"]},index=idx);a["Volume"]=1e6
    a.attrs["adjusted_close_source"]="provider"
    m=pd.DataFrame({"Close":100*np.exp(.0003*x+.005*np.sin(x/10))},index=idx);m.attrs["price_kind"]="adjusted_close"
    return a,m

def spine(day="2026-12-24",status="current"):
    return {"completed_market_date":day,"expected_completed_date":day,"market_status":status,"calendar":"XNYS","history_integrity":{"status":"verified","completed_rows_checked":252}}

def market(a,m,s=None,scope="full_equity"):
    return compute_market(a,{"SPY":m},s or spine(),instrument_scope=scope,currency="USD")

def make_payload(bars):
    a,m=bars;s=spine();p=market(a,m,s)
    old=compute_entry_context(a,s,ticker="TEST",instrument_scope="full_equity",currency="USD")
    ratings=risk_grade_reconciliation(s,old)
    return {"ticker":"TEST","quote_currency":"USD","instrument_scope":"full_equity","fetched_at":"2026-12-25T01:00:00+00:00","data_spine":s,"second_gate_market":p,"risk_reconciliation":ratings,"financial_health":{"status":"limited","scope":"operating_company","financial_currency":"USD","checks_available":2,"checks_total":8},"valuation_target":{"status":"unavailable"}}

def test_metrics_match_incumbent(bars):
    a,m=bars;p=make_payload(bars);cur=p["second_gate_market"]["current"];o=compute_entry_context(a,spine(),ticker="TEST",instrument_scope="full_equity",currency="USD")
    assert cur["depth126"]==pytest.approx(o["entry"]["depth"])
    assert cur["rsi14"]==pytest.approx(o["entry"]["rsi14"])
    assert cur["risk"]["downside20"]==pytest.approx(o["price_risk"]["stock_downside_vol"])
    assert cur["risk"]["grade"]==p["risk_reconciliation"]["risk"]["grade"]
    assert cur["risk"]["vol63"]==pytest.approx(a["Adj Close"].pct_change().tail(63).std()*np.sqrt(252))
    assert cur["lifecycle"]["state"] in {"early_repair","confirmed_observation","extended","continuing","stable","initial_or_mixed"}
    e=build_evidence(p);assert e["historical_risk"]["status"]=="unavailable"
    assert "rows" not in e["historical_risk"]

def test_contexts_same_numbers_and_identity(bars):
    e=build_evidence(make_payload(bars))
    assert json.loads(json.dumps(e,allow_nan=False))==e
    assert e==build_evidence(make_payload(bars))
    seen={x["id"] for x in e["observations"]}
    assert len({tuple(brief(e,k)["evidence_order"]) for k in CONTEXTS})==3
    for k in CONTEXTS:
        b=brief(e,k);assert b["evidence_id"]==e["evidence_id"]
        assert {x["id"] for x in b["observations"]}==seen
    assert e["valuation"]["status"]=="unavailable" and e["market"]["current"]
    assert e["forecast_status"]=="not_established"

def test_future_rows_leave_prefix_unchanged(bars):
    a,m=bars;day=str(a.index[-6].date())
    first=market(a.iloc[:-5],m.iloc[:-5],spine(day))
    assert first==market(a,m,spine(day))
    assert market(a,m)["prior"]["5"]==first["current"]

def test_partial_benchmark_and_stale_and_gap(bars):
    a,m=bars
    p=market(a,m.drop(m.index[-4]))
    assert p["status"]=="partial" and p["current"]["risk"]["vol63"] is not None
    assert p["current"]["risk"]["beta126"] is None and p["current"]["lifecycle"]["state"] is None
    assert market(a.drop(a.index[-60]),m)["current"] is None
    assert market(a,m,spine(status="behind"))["current"] is None
    assert market(a,m,scope="etf")["current"] is None
    a.attrs["adjusted_close_source"]="synthetic"
    assert market(a,m)["current"] is None

def test_full_detail_generation_mismatch_is_independent(bars):
    p=make_payload(bars);e=build_evidence(p)
    m={"ticker":"TEST","date":"2026-12-24","status":"observed","market":{"industry_excess20":.05,"industry_return20":p["second_gate_market"]["current"]["return20"]-.05,"relative_method":{"version":RELATIVE_VERSION,"industry_excess":{"status":"observed","required_closes":20}}},"data_spine":{"research_prepared_at":"wrong"}}
    v={"research_generation":"wrong","market_as_of":"2026-12-24","target":{"ticker":"TEST","quote_session":"2026-12-24","status":"available"}}
    f=build_evidence(p,relative=m,valuation=v,detail_requested=True)
    assert f["core_evidence_id"]==e["core_evidence_id"]
    assert f["market"]==e["market"]
    assert f["relative"]["status"]=="unavailable"
    assert f["valuation"]["detail_status"]=="unavailable"
    m["data_spine"]["research_prepared_at"]=p["fetched_at"]
    f=build_evidence(p,relative=m,detail_requested=True)
    assert f["relative"]["market"]["industry_excess20"]==.05

def test_api_read_only_invariance_and_generation(bars,monkeypatch):
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    p=make_payload(bars)
    monkeypatch.setattr(service,"research_payload",lambda _:deepcopy(p))
    monkeypatch.setattr(service,"revalidate_market_date",lambda p:p)
    client=TestClient(app,base_url="http://127.0.0.1")
    out=[client.get("/api/research/TEST/timing",params={"context":k,"generation":p["fetched_at"]}) for k in CONTEXTS]
    assert all(r.status_code==200 for r in out)
    values=[r.json() for r in out];assert values[0]["evidence"]==values[1]["evidence"]==values[2]["evidence"]
    assert client.get("/api/research/TEST/timing?generation=wrong").status_code==409
    assert client.get("/api/research/TEST/timing?context=buy").status_code==422
    assert client.get("/api/research/TEST/timing?detail=wrong").status_code==422
    def fail(*args):raise RuntimeError("provider failure")
    monkeypatch.setattr(service,"relative_for_snapshot",fail);monkeypatch.setattr(service,"valuation_for_snapshot",fail);monkeypatch.setattr(service,"_filed",fail)
    full=client.get("/api/research/TEST/timing?detail=full").json()["evidence"]
    assert full["market"]==values[0]["evidence"]["market"]
    assert full["filed_context"]["status"]=="unavailable"

def test_registry_no_weight_or_duplicate_rank():
    r=registry();assert len({f["id"] for f in r["factors"]})==len(r["factors"])
    assert r["timing_score"] is None and "legacy_rank_weights_changed" not in r
    assert r["exact_rank_dependency"]["same_rank_as"]=="return20"


def test_workbench_timeline_is_additive_and_prefix_exact(bars):
    a,m=bars; p={}
    core=compute_market(a,{'SPY':m},spine(),instrument_scope='full_equity',currency='USD',presentation=p)
    assert core == market(a,m)
    assert p['version']=='market-timeline-v1' and len(p['rows'])==252
    assert p['rows'][-1]['lifecycle']==core['current']['lifecycle']
    assert p['rows'][-1]['return20']==core['current']['return20']
    assert p['rows'][-1]['spy_excess20']==core['current']['spy_excess20']
    assert p['rows'][-1]['depth126']==core['current']['depth126']
    for i in [3,20,126,251]:
        selected=p['rows'][i];day=selected['date']; earlier={}
        result=compute_market(a,{'SPY':m},spine(day),instrument_scope='full_equity',currency='USD',presentation=earlier)
        assert earlier['rows'][-1]==selected
        assert result['current']['lifecycle']==selected['lifecycle']
    # Display data are not included in the portable evidence contract.
    raw=make_payload(bars); before=build_evidence(raw)
    raw['market_presentation']={'timeline':p}
    assert build_evidence(raw)==before
    stale={};compute_market(a,{'SPY':m},spine(status='behind'),instrument_scope='full_equity',currency='USD',presentation=stale)
    assert not stale
    gap={};compute_market(a,{'SPY':m.drop(m.index[-4])},spine(),instrument_scope='full_equity',currency='USD',presentation=gap)
    assert gap['rows'][-1]['spy_excess20'] is None and gap['rows'][-1]['quadrant'] is None
