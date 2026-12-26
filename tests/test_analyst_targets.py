"""Public fictional inputs only. No provider credentials or real research observations."""

from copy import deepcopy
import pandas as pd
import pytest

from src.analyst_targets import (
    consensus,
    target_series,
    valuation_balance,
    yahoo_events,
    POLICY,
)
from src.research_evidence import build_evidence, company_readout, brief
from scripts.build_moonlit_showcase import showcase_inputs

DAY = "2026-12-24"


def calls():
    return [
        dict(firm=firm, date="2026-12-15", target=100 + n, currency="USD")
        for n, firm in enumerate(POLICY)
    ]


def test_weights_expiry_and_exact_names():
    data = calls()
    data[0].update(date="2026-09-25")
    data[2].update(date="2026-06-24")
    data[3].update(date="2026-06-23")
    data.append({**data[1], "firm": "Goldman Sachs lookalike", "target": 1000})
    result = consensus(data, DAY)
    f = {x["firm"]: x for x in result["firms"]}
    assert len(f) == 4 and "Wells Fargo" not in f
    assert f["JPMorgan"]["raw"] == pytest.approx(0.625)
    assert sum(x["weight"] for x in f.values()) == pytest.approx(1)
    assert max(x["weight"] for x in f.values()) <= 0.45
    assert result["mean"] == pytest.approx(
        sum(x["weight"] * x["target"] for x in f.values())
    )


def test_one_firm_one_update_and_withdrawals():
    data = calls()
    data.extend(
        [
            {**data[0], "firm": "J.P. Morgan", "date": "2026-12-21", "target": 121},
            {**data[1], "date": "2026-12-22", "withdrawn": True},
            {**data[2], "date": "2026-12-26", "target": 800},
            {**data[3], "target": 444},
        ]
    )
    f = {x["firm"]: x for x in consensus(data, DAY)["firms"]}
    assert set(f) == {"JPMorgan", "Bernstein", "Jefferies"}
    assert f["JPMorgan"]["target"] == 121 and f["Bernstein"]["target"] == 102
    assert consensus(data, DAY, ["2026-12-17"])["status"] == "insufficient"


def test_invalid_or_stale_records_never_vote():
    for value in (0, -1, None, True, float("nan"), float("inf")):
        assert consensus([{**x, "target": value} for x in calls()], DAY)["count"] == 0
    assert consensus([{**x, "currency": "EUR"} for x in calls()], DAY)["count"] == 0
    assert (
        consensus([{**x, "date": "2026-07-01"} for x in calls()], DAY)["status"]
        == "insufficient"
    )
    assert consensus(calls()[:2], DAY)["mean"] is None
    assert (
        consensus(calls()[:3] + [dict(calls()[3], target=800)], DAY)["status"]
        == "fragile"
    )


def test_personal_weights_require_dated_sources():
    data = calls()
    data[0].update(analyst="Demo Analyst", conviction="high")
    raw = lambda m: next(
        i for i in consensus(data, DAY, profiles=m)["firms"] if i["firm"] == "JPMorgan"
    )
    assert raw({})["conviction"] == 1
    key = ("JPMorgan", "Demo Analyst")
    profile = {
        key: {
            "from": "2026-01-01",
            "through": "2026-12-31",
            "record": "documented",
            "relevant_training": True,
            "source": "Fictional biography",
        }
    }
    data[0]["conviction_source"] = "Fictional research note"
    assert raw(profile)["personal"] == pytest.approx(1.1 * 1.02)
    assert raw(profile)["conviction"] == 1.05
    profile[key]["from"] = "2027-01-01"
    assert raw(profile)["personal"] == 1


def test_provider_fields_and_early_close():
    frame = pd.DataFrame(
        [
            {"Firm": "JPMorgan", "currentPriceTarget": {"raw": 101}},
            {"Firm": "Bernstein", "currentPriceTarget": 200},
        ],
        index=pd.to_datetime(["2026-12-24 17:59", "2026-12-24 18:01"]),
    )
    events = yahoo_events(frame, DAY)
    assert len(events) == 1 and events[0]["target"] == 101


