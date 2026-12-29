"""Measure one previously saved 21-session forecast using local adjusted closes."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path

import numpy as np
import pandas as pd

from moonlit_sdk import verify_bundle
from src.market_hours import _calendar


def evaluate(bundle, prices, as_of):
    receipt = verify_bundle(bundle)
    e = bundle["evidence"]
    origin = e["market_as_of"]
    if (not isinstance(as_of, str) or date.fromisoformat(as_of).isoformat() != as_of
            or not origin or as_of < origin or e.get("market_status") != "current"
            or e.get("expected_session") != origin):
        raise ValueError("Expected a current forecast and an evaluation date on or after it")
    risk = e["market"]["current"]["risk"]
    o = risk.get("outlook") or {}
    v = o.get("annualized_volatility")
    if (not risk.get("grade") or o.get("status") != "estimated" or o.get("horizon") != 21
            or o.get("as_of") != origin or not o.get("training_end")
            or o["training_end"] >= origin or type(v) not in (int, float)
            or not np.isfinite(v) or v <= 0):
        raise ValueError("No eligible dated 21-session forecast in this receipt")
    cal = _calendar("XNYS")
    start = cal.sessions.get_loc(pd.Timestamp(origin))
    sessions = cal.sessions[start:start+22]
    if len(sessions) != 22:
        raise ValueError("Session calendar ends before maturity")
    end = str(sessions[-1].date())
    common = dict(origin=origin, maturity=end, as_of=as_of, ticker=e["ticker"],
                  mode=receipt["data_mode"], evidence_id=receipt["evidence_id"],
                  model_sha256=o["model_sha256"], forecast=v,
                  scope="Local comparison only. The receipt cannot prove when it was saved.")
    if as_of < end:
        return dict(common, status="pending")
    data = prices[prices["ticker"] == e["ticker"]].copy()
    data["date"] = pd.to_datetime(data["date"], format="%Y-%m-%d", errors="raise")
    data = data[data.date.isin(sessions)]
    if data.date.duplicated().any():
        raise ValueError("Duplicate stock sessions")
    closes = pd.to_numeric(data.set_index("date")["Adj Close"].reindex(sessions), errors="coerce")
    valid = np.isfinite(closes) & (closes > 0)
    if not valid.all():
        return dict(common, status="incomplete", missing=[str(d.date()) for d in sessions[~valid]])
    actual = float(closes.pct_change(fill_method=None).iloc[1:].std(ddof=1) * np.sqrt(252))
    if not np.isfinite(actual):
        raise ValueError("Invalid realized volatility")
    ratio = max(actual**2, 1e-8) / max(v**2, 1e-8)
    return dict(common, status="evaluated", realized=actual, signed_error_pp=100*(v-actual),
                absolute_error_pp=100*abs(v-actual), qlike=float(ratio-np.log(ratio)-1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("passport", type=Path)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--as-of", required=True, help="Latest completed session (YYYY-MM-DD)")
    args = parser.parse_args()
    bundle = json.loads(args.passport.read_text(encoding="utf-8"))
    prices = pd.read_csv(args.csv, usecols=["ticker", "date", "Adj Close"], dtype={"ticker": str})
    print(json.dumps(evaluate(bundle, prices, args.as_of), indent=2, allow_nan=False))
