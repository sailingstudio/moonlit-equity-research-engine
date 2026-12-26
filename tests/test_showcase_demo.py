"""Contract checks for the complete, separately versioned synthetic example."""
import json
import math
import pytest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from moonlit_sdk import load_demo, verify_bundle, verify_source, invoke_tool
from scripts.build_moonlit_showcase import build_showcase
from server import moonlit_main, agent_api

ROOT=Path(__file__).resolve().parents[1]

# NumPy reductions can differ by a few binary floating-point units between
# processors even with identical package versions. Limit replay tolerance to
# the precise paths of the affected 126-return statistics; every other
# value, key, label and classification must match exactly. Receipt integrity
# and hashes are still verified byte-for-byte against each receipt's own
# canonical preimages.
_RISK_SUFFIXES = (
    ("current", "risk"), ("prior", "1", "risk"), ("prior", "5", "risk"),
)
_REPLAY_FLOAT_PATHS = {
    (root, "market", *suffix, metric)
    for root in ("evidence", "core")
    for suffix in _RISK_SUFFIXES
    for metric in ("vol126", "beta126")
} | {
    (root, "risk_intelligence", "current", metric)
    for root in ("evidence", "core")
    for metric in ("vol126", "beta126")
} | {
    ("workbench", "research", "second_gate_market", *suffix, metric)
    for suffix in _RISK_SUFFIXES
    for metric in ("vol126", "beta126")
}


# The weighted norm can differ by one ULP on the release runner.
_REPLAY_FLOAT_PATHS.update(
    (*prefix, *suffix, "context", "ewma_rms")
    for prefix in (("evidence", "market"), ("core", "market"),
                   ("workbench", "research", "second_gate_market"))
    for suffix in _RISK_SUFFIXES
)


def _assert_replay_equal(actual, expected, path):
    assert type(actual) is type(expected), path
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys(), path
        for key in expected:
            _assert_replay_equal(actual[key], expected[key], (*path, key))
    elif isinstance(expected, list):
        assert len(actual) == len(expected), path
        for i, (a, e) in enumerate(zip(actual, expected)):
            _assert_replay_equal(a, e, (*path, i))
    elif path in _REPLAY_FLOAT_PATHS and isinstance(expected, float):
        assert math.isfinite(actual) and math.isfinite(expected), path
        # Eight units in the last place (ULPs) are far smaller than any
        # presentation precision. No arbitrary decimal-scale tolerance.
        assert abs(actual - expected) <= 8 * max(math.ulp(actual), math.ulp(expected)), (
            path, actual, expected
        )
    else:
        assert actual == expected, (path, actual, expected)


def test_showcase_is_built_by_the_actual_engine():
    # The replay is intentionally independent of platform-specific transcendental
    # input generation. Only production arithmetic still runs on frozen inputs.
    with patch("scripts.build_moonlit_showcase._generate_fictional_prices",
               side_effect=AssertionError("replay must use frozen fictional input")):
        b,payload=build_showcase()
    saved=load_demo("showcase")
    for receipt in (b, saved):
        assert verify_bundle(receipt)["data_mode"] == "synthetic_demo"
        assert verify_source(receipt, ROOT)["status"] == "selected_source_matches"
    _assert_replay_equal(
        {k:v for k,v in b["evidence"].items() if k not in ("evidence_id","core_evidence_id")},
        {k:v for k,v in saved["evidence"].items() if k not in ("evidence_id","core_evidence_id")},
        ("evidence",),
    )
    _assert_replay_equal(
        json.loads(b["passport"]["canonical"]["core"]),
        json.loads(saved["passport"]["canonical"]["core"]),
        ("core",),
    )
    assert b["factor_registry"] == saved["factor_registry"]
    assert b["briefs"].keys() == saved["briefs"].keys()
    for key in saved["briefs"]:
        assert {k:v for k,v in b["briefs"][key].items() if k!="evidence_id"} == {
            k:v for k,v in saved["briefs"][key].items() if k!="evidence_id"
        }
    _assert_replay_equal(
        payload, json.loads((ROOT/"moonlit_sdk/fixtures/showcase_workbench.json").read_text()),
        ("workbench",),
    )


def test_replay_tolerance_is_path_specific_and_binary_scale():
    path=("evidence", "market", "current", "risk", "beta126")
    reference=4.392827855516185
    _assert_replay_equal(math.nextafter(reference, math.inf), reference, path)
    with pytest.raises(AssertionError):
        _assert_replay_equal(reference + 1e-10, reference, path)
    with pytest.raises(AssertionError):
        _assert_replay_equal(math.nextafter(reference, math.inf), reference,
                             ("evidence", "valuation", "beta126"))
    with pytest.raises(AssertionError):
        _assert_replay_equal("R3", "R2", ("evidence","market","current","risk","grade"))
    with pytest.raises(AssertionError):
        _assert_replay_equal(True, 1, ("evidence","business","checks_available"))

