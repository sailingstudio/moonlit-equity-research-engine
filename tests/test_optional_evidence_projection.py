"""Proof-of-Intelligence live-only method receipts, with fictional fixture inputs."""
from copy import deepcopy
import pytest
from moonlit_sdk import verify_bundle, VerificationError
from src.relative_evidence import LIVE_RELATIVE_VERSION
from src.valuation_reference import LIVE_COMPARISON_VERSION, GAP_REFERENCE, GAP_BOUNDARY_EPSILON
from src.valuation_history import LIVE_HISTORY_VERSION, BAND, BAND_BOUNDARY_EPSILON


def test_full_harness_retains_new_method_contracts_without_core_change(monkeypatch):
    from fastapi.testclient import TestClient
    from server.moonlit_main import app
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    from server import research_evidence_service as service
    from scripts.build_moonlit_demo import demo_payload

    p=demo_payload("entry")
    p["ticker"]="TEST"; p["valuation_target"]["ticker"]="TEST"
    day=p["data_spine"]["completed_market_date"]
    gen=p["fetched_at"]
    rel={"ticker":p["ticker"],"date":day,"status":"observed","reason":"",
         "benchmark":"DEMO-IND","live_data_contract":"moonlit-relative-xnys-20-close-v1",
         "data_spine":{"research_prepared_at":gen,"market_sources":[]},
         "market":{"industry_return20":0.03,"industry_excess20":0.01,
                   "relative_method":{"version":LIVE_RELATIVE_VERSION,
                    "industry_excess":{"status":"observed","reason":"","required_closes":20}}}}
    val={"ticker":p["ticker"],"target":deepcopy(p["valuation_target"]),
         "research_generation":gen,"market_as_of":day,"status":"partial",
         "version":LIVE_COMPARISON_VERSION,
         "comparison_policy":{"threshold":GAP_REFERENCE,"inclusive_boundary_epsilon":GAP_BOUNDARY_EPSILON},
         "comparisons":{"trailing":{"class":"below","value":24.0,"peer_median":30.0,"gap":-0.2,"available":3,"expected":3}},
         "peers":[],"self_history":{"version":LIVE_HISTORY_VERSION,
           "comparison_policy":{"threshold":BAND,"inclusive_boundary_epsilon":BAND_BOUNDARY_EPSILON},
           "status":"available","class":"below"}}
    from src.analyst_intelligence import assemble
    val["analyst_intelligence"]=assemble(ticker=p["ticker"],session=day,generation=gen,
        targets={"status":"conditional_reference","raw_consensus":120.0,"matp_half_premium":110.0},
        expectations={"status":"observed_estimates","growth":0.1})
    monkeypatch.setattr(service,"research_payload",lambda _:deepcopy(p))
    monkeypatch.setattr(service,"revalidate_market_date",lambda p:p)
    monkeypatch.setattr(service,"relative_for_snapshot",lambda *a:deepcopy(rel))
    monkeypatch.setattr(service,"valuation_for_snapshot",lambda *a:deepcopy(val))
    monkeypatch.setattr(service,"_filed",lambda *a:None)
    monkeypatch.setattr(service,"business_model_for_snapshot",lambda *a:None)
    with TestClient(app,base_url="http://127.0.0.1") as client:
        core=client.get("/api/research/TEST/timing").json()
        response=client.get("/api/research/TEST/timing?detail=full&context=upside")
        assert response.status_code==200, response.text
        full=response.json()
    assert verify_bundle(full)["core_evidence_id"]==verify_bundle(core)["core_evidence_id"]
    assert full["evidence"]["relative"]["method_context"]["industry_excess"]["status"]=="observed"
    assert "residual" not in full["evidence"]["relative"]["method_context"]
    assert full["evidence"]["relative"]["live_data_contract"]=="moonlit-relative-xnys-20-close-v1"
    assert full["evidence"]["valuation"]["peer_comparison_method"]["version"]==LIVE_COMPARISON_VERSION
    assert full["evidence"]["valuation"]["history_comparison_method"]["version"]==LIVE_HISTORY_VERSION
    assert "history_comparison_method" not in core["evidence"]["valuation"]
    assert "peer_comparison_method" not in core["evidence"]["valuation"]
    assert "method_context" not in core["evidence"]["relative"]
    assert full["evidence"]["valuation"]["analyst_intelligence"]==val["analyst_intelligence"]
    assert "analyst_intelligence" not in core["evidence"]["valuation"]
    changed=deepcopy(full)
    changed["evidence"]["valuation"]["peer_comparison_method"]["threshold"]=0.3
    with pytest.raises(VerificationError):
        verify_bundle(changed)


