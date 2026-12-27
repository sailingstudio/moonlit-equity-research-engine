from copy import deepcopy
import pytest
from moonlit_sdk import load_demo
from moonlit_sdk.passport import verify_bundle, VerificationError
from src.analyst_intelligence import target_intelligence, annual_expectations, DEFAULT_EXCLUSIONS, local_research_registry
from src.research_evidence import build_evidence, brief
from scripts.build_moonlit_showcase import showcase_inputs

DAY="2026-12-24"
NOW="2026-12-26T14:00:00+00:00"


def rows():
    return [dict(firm=f"Firm {i}",date="2026-12-15",currency="USD",target=t)
            for i,t in enumerate((112,114,116,118))]


def raw():
    return {"defaultMethodology":"nongaap","trend":[
        {"period":"0y","endDate":"2026-12-31","earningsEstimate":{"avg":2.5,"numberOfAnalysts":4,"earningsCurrency":"USD"}},
        {"period":"+1y","endDate":"2027-12-31","earningsEstimate":{"avg":2.76,"numberOfAnalysts":3,"earningsCurrency":"USD"},
         "epsTrend":{"current":2.76,"90daysAgo":2.8,"30daysAgo":0,"epsTrendCurrency":"USD"}}]}


def target(data=None, **kw):
    return target_intelligence(rows() if data is None else data,session=DAY,spot=100.,**kw)


def test_half_premium_and_original_consensus():
    a=target()
    assert a["status"]=="conditional_reference"
    assert a["raw_consensus"]==pytest.approx(115.)
    assert a["matp_half_premium"]==pytest.approx(107.5)
    assert a["unit_status"]=="provider_listing_assumption"
    assert a["score_effect"] is False
    assert a["effective_n"]==pytest.approx(4.)


def test_exclusion_registry_uses_exact_alias_before_normalization():
    data=rows()+[dict(firm="Example Research & Co., LLC",date=DAY,currency="USD",target=900),
                 dict(firm="Fictional Advisory LLC",date=DAY,currency="USD",target=900),
                 dict(firm="Firm 1",date=DAY,currency="USD",target=900,analyst="DEMO ANALYST")]
    registry={"version":"demo-preferences-v1","enabled":True,
              "institutions":["example research & co llc","Fictional Advisory LLC"],
              "analysts":["Demo Analyst"]}
    assert target(data)["registry_enabled"] is False
    assert target(data)["status"]=="fragile"
    a=target(data,registry=registry)
    assert a["count"]==3 and len(a["excluded"])==3
    assert all(f["weight"]==0 for f in a["excluded"])
    assert a["raw_consensus"]==pytest.approx((112+116+118)/3)
    assert target(data,registry={**registry,"enabled":False})["status"]=="fragile"
    assert target(data)["registry_sha256"]!=a["registry_sha256"]


def test_recalculate_coverage_and_never_resurrect_stale_target():
    data=rows()[:3]+[dict(firm="Firm 1",date=DAY,currency="USD",target=200,withdrawn=True)]
    assert target(data)["count"]==2
    assert target(data)["withheld"][0]["reason"]=="withdrawn_latest_observation"
    assert target(data)["matp_half_premium"] is None
    assert target(rows(),splits=[DAY])["count"]==0
    assert target(rows(),splits=[DAY])["outside_window_counts"]=={"at_or_before_split":4}


def test_fragile_consensus_not_calibrated():
    a=target(rows()+[dict(firm="Extreme",date=DAY,currency="USD",target=1000)])
    assert a["status"]=="fragile" and a["matp_half_premium"] is None
    assert target([{**r,"currency":"EUR"} for r in rows()])["count"]==0


def test_current_annual_estimates_growth_conditional_and_revisions():
    a=annual_expectations(raw(),retrieved_at=NOW,spot=30.58,quote_currency="USD")
    assert a["growth"]==pytest.approx(.104)
    assert a["growth_status"]=="conditional_same_provider"
    assert a["market_multiple"] is None
    assert a["periods"][1]["revisions"]==[{"days_ago":90,"reported_eps":2.8,"change":pytest.approx(2.76/2.8-1)}]
    assert a["vintage"]=="current_response_not_historical_snapshot"


def test_missing_or_differing_units_and_false_numbers_withhold():
    for field,value in (("earningsCurrency","EUR"),("avg",0),("numberOfAnalysts",1)):
        x=raw();x["trend"][1]["earningsEstimate"][field]=value
        assert annual_expectations(x,retrieved_at=NOW)["growth"] is None
    x=raw();x.pop("defaultMethodology")
    assert annual_expectations(x,retrieved_at=NOW)["growth"] is None
    x=raw();x["trend"].append(x["trend"][0])
    assert annual_expectations(x,retrieved_at=NOW)["status"]=="unavailable"