def test_tag_runner_ewma_replay():
    path = ("evidence", "market", "prior", "5", "risk", "context", "ewma_rms")
    expected = 0.1548437444690606
    _assert_replay_equal(0.15484374446906057, expected, path)
    for wrong_path in (path[:-1]+("tail_loss_5pct",), ("other", "ewma_rms")):
        with pytest.raises(AssertionError):
            _assert_replay_equal(0.15484374446906057, expected, wrong_path)
    with pytest.raises(AssertionError):
        _assert_replay_equal(expected + 9 * math.ulp(expected), expected, path)


def test_showcase_all_applicable_categories_are_observed():
    e=load_demo("showcase")["evidence"]
    m=e["market"]["current"]
    assert e["ticker"]=="DEMO-E" and e["detail_requested"] is True
    assert e["market_status"]=="current" and e["forecast_status"]=="not_established"
    assert m["risk"]["grade"] in ("R1","R2","R3","R4")
    assert all(m["risk"][k] is not None for k in ("vol20","vol63","vol126","beta126","drawdown20","downside20"))
    assert m["lifecycle"]["status"]=="observed"
    assert e["relative"]["status"]=="observed" and e["relative"]["proxy"]=="DEMO-IND"
    assert e["business"]["status"]=="complete" and e["business"]["checks_available"]==8
    assert e["valuation"]["detail_status"]=="complete"
    assert e["valuation"]["references"]["trailing"]["available"]==4
    assert e["valuation"]["references"]["forward"]["available"]==4
    assert e["valuation"]["references"]["history"]["class"]!="unknown"
    assert e["filed_context"]["status"]=="observed" and e["filed_context"]["coverage"]==6
    assert e["filed_context"]["source"] is None
    assert e["business_model"]["status"]=="not_applicable"
    assert e["historical_risk"]["status"]=="not_applicable" and not e["historical_risk"].get("rows")
    assert e["risk_intelligence"]["status"]=="not_applicable" and not e["risk_intelligence"]["historical_grade"]
    assert e["risk_intelligence"]["current"]["grade"]==m["risk"]["grade"]
    assert all(x["status"]=="synthetic" for x in e["source_receipts"])
    assert not [o for o in e["observations"] if o["kind"]=="missing"]
    absent=load_demo("missing")["evidence"]
    assert absent["market"]["current"] is None and absent["business"]["status"]=="unavailable"

def test_workbench_fixture_does_not_contact_provider_or_mutate_watchlist(monkeypatch):
    monkeypatch.delenv("MOONLIT_ENABLE_PROVIDER_READS",raising=False)
    with patch.object(moonlit_main,"research_payload") as real, patch.object(moonlit_main,"valuation_payload") as val, patch.object(moonlit_main,"add_to_watchlist") as watch:
        c=TestClient(moonlit_main.app,base_url="http://127.0.0.1")
        r=c.get("/api/demo-workbench/showcase")
        assert r.status_code==200
        body=r.json()
        assert body["bundle"]==load_demo("showcase")
        p=body["research"];e=body["bundle"]["evidence"]
        assert p["ticker"]==e["ticker"] and p["fetched_at"]==e["research_generation"]
        assert body["valuation"]["research_generation"]==e["research_generation"]
        assert p["financial_health"]["checks_available"]==8
        real.assert_not_called();val.assert_not_called();watch.assert_not_called()
        assert c.get("/api/research/DEMO-E").status_code==403
    a=TestClient(agent_api.app,base_url="http://127.0.0.1")
    assert a.get("/api/demo/showcase").json()==load_demo("showcase")
    assert invoke_tool("moonlit_demo",{"case":"showcase"})["passport_bundle"]==load_demo("showcase")

def _typed(metric="depth126",threshold="0.20",reference=None,operator="ge"):
    from moonlit_sdk import metric_specs
    spec=next(s for s in metric_specs()["metrics"] if s["metric_id"]==metric)
    return dict(ticker="DEMO-E",as_of="2026-12-24",metric_id=metric,operator=operator,
                threshold=threshold,unit=spec["unit"],basis=spec["basis"],reference=reference)

def _reissue_showcase(edit, *,mode="synthetic_demo"):
    from copy import deepcopy
    from moonlit_sdk.passport import canonical,sha256,CORE_OMIT,build_passport
    src=load_demo("showcase"); e=deepcopy(src["evidence"])
    core=json.loads(src["passport"]["canonical"]["core"])
    # Apply shared fields identically; relative details can be edited only in selected.
    edit(e)
    for k in core:
        if k not in ("relative","valuation"):core[k]=deepcopy(e[k])
    # Base valuation can remain unchanged; optional relative evidence is independent.
    core["core_evidence_id"]=sha256(canonical({k:v for k,v in core.items() if k not in CORE_OMIT}))
    core["detail_requested"]=False
    core["observations"]=json.loads(src["passport"]["canonical"]["core"]).get("observations",[])
    e["core_evidence_id"]=core["core_evidence_id"]
    e["evidence_id"]=sha256(canonical({k:v for k,v in e.items() if k!="evidence_id"}))
    briefs={k:{**v,"evidence_id":e["evidence_id"],"observations":e["observations"]} for k,v in src["briefs"].items()}
    p=build_passport(e,core,briefs,src["factor_registry"],engine={},data_mode=mode)
    return {"evidence":e,"brief":briefs["entry"],"briefs":briefs,"factor_registry":src["factor_registry"],"passport":p}