def test_monthly_snapshots_do_not_backfill_later_calls():
    data = calls()
    report = target_series(data, "XYZ", DAY, 80.0, [], DAY, source="Synthetic")
    assert report["signal"] == "above" and len(report["monthly"]) == 5
    assert all(x["mean"] is None for x in report["monthly"])
    assert report["without_min"] <= report["mean"] <= report["without_max"]
    refs = {
        "trailing": {"class": "near"},
        "history": {"class": "near"},
        "forward": {"class": "near"},
    }
    assert valuation_balance(refs, {})["label"] == "mixed"
    assert valuation_balance(refs, report)["label"] == "supportive"
    assert valuation_balance(refs, report)["without_analysts"] == dict(
        label="mixed", coverage=0.60, balance=0
    )
    assert valuation_balance({}, report)["label"] == "insufficient"
    assert valuation_balance(refs, {**report, "status": "fragile"})["label"] == "mixed"


def test_target_changes_assessment_while_health_is_invariant():
    p, relative, val, filed, model = showcase_inputs()

    def build(v):
        return build_evidence(
            p,
            relative=relative,
            valuation=v,
            filed=filed,
            business_model=model,
            detail_requested=True,
        )

    before = build(val)
    down = deepcopy(val)
    down["analyst_targets"] = target_series(
        [{**c, "target": 65} for c in calls()],
        p["ticker"],
        DAY,
        down["target"]["price"],
        [],
        DAY,
        source="Synthetic",
    )
    after = build(down)
    assert before["business"] == after["business"]
    assert before["core_evidence_id"] == after["core_evidence_id"]
    assert before["evidence_id"] != after["evidence_id"]
    assert before["valuation"]["balance"]["label"] == "supportive"
    assert after["valuation"]["balance"]["label"] == "mixed"
    for context in ("entry", "downside", "upside"):
        assert set(company_readout(p, down)) <= {
            x["text"] for x in brief(after, context)["observations"]
        }
    down["analyst_targets"]["ticker"] = "OTHER"
    assert "analyst_targets" not in build(down)["valuation"]
    val["research_generation"] = "OTHER"
    assert "balance" not in build(val)["valuation"]


def test_yahoo_adapter_uses_dated_calls_and_requires_split_history(monkeypatch):
    from server import valuation_service as service
    from src.market_hours import _calendar
    from types import SimpleNamespace

    feed = pd.DataFrame(
        [{"Firm": r["firm"], "currentPriceTarget": r["target"]} for r in calls()],
        index=[pd.Timestamp("2026-12-15 16:00")] * 5,
    )
    bars = pd.DataFrame(
        {"Stock Splits": 0.0},
        index=_calendar("XNYS").sessions_in_range("2025-01-01", DAY),
    )
    monkeypatch.setattr(
        service.yf, "Ticker", lambda t: SimpleNamespace(upgrades_downgrades=feed)
    )
    monkeypatch.setattr(service, "yahoo_call", lambda fn: fn())
    monkeypatch.setattr(service, "yahoo_history", lambda *a, **kw: bars)
    fetch = lambda: service.analyst_reference(
        "XYZ", DAY, dict(ticker="XYZ", price=80.0, quote_currency="USD")
    )
    assert fetch()["signal"] == "above"
    bars.loc[DAY, "Stock Splits"] = 2
    assert fetch()["status"] == "insufficient"
    bars.drop(index=bars.index[-1], inplace=True)
    assert fetch()["status"] == "unavailable"


def test_prior_month_close_excludes_late_calls():
    frame = pd.DataFrame(
        [
            {"Firm": "JPMorgan", "currentPriceTarget": 90},
            {"Firm": "JPMorgan", "currentPriceTarget": 150},
        ],
        index=pd.to_datetime(["2026-11-30 20:30", "2026-11-30 21:30"]),
    )
    events = yahoo_events(frame, DAY)
    november = consensus(events, "2026-11-30")
    assert november["firms"][0]["target"] == 90
    assert consensus(events, DAY)["count"] == 0  # conflicting reports on one day
