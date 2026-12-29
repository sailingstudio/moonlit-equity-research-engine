"""Refactor guard: terminology is not a new numerical or public-wire version."""
from copy import deepcopy
from importlib import import_module
from pathlib import Path
import hashlib
import json

import pytest
from moonlit_sdk import Claim, audit_claim, load_demo, metric_specs, tool_manifest, verify_bundle, verify_claim_card, verify_source
from moonlit_sdk.passport import VerificationError, build_passport
from scripts.build_moonlit_demo import build_demo, demo_payload
from server import agent_api, moonlit_main

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
CASES = json.loads((FIXTURES / "prior-v4-wire.json").read_text())

# Only identity digests and explicitly audited reader-facing strings may change.
# Every observation value, null, unit, status, method version and key is checked.
COPY_SUBSTITUTIONS = {
    "Descriptive causal replay of a frozen historical taxonomy; no buy signal or future probability.": "Chronological rule-based classification of the observed price path; no buy signal or future probability.",
    "Deep pullback from a completed 126-close peak.": "Price is at least 20% below its highest adjusted close over the last 126 completed sessions.",
    "The observed lifecycle shows active pressure or a retest.": "The observed price-path classification indicates continued selling pressure or a retest.",
    "Same-generation named-industry excess return is not available.": "Named-industry excess return from the same research generation is not available.",
    "Comparable observed risk grade unavailable.": "Comparable historical price-risk grade unavailable.",
    "Is weakness company-specific relative to its reference group, or shared by peers?": "Is the observed price decline larger or smaller than the named industry or market proxy?",
    "Is the rising price consistent with the independently reviewed valuation range?": "How do the observed price rise and current P/E multiples compare with the separately reviewed valuation references?",
    "Recent price path shows stabilization or repair evidence; no forecast is implied.": "The observed price path meets defined stabilization or rebound criteria; no forecast is implied.",
    "Current matching Second" " Gate market evidence unavailable or stale.": "Current matching market evidence unavailable or stale.",
    "A comparable lifecycle reading is not available.": "A comparable price recovery classification is not available.",
    "Price distance from the recent peak is observed; it is not an intrinsic value discount.": "Price distance below the highest adjusted close over the last 126 completed sessions; not a measure of intrinsic value.",
    "The price is outside or has mixed evidence within the pullback protocol.": "Observed price is outside the pullback criteria or shows mixed recovery evidence.",
}

def prior_projection(value):
    """Check only the two intentional changes before comparing frozen v4 data."""
    if isinstance(value, list):
        return [prior_projection(v) for v in value]
    if not isinstance(value, dict):
        return value
    old = {k:prior_projection(v) for k,v in value.items()}
    if "evidence_order" in old and "questions" in old:
        # Project only the new, separately validated brief extension out of the v4 wire.
        verdict = old.pop("research_verdict")
        assert verdict["version"] == "moonlit-research-verdict-v2"
        assert verdict["score_effect"] is False
    if "path_evidence" in old and "lifecycle" in old:
        path = old.pop("path_evidence")
        assert path["version"] == "observed-path-v1"
        assert path["as_of"] == old["as_of"] and path["score_effect"] is False
    if "beta126" in old and "grade_basis" in old:
        context = old.pop("context")
        assert set(context) == {"version","driver","ewma_rms","tail_loss_5pct","intervals"}
        assert context["version"] == "path-statistics-v1"
        assert context["intervals"] == 126
    if "timing_state" in old and "state" in old:
        assert old["version"] == "observed-recovery-v2-bounded-history"
        # Downside passes exactly 10% one day before the old float comparison.
        if old.get("episode_start") == "2026-10-15":
            assert old["age_sessions"] in (49,48,44)
            old["age_sessions"] -= 1
            old["episode_start"] = "2026-10-16"
        old["version"] = "phase2-recovery-2026-12-25-v1-descriptive"
    return old


