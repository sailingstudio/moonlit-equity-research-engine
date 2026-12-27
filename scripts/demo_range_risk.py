"""Offline smoke test for the full training and estimation path with fictional data."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from scripts.train_range_risk import panel, walk_forward, summarize, final_model
from src.market_hours import _calendar
from src.range_risk import readout


def fictional_bars(extra_training_names=0):
    dates = _calendar("XNYS").sessions_in_range("2020-01-02", "2024-12-31")
    rng = np.random.default_rng(16)
    n = len(dates)
    volatility = 0.012 + 0.005 * np.sin(np.arange(n) * 0.04)
    market = volatility * rng.normal(size=n)
    benchmark = 100 * np.exp(np.cumsum(market))
    frames = []
    names = ("DEMO-A", "DEMO-B", "DEMO-C") + tuple(
        f"DEMO-FIT-{i:02d}" for i in range(extra_training_names)
    )
    for i, name in enumerate(names):
        move = (0.8 + i * 0.1) * market + volatility * rng.normal(size=n)
        close = 80 * np.exp(np.cumsum(move))
        opening = close * np.exp(-0.6 * move)
        width = volatility * rng.uniform(0.25, 0.75, n)
        frames.append(
            pd.DataFrame(
                {
                    "date": dates,
                    "ticker": name,
                    "sample": "check" if i == 2 else "train",
                    "spy": benchmark,
                    "Open": opening,
                    "Close": close,
                    "High": np.maximum(opening, close) * (1 + width),
                    "Low": np.minimum(opening, close) * (1 - width),
                    "Adj Close": close,
                    "Volume": 2e6,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def example():
    bars = fictional_bars()
    data = panel(bars)
    folds = walk_forward(data, 2023)
    print("Fictional data only. Results test the calculation, not market performance.")
    for row in summarize(folds):
        if row["sample"] == "check":
            print(f"{row['method']:12s}  RMSE {row['rmse']:.3%}  MAE {row['mae']:.3%}")
    stock = bars[bars["sample"] == "check"].set_index("date")
    stock.attrs["adjusted_close_source"] = "provider"
    spy = stock[["spy"]].rename(columns={"spy": "Close"})
    spy.attrs["price_kind"] = "adjusted_close"
    day = stock.index.max()
    with TemporaryDirectory() as folder:
        path = Path(folder) / "fictional.json"
        model = final_model(data, folds, day)
        path.write_text(json.dumps(model, allow_nan=False), encoding="utf-8")
        result = readout(path, stock, spy, str(day.date()))
    if result["status"] != "estimated":
        raise RuntimeError(result["reason"])
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    example()
