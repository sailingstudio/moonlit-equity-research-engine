"""Synthetic quotes only. Test event time, cohort separation and application wiring."""

import json
import numpy as np
import pandas as pd
import pytest

from scripts.demo_range_risk import fictional_bars
from scripts.train_range_risk import panel, walk_forward, summarize
from scripts.build_moonlit_showcase import showcase_inputs, DATE
from src.market_hours import _calendar
from src.range_risk import estimate, features, fit, readout, attach_outlook, FEATURES
from src.research_evidence import brief, build_evidence


@pytest.fixture(scope="module")
def sample():
    bars = fictional_bars()
    data = panel(bars)
    return bars, data


def test_signals_use_only_prefix_and_label_begins_next_close(sample):
    bars, data = sample
    stock = bars[bars.ticker == "DEMO-A"].set_index("date")
    x, _ = features(stock, stock.spy)
    short = stock.iloc[:600]
    y, _ = features(short, short.spy)
    np.testing.assert_allclose(x.iloc[599], y.iloc[-1])
    row = data[(data.ticker == "DEMO-A") & (data.date == stock.index[599])].iloc[0]
    assert row.end == stock.index[620]
    assert row.target == pytest.approx(
        stock.Close.iloc[599:621].pct_change().std() * np.sqrt(252)
    )
    assert row.systematic**2 + row.residual**2 == pytest.approx(row.vol63**2)
    assert len(FEATURES) == len(set(FEATURES))


def test_walk_forward_never_learns_from_check_stocks_or_same_year(sample):
    _, data = sample
    folds = walk_forward(data, 2023)
    altered = data.copy()
    altered.loc[
        (altered["sample"] == "check") | (altered.end.dt.year >= 2023), "target"
    ] = 9.0
    other = walk_forward(altered, 2023)
    assert (folds.trained_through.dt.year < folds.date.dt.year).all()
    np.testing.assert_allclose(
        folds[folds.date.dt.year == 2023].complete,
        other[other.date.dt.year == 2023].complete,
    )
    scores = summarize(folds)
    assert len(scores) == 14
    assert len(scores[0]["interval_126"]) == 2
    with pytest.raises(ValueError):
        walk_forward(data, 2021)


def test_integrity_gates(sample):
    bars, _ = sample
    for field, value in [("sample", "check"), ("spy", 1.0)]:
        bad = bars.copy()
        bad.loc[0, field] = value
        with pytest.raises(ValueError):
            panel(bad)
    with pytest.raises(ValueError):
        panel(pd.concat([bars, bars.iloc[:1]]))
    bad = bars.copy()
    bad.loc[500, "Volume"] = 0
    q = panel(bad)
    t = q[q.ticker == "DEMO-A"]
    assert t[(t.date <= bars.date.iloc[500]) & (t.end >= bars.date.iloc[500])].empty
    assert t[t.date.between(bars.date.iloc[500], bars.date.iloc[752])].empty


@pytest.fixture()
def live(sample, tmp_path):
    bars, data = sample
    path = tmp_path / "model.json"
    stock = bars[bars["sample"] == "check"].set_index("date").tail(300)
    stock.index = _calendar("XNYS").sessions_window(DATE, -300)
    stock.attrs["adjusted_close_source"] = "provider"
    spy = stock[["spy"]].rename(columns={"spy": "Close"})
    spy.attrs["price_kind"] = "adjusted_close"
    model = fit(data[data["sample"] == "train"])
    path.write_text(json.dumps(model))
    return path, stock, spy, model