def compare_wire(actual, expected, path=()):
    if isinstance(expected, dict):
        assert isinstance(actual,dict) and set(actual)==set(expected), path
        for key in expected:
            if key in ("evidence_id","core_evidence_id"):  # textual changes also change these hashes
                assert isinstance(actual[key],str) and len(actual[key])==64, (*path,key)
            else:
                compare_wire(actual[key],expected[key],(*path,key))
    elif isinstance(expected,list):
        assert isinstance(actual,list) and len(actual)==len(expected),path
        for n,(a,b) in enumerate(zip(actual,expected)):
            compare_wire(a,b,(*path,n))
    elif isinstance(expected,float):
        assert actual==pytest.approx(expected,abs=1e-12,rel=1e-10),path
    else:
        replacement=expected
        if isinstance(expected,str) and expected in COPY_SUBSTITUTIONS:
            assert path[-1] in ("text","note","reason") or len(path)>1 and path[-2]=="questions", path
            replacement=COPY_SUBSTITUTIONS[expected]
        assert type(actual)==type(replacement) and actual==replacement,path

@pytest.mark.parametrize("case",sorted(CASES))
def test_prior_v4_wire_and_values_remain_compatible(case):
    fresh=build_demo(case)
    for k,data in CASES[case]["expected"].items():
        compare_wire(prior_projection(fresh[k]),data,(case,k))
    assert verify_bundle(fresh)["data_mode"]=="synthetic_demo"
    assert set(fresh["briefs"])=={"entry","downside","upside"}
    raw=demo_payload(case)
    assert "second_gate_market" in raw
    assert raw["second_gate_market"]["version"]=="second-gate-market-v2-completed-prefix"
    assert raw["second_gate_market"]["risk_version"]=="second-gate-observed-risk-v2-inclusive-boundary"
    assert fresh["evidence"]["version"]=="second-gate-evidence-v4"
    assert fresh["factor_registry"]["version"]=="second-gate-factor-registry-v2"
    assert fresh["passport"]["version"]=="moonlit-evidence-passport-v1"
    assert "health8" in {f["id"] for f in fresh["factor_registry"]["factors"]}

@pytest.mark.parametrize("version,sha",[
    (4,"8ca8dc06519aad1145e8c1af37d9f8eb708c9ef8afe74490adf6070cce02cd44"),
])
def test_pre_rename_receipt_integrity_and_exact_claim(version,sha):
    path=FIXTURES/f"archived-v{version}-entry.json"
    assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
    old=json.loads(path.read_bytes())
    original=verify_bundle(old)
    assert old["evidence"]["version"]=="second-gate-evidence-v4"
    claim=Claim.from_mapping({"ticker":"DEMO-A","as_of":"2026-12-24","metric_id":"depth126","operator":"ge","threshold":"0.20","unit":"fraction","basis":"adj_close_peak126"})
    card=audit_claim(old,claim)
    assert card["status"]=="supported"
    assert verify_claim_card(card,old)["status"]=="claim_card_reconstructed"
    current=audit_claim(load_demo("entry"),claim)
    assert current["observation"]["value"]==card["observation"]["value"]
    assert current["receipt_identity"]["evidence_version"]==card["receipt_identity"]["evidence_version"]
    assert verify_bundle(old)==original

