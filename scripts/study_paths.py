"""Offline recovery and forward risk study. Never imported by the serving engine."""
import argparse
import json
import numpy as np
import pandas as pd
from src.market_evidence import lifecycle_features, replay_lifecycle, risk_metrics
from src.market_hours import _calendar


def survival(spells):
    """Kaplan-Meier estimate of remaining outside 5% of the fixed peak."""
    remaining, probability, table = len(spells), 1., []
    for day in sorted({d for d, _ in spells}):
        events = sum(d == day and recovered for d, recovered in spells)
        censored = sum(d == day and not recovered for d, recovered in spells)
        probability *= 1 - events/remaining
        table.append(dict(day=day, at_risk=remaining, recovered=events,
                          censored=censored, unrecovered=probability))
        remaining -= events + censored
    return table


def sample(frame, horizon=20):
    if horizon not in (20, 21, 63, 126):
        raise ValueError("Unsupported forward horizon")
    required = ["date", "ticker", "adjusted", "close", "volume", "spy"]
    x = frame[required].copy()
    x["date"] = pd.to_datetime(x.date, format="%Y-%m-%d")
    if (x.empty or x.isna().any().any() or x.duplicated(["ticker","date"]).any()
            or x.groupby("date").spy.nunique().max() > 1):
        raise ValueError("Missing or duplicate input, or inconsistent benchmark")
    values = x[required[2:]].to_numpy(float)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("Positive finite prices and volumes required")
    sessions = _calendar("XNYS").sessions_in_range(x.date.min(), x.date.max())
    if not x.date.isin(sessions).all():
        raise ValueError("Off-calendar observations")
    rows, spells = [], []
    for ticker, group in x.groupby("ticker"):
        g = group.set_index("date").sort_index()
        g = g.reindex(sessions[(sessions >= g.index.min()) & (sessions <= g.index.max())])
        c = g.adjusted
        f = lifecycle_features(c, g.close, g.volume, c.notna(), g.spy)
        f["eligible"] &= g.spy.rolling(20).count().eq(20)
        path = replay_lifecycle(c, f)
        if "episode" in path:
            for _, episode in path.groupby("episode"):
                last = episode.iloc[-1]
                spells.append((int(last.age_sessions), bool(last.fixed_depth <= .05+1e-12)))
        # Every 21st exchange session on a common grid. Include today's close
        # in the future running peak, but never include future data in inputs.
        for date in g.index.intersection(sessions[::21]):
            j = g.index.get_loc(date)
            state = path.state.iloc[j]
            if pd.isna(state):
                continue
            future = c.iloc[j:j+horizon+1]
            if len(future) != horizon+1 or future.isna().any():
                continue
            risk = risk_metrics(c.iloc[j-126:j+1], g.spy.iloc[j-126:j+1])
            ctx = risk["context"]
            rows.append(dict(date=date, end=future.index[-1], ticker=ticker,
                             y=int((1-future/future.cummax()).max() >= .10-1e-12),
                             vol=risk["vol20"], vol63=risk["vol63"], vol126=risk["vol126"],
                             beta=risk["beta126"], downside=risk["downside20"],
                             drawdown=risk["drawdown20"], horizon=horizon, depth=f.depth126.iloc[j],
                             r5=f.r5.iloc[j], r19=f.r20.iloc[j],
                             band=int(risk["grade"][1]), ewma=ctx["ewma_rms"],
                             tail=ctx["tail_loss_5pct"],
                             **{f"s{k}":int(state == k) for k in range(1,11)}))
    return pd.DataFrame(rows), survival(spells)


def predict(train, test, features):
    """Ridge logistic regression. Training-only scaling and fixed penalty."""
    x = train[features].to_numpy(float)
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-10] = 1
    a = np.column_stack((np.ones(len(x)), (x-mean)/scale))
    b = np.column_stack((np.ones(len(test)), (test[features].to_numpy(float)-mean)/scale))
    beta = np.zeros(a.shape[1])
    penalty = np.diag([0.] + [5.]*len(features))
    y = train.y.to_numpy()
    for _ in range(60):
        p = 1/(1+np.exp(-np.clip(a@beta, -35, 35)))
        h = a.T @ ((p*(1-p))[:, None]*a) + penalty
        step = np.linalg.solve(h, a.T@(p-y)+penalty@beta)
        beta -= step
        if np.max(np.abs(step)) < 1e-8:
            return 1/(1+np.exp(-np.clip(b@beta, -35, 35)))
    raise ValueError("Model did not converge")