def test_readme_showcase_claim_cli_supported_refuted(tmp_path):
    import subprocess,sys
    p=tmp_path/"showcase.json"; card=tmp_path/"card.json"
    def run(*a):return subprocess.run([sys.executable,"-m","moonlit_sdk",*map(str,a)],capture_output=True,text=True,check=True)
    run("demo","showcase","--json",p)
    def audit(threshold):
        return json.loads(run("audit-claim",p,"--ticker","DEMO-E","--as-of","2026-12-24","--metric","depth126",
            "--op","ge","--threshold",threshold,"--unit","fraction","--basis","adj_close_peak126","--json",card).stdout)
    assert audit("0.20")["status"]=="supported"
    assert audit("0.23")["status"]=="refuted"
    assert json.loads(run("verify-claim",p,card).stdout)["status"]=="claim_card_reconstructed"

def test_role_specific_showcase_claim_sources_and_rejections():
    from moonlit_sdk import audit_claim
    p=load_demo("showcase")
    for metric,ref,pointers in (
      ("depth126",None,[0]),("spy_excess20","SPY",[0,1]),("beta126","SPY",[0,1]),
      ("forward_pe",None,[3]),("industry_excess20","DEMO-IND",[0,2])):
        a=audit_claim(p,_typed(metric,threshold="0",reference=ref))
        assert a["status"] in ("supported","refuted")
        assert [int(r["pointer"].split("/")[-1]) for r in a["source_receipts"] if "/source_receipts/" in r["pointer"]]==pointers
    for changes in ({"basis":"raw close"},{"currency":"HKD"},{"observation":"2026-12-23"},
                    {"retrieved_at":"2026-12-26T00:00:00+00:00"},{"observations":1},
                    {"observations":None},{"name":"Fictional SPY reference"},{"status":"unavailable"}):
        q=_reissue_showcase(lambda e:e["source_receipts"][0].update(changes))
        assert audit_claim(q,_typed())["reason_code"]=="source_receipt_missing"
    q=_reissue_showcase(lambda e:e["source_receipts"].append(dict(e["source_receipts"][0])))
    assert audit_claim(q,_typed())["reason_code"]=="source_receipt_missing"
    q=_reissue_showcase(lambda e:e["source_receipts"].pop(1))
    assert audit_claim(q,_typed("spy_excess20",reference="SPY"))["reason_code"]=="reference_receipt_missing"
    q=_reissue_showcase(lambda e:e["source_receipts"][3].update(basis="Generated valuation references"))
    assert audit_claim(q,_typed("forward_pe"))["reason_code"]=="source_receipt_missing"
    q=_reissue_showcase(lambda e:e["source_receipts"].pop(2))
    assert audit_claim(q,_typed("industry_excess20",reference="DEMO-IND"))["reason_code"]=="reference_receipt_missing"
    q=_reissue_showcase(lambda e:e["relative"]["receipts"][1].update(basis="raw close"))
    assert audit_claim(q,_typed("industry_excess20",reference="DEMO-IND"))["reason_code"]=="reference_receipt_missing"
    for mode in ("live_provider","offline_replay"):
        q=_reissue_showcase(lambda e:None,mode=mode)
        assert audit_claim(q,_typed())["reason_code"]=="source_receipt_missing"
    p["evidence"]["market"]["current"]["depth126"]=.99
    assert audit_claim(p,_typed())["reason_code"]=="passport_unverified"

def test_summary_distinguishes_fictional_missing_and_provider_modes():
    from moonlit_sdk import summarize
    p=load_demo("showcase"); s=summarize(p)
    assert "simulated SPY reference" in s and "Simulated trailing P/E: 24.0×" in s
    assert "provider trailing P/E" not in s.lower() and "simulated forward P/E: 19.0×" in s
    missing=summarize(load_demo("missing"))
    assert "Unavailable below" not in missing and "Price position: Unavailable (no verified completed price path)" in missing
    assert "Market evidence unavailable:" in missing
    old=summarize(load_demo("entry"))
    assert "Unavailable — independent risk-grade calculations did not agree" in old
    real=summarize(_reissue_showcase(lambda e:None,mode="live_provider"))
    assert "Provider trailing P/E: 24.0×" in real and "provider-estimated forward P/E: 19.0×" in real
    assert "simulated" not in real.lower()

def test_explicit_synthetic_provider_cannot_masquerade_as_available():
    from moonlit_sdk import audit_claim
    def masquerade(e):
        e["source_receipts"][0].update(name="Daily prices",basis="provider · native Close / independent adjusted Close",status="available")
    for mode in ("synthetic_demo","offline_replay","live_provider"):
        q=_reissue_showcase(masquerade,mode=mode)
        assert audit_claim(q,_typed())["reason_code"]=="source_receipt_missing"
    q=_reissue_showcase(lambda e:e["relative"]["receipts"][1].update(basis="adjusted_close"))
    assert audit_claim(q,_typed("industry_excess20",reference="DEMO-IND"))["reason_code"]=="reference_receipt_missing"
