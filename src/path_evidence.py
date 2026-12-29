"""Matched daily measurements and life-cycle transitions on a completed session grid."""
from __future__ import annotations

import math
import numpy as np
import pandas as pd

WINDOWS = (5, 21, 63)


def matched_ranges(bars: pd.DataFrame) -> dict:
    """Use the same transformation, calendar and observations for both measures."""
    a = bars[["Open", "High", "Low", "Close"]].astype(float)
    o, h, l, c = (a[k] for k in a)
    valid = (np.isfinite(a).all(axis=1) & (a > 0).all(axis=1)
             & (h >= np.maximum(o, c)) & (l <= np.minimum(o, c)))
    hl = np.log(h.where(valid) / l.where(valid))
    oc = np.log(c.where(valid) / o.where(valid)).abs()
    def measure(x, n):
        return np.sqrt(x.pow(2).rolling(n, min_periods=n).mean() * (252 / (4 * math.log(2))))
    return {n: (measure(hl, n), measure(oc, n)) for n in WINDOWS}


def stabilization(states):
    """One spell spans both easing and stable days. Unknowns break continuity."""
    states = list(states)
    known = [None if pd.isna(s) else s in (4, 5) for s in states]
    current = known[-1] if known else None
    previous = known[-2] if len(known) >= 2 else None
    # 63 transitions ending yesterday need 64 prior states.
    prior = known[-65:-1]
    count = None
    if len(prior) == 64 and None not in prior:
        count = sum(not a and b for a, b in zip(prior, prior[1:]))
    run = 0
    for item in reversed(known):
        if item is not True:
            break
        run += 1
    bounded = run > 0 and (run == len(known) or known[-run-1] is None)
    return dict(active=current, entry=current and not previous if current is not None and previous is not None else None,
                run_sessions=run if current is not None else None, lower_bound=bounded,
                prior_entries_63=count)


def path_evidence(bars, states, day):
    """Only validated, calendar-aligned data from the market calculation enter here."""
    if not bars.index.equals(states.index) or bars.empty or str(bars.index[-1].date()) != day:
        raise ValueError("Mismatched observation dates")
    rows = []
    for n, (high_low, endpoint) in matched_ranges(bars.tail(63)).items():
        a, b = float(high_low.iloc[-1]), float(endpoint.iloc[-1])
        if math.isfinite(a) and math.isfinite(b):
            rows.append(dict(sessions=n, high_low=round(a, 12), open_close=round(b, 12)))
    return dict(version="observed-path-v1", as_of=day, windows=rows,
                stabilization=stabilization(states), score_effect=False)