def test_estimation_matches_offline_and_decomposes(live):
    path, stock, spy, model = live
    result = readout(path, stock, spy, DATE)
    assert result["status"] == "estimated"
    x, _ = features(stock, spy.Close)
    assert result["annualized_volatility"] == pytest.approx(
        estimate(model, x.tail(1))[0]
    )
    assert result["annualized_volatility"] == pytest.approx(
        result["intercept"] + sum(result["contributions"].values())
    )
    assert (
        readout(path, stock.drop(stock.index[-3]), spy, DATE)["status"] == "unavailable"
    )
    assert (
        readout(path, stock, spy.drop(spy.index[-3]), DATE)["status"] == "unavailable"
    )
    stock.attrs.clear()
    assert readout(path, stock, spy, DATE)["status"] == "unavailable"


@pytest.mark.parametrize(
    "bad",
    [
        {"trained_through": DATE},
        {"trained_through": "2030-01-01"},
        {"fields": []},
        {"horizon": 5},
        {"scale": [0] * len(FEATURES)},
        {"coef": [float("nan")] * len(FEATURES)},
    ],
)
def test_bad_models_are_withheld(live, bad):
    path, stock, spy, model = live
    path.write_text(json.dumps({**model, **bad}))
    assert readout(path, stock, spy, DATE)["status"] == "unavailable"


def test_prediction_reaches_all_briefs_and_disappears_when_stale(live):
    path, stock, spy, _ = live
    p, *_ = showcase_inputs()
    market = p["second_gate_market"]
    base = build_evidence(p)
    attach_outlook(market, stock, spy, None)
    assert base == build_evidence(p)
    attach_outlook(market, stock, spy, path)
    e = build_evidence(p)
    assert e["forecast_status"] == "experimental_volatility_only"
    assert e["core_evidence_id"] != base["core_evidence_id"]
    assert (
        e["market"]["current"]["risk"]["grade"]
        == base["market"]["current"]["risk"]["grade"]
    )
    for context in ("entry", "downside", "upside"):
        assert any(
            o["id"] == "model_review_v1" and "21 sessions" in o["text"]
            for o in brief(e, context)["observations"]
        )
    p["risk_reconciliation"] = {}
    assert (
        build_evidence(p)["market"]["current"]["risk"]["outlook"]["status"]
        == "unavailable"
    )
    p["data_spine"]["market_status"] = "behind"
    assert build_evidence(p)["market"]["current"] is None


def test_calibration_excludes_unfinished_outcomes_and_check_stocks(sample):
    from scripts.train_range_risk import error_band, final_model

    bars, data = sample
    folds = walk_forward(data, 2023)
    cutoff = pd.Timestamp("2024-01-01")
    band = error_band(folds, cutoff)
    assert band["through"] < "2024-01-01"
    assert 126 <= band["dates"] <= 504
    altered = folds.copy()
    altered.loc[(altered["sample"] == "check") | (altered.end >= cutoff), "target"] = (
        9.0
    )
    assert band == error_band(altered, cutoff)
    assert error_band(folds, pd.Timestamp("2023-02-01")) is None
    assert final_model(data, folds, cutoff)["error_band"] == band
    test = folds[folds.date >= cutoff]
    assert (test.band_through < cutoff).all()
    np.testing.assert_allclose(test.lower, test.complete * band["low"])
    np.testing.assert_allclose(test.upper, test.complete * band["high"])


def test_workbench_feature_explanation_is_additive_and_bound_to_model(live):
    path, stock, spy, model = live
    detail={};actual=readout(path,stock,spy,DATE,presentation=detail)
    assert actual==readout(path,stock,spy,DATE)
    assert detail['model_sha256']==actual['model_sha256'] and detail['as_of']==DATE
    assert len(detail['features'])==len(FEATURES)==24
    for k in actual['contributions']:
        group=[f for f in detail['features'] if f['group']==k]
        assert sum(f['contribution'] for f in group)==pytest.approx(actual['contributions'][k])
    for f in detail['features']:
        assert -6<=f['standardized_clipped']<=6
        assert f['contribution']==pytest.approx(f['coefficient']*f['standardized_clipped'])
    absent={};assert readout(path.with_name('absent.json'),stock,spy,DATE,presentation=absent)['status']=='unavailable'
    assert not absent
