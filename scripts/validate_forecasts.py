"""Optional paired, annual evaluation of the exact six public forecast methods."""
from __future__ import annotations

import hashlib
import json
import numpy as np
import pandas as pd

from scripts.fit_risk_models import log_fit
from scripts.train_range_risk import panel
from src.model_validation import METHODS_V2, VERSION_V2, validate_report
from src.range_risk import BASE, RANGE, FEATURES, LOG6, VERSION, estimate, fit

# This particular nested fit retains all three ranges and both downside inputs.
COMBINED15 = BASE + RANGE + ("down5", "down21", "stock_ret")
ENDPOINT24 = tuple(k.replace("range", "endpoint") for k in FEATURES)


def forecasts(data, first_year):
    outputs = []
    for year, test in data[data.date.dt.year >= first_year].groupby(data.date.dt.year):
        train = data[(data["sample"] == "train") & (data.end < pd.Timestamp(year, 1, 1))]
        if train.date.nunique() < 252:
            raise ValueError(f"Need 252 matured training dates before {year}")
        x = test.copy()
        for name, fields in (("level24", FEATURES), ("combined15", COMBINED15),
                             ("endpoint24", ENDPOINT24)):
            x[name] = estimate(fit(train, fields), x)
        log = log_fit(train, LOG6)
        z = (np.log(x[list(LOG6)].to_numpy(float).clip(1e-6)) - log["mean"]) / log["sd"]
        x["log6"] = np.exp(log["intercept"] + z.clip(-6, 6) @ log["coef"]) * log["k"]
        x["blend"] = (x.level24 + x.log6) / 2
        x["last_training_outcome"] = train.end.max()
        outputs.append(x)
    if not outputs:
        raise ValueError("No mature validation origins in the requested years")
    return pd.concat(outputs, ignore_index=True)


def bands(loss, baseline, block):
    """Paired circular blocks of entire dates. Differences use the loss's units."""
    n = len(loss)
    if n < 378:
        return None
    rng = np.random.default_rng(5500 + block)
    results = []
    for _ in range(50):
        starts = rng.integers(n, size=(100, (n + block - 1) // block, 1))
        idx = ((starts + np.arange(block)) % n).reshape(100, -1)[:, :n]
        a, b = loss[idx].mean(axis=1), baseline[idx].mean(axis=1)
        results.append(np.column_stack((np.sqrt(a[:, 0]) - np.sqrt(b[:, 0]), a[:, 1] - b[:, 1])))
    bounds = np.quantile(np.vstack(results), [.025, .975], axis=0)
    return {"rmse": bounds[:, 0].tolist(), "qlike": bounds[:, 1].tolist()}


def score_cohort(group):
    # Keep every finite forecast, including a zero level. Floor only the variance ratio.
    y = group.target
    daily = {}
    for name in METHODS_V2:
        pred = group[name]
        if not np.isfinite(pred).all() or (pred < 0).any():
            raise ValueError("Nonfinite or negative prediction")
        error = pred - y
        u = y.pow(2).clip(lower=1e-8) / pred.pow(2).clip(lower=1e-8)
        values = pd.DataFrame(dict(mse=error**2, qlike=u - np.log(u) - 1,
                                   mae=error.abs(), bias=error))
        daily[name] = values.groupby(group.date).mean()
    scores = []
    for name, observations in daily.items():
        avg = observations.mean()
        scores.append(dict(method=name, rmse=float(np.sqrt(avg.mse)), mae=float(avg.mae),
                           qlike=float(avg.qlike), bias=float(avg.bias)))
    def intervals(left, right):
        a, b = (daily[k][["mse", "qlike"]].to_numpy() for k in (left, right))
        return {str(block): bands(a, b, block) for block in (63, 126)}
    return dict(sample=group["sample"].iloc[0], rows=len(group), dates=group.date.nunique(),
                stocks=group.ticker.nunique(), first_signal=str(group.date.min().date()),
                last_signal=str(group.date.max().date()), last_outcome=str(group.end.max().date()),
                scores=scores, blend_minus_level=intervals("blend", "level24"),
                level_minus_endpoints=intervals("level24", "endpoint24"),
                level_minus_small=intervals("level24", "combined15"))


def create_report(bars, cutoff, artifacts, first_year, dataset_digest, fictional=False):
    bars = bars[bars.date < cutoff].copy()
    origins = forecasts(panel(bars, include_endpoints=True), first_year)
    # Count supplied stock-dates, including rows too recent to have a mature outcome.
    # An entirely excluded cohort is still visible. Never infer gaps as submitted rows.
    coverage = {}
    for sample, rows in bars.loc[bars.date.dt.year >= first_year].groupby("sample"):
        scored = int((origins["sample"] == sample).sum())
        coverage[sample] = dict(supplied=len(rows), excluded=len(rows) - scored)
    level = json.loads(artifacts["level.json"])
    return validate_report(dict(
        version=VERSION_V2, model_version=VERSION, horizon=21, fictional=fictional,
        model_sha256=hashlib.sha256(artifacts["blend.json"]).hexdigest(),
        level_sha256=hashlib.sha256(artifacts["level.json"]).hexdigest(),
        model_training_end=level["trained_through"], dataset_sha256=dataset_digest,
        data_end=str(bars.date.max().date()), first_test_year=first_year, coverage=coverage,
        cohorts=[score_cohort(g) for _, g in origins.groupby("sample")]))
