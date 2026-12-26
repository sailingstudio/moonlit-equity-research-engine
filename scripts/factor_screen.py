"""Screen monthly signals against separately supplied realized outcomes.

Usage: python -m scripts.factor_screen signals.csv outcomes.csv > results.csv
Both files are keyed by decision date and ticker. Signals also contain a group
column. Outcomes carry their entry and exit dates. See docs/METHODOLOGY.md.
"""

import argparse
import sys
import numpy as np
import pandas as pd


def screen(signals, outcomes, cutoffs=(2020, 2023), minimum=40):
    """Mean monthly rank correlations after removing contemporaneous group means."""
    if len(cutoffs) != 2 or cutoffs[0] >= cutoffs[1] or minimum < 3:
        raise ValueError("Supply two increasing years and at least three observations")
    keys = ["date", "ticker"]
    frames = []
    for frame in (signals, outcomes):
        frame = frame.copy()
        frame["date"] = pd.to_datetime(frame["date"], errors="raise")
        if frame[keys].isna().any().any() or frame.duplicated(keys).any():
            raise ValueError("Missing or repeated date and ticker")
        frames.append(frame.set_index(keys))
    left, right = frames
    start, end = [
        pd.to_datetime(right.pop(key), errors="raise") for key in ("entry", "exit")
    ]
    if not ((start > right.index.get_level_values("date")) & (end > start)).all():
        raise ValueError("Require signal date before entry and entry before exit")
    if left["group"].isna().any() or not left.index.intersection(right.index).size:
        raise ValueError("Require groups and matched observations")
    if left.columns.intersection(right.columns).size:
        raise ValueError("Outcome names must differ from signal names")
    if (
        start.groupby(level="date").nunique().gt(1).any()
        or end.groupby(level="date").nunique().gt(1).any()
    ):
        raise ValueError("Each decision date needs one common holding period")
    groups = left.pop("group")
    years = start.dt.year.groupby(level="date").first()
    records = []
    for factor, signal in left.items():
        for label, outcome in right.items():
            pair = pd.concat([signal, outcome], axis=1, join="inner").astype(float)
            pair = pair.replace([np.inf, -np.inf], np.nan).dropna()
            dates = pair.index.get_level_values("date")
            ranks = pair.groupby(level="date").rank(method="average")
            residual = ranks - ranks.groupby(
                [dates, groups.reindex(pair.index)]
            ).transform("mean")
            cross = (residual[factor] * residual[label]).groupby(level="date").sum()
            norm = residual.pow(2).groupby(level="date").sum().prod(axis=1).pow(0.5)
            eligible = (norm > 0) & (pair.groupby(level="date").size() >= minimum)
            ic = cross[eligible] / norm[eligible]
            y = years.reindex(ic.index)
            early, late = cutoffs
            row = dict(factor=factor, outcome=label, months=len(ic))
            for i, mask in enumerate((y < early, (y >= early) & (y < late), y >= late)):
                row[f"n{i}"] = int(mask.sum())
                row[f"ic{i}"] = ic[mask].mean()
            records.append(row)
    return pd.DataFrame(records)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("signals")
    cli.add_argument("outcomes")
    cli.add_argument("--cutoffs", type=int, nargs=2, default=(2020, 2023))
    cli.add_argument("--minimum", type=int, default=40)
    args = cli.parse_args()
    screen(
        pd.read_csv(args.signals),
        pd.read_csv(args.outcomes),
        args.cutoffs,
        args.minimum,
    ).to_csv(sys.stdout, index=False)