def test_route_method_and_tools_wire_contract():
    expected_app={
        ("/api/historical-patterns","GET"),("/api/model-validation","GET"),("/api/strategy-lab","GET"),
        ("/api/preview/config","GET"),("/api/preview/provider-authorization","POST"),("/api/demo/{case}","GET"),("/api/demo-workbench/showcase","GET"),("/api/health","GET"),
        ("/api/moonlit/search","GET"),("/api/research/{ticker}/progress","GET"),("/api/research/{ticker}","GET"),
        ("/api/research/{ticker}/timing","GET"),("/api/research/{ticker}/valuation","GET"),
        ("/api/research/{ticker}/history","GET"),("/api/research/{ticker}/intraday","GET"),
        ("/api/watchlist","GET"),("/api/watchlist","POST"),("/api/watchlist/{ticker}","DELETE"),
        ("/api/moonlit/watchlist/refresh","POST"),("/api/moonlit/watchlist/refresh","GET"),
    }
    def methods(app):return {(r.path,m) for r in app.routes if r.path.startswith("/api/") for m in r.methods}
    assert methods(moonlit_main.app)==expected_app
    assert methods(agent_api.app)=={("/api/health","GET"),("/api/capabilities","GET"),("/api/demo/{case}","GET"),("/api/research/{ticker}/timing","GET")}
    manifest=tool_manifest(allow_provider_read=True,allow_full_detail=True)
    assert manifest["version"]=="moonlit-agent-tools-v1"
    assert [t["name"] for t in manifest["tools"]]==["moonlit_demo","moonlit_metric_specs","moonlit_audit_claim","moonlit_read_security"]
    tools={t["name"]:t["input_schema"] for t in manifest["tools"]}
    assert set(tools["moonlit_audit_claim"]["required"])=={"passport_bundle","claim"}
    assert tools["moonlit_read_security"]["properties"]["context"]["enum"]==["entry","downside","upside"]
    assert tools["moonlit_read_security"]["properties"]["detail"]["enum"]==["core","full"]
    assert {m["metric_id"] for m in metric_specs()["metrics"]}=={
        "beta126","depth126","downside20","drawdown20","forward_pe","industry_excess20","return20","return5","rsi14","spy_excess20","trailing_pe","vol126","vol20","vol63"}

@pytest.mark.parametrize("old,new",[
    ("src.second_gate","src.research_evidence"),
    ("src.second_gate_market","src.market_evidence"),
    ("src.second_gate_factors","src.evidence_registry"),
    ("server.second_gate_service","server.research_evidence_service"),
])
def test_python_compatibility_aliases_are_same_module(old,new):
    assert import_module(old) is import_module(new)

def test_source_hashes_identify_canonical_modules_not_compatibility_wrappers(tmp_path):
    p=load_demo("entry");sources=p["passport"]["manifest"]["engine"]["source_sha256"]
    assert {"src/research_evidence.py","src/market_evidence.py","src/evidence_registry.py",
            "server/research_evidence_service.py"} <= set(sources)
    assert not ({"src/second_gate.py","src/second_gate_market.py","src/second_gate_factors.py",
                  "server/second_gate_service.py","src/second_gate_risk_context.json"} & set(sources))
    assert verify_source(p,ROOT)["status"]=="selected_source_matches"
    assert p["passport"]["manifest"]["engine"]["source_identity_version"]=="moonlit-public-source-v4"
    assert "src/historical_risk_reference.json" not in sources and "src/risk_intelligence_context.json" not in sources
    # An archived receipt still parses as the original source generation. Its
    # source identities must not falsely claim to match the changed checkout.
    old=json.loads((FIXTURES/"archived-v4-entry.json").read_text())
    legacy=verify_source(old,ROOT)
    assert legacy["status"]=="selected_source_differs"
    assert "src/second_gate_market.py" in set(legacy["different"])|set(legacy["missing"])
    # The source checker must not permit reading outside the supplied root.
    target=tmp_path/"src";target.mkdir()
    (target/"market_evidence.py").symlink_to(ROOT/"src/market_evidence.py")
    assert "src/market_evidence.py" in verify_source(p,tmp_path)["missing"]

def test_source_manifest_rejects_artifact_path_injection():
    p=load_demo("entry")
    engine=deepcopy(p["passport"]["manifest"]["engine"])
    engine["source_sha256"]["../untrusted.txt"]="0"*64
    damaged={**p,"passport":build_passport(p["evidence"],p["evidence"],p["briefs"],p["factor_registry"],engine=engine,data_mode="synthetic_demo")}
    with pytest.raises(VerificationError,match="Unsupported source identity name"):
        verify_source(damaged,ROOT)
