"""Research-spec refitting checks on fictional inputs only."""
import json
import hashlib
import numpy as np
import pandas as pd
import pytest

from scripts.fit_risk_models import build, completed_month_ends, example_bars, log_fit, tracking_rows
from src.market_hours import _calendar
from src.native_tracking import N, W
from src.range_risk import LOG6, RIDGE

@pytest.mark.parametrize("equal", [False, True])
def test_log_fit_matches_unclipped_ridge_and_rms_calibration(equal):
    # A large standardized outlier distinguishes training clipping from
    # inference clipping. Heterogeneous residuals distinguish mean from RMS.
    rng = np.random.default_rng(542)
    x = rng.normal(size=(400, 3))
    x[-1, 0] = 50
    x[:, 2] = 1
    target = np.exp(.1 + .06 * x[:, 0] + rng.normal(0, .5, len(x)))
    rows = pd.DataFrame(np.exp(x), columns=list(W))
    rows["target"] = target
    actual = log_fit(rows, W, equal=equal)
    z0 = np.log(rows[list(W)].to_numpy().clip(1e-6))
    if equal:
        z0 = z0.mean(axis=1, keepdims=True)
    y = np.log(target.clip(1e-6))
    mu = z0.mean(0)
    sd = z0.std(0).clip(1e-8)
    z = (z0-mu)/sd
    beta = np.linalg.solve(z.T @ z + len(z)*RIDGE*np.eye(z.shape[1]), z.T @ (y-y.mean()))
    ratio = np.exp(y-y.mean()-z.clip(-6,6)@beta)
    rms = np.sqrt(np.mean(ratio**2))
    assert np.allclose(actual["coef"], beta, rtol=0, atol=1e-12)
    assert np.allclose(actual["sd"], sd, rtol=0, atol=1e-12)
    assert actual["k"] == pytest.approx(rms, abs=1e-12)
    assert abs(actual["k"]-ratio.mean()) > .001
    assert np.max(np.abs(z)) > 6

def test_month_end_origins_and_mature_label_cutoff():
    dates = _calendar("XNYS").sessions_in_range("2024-01-02","2024-04-10")
    assert [str(v.date()) for v in completed_month_ends(dates)] == [
        "2024-01-31", "2024-02-29", "2024-03-28"
    ]
    bars = example_bars()
    train = bars[bars["sample"]=="train"]
    rows = tracking_rows(train)
    origins = _calendar("XNYS").sessions_in_range(train.date.min(),train.date.max())
    assert rows.date.isin(completed_month_ends(origins)).all()
    assert set(rows.ticker).isdisjoint(bars[bars["sample"]=="check"].ticker)
    assert all(rows.end > rows.date)
    assert ((origins.get_indexer(rows.end)-origins.get_indexer(rows.date)) == 63).all()
    cutoff = pd.Timestamp("2024-12-31")
    a = build(bars,cutoff)
    level = json.loads(a["level.json"])
    blend = json.loads(a["blend.json"])
    tracking = json.loads(a["tracking.json"])
    assert blend["level_model_sha256"] == hashlib.sha256(a["level.json"]).hexdigest()
    assert blend["log6"]["fields"] == list(LOG6)
    assert blend["weight_level"] == .5
    assert level["trained_through"] < str(cutoff.date())
    assert tracking["fit_protocol"] == "local-heritage-monthend63-log-rms-v2"
    for name, m in tracking["years"]["2024"].items():
        eligible=rows[rows.end < pd.Timestamp("2024-01-01")]
        if name != "expanded_three":
            eligible = eligible[eligible.pool=="base"]
        assert m["rows"] == len(eligible)
        assert m["last_label"] == eligible.end.max().date().isoformat()
        assert m["last_label"] < "2024-01-01"
        fields=N if name=="old_nine" else W
        expected=log_fit(eligible,fields,equal=name=="old_equal")
        assert m["k"] == pytest.approx(expected["k"], abs=1e-12)
