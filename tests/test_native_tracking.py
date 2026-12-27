"""Local on-demand lane: local test fits, generated price inputs."""

import os, json, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from src.market_hours import _calendar
from src.native_tracking import (
    prepare_basis,
    readout,
    ENV,
    HASH_ENV,
)
from src.relative_evidence import industry_excess
from src.research_evidence import build_evidence

DAY = "2026-12-24"


@pytest.fixture
def pair(monkeypatch, tmp_path):
    from scripts.fit_risk_models import build, example_bars

    file = tmp_path / "tracking.json"
    file.write_bytes(build(example_bars(), pd.Timestamp(DAY))["tracking.json"])
    monkeypatch.setenv(ENV, str(file))
    monkeypatch.setenv(HASH_ENV, hashlib.sha256(file.read_bytes()).hexdigest())
    dates = _calendar("XNYS").sessions_window(DAY, -253)
    rng = np.random.default_rng(413)
    market = rng.normal(0.0001, 0.01, len(dates))
    sector = 0.8 * market + rng.normal(0, 0.01, len(dates))
    stock = market + sector * 0.3 + rng.normal(0, 0.02, len(dates))
    s = lambda r: pd.Series(100 * np.cumprod(1 + r), index=dates)
    c = s(stock)
    b = pd.DataFrame(
        {
            "Open": c * 0.995,
            "High": c * 1.01,
            "Low": c * 0.98,
            "Close": c,
            "Adj Close": c,
            "Volume": 5e5,
        },
        index=dates,
    )
    b.attrs["adjusted_close_source"] = "provider"
    spy = pd.DataFrame({"Close": s(market)})
    spy.attrs["price_kind"] = "adjusted_close"
    ref = s(sector)
    ref.attrs.update(ticker="SOXX", price_kind="adjusted_close")
    p = {
        "ticker": "TEST",
        "instrument_scope": "full_equity",
        "quote_currency": "USD",
        "fetched_at": "synthetic-unit-fixture",
        "data_spine": {
            "completed_market_date": DAY,
            "expected_completed_date": DAY,
            "market_status": "current",
            "calendar": "XNYS",
            "history_integrity": {"status": "verified"},
        },
    }
    return p, b, spy, ref


def test_exact_fields_and_cutoff(pair):
    p, b, m, s = pair
    p["industry_tracking_basis"] = prepare_basis(p, b, m)
    assert p["industry_tracking_basis"]["status"] == "prepared"
    t = readout(p, "SOXX", s)
    assert t["status"] == "estimated" and t["estimate"] == t["comparison"]["old_nine"]
    assert t["fit_receipts"]["old_nine"]["fit_identity"] == "local_fit"
    assert t["fit_receipts"]["old_nine"]["rows"] >= 252
    assert t["fit_receipts"]["expanded_three"]["rows"] >= 252
    assert t["fit_receipts"]["expanded_three"]["names"] == 12
    assert not t["score_effect"] and not t["prospective_receipt"]
    spread = b["Adj Close"].pct_change() - s.pct_change()
    for j in (20, 63, 126):
        assert np.isclose(t["features"][f"tr{j}"], spread.tail(j).std() * np.sqrt(252))
    for j in (5, 21, 63):
        x = np.log(b.High / b.Low)
        assert np.isclose(
            t["features"][f"range{j}"],
            np.sqrt((x.tail(j) ** 2).mean() * 252 / (4 * np.log(2))),
        )
    doc = json.loads(Path(os.environ[ENV]).read_text())
    for k in ("old_nine", "expanded_three", "old_three", "old_equal"):
        f = t["features"]
        model = doc["years"]["2026"][k]
        x = np.log([f[v] for v in model["fields"]])
        if k == "old_equal":
            x = np.array([x.mean()])
        val = model["k"] * np.exp(
            model["intercept"]
            + np.clip((x - model["mean"]) / model["sd"], -6, 6) @ model["coef"]
        )
        assert np.isclose(t["comparison"][k], val)


