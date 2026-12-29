"""Contract tests for observable paths, verdicts and paired validation."""
from copy import deepcopy
import asyncio
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from moonlit_sdk import load_demo, verify_bundle
from moonlit_sdk.verdict import interpret
from scripts.check_forecast import evaluate
from scripts.demo_risk_verdict import example
from scripts.fit_risk_models import build, example_bars
from scripts.train_range_risk import panel
from scripts.validate_forecasts import COMBINED15, ENDPOINT24, create_report, forecasts
from server.moonlit_main import model_validation
from src.market_hours import _calendar
from src.model_validation import load_validation_report, validate_report
from src.path_evidence import matched_ranges, stabilization
from src.range_risk import FEATURES, MARKET, features


def test_same_endpoints_different_daily_ranges():
    a = pd.DataFrame(dict(Open=100., Close=100., Low=99., High=101.), index=range(64))
    b = a.assign(Low=96., High=104.)
    left, right = matched_ranges(a), matched_ranges(b)
    for n in (5, 21, 63):
        assert left[n][1].iloc[-1] == right[n][1].iloc[-1] == 0
        assert left[n][0].iloc[-1] == pytest.approx(0.19067863)
        assert right[n][0].iloc[-1] == pytest.approx(0.76309624)
    b.loc[55, "High"] = np.nan
    result = matched_ranges(b)
    assert np.isfinite(result[5][0].iloc[-1])
    assert np.isnan(result[21][0].iloc[-1]) and np.isnan(result[21][1].iloc[-1])


def test_recurrence_only_counts_known_transitions_ending_yesterday():
    s = [0]*60 + [4, 5, 4, 6, 5]
    reading = stabilization(s)
    assert reading == dict(active=True, entry=True, run_sessions=1, lower_bound=False, prior_entries_63=1)
    assert stabilization(s+[4])["prior_entries_63"] == 2
    assert stabilization(s+[4])["run_sessions"] == 2
    assert stabilization(s[1:])["prior_entries_63"] is None
    s[35] = None
    assert stabilization(s)["prior_entries_63"] is None
    assert stabilization([None, 5, 4])["lower_bound"]
    assert stabilization([5, None])["run_sessions"] is None


def test_calculation_and_verdict_do_not_double_count_signals():
    b = load_demo("showcase")
    e = deepcopy(b["evidence"])
    v = interpret(e)
    assert v["version"] == "moonlit-research-verdict-v2" and v["path"]
    assert all(x["research_verdict"] == v for x in b["briefs"].values())
    c = e["market"]["current"]
    grade = c["risk"]["grade"]
    c["lifecycle"].update(timing_state="stabilizing", status="observed")
    c["path_evidence"]["stabilization"].update(active=True, entry=True, run_sessions=1,
                                               prior_entries_63=3, lower_bound=False)
    v = interpret(e)
    assert "recurred" in " ".join(v["lines"])
    assert v["score_effect"] is False and c["risk"]["grade"] == grade
    c["lifecycle"]["timing_state"] = "early_repair"
    assert interpret(e)["headline"] != v["headline"]
    c["path_evidence"]["as_of"] = "2020-01-01"
    assert interpret(e)["path"] is None
    e["market_status"] = "behind"
    assert interpret(e)["status"] == "withheld" and not interpret(e)["lines"]


def test_equal_blend_preserves_component_disagreement():
    e = deepcopy(load_demo("showcase")["evidence"])
    o = dict(status="estimated", model_kind="heritage-24plus6-primary-v1",
             as_of=e["market_as_of"], horizon=21, annualized_volatility=.33,
             reference=.30, level_component={"annualized_volatility":.28},
             challenger={"corrected_log6":.38})
    e["market"]["current"]["risk"]["outlook"] = o
    a = interpret(e)
    o.update(level_component={"annualized_volatility":.32}, challenger={"corrected_log6":.34})
    b = interpret(e)
    assert a["total_21"]["annualized"] == b["total_21"]["annualized"] == .33
    assert a["total_21"]["components_disagree"] and not b["total_21"]["components_disagree"]
    assert a["summary"] != b["summary"]


@pytest.fixture(scope="module")
def paired():
    bars = example_bars()
    cutoff = pd.Timestamp("2024-12-31")
    files = build(bars, cutoff)
    report = create_report(bars, cutoff, files, 2023, "a"*64, True)
    return files, report


def test_exact_feature_sets_and_training_cutoff():
    assert len(COMBINED15) == 15 and len(ENDPOINT24) == 24
    assert set(FEATURES)-set(COMBINED15) == set(MARKET) | {"jump", "drawdown"}
    bars = example_bars()
    a = bars[bars.ticker=="DEMO-A"].set_index("date")
    x, _ = features(a, a.spy)
    for n, (hl, _) in matched_ranges(a).items():
        assert hl.iloc[-1] == pytest.approx(x[f"range{n}"].iloc[-1])
    frame = panel(bars, include_endpoints=True)
    frozen = forecasts(frame, 2023)
    assert (frozen.last_training_outcome.dt.year < frozen.date.dt.year).all()
    frame.loc[frame["sample"]=="check", "target"] *= 3
    pd.testing.assert_frame_equal(frozen[["level24","blend"]], forecasts(frame, 2023)[["level24","blend"]])


