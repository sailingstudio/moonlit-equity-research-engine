"""Train and evaluate a private 21-session risk model on authorized daily OHLCV."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.market_hours import _calendar
from src.range_risk import (
    BASE,
    FEATURES,
    HORIZON,
    MARKET,
    RANGE,
    estimate,
    features,
    fit,
    eligible,
)

VARIANTS = {
    "calibrated": ("reference", "vol63"),
    "har": BASE,
    "market": BASE + MARKET,
    "range": BASE + RANGE,
    "complete": FEATURES,
}


def panel(bars, *, include_endpoints=False):
    """Align before making labels. Never compress missing trading days."""
    if (
        bars.empty
        or bars.duplicated(["date", "ticker"]).any()
        or bars[["date", "ticker", "sample"]].isna().any().any()
        or not set(bars["sample"]) <= {"train", "check"}
        or bars.groupby("ticker")["sample"].nunique().gt(1).any()
        or bars.groupby("date").spy.nunique().gt(1).any()
    ):
        raise ValueError(
            "Check ticker, sample assignment, benchmark and duplicate dates"
        )
    cal = _calendar("XNYS")
    sessions = cal.sessions_in_range(bars.date.min(), bars.date.max())
    if not bars.date.isin(sessions).all():
        raise ValueError("Unexpected exchange date")
    frames = []
    for ticker, g in bars.groupby("ticker"):
        a = g.set_index("date").reindex(sessions)
        x, adj = features(a, a.spy)
        if include_endpoints:
            from src.path_evidence import matched_ranges
            for n, (_, endpoint) in matched_ranges(a).items():
                x[f"endpoint{n}"] = endpoint
        x["reference"] = x[list(BASE)].mean(axis=1, skipna=False)
        x["target"] = adj.pct_change(fill_method=None).rolling(HORIZON).std().shift(
            -HORIZON
        ) * np.sqrt(252)
        x["end"] = sessions.to_series().shift(-HORIZON)
        x["ticker"] = ticker
        x["sample"] = g["sample"].iloc[0]
        frames.append(x[eligible(a, adj)].dropna())
    return (
        pd.concat(frames)
        .rename_axis("date")
        .reset_index()
        .sort_values(["date", "ticker"])
    )


def error_band(history, cutoff):
    """Pool only past walk-forward errors in the training cohort.

    Equal date weights limit the influence of varying cross-section size.
    These are empirical percentiles. Overlap and regime changes preclude a
    distribution-free coverage guarantee.
    """
    g = history[
        (history["sample"] == "train") & (history.end < cutoff) & (history.complete > 0)
    ]
    dates = np.sort(g.date.unique())[-504:]
    if len(dates) < 126:
        return None
    g = g[g.date.isin(dates)]
    relative = g.target / g.complete
    weights = 1 / g.groupby("date").target.transform("size")
    order = np.argsort(relative.to_numpy())
    cdf = np.cumsum(weights.to_numpy()[order])
    low, high = relative.to_numpy()[order][
        np.searchsorted(cdf, cdf[-1] * np.array([0.1, 0.9]))
    ]
    if not 0 <= low < high < 100:
        return None
    return dict(
        low=float(low),
        high=float(high),
        dates=len(dates),
        through=str(g.end.max().date()),
    )


def final_model(data, folds, cutoff):
    """Final deployment fit never uses check stocks or same-day outcomes."""
    model = fit(data[(data["sample"] == "train") & (data.end < cutoff)])
    model["error_band"] = error_band(folds, cutoff)
    return model


def walk_forward(data, first_year):
    """Freeze parameters at the start of each test year."""
    blocks, history = [], []
    for year in sorted(data.date.dt.year.unique()):
        if year < first_year - 3:
            continue
        train = data[
            (data["sample"] == "train") & (data.end < pd.Timestamp(year, 1, 1))
        ]
        test = data[data.date.dt.year == year].copy()
        if train.date.nunique() < 252:
            if year < first_year:
                continue
            raise ValueError(f"Need 252 mature training dates before {year}")
        test["trained_through"] = train.end.max()
        for name, fields in VARIANTS.items():
            if year >= first_year or name == "complete":
                test[name] = estimate(fit(train, fields), test)
        if year >= first_year:
            band = (
                error_band(pd.concat(history), pd.Timestamp(year, 1, 1))
                if history
                else None
            )
            test["lower"] = test.complete * band["low"] if band else np.nan
            test["upper"] = test.complete * band["high"] if band else np.nan
            test["band_through"] = pd.Series(
                pd.Timestamp(band["through"]) if band else pd.NaT,
                index=test.index,
                dtype="datetime64[ns]",
            )
            blocks.append(test)
        history.append(test[["date", "sample", "end", "complete", "target"]])
    if not blocks:
        raise ValueError("No evaluation dates")
    return pd.concat(blocks, ignore_index=True)


def summarize(test):
    """Resample whole dates together. All models see identical stocks and dates."""
    rows = []
    methods = ["vol63", "reference", *VARIANTS]
    for group, g in test.groupby("sample"):
        errors = g[methods].sub(g.target, axis=0)
        mse = errors.pow(2).groupby(g.date).mean()
        scores = mse.mean().pow(0.5)
        for key in methods:
            row = dict(
                sample=group,
                method=key,
                rows=len(g),
                dates=len(mse),
                rmse=float(scores[key]),
                mae=float(errors[key].abs().groupby(g.date).mean().mean()),
            )
            if key == "complete":
                covered = g.dropna(subset=["lower", "upper"])
                if not covered.empty:
                    inside = covered.target.between(covered.lower, covered.upper)
                    row["band_dates"] = covered.date.nunique()
                    row["coverage"] = float(inside.groupby(covered.date).mean().mean())
                    row["mean_width"] = float(
                        (covered.upper - covered.lower)
                        .groupby(covered.date)
                        .mean()
                        .mean()
                    )
            # Paired improvement, positive favors the full model.
            if len(mse) >= 378 and key != "complete" and scores[key] > 0:
                row["gain"] = float(1 - scores["complete"] / scores[key])
                for length in (63, 126):
                    rng = np.random.default_rng(42)
                    n = len(mse)
                    sims = []
                    for _ in range(20):
                        starts = rng.integers(
                            n, size=(250, (n + length - 1) // length, 1)
                        )
                        idx = ((starts + np.arange(length)) % n).reshape(250, -1)[:, :n]
                        a, b = (
                            mse[k].to_numpy()[idx].mean(1) for k in ("complete", key)
                        )
                        if (b > 0).all():
                            sims.extend(1 - np.sqrt(a / b))
                    if len(sims) == 5000:
                        row[f"interval_{length}"] = np.quantile(
                            sims, [0.025, 0.975]
                        ).tolist()
            rows.append(row)
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("bars", type=Path)
    cli.add_argument("--first-year", type=int, required=True)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--validation-report", type=Path, help="Optional aggregate walk-forward validation JSON sidecar")
    cli.add_argument(
        "--start", help="First training signal date (supply earlier bars for lookback)"
    )
    args = cli.parse_args()
    from src.model_validation import file_sha256, make_validation_report

    if args.validation_report and (args.validation_report.exists() or args.validation_report.resolve() == args.output.resolve()):
        cli.error("Validation report output must be a new file, separate from the model")
    dataset_digest = file_sha256(args.bars) if args.validation_report else None
    bars = pd.read_csv(args.bars, parse_dates=["date"], dtype={"ticker": str})
    if dataset_digest is not None and dataset_digest != file_sha256(args.bars):
        cli.error("Input CSV changed while being read")
    data = panel(bars)
    if args.start:
        data = data[data.date >= pd.Timestamp(args.start)]
    folds = walk_forward(data, args.first_year)
    scores = summarize(folds)
    print(json.dumps(scores, indent=2, allow_nan=False))
    model = final_model(data, folds, bars.date.max())
    model_bytes = json.dumps(model, allow_nan=False, indent=2).encode("utf-8")
    report_bytes = None
    if args.validation_report:
        report = make_validation_report(
            model=model, model_sha256=hashlib.sha256(model_bytes).hexdigest(),
            dataset_sha256=dataset_digest, data_start=str(bars.date.min().date()),
            data_end=str(bars.date.max().date()), first_test_year=args.first_year,
            training_signal_start=str(pd.Timestamp(args.start).date()) if args.start else None,
            folds=folds, scores=scores,
        )
        report_bytes = json.dumps(report, allow_nan=False, indent=2).encode("utf-8")
    with args.output.open("xb") as file:
        file.write(model_bytes)
    if args.validation_report:
        with args.validation_report.open("xb") as file:
            file.write(report_bytes)
