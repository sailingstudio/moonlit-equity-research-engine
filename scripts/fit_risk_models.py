"""Fit both risk horizons offline using an operator-supplied daily panel."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.train_range_risk import panel
from src.market_hours import _calendar
from src.native_tracking import METHODS, N, W, PROXIES
from src.range_risk import CHALLENGER_VERSION, LOG6, RIDGE, eligible, features, fit


def log_fit(rows, fields, equal=False):
    """Standardized log ridge with in-sample multiplicative bias correction."""
    x = np.log(rows[list(fields)].to_numpy(float).clip(1e-6))
    if equal:
        x = x.mean(axis=1, keepdims=True)
    y = rows.target.to_numpy(float)
    if (
        len(y) < 252
        or not np.isfinite(x).all()
        or not np.isfinite(y).all()
        or min(y) <= 0
    ):
        raise ValueError("Need at least 252 mature positive observations per fit")
    mean, sd = x.mean(axis=0), x.std(axis=0)
    sd[sd < 1e-10] = 1
    z = ((x - mean) / sd).clip(-6, 6)
    intercept = np.log(y).mean()
    coef = np.linalg.solve(
        z.T @ z + len(z) * RIDGE * np.eye(z.shape[1]), z.T @ (np.log(y) - intercept)
    )
    k = (y / np.exp(intercept + z @ coef)).mean()
    return dict(
        fields=list(fields),
        mean=mean.tolist(),
        sd=sd.tolist(),
        coef=coef.tolist(),
        intercept=float(intercept),
        k=float(k),
    )


def tracking_rows(bars):
    """Daily training examples. Fit the market leg first, then orthogonal industry."""
    dates = _calendar("XNYS").sessions_in_range(bars.date.min(), bars.date.max())
    blocks = []
    for ticker, group in bars.groupby("ticker"):
        if (
            group.proxy.nunique() != 1
            or group.proxy.iloc[0] not in PROXIES
            or group.pool.nunique() != 1
            or group.proxy.isna().any()
        ):
            raise ValueError("One supported proxy and pool per stock required")
        g = group.set_index("date").reindex(dates)
        f, adj = features(g, g.spy)
        s = g.industry.where(g.industry.gt(0) & np.isfinite(g.industry))
        r = adj.pct_change(fill_method=None)
        m = g.spy.pct_change(fill_method=None)
        i = s.pct_change(fill_method=None)
        spread = r - i
        t = f[list(N[-3:])].copy()
        for n in (20, 63, 126):
            t[f"tr{n}"] = spread.rolling(n).std() * np.sqrt(252)

        def cov(a, b):
            return a.rolling(126).cov(b)

        vm = cov(m, m)
        vm = vm.where(vm > 1e-14)
        market = cov(r, m) ** 2 / vm
        residual = cov(i, i) - cov(i, m) ** 2 / vm
        sector = (cov(r, i) - cov(r, m) * cov(i, m) / vm) ** 2 / residual.where(
            residual > 1e-14
        )
        t["market"] = np.sqrt(market * 252)
        t["sector"] = np.sqrt(sector * 252)
        t["own"] = np.sqrt((cov(r, r) - market - sector).clip(lower=0) * 252)
        t["target"] = spread.rolling(63).std().shift(-63) * np.sqrt(252)
        t["end"] = dates.to_series().shift(-63)
        t["ticker"] = ticker
        t["pool"] = group.pool.iloc[0]
        blocks.append(
            t[eligible(g, adj) & (t[list(W)] > 0).all(axis=1) & t.target.gt(0)].dropna()
        )
    return pd.concat(blocks)


def build(bars, cutoff):
    """Do not use the cutoff session, check stocks or unmatured labels."""
    if (
        cutoff.tzinfo is not None
        or cutoff.normalize() != cutoff
        or bars.date.isna().any()
    ):
        raise ValueError("Supply dates without times or time zones")
    bars = bars.loc[bars.date < cutoff].copy()
    if (
        not set(bars.pool) <= {"base", "additional"}
        or bars.groupby("ticker")["sample"].nunique().gt(1).any()
        or not set(bars["sample"]) <= {"train", "check"}
    ):
        raise ValueError("Check pool and train/check assignments")
    bars = bars[bars["sample"] == "train"]
    if bars.groupby(["date", "proxy"]).industry.nunique().gt(1).any():
        raise ValueError("Conflicting industry closes")
    data = panel(bars)
    data = data[data.target.gt(0)]
    level = fit(data)

    def digest(raw):
        return hashlib.sha256(raw).hexdigest()

    level["research_scope"] = dict(
        kind="heritage-expanded24-research-v1",
        score_effect=False,
        training_names=int(data.ticker.nunique()),
        training_observations=len(data),
        protocol_sha256=digest(b"local-daily-log-ridge-v1"),
        fit_source_sha256=digest(Path(__file__).read_bytes()),
    )

    def encode(d):
        return json.dumps(d, allow_nan=False, sort_keys=True, indent=2).encode()

    raw = encode(level)
    log = log_fit(data, LOG6)
    blend = dict(
        version=CHALLENGER_VERSION,
        horizon=21,
        level_model_sha256=digest(raw),
        trained_through=level["trained_through"],
        observations=len(data),
        weight_level=0.5,
        score_effect=False,
        log6=dict(
            fields=log["fields"],
            center=log["mean"],
            scale=log["sd"],
            coef=log["coef"],
            intercept=log["intercept"],
            multiplicative_calibration=log["k"],
        ),
    )
    history = tracking_rows(bars)
    history = history[history.end < pd.Timestamp(cutoff.year, 1, 1)]
    fits = {}
    for name in METHODS:
        rows = history if name == "expanded_three" else history[history.pool == "base"]
        spec = log_fit(rows, N if name == "old_nine" else W, equal=name == "old_equal")
        fits[name] = dict(
            **spec,
            fit_identity="local_fit",
            rows=len(rows),
            names=int(rows.ticker.nunique()),
            last_label=rows.end.max().date().isoformat(),
        )
    tracking = dict(
        version="heritage-native-tracking-model-v1",
        score_effect=False,
        years={str(cutoff.year): fits},
    )
    return {
        "level.json": raw,
        "blend.json": encode(blend),
        "tracking.json": encode(tracking),
    }


def example_bars():
    from scripts.demo_range_risk import fictional_bars

    bars = fictional_bars()
    bars["pool"] = np.where(bars.ticker == "DEMO-B", "additional", "base")
    bars["proxy"] = "XLK"
    dates = bars.date.unique()
    moves = np.random.default_rng(42).normal(0, 0.01, len(dates))
    bars["industry"] = bars.spy * bars.date.map(
        dict(zip(dates, np.exp(moves.cumsum())))
    )
    return bars


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true")
    source.add_argument("--csv", type=Path)
    cli.add_argument("--cutoff", help="First eligible forecast date (YYYY-MM-DD)")
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if not args.demo and not args.cutoff:
        cli.error("--csv requires --cutoff")
    bars = (
        example_bars()
        if args.demo
        else pd.read_csv(args.csv, parse_dates=["date"], dtype={"ticker": str})
    )
    cutoff = pd.Timestamp(args.cutoff or "2024-12-31")
    artifacts = build(bars, cutoff)
    args.output.mkdir(parents=True, exist_ok=False, mode=0o700)
    for name, raw in artifacts.items():
        (args.output / name).write_bytes(raw)
        print(name, hashlib.sha256(raw).hexdigest())
    if args.demo:
        print(
            "Fictional data for software checks only. Never apply these fits to securities."
        )