def test_share_and_currency_must_match_for_multiple():
    x=raw()
    for r in x["trend"]:r["shareBasis"]="ordinary-share"
    a=annual_expectations(x,retrieved_at=NOW,spot=30.58,quote_currency="USD",quote_share_basis="ordinary-share")
    assert a["market_multiple"]==pytest.approx(30.58/2.76)
    assert annual_expectations(x,retrieved_at=NOW,spot=30.58,quote_currency="USD",quote_share_basis="ADR")["market_multiple"] is None


def test_showcase_receipt_contains_research_without_changing_production():
    demo=load_demo("showcase")
    assert verify_bundle(demo)["status"]=="integrity_verified"
    a=demo["evidence"]["valuation"]["analyst_intelligence"]
    assert a["score_effect"] is False and a["production_score_eligible"] is False
    assert a["targets"]["matp_half_premium"] is not None
    changed=deepcopy(demo)
    changed["evidence"]["valuation"]["analyst_intelligence"]["targets"]["raw_consensus"]=999
    with pytest.raises(VerificationError):verify_bundle(changed)
    # Archived previous score and core numeric parity are checked separately.



def test_public_registry_empty_and_local_opt_in_requires_valid_file(monkeypatch, tmp_path):
    import json
    assert DEFAULT_EXCLUSIONS["institutions"] == () and DEFAULT_EXCLUSIONS["analysts"] == ()
    monkeypatch.delenv("MOONLIT_ENABLE_RESEARCH_EXCLUSIONS", raising=False)
    monkeypatch.delenv("MOONLIT_RESEARCH_EXCLUSIONS_FILE", raising=False)
    assert local_research_registry()["enabled"] is False
    monkeypatch.setenv("MOONLIT_ENABLE_RESEARCH_EXCLUSIONS", "1")
    with pytest.raises(ValueError):
        local_research_registry()
    p=tmp_path/"local-policy.json"
    config={"version":"demo-local-v1","enabled":True,"institutions":["Example Research LLC"],"analysts":["Demo Person"]}
    p.write_text(json.dumps(config))
    monkeypatch.setenv("MOONLIT_RESEARCH_EXCLUSIONS_FILE", str(p))
    assert local_research_registry()==config
    p.write_text(json.dumps({**config,"institutions":"bad"}))
    with pytest.raises(ValueError,match="unavailable or invalid"):
        local_research_registry()
    p.write_bytes(b"x" * 65537)
    with pytest.raises(ValueError,match="unavailable or invalid"):
        local_research_registry()
    monkeypatch.setenv("MOONLIT_ENABLE_RESEARCH_EXCLUSIONS", "0")
    assert local_research_registry() == DEFAULT_EXCLUSIONS



def test_research_currency_enrichment_preserves_public_event_rows():
    import pandas as pd
    from src.analyst_targets import yahoo_events
    from src.analyst_intelligence import research_event_currency_status
    frame = pd.DataFrame([
        {"Firm":"Demo Research","currentPriceTarget":120,"priceTargetCurrency":"USD"},
        {"Firm":"Example Markets","currentPriceTarget":130,"priceTargetCurrency":None},
        {"Firm":"Future","currentPriceTarget":200,"priceTargetCurrency":"USD"},
    ],index=pd.to_datetime(["2026-12-15 16:00","2026-12-16 16:00","2026-12-28 16:00"]))
    events = yahoo_events(frame,DAY)
    enriched = research_event_currency_status(frame,DAY,events)
    assert [r["explicit_currency"] for r in enriched] == [True,False]
    assert [{k:v for k,v in r.items() if k != "explicit_currency"} for r in enriched] == events
    with pytest.raises(ValueError):
        research_event_currency_status(frame,DAY,events[:1])


def test_verdict_keeps_growth_revision_and_price_gap_distinct():
    from moonlit_sdk.verdict import expectations
    intel = dict(targets=target(), expectations=annual_expectations(raw(),retrieved_at=NOW))
    v, note = expectations(intel)
    assert v["divergence"] is True and "opposite" in note
    assert v["matp_half_premium"] == pytest.approx(107.5)
    assert v["half_premium_gap"] == pytest.approx(.075)
    assert v["expected_eps_growth"] > 0 > v["reported_next_year_revision_90d"]
    intel["expectations"]["periods"][1]["analyst_count"]=1
    v, note = expectations(intel)
    assert v["divergence"] is None and v["reported_next_year_revision_90d"] is None
    intel["targets"]["status"]="fragile"
    assert expectations(intel)[0]["matp_half_premium"] is None


def test_research_verdict_matches_all_contexts_and_tool():
    from moonlit_sdk import invoke_tool, summarize
    packet = invoke_tool("moonlit_demo", {"case":"showcase"})
    verdict = packet["research_verdict"]
    assert verdict["expectations"]["divergence"] is True
    assert verdict["score_effect"] is False
    bundle=packet["passport_bundle"]
    assert all(v["research_verdict"]==verdict for v in bundle["briefs"].values())
    assert verdict["headline"] in summarize(bundle)
    assert invoke_tool("moonlit_demo",{"case":"missing"})["research_verdict"]["status"]=="withheld"
