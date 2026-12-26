"""Experimental, locally fitted 21-session risk model. No data downloads."""

from __future__ import annotations

from datetime import date
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from src.market_hours import _calendar

VERSION = "range-market-har-v1"
HORIZON = 21
RIDGE = 0.01
BASE = ("vol20", "vol63", "vol126")
MARKET = (
    "systematic",
    "residual",
    "market5",
    "market21",
    "market63",
    "market_down",
    "market_ret",
)
RANGE = (
    "range5",
    "range21",
    "range63",
    "overnight",
    "day_move",
    "abs5",
    "abs21",
    "abs63",
    "abs126",
)
PATH = ("down5", "down21", "stock_ret", "drawdown", "jump")
FEATURES = BASE + MARKET + RANGE + PATH


def features(bars, spy):
    """Past-only features. Caller supplies aligned, exchange-session-indexed data."""
    if (
        not bars.index.equals(spy.index)
        or not bars.index.is_monotonic_increasing
        or bars.index.has_duplicates
    ):
        raise ValueError("Expected identical ordered session indexes")
    cols = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
    frame = bars[cols].astype(float)
    op, hi, lo, cl, adj, volume = (frame[k] for k in cols)
    valid = (
        np.isfinite(frame).all(axis=1)
        & (frame > 0).all(axis=1)
        & (hi >= np.maximum(op, cl))
        & (lo <= np.minimum(op, cl))
    )
    adj = adj.where(valid)
    spy = spy.where(np.isfinite(spy) & (spy > 0))
    r, market = adj.pct_change(fill_method=None), spy.pct_change(fill_method=None)
    annual = math.sqrt(252)
    out = {f"vol{n}": r.rolling(n).std() * annual for n in (20, 63, 126)}
    for n in (5, 21, 63):
        out[f"market{n}"] = market.rolling(n).std() * annual
    # Orthogonal one-factor decomposition, with the same observations in both legs.
    cov = r.rolling(63).cov(market)
    var = market.rolling(63).var()
    out["systematic"] = cov.abs() / np.sqrt(var.where(var > 1e-14)) * annual
    out["residual"] = np.sqrt(
        (out["vol63"] ** 2 - out["systematic"] ** 2).clip(lower=0)
    )
    out["market_down"] = market.clip(upper=0).abs().rolling(21).mean() * annual
    out["market_ret"] = spy / spy.shift(21) - 1
    # Adjustment factors cancel within each day's native H/L and C/O ratios.
    hl = np.log(hi / lo) / math.sqrt(4 * math.log(2))
    for n in (5, 21, 63):
        out[f"range{n}"] = np.sqrt(hl.pow(2).rolling(n).mean() * 252)
    out["overnight"] = ((op / cl) * adj / adj.shift() - 1).abs().rolling(
        21
    ).mean() * annual
    out["day_move"] = (cl / op - 1).abs().rolling(21).mean() * annual
    for n in (5, 21, 63, 126):
        out[f"abs{n}"] = r.abs().rolling(n).mean() * annual
    for n in (5, 21):
        out[f"down{n}"] = r.clip(upper=0).abs().rolling(n).mean() * annual
    out["stock_ret"] = adj / adj.shift(21) - 1
    out["drawdown"] = 1 - adj / adj.rolling(126).max()
    out["jump"] = r.abs().rolling(21).max()
    result = pd.DataFrame(out).replace([np.inf, -np.inf], np.nan)
    complete = (valid & spy.notna()).rolling(127).sum().eq(127)
    return result.where(complete), adj


def eligible(bars, adjusted):
    """Match the training universe before using an estimate."""
    liquid = (bars.Close * bars.Volume).shift().rolling(20).median().ge(1e6)
    return adjusted.rolling(253).count().eq(253) & liquid


def fit(train, fields=FEATURES):
    """Fixed ridge penalty per row. No serialized executable estimator."""
    x = train[list(fields)].to_numpy(float)
    y = train["target"].to_numpy(float)
    if (
        len(x) < 252
        or not np.isfinite(x).all()
        or not np.isfinite(y).all()
        or y.min() < 0
    ):
        raise ValueError("Need at least 252 valid observations")
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale < 1e-10] = 1
    z = (x - mean) / scale
    beta = np.linalg.solve(
        z.T @ z + len(z) * RIDGE * np.eye(len(fields)), z.T @ (y - y.mean())
    )
    return dict(
        version=VERSION,
        horizon=HORIZON,
        fields=list(fields),
        center=mean.tolist(),
        scale=scale.tolist(),
        coef=beta.tolist(),
        intercept=float(y.mean()),
        trained_through=str(pd.Timestamp(train.end.max()).date()),
        observations=len(y),
    )


def components(model, x):
    """Restrict extrapolation to six training standard deviations in each input."""
    z = (x[model["fields"]].to_numpy(float) - model["center"]) / model["scale"]
    return z.clip(-6, 6) * model["coef"]