def test_legacy_fixture_still_retains_versioned_receipt():
    from moonlit_sdk import load_demo
    for case in ("entry","downside","upside","missing"):
        assert verify_bundle(load_demo(case))["status"]=="integrity_verified"


def test_real_optional_engine_short_proxy_to_synthetic_claim(monkeypatch):
    """Actual live-lane math and receipt contract; only providers mocked."""
    import numpy as np
    import pandas as pd
    from server import relative_service
    from scripts.build_moonlit_demo import demo_payload
    from src.market_hours import _calendar
    from src.research_evidence import build_evidence, brief, CONTEXTS
    from src.evidence_registry import registry
    from server.evidence_passport import attach_passport
    from moonlit_sdk.claims import Claim, audit_claim, verify_claim_card

    p=demo_payload("entry")
    day=p["data_spine"]["completed_market_date"]
    gen=p["fetched_at"]
    idx=_calendar("XNYS").sessions_in_range("2024-01-02",day)
    t=np.arange(len(idx))
    baseline=100*np.exp(.00020*t+.008*np.sin(t/6))
    stock=baseline.copy()
    stock[-45:-13]=np.linspace(baseline[-46],baseline[-46]*.70,32)
    stock[-13:]=np.linspace(stock[-14],baseline[-46]*.79,13)
    spy=pd.Series(100*np.exp(.00024*t+.009*np.sin(t/13)),index=idx)
    ind=pd.Series(np.linspace(100,103,20),index=idx[-20:])
    for s in (spy,ind):
        s.attrs["retrieved_at"]=gen
    # This is a new synthetic receipt, not the immutable original teaching
    # fixture. Give it a role-specific stock-price receipt for the input path.
    p["data_spine"]["sources"]=[{"name":"Fictional daily bars","provider":"Synthetic showcase generator",
        "basis":"Generated USD native and adjusted closes","observation":day,"retrieved_at":gen,
        "status":"synthetic","currency":"USD","observations":len(idx)}]
    p["industry"]="Semiconductors"
    p["price_history"]=[{"date":str(d.date()),"adjusted_close":float(stock[i]),
                        "close":float(stock[i]),"volume":int(1_000_000+i%7*20_000),
                        "completed":True} for i,d in enumerate(idx)]
    monkeypatch.setattr(relative_service,"reference_prices",lambda *a:{"SPY":spy,"SOXX":ind})
    relative_service.relative_payload.cache_clear()
    try:
        rel=relative_service.relative_for_snapshot(p["ticker"],p)
        expect=float(stock[-1]/stock[-20]-1.03)
        assert rel["market"]["industry_excess20"]==pytest.approx(expect,abs=1e-12)
        assert "residual_repair" not in rel["market"]
        assert "residual" not in rel["market"]["relative_method"]
        core=build_evidence(p)
        ev=build_evidence(p,relative=rel,detail_requested=True)
        briefs={k:brief(ev,k) for k in CONTEXTS}; factors=registry()
        bundle={"evidence":ev,"brief":briefs["entry"],"briefs":briefs,"factor_registry":factors,
                "passport":attach_passport(ev,core,briefs,factors,data_mode="synthetic_demo")}
        assert verify_bundle(bundle)["data_mode"]=="synthetic_demo"
        claim=Claim(p["ticker"],day,"industry_excess20","gt" if expect>0 else "lt",
                    "0","fraction_difference","adj_close_excess20closes","SOXX")
        card=audit_claim(bundle,claim)
        assert card["status"]=="supported",card
        assert verify_claim_card(card,bundle)["status"]=="claim_card_reconstructed"
        assert verify_claim_card(card,bundle)["claim_status"]=="supported"
        wrong=Claim(p["ticker"],day,"industry_excess20","gt","0",
                    "fraction_difference","adj_close_excess20closes","OTHER")
        assert audit_claim(bundle,wrong)["status"]=="unknown"
    finally:
        relative_service.relative_payload.cache_clear()
