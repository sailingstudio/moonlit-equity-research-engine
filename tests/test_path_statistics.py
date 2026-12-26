import numpy as np
import pandas as pd
import pytest
from src.market_evidence import lifecycle_features, replay_lifecycle, _state
from src.path_statistics import risk_context, robust_reference
from src.market_hours import _calendar
from scripts.study_paths import survival, sample, evaluate


def replay(values):
    c = pd.Series(values, index=pd.bdate_range(end="2025-01-31", periods=len(values)))
    features = lifecycle_features(c,c,c*0+1e6,c.notna(),c*0+100)
    return _state(replay_lifecycle(c,features).iloc[-1])


@pytest.mark.parametrize("scale", [.01, 1, 1000])
def test_exact_boundaries(scale):
    def run(*tail):
        return replay(np.array([100.]*260+list(tail))*scale)
    assert run(90)["age_sessions"] == 0
    assert run(90.000001)["state"] == "outside_pullback"
    assert run(89.999999)["age_sessions"] == 0
    assert run(80,95)["episode_ended"]
    assert not run(80,94.999999)["episode_ended"]
    assert run(80,95,96)["state"] == "outside_pullback"


def test_mid_episode_and_reset():
    a = [100.]*260+[80.]+[90.]*6+[81.]
    assert replay(a)["state"] == "retest"
    assert replay(a[-253:])["history_limited"]
    assert replay(a[-253:]+[100.,90.])["age_sessions"] == 0


def test_reference_and_tail():
    c = pd.Series([100.]*126+[90.])
    r = risk_context(c,.1,.1)
    assert r["driver"] == "drawdown"
    assert r["tail_loss_5pct"] == pytest.approx(.10/6.3)
    assert r["ewma_rms"] == pytest.approx(.1*np.sqrt(252/sum(2**(-i/20) for i in range(126))))
    assert risk_context(c[1:],None,None)["tail_loss_5pct"] is None
    assert robust_reference([8,8,8],12)["log_robust_z"] is None
    assert robust_reference([1,2,4],4)["log_robust_z"] == pytest.approx(1/1.4826)


def test_censoring_and_ties():
    curve = survival([(1,True),(1,False),(3,True),(4,False)])
    assert [r["unrecovered"] for r in curve] == [.75,.375,.375]


def test_walk_forward_prefix_and_calendar():
    dates = _calendar("XNYS").sessions_in_range("2017-01-03","2024-12-31")
    rng = np.random.default_rng(42)
    frames = []
    for ticker in ("A","B","C"):
        c = 100*np.exp(np.cumsum(rng.normal(.0005,.02,len(dates))))
        frames.append(pd.DataFrame(dict(date=dates,ticker=ticker,adjusted=c,close=c,volume=1e7,spy=100+np.sin(np.arange(len(dates))))))
    data = pd.concat(frames)
    full, _ = sample(data)
    prefix, _ = sample(data[data.date <= dates[-300]])
    pd.testing.assert_frame_equal(full[full.end<=dates[-300]].reset_index(drop=True),prefix)
    result = evaluate(full)
    assert result["dates"] >= 24
    assert 0 < result["models"]["base"]["brier"] < 1
    assert len(result["models"]["stage"]["brier_improvement_vs_base_95pct"]) == 2
    assert "brier_improvement_vs_simple_combo_95pct" in result["models"]["combo_stage"]
    longer, _ = sample(data, 63)
    assert evaluate(longer)["horizon"] == 63
    with pytest.raises(ValueError, match="separately"):
        evaluate(pd.concat([full,longer]))
    with pytest.raises(ValueError, match="benchmark"):
        evaluate(full.assign(beta=np.nan))
    with pytest.raises(ValueError):
        sample(pd.concat([data,data.iloc[:1]]))


def test_forecast_weighting_and_inclusive_last_bin():
    from scripts.study_paths import score_forecasts
    data = pd.DataFrame(dict(date=[1,1,1,2], y=[0,0,1,0], forecast=[0.,0.,1.,1.]))
    result = score_forecasts(data, "forecast")
    assert result["brier"] == .25
    assert result["date_weighted_brier"] == .5
    assert result["calibration"][-1] == dict(decile=9, observations=2, dates=2,
                                              predicted=1., observed=.5)
    with pytest.raises(ValueError):
        score_forecasts(data.assign(forecast=np.nan), "forecast")