def score_forecasts(out, key):
    """Report both observation-weighted and equal-date forecast errors."""
    predicted = out[key]
    if not predicted.between(0, 1).all():
        raise ValueError("Invalid forecast probability")
    loss = (predicted-out.y)**2
    # Fixed deciles preserve comparability across models and periods.
    bins = np.minimum(np.floor(predicted*10).astype(int), 9)
    calibration = []
    for decile, group in out.groupby(bins):
        calibration.append(dict(decile=int(decile), observations=len(group),
                                dates=int(group.date.nunique()),
                                predicted=float(group[key].mean()),
                                observed=float(group.y.mean())))
    return dict(brier=float(loss.mean()), predicted=float(predicted.mean()),
                date_weighted_brier=float(loss.groupby(out.date).mean().mean()),
                calibration=calibration)


def evaluate(rows):
    if rows.empty:
        raise ValueError("No complete windows")
    if rows.horizon.nunique() != 1:
        raise ValueError("Evaluate each horizon separately")
    horizon = int(rows.horizon.iloc[0])
    candidates = len(rows)
    rows = rows.dropna(subset=["beta"]).copy()
    if rows.empty:
        raise ValueError("No complete benchmark windows for the common sample")
    risk = ["vol","vol63","vol126","beta","downside","drawdown"]
    if (rows[risk[:3]] <= 0).any().any():
        rows = rows[rows[risk[:3]].gt(0).all(axis=1)].copy()
    for key in risk[:3]:
        rows["log_"+key] = np.log(rows[key])
    risk = ["log_vol","log_vol63","log_vol126",*risk[3:]]
    base = ["vol", "depth", "r5", "r19"]
    stages = [f"s{k}" for k in range(1,11)]
    models = dict(vol=["vol"], base=base, stage=base+stages,
                  extended=base+stages+["band","ewma","tail"],
                  simple_combo=risk, combo_stage=risk+stages,
                  combo_extended=risk+stages+["band","ewma","tail"])
    dates = sorted(rows.date.unique())
    outputs = []
    for i in range(24, len(dates), 12):
        train = rows[rows.end < dates[i]]
        test = rows[rows.date.isin(dates[i:i+12])]
        if train.date.nunique() < 24 or train.y.nunique() != 2:
            continue
        forecasts = {k:predict(train,test,v) for k,v in models.items()}
        outputs.append(test[["date","y"]].assign(frequency=train.y.mean(), **forecasts))
    if not outputs:
        raise ValueError("Need 24 mature training dates, both outcomes and a test block")
    out = pd.concat(outputs)
    results = {}
    for key in ["frequency", *models]:
        results[key] = score_forecasts(out, key)
    # Keep all tickers from each date together. Positive differences favor challenger.
    comparisons = dict(stage="base", extended="base", combo_stage="simple_combo",
                       combo_extended="simple_combo")
    diff = pd.DataFrame({k:(out[ref]-out.y)**2-(out[k]-out.y)**2
                         for k,ref in comparisons.items()})
    for k,ref in comparisons.items():
        results[k]["brier_improvement_vs_"+ref] = float(diff[k].mean())
    grouped = diff.groupby(out.date)
    n = len(grouped)
    block = max(3, (horizon+20)//21)
    if n >= max(24, 6*block):
        rng = np.random.default_rng(42)
        starts = rng.integers(n, size=(1000, (n+block-1)//block, 1))
        idx = ((starts+np.arange(block)) % n).reshape(1000,-1)[:,:n]
        means = grouped.sum().to_numpy()[idx].sum(1)/grouped.size().to_numpy()[idx].sum(1)[:,None]
        for k, limits in zip(diff, np.quantile(means,[.025,.975],axis=0).T):
            results[k]["brier_improvement_vs_"+comparisons[k]+"_95pct"] = limits.tolist()
    return dict(horizon=horizon, block_dates=block, common_sample_exclusions=candidates-len(rows),
                observations=len(out), dates=n, observed=float(out.y.mean()), models=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv")
    parser.add_argument("--horizon", type=int, choices=[20,21,63,126], default=20)
    args = parser.parse_args()
    rows, curve = sample(pd.read_csv(args.csv), args.horizon)
    print(json.dumps(dict(validation=evaluate(rows), recovery=curve), allow_nan=False, indent=2))