def estimate(model, x):
    return np.maximum(0.0, model["intercept"] + components(model, x).sum(axis=1))


def load_model(path):
    if not Path(path).is_file() or Path(path).stat().st_size > 32768:
        raise ValueError("Oversized risk model")
    raw = Path(path).read_bytes()
    m = json.loads(raw)
    if (
        not isinstance(m, dict)
        or m.get("version") != VERSION
        or m.get("fields") != list(FEATURES)
        or m.get("horizon") != HORIZON
        or type(m.get("observations")) is not int
        or m["observations"] < 252
        or type(m.get("intercept")) not in (int, float)
        or not 0 < m["intercept"] < 10
    ):
        raise ValueError("Incompatible model")
    if date.fromisoformat(m["trained_through"]).isoformat() != m["trained_through"]:
        raise ValueError("Bad model cutoff")
    band = m.get("error_band")
    if band is not None:
        if (
            not isinstance(band, dict)
            or type(band.get("dates")) is not int
            or not 126 <= band["dates"] <= 504
            or any(type(band.get(k)) not in (int, float) for k in ("low", "high"))
            or not 0 <= band["low"] < band["high"] < 100
            or date.fromisoformat(band["through"])
            > date.fromisoformat(m["trained_through"])
        ):
            raise ValueError("Invalid error band")
    for key in ("center", "scale", "coef"):
        v = m[key]
        if (
            not isinstance(v, list)
            or len(v) != len(FEATURES)
            or any(type(a) not in (int, float) or not math.isfinite(a) for a in v)
            or (key == "scale" and min(v) <= 0)
        ):
            raise ValueError("Bad model parameter")
    return m, hashlib.sha256(raw).hexdigest()


def readout(path, prices, spy, session, *, presentation=None):
    """An invalid or future-trained optional model never invalidates observed facts."""
    missing = dict(version=VERSION, status="unavailable", horizon=HORIZON)
    try:
        model, digest = load_model(path)
        if model["trained_through"] >= session:
            return {**missing, "reason": "Model cutoff must precede the observation."}
        from src.entry_context import completed_date_prefix

        index = _calendar("XNYS").sessions_window(session, -253)
        if len(index) != 253:
            raise ValueError("Missing sessions")
        a = completed_date_prefix(prices, session).reindex(index)
        b = completed_date_prefix(spy, session).reindex(index)
        if (
            prices.attrs.get("adjusted_close_source") != "provider"
            or spy.attrs.get("price_kind") != "adjusted_close"
        ):
            raise ValueError("Unknown basis")
        x, adj = features(a, b["Close"])
        if not eligible(a, adj).iloc[-1]:
            raise ValueError("Insufficient valid history or liquidity")
        last = x.tail(1)
        forecast = float(estimate(model, last)[0])
        reference = float(last[list(BASE)].to_numpy().mean())
        if not (
            math.isfinite(forecast)
            and 0 < forecast < 10
            and math.isfinite(reference)
            and reference > 0
        ):
            raise ValueError("Invalid estimate")
        effects = pd.Series(components(model, last)[0], index=FEATURES)
        groups = {
            "trailing": BASE,
            "market": MARKET,
            "range_and_gaps": RANGE,
            "path": PATH,
        }
        contributions = {
            k: float(effects.loc[list(v)].sum()) for k, v in groups.items()
        }
        if presentation is not None:
            raw_values=last.iloc[0]
            presentation.update(version="risk-explanation-v1",as_of=session,model_sha256=digest,
                features=[{"name":name,"group":group,"value":float(raw_values[name]),
                    "standardized_clipped":float(np.clip((raw_values[name]-model["center"][FEATURES.index(name)])/model["scale"][FEATURES.index(name)],-6,6)),
                    "coefficient":model["coef"][FEATURES.index(name)],"contribution":float(effects[name])}
                    for group,names in groups.items() for name in names])
        band = model.get("error_band")
        return dict(
            version=VERSION,
            status="estimated",
            historical_range=(
                {
                    "lower": forecast * band["low"],
                    "upper": forecast * band["high"],
                    "dates": band["dates"],
                    "through": band["through"],
                }
                if band
                else None
            ),
            contributions=contributions,
            intercept=model["intercept"],
            horizon=HORIZON,
            as_of=session,
            model_sha256=digest,
            training_end=model["trained_through"],
            annualized_volatility=forecast,
            reference=reference,
            systematic63=float(last.systematic.iloc[0]),
            residual63=float(last.residual.iloc[0]),
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        ArithmeticError,
        RecursionError,
    ):
        return {
            **missing,
            "reason": "Local model or verified price history unavailable.",
        }


def attach_outlook(market, prices, spy, path, *, presentation=None):
    """Only attach to a verified current equity result. No fallback to a different model."""
    current = market.get("current") or {}
    risk = current.get("risk") or {}
    if path and risk.get("grade") and market.get("as_of"):
        risk["outlook"] = readout(path, prices, spy, market["as_of"], presentation=presentation)
