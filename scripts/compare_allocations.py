"""Offline equal-capital comparison on a common preselected universe."""

import argparse
import sys
import pandas as pd
import numpy as np


def compare(frame, signals, capital=100000.0, bps=10.0):
    """Compare equal and inverse-risk weights, including drift and liquidation."""
    if not (np.isfinite(capital) and capital > 0 and 0 <= bps <= 100):
        raise ValueError("Check capital and one-way cost (0–100 bp)")
    x = frame.copy()
    keys = ["date", "entry", "exit", "ticker"]
    if (
        x.empty
        or x[keys].isna().any().any()
        or x.duplicated(["date", "ticker"]).any()
        or not signals
        or len(set(signals)) != len(signals)
        or set(signals).intersection([*keys, "equal", "asset_return"])
    ):
        raise ValueError("Require unique signals and one row per ticker and date")
    for k in keys[:3]:
        x[k] = pd.to_datetime(x[k], errors="raise")
    if (
        not ((x.date < x.entry) & (x.entry < x.exit)).all()
        or x.groupby("date")[["entry", "exit"]].nunique().gt(1).any().any()
        or not np.isfinite(x[[*signals, "asset_return"]]).all().all()
        or (x[signals] <= 0).any().any()
        or (x.asset_return < -1).any()
    ):
        raise ValueError(
            "Check dates, common horizon, positive risks and realized returns"
        )
    rate = bps / 10000
    records = []
    for name in ["equal", *signals]:
        old = pd.Series(dtype=float)
        value = capital
        last = None
        for day, g in x.groupby("date", sort=True):
            g = g.set_index("ticker")
            start, end = g.entry.iloc[0], g.exit.iloc[0]
            if last is not None and last != start:
                raise ValueError("Periods must be contiguous and non-overlapping")
            last = end
            w = (
                pd.Series(1.0, index=g.index)
                if name == "equal"
                else g[name].min() / g[name]
            )
            w = w / w.sum()
            dollars = value
            # Fixed point for costs on both buys and sells. Contraction <= 0.01.
            for _ in range(12):
                fee = rate * (w * dollars).sub(old, fill_value=0.0).abs().sum()
                dollars = value - fee
            old = dollars * w * (1 + g.asset_return)
            value = old.sum()
            records.append(
                dict(model=name, date=day, entry=start, exit=end, value=value, fee=fee)
            )
        records[-1]["fee"] += value * rate
        records[-1]["value"] *= 1 - rate
    return pd.DataFrame(records)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("csv")
    cli.add_argument("signals", nargs="+")
    cli.add_argument("--capital", type=float, default=100000.0)
    cli.add_argument("--bps", type=float, default=10.0)
    a = cli.parse_args()
    compare(pd.read_csv(a.csv), a.signals, a.capital, a.bps).to_csv(
        sys.stdout, index=False
    )
