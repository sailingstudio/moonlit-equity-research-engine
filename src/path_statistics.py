"""Descriptive statistics over completed adjusted closes, with explicit support."""
import math
import numpy as np


def risk_context(closes, drawdown, downside):
    """Fixed 126-interval horizon. EWMA is normalized for finite history."""
    out = {"version": "path-statistics-v1", "intervals": 126,
           "ewma_rms": None, "tail_loss_5pct": None, "driver": None}
    if drawdown is not None and downside is not None:
        bands = [sum(x + 1e-12 >= cut for cut in cuts)
                 for x, cuts in [(drawdown, (.05, .10, .20)), (downside, (.15, .30, .50))]]
        out["driver"] = ("both" if bands[0] == bands[1] else
                         "drawdown" if bands[0] > bands[1] else "downside")
    p = np.asarray(closes.iloc[-127:], dtype=float)
    if len(p) != 127 or not np.isfinite(p).all() or p.min() <= 0:
        return out
    r = p[1:] / p[:-1] - 1
    weights = np.exp2(-np.arange(125, -1, -1) / 20)
    # Integrate the empirical quantile function, including fractional boundary mass.
    losses = np.sort(-r)[::-1]
    mass = len(losses) * .05
    k = int(mass)
    tail = (losses[:k].sum() + (mass-k)*losses[k])/mass
    rms = np.linalg.norm(r*np.sqrt(weights/weights.sum())) * math.sqrt(252)
    if np.isfinite([tail, rms]).all():
        out.update(ewma_rms=float(rms), tail_loss_5pct=float(tail))
    return out


def robust_reference(values, current):
    """Median absolute deviation on log multiples. Flat samples have no z score."""
    x = np.log(np.asarray(values, dtype=float))
    center = np.median(x)
    mad = np.median(np.abs(x-center))
    return {"log_mad": float(mad), "log_robust_z": None if mad <= 1e-12 else
            float((math.log(current)-center)/(1.4826*mad))}