@pytest.mark.parametrize(
    "bad",
    [
        "stock_gap",
        "invalid_ohlc",
        "bad_basis",
        "proxy_basis",
        "wrong_series",
        "market_gap",
        "sector_gap",
        "stale",
        "wrong_hash",
        "wrong_proxy",
        "generation_mismatch",
        "modified_basis",
    ],
)
def test_withholds(pair, monkeypatch, bad):
    p, b, m, s = pair
    if bad == "stock_gap":
        b = b.drop(b.index[-3])
    if bad == "invalid_ohlc":
        b.loc[b.index[-2], "High"] = 0
    if bad == "proxy_basis":
        s.attrs.pop("price_kind")
    if bad == "wrong_series":
        s.attrs["ticker"] = "XLK"
    if bad == "bad_basis":
        b.attrs["adjusted_close_source"] = "unknown"
    if bad == "market_gap":
        m = m.iloc[:-1]
    if bad == "sector_gap":
        s = s.iloc[:-1]
    if bad == "stale":
        p["data_spine"]["market_status"] = "behind"
    p["industry_tracking_basis"] = prepare_basis(p, b, m)
    if bad == "wrong_hash":
        monkeypatch.setenv(HASH_ENV, "0" * 64)
    if bad == "generation_mismatch":
        p["fetched_at"] = "different"
    if bad == "modified_basis":
        p["industry_tracking_basis"]["basis"]["market_returns"][0] = 999
    t = readout(p, "BIL" if bad == "wrong_proxy" else "SOXX", s)
    assert t["status"] == "withheld" and "estimate" not in t


def test_full_only_and_bound(pair):
    p, b, m, s = pair
    p["industry_tracking_basis"] = prepare_basis(p, b, m)
    t = readout(p, "SOXX", s)
    relative = dict(
        ticker="TEST",
        date=DAY,
        status="observed",
        benchmark="SOXX",
        market=industry_excess(b["Adj Close"], s, DAY),
        data_spine=dict(research_prepared_at=p["fetched_at"], market_sources=[]),
        industry_tracking=t,
    )
    core = build_evidence(p)
    full = build_evidence(p, relative=relative, detail_requested=True)
    assert core["core_evidence_id"] == full["core_evidence_id"]
    assert core["forecast_status"] == "not_established"
    assert full["forecast_status"] == "experimental_volatility_only"
    assert "industry_tracking" not in core["relative"]
    assert full["relative"]["industry_tracking"] == t
    assert any(o["id"] == "industry_tracking_v1" for o in full["observations"])
    relative["industry_tracking"]["session"] = "2026-12-23"
    new = build_evidence(p, relative=relative, detail_requested=True)
    assert new["relative"]["industry_tracking"]["status"] == "withheld"


def test_integrated_offline_verdict_and_mature_labels():
    from scripts.demo_risk_verdict import example
    from scripts.fit_risk_models import build, example_bars

    bundle = example()
    v = bundle["brief"]["research_verdict"]
    assert (
        v["tracking_63"]["annualized"]
        == bundle["evidence"]["relative"]["industry_tracking"]["estimate"]
    )
    assert v["total_21"]["model"] == "24+6"
    assert v["expectations"]["divergence"] is True
    assert "industry_tracking_basis" not in json.dumps(bundle)
    bars = example_bars()
    day = pd.Timestamp("2024-12-31")
    original = build(bars, day)
    bars.loc[(bars["sample"] == "check") | (bars.date >= day), "Adj Close"] = 1.0
    assert build(bars, day) == original
    bars.loc[bars.date.dt.year == 2024, "industry"] *= 1.1
    assert build(bars, day)["tracking.json"] == original["tracking.json"]


def test_malformed_cutoff_fails_closed_even_with_matching_digest(pair, monkeypatch):
    p, b, m, s = pair
    p["industry_tracking_basis"] = prepare_basis(p, b, m)
    file = Path(os.environ[ENV])
    data = json.loads(file.read_bytes())
    data["years"]["2026"]["old_nine"]["last_label"] = "0000-11-40"
    file.write_text(json.dumps(data))
    monkeypatch.setenv(HASH_ENV, hashlib.sha256(file.read_bytes()).hexdigest())
    assert readout(p, "SOXX", s)["status"] == "withheld"