def test_paired_validation_binds_both_files(paired, tmp_path, monkeypatch):
    files, report = paired
    for name, raw in files.items():
        (tmp_path/name).write_bytes(raw)
    path = tmp_path/"validation.json"
    path.write_text(json.dumps(report))
    for key, name in (("MODEL","level.json"), ("CHALLENGER","blend.json"), ("VALIDATION","validation.json")):
        monkeypatch.setenv("MOONLIT_RISK_"+key, str(tmp_path/name))
    digest = hashlib.sha256(files["blend.json"]).hexdigest()
    def result():
        return asyncio.run(model_validation(digest, report["model_training_end"], "2025-01-02"))
    assert result()["status"] == "available"
    assert {c["sample"] for c in report["cohorts"]} == {"train","check"}
    for cohort in report["cohorts"]:
        counts = report["coverage"][cohort["sample"]]
        assert counts["excluded"] > 0 and counts["supplied"] == counts["excluded"] + cohort["rows"]
    incorrect = deepcopy(report)
    incorrect["coverage"]["check"]["excluded"] += 1
    with pytest.raises(ValueError):
        validate_report(incorrect)
    assert report["cohorts"][0]["blend_minus_level"]["126"] is not None
    (tmp_path/"blend.json").write_bytes(files["blend.json"] + b" ")
    assert result()["status"] == "unavailable"
    assert load_validation_report(path,digest,training_end="2017-01-01",as_of="2018-01-01")["status"]=="unavailable"
    for key, val in [("raw_prices", [1,2]), ("bias", float("inf")), ("qlike", -1), ("method", "unknown")]:
        bad = deepcopy(report)
        bad["cohorts"][0]["scores"][0][key] = val
        with pytest.raises(ValueError):
            validate_report(bad)


def test_forecast_outcome_pending_missing_complete():
    b = example()
    origin = verify_bundle(b)["market_as_of"]
    cal = _calendar("XNYS")
    start = cal.sessions.get_loc(pd.Timestamp(origin))
    dates = cal.sessions[start:start+22]
    prices = pd.DataFrame({"ticker":b["evidence"]["ticker"], "date":dates, "Adj Close":np.arange(100,122)})
    day = str(dates[-1].date())
    assert evaluate(b, prices, origin)["status"] == "pending"
    assert evaluate(b, prices.drop(7), day)["status"] == "incomplete"
    with pytest.raises(ValueError):
        evaluate(b, pd.concat([prices,prices]), day)
    done = evaluate(b, prices, day)
    assert done["mode"] == "synthetic_demo" and done["status"] == "evaluated"
    assert done["realized"] == pytest.approx(prices["Adj Close"].pct_change().std()*np.sqrt(252))



def test_core_watchlist_summary_and_offline_brief_share_the_same_verdict():
    from scripts.build_moonlit_demo import demo_payload
    from server.research_service import research_evidence_row
    from src.research_evidence import build_evidence
    from src.evidence_store import normalize_research_frame
    for case in ("entry", "downside", "upside", "missing"):
        payload = demo_payload(case)
        v = interpret(build_evidence(payload))
        row = research_evidence_row(payload)
        record = normalize_research_frame([row]).iloc[0]
        if v["status"] == "observed":
            assert v["summary"] == record["research_summary"]
            assert v["summary"] == load_demo(case)["brief"]["research_verdict"]["summary"]
        else:
            assert pd.isna(record["research_summary"])


def test_scenario_walkthrough_keeps_grade_and_preserves_each_caution():
    from scripts.demo_risk_verdict import scenarios
    cases = scenarios()
    assert cases["No local model"]["total_21"] is None
    assert cases["Both branches"]["total_21"]["model"] == "24+6"
    assert cases["Missing log branch"]["total_21"]["model"] == "24-input fallback"
    first, repeat = cases["First entry in window"], cases["Repeat entry"]
    assert first["path"]["stabilization"]["prior_entries_63"] == 0
    assert repeat["path"]["stabilization"]["prior_entries_63"] == 1
    assert first["headline"] == repeat["headline"] and first["summary"] != repeat["summary"]
    assert "recurred" in repeat["summary"]
    for v in cases.values():
        assert v["score_effect"] is False
        assert all(c in v["summary"] for c in v["cautions"])


def test_risk_boundary_and_analyst_dependence_do_not_rewrite_financial_health():
    from src.market_evidence import observed_risk_grade
    e = deepcopy(load_demo("showcase")["evidence"])
    original = deepcopy(e["business"])
    risk = e["market"]["current"]["risk"]
    balance = e["valuation"]["balance"]
    risk["grade"] = observed_risk_grade(.0999, .16, corrected=True)
    low = interpret(e)
    risk["grade"] = observed_risk_grade(.10, .16, corrected=True)
    high = interpret(e)
    assert "R2" in low["headline"] and "R3" in high["headline"]
    assert "elevated observed risk" in high["summary"] and "elevated observed risk" not in low["summary"]
    balance["without_analysts"]["label"] = "mixed"
    qualified = interpret(e)
    assert "when analyst targets are removed" in qualified["summary"]
    assert "when analyst targets are removed" not in high["summary"]
    assert e["business"] == original and qualified["stage"] == low["stage"]
