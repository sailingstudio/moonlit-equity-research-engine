"""Local on-demand 63-session industry tracking volatility, separate from the prospective ledger."""

from __future__ import annotations
from hashlib import sha256
from pathlib import Path
import json, math, os
from datetime import date
import numpy as np
import pandas as pd
from src.entry_context import (
    completed_date_prefix,
    current_stock_evidence,
    native_ohlcv_valid,
)
from src.market_hours import exact_xnys_sessions
from src.model_identity import INSTRUMENT_SCOPE_EQUITY
from src.range_risk import features as range_features, eligible

VERSION = "heritage-native-tracking-v1"
ENV = "MOONLIT_NATIVE_TRACKING_MODEL"
HASH_ENV = "MOONLIT_NATIVE_TRACKING_SHA256"
W = ("tr20", "tr63", "tr126")
N = W + ("market", "sector", "own", "range5", "range21", "range63")
METHODS = ("old_nine", "expanded_three", "old_three", "old_equal")
PROXIES = {
    "IGV",
    "SOXX",
    "XLB",
    "XLC",
    "XLE",
    "XLF",
    "XLI",
    "XLK",
    "XLP",
    "XLRE",
    "XLU",
    "XLV",
    "XLY",
}


def enabled():
    return bool(os.environ.get(ENV))


def digest(x):
    return sha256(
        json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def positive(x):
    return type(x) in (float, int) and math.isfinite(x) and x > 0


def identity(p, proxy=None):
    return dict(
        version=VERSION,
        ticker=p.get("ticker"),
        session=(p.get("data_spine") or {}).get("completed_market_date"),
        research_generation=p.get("fetched_at"),
        proxy=proxy,
        horizon_sessions=63,
        score_effect=False,
        production_score_eligible=False,
        prospective_receipt=False,
    )


def prepare_basis(p, bars, spy):
    """Prepare only already fetched stock and SPY data; no requests or ledger access."""
    base = identity(p)
    out = {**base, "status": "withheld"}
    try:
        day = base["session"]
        spine = p.get("data_spine") or {}
        if (
            p.get("instrument_scope") != INSTRUMENT_SCOPE_EQUITY
            or p.get("quote_currency") != "USD"
        ):
            raise ValueError("USD individual equity required.")
        if spine.get("calendar") != "XNYS" or not current_stock_evidence(spine, day):
            raise ValueError("Verified current completed XNYS stock session required.")
        if (
            bars.attrs.get("adjusted_close_source") != "provider"
            or spy.attrs.get("price_kind") != "adjusted_close"
        ):
            raise ValueError("Stock and SPY adjusted-close bases required.")
        a = completed_date_prefix(bars, day)
        ix = exact_xnys_sessions(a.index, day, 253)
        a = a.loc[ix]
        if (
            not native_ohlcv_valid(a).all()
            or not np.isfinite(a["Adj Close"]).all()
            or not (a["Adj Close"] > 0).all()
        ):
            raise ValueError("Incomplete 253-session stock OHLCV.")
        if not eligible(a, a["Adj Close"]).iloc[-1]:
            raise ValueError("Lagged median liquidity below USD 1 million.")
        b = completed_date_prefix(spy, day)
        recent = exact_xnys_sessions(b.index, day, 127)
        if not ix[-127:].equals(recent):
            raise ValueError("Stock/SPY session mismatch.")
        m = b.loc[recent, "Close"].astype(float)
        if not np.isfinite(m).all() or not (m > 0).all():
            raise ValueError("Invalid adjusted SPY closes.")
        # Identical calculation for range5/21/63, with same 127 completed window.
        f, adj = range_features(a.loc[recent], m)
        r = adj.pct_change(fill_method=None).iloc[1:]
        mr = m.pct_change(fill_method=None).iloc[1:]
        ranges = {k: float(f[k].iloc[-1]) for k in N[-3:]}
        if (
            not all(math.isfinite(v) and v >= 0 for v in ranges.values())
            or not np.isfinite(r).all()
            or not np.isfinite(mr).all()
        ):
            raise ValueError("Incomplete range or returns features.")
        raw = dict(
            dates=[v.date().isoformat() for v in recent],
            stock_returns=r.tolist(),
            market_returns=mr.tolist(),
            ranges=ranges,
            history_sessions=253,
            lagged_liquid=True,
            spy_retrieved_at=spy.attrs.get("retrieved_at"),
        )
        return {**base, "status": "prepared", "basis": raw, "basis_sha256": digest(raw)}
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        ArithmeticError,
        RecursionError,
        ImportError,
    ):
        return {
            **out,
            "reason": "Verified 253-session stock OHLCV, lagged liquidity and 127 adjusted SPY closes are required.",
        }


def load_model(day):
    path = Path(os.environ[ENV])
    if not path.is_absolute() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("Invalid local artifact")
    raw = path.read_bytes()
    h = sha256(raw).hexdigest()
    if h != os.environ.get(HASH_ENV):
        raise ValueError("Local model identity mismatch")
    d = json.loads(raw)
    if (
        d.get("version") != "heritage-native-tracking-model-v1"
        or d.get("score_effect") is not False
    ):
        raise ValueError("Invalid artifact schema")
    models = d["years"][day[:4]]
    if set(models) != set(METHODS):
        raise ValueError("Missing comparisons")
    for j, m in models.items():
        names = 1 if j == "old_equal" else 9 if j == "old_nine" else 3
        fields = list(N if names == 9 else W)
        if (
            m.get("fields") != fields
            or date.fromisoformat(m["last_label"]).isoformat() != m["last_label"]
            or m["last_label"] >= day[:4] + "-01-01"
            or type(m["rows"]) is not int
            or m["rows"] < 252
            or type(m["names"]) is not int
            or not 1 <= m["names"] <= m["rows"]
            or m.get("fit_identity")
            not in {
                "exact_archived_2026",
                "same_spec_full_permitted_pool_refit",
                "local_fit",
            }
            or any(
                not isinstance(m[k], list)
                or len(m[k]) != names
                or not all(type(v) in (int, float) and math.isfinite(v) for v in m[k])
                for k in ("mean", "sd", "coef")
            )
            or not all(positive(v) for v in m["sd"])
            or not positive(m["k"])
            or type(m["intercept"]) not in (int, float)
            or not math.isfinite(m["intercept"])
        ):
            raise ValueError("Bad model cutoff or parameters")
    return models, h


def predict(m, fs, name):
    v = np.log(np.asarray([fs[k] for k in m["fields"]], float).clip(1e-6))
    if name == "old_equal":
        v = np.array([v.mean()])
    p = float(
        np.exp(m["intercept"] + np.clip((v - m["mean"]) / m["sd"], -6, 6) @ m["coef"])
        * m["k"]
    )
    if not positive(p) or p >= 10:
        raise ValueError("Forecast outside supported domain")
    return p


def readout(p, proxy, series):
    base = identity(p, proxy)
    out = {**base, "status": "withheld"}
    try:
        b = p["industry_tracking_basis"]
        day = base["session"]
        if not current_stock_evidence(p.get("data_spine"), day):
            raise ValueError("Stale session")
        if proxy not in PROXIES:
            raise ValueError("No matching supported industry fund")
        if b.get("status") != "prepared" or any(
            b.get(k) != base[k]
            for k in ("ticker", "session", "research_generation", "version")
        ):
            raise ValueError("No matched basis")
        x = b["basis"]
        if (
            digest(x) != b["basis_sha256"]
            or x["history_sessions"] != 253
            or x["lagged_liquid"] is not True
        ):
            raise ValueError("Invalid basis")
        if (
            series is None
            or series.attrs.get("price_kind") != "adjusted_close"
            or series.attrs.get("ticker") != proxy
        ):
            raise ValueError("Missing sector close")
        s = completed_date_prefix(series, day)
        idx = exact_xnys_sessions(s.index, day, 127)
        if x["dates"] != [v.date().isoformat() for v in idx]:
            raise ValueError("Mismatched sector dates")
        v = s.loc[idx].to_numpy(float)
        if not np.isfinite(v).all() or not (v > 0).all():
            raise ValueError("Bad sector close")
        sr = pd.Series(v).pct_change(fill_method=None).iloc[1:].to_numpy()
        r = np.asarray(x["stock_returns"], float)
        market = np.asarray(x["market_returns"], float)
        if (
            r.shape != (126,)
            or market.shape != (126,)
            or not np.isfinite(r).all()
            or not np.isfinite(market).all()
        ):
            raise ValueError("Bad return series")
        spread = r - sr
        fs = {
            f"tr{j}": float(spread[-j:].std(ddof=1) * np.sqrt(252))
            for j in (20, 63, 126)
        }
        vr, vm, vs = np.var(r, ddof=1), np.var(market, ddof=1), np.var(sr, ddof=1)
        cov = lambda a, b: np.cov(a, b, ddof=1)[0, 1]
        m = cov(r, market) ** 2 / vm if vm > 1e-14 else np.nan
        sec_var = vs - cov(sr, market) ** 2 / vm if vm > 1e-14 else np.nan
        i = (
            (cov(r, sr) - cov(r, market) * cov(sr, market) / vm) ** 2 / sec_var
            if sec_var > 1e-14
            else np.nan
        )
        fs.update(
            market=float(np.sqrt(m * 252)),
            sector=float(np.sqrt(i * 252)),
            own=float(np.sqrt(max(0, vr - m - i) * 252)),
            **x["ranges"],
        )
        if (
            set(fs) != set(N)
            or not all(
                type(v) in (int, float) and math.isfinite(v) and v >= 0
                for v in fs.values()
            )
            or not all(positive(fs[k]) for k in W)
        ):
            raise ValueError("Incomplete tracking projection")
        models, hash_ = load_model(day)
        comparisons = {j: predict(models[j], fs, j) for j in METHODS}
        comparisons["trailing63"] = fs["tr63"]
        comparisons["geometric_mean_raw"] = float(
            np.exp(np.log([fs[k] for k in W]).mean())
        )
        return {
            **base,
            "status": "estimated",
            "primary": "old_nine",
            "estimate": comparisons["old_nine"],
            "comparison": comparisons,
            "historical_tracking": {k: fs[k] for k in W},
            "features": fs,
            "model_sha256": hash_,
            "fit_year": int(day[:4]),
            "fit_receipts": {
                j: {k: m[k] for k in ("names", "rows", "last_label", "fit_identity")}
                for j, m in models.items()
            },
            "input_sha256": digest(
                {
                    "stock_spy": b["basis_sha256"],
                    "proxy": proxy,
                    "sector_closes": v.tolist(),
                }
            ),
            "basis": "adjusted-close daily stock minus named industry ETF return",
            "sources": {
                "stock_session": day,
                "spy_session": day,
                "sector_session": day,
                "spy_retrieved_at": x["spy_retrieved_at"],
                "sector_retrieved_at": series.attrs.get("retrieved_at"),
            },
            "historical_range": None,
            "note": "Experimental point forecast of tracking standard deviation, not excess-return direction, idiosyncratic residual risk, probability or scoring. Retrospective sample reused; no prospective receipt created.",
        }
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        ArithmeticError,
        RecursionError,
        ImportError,
    ):
        return {
            **out,
            "reason": "Tracking estimate withheld: matched complete stock/SPY/industry history, valid parameters and strict pre-origin model cutoff required.",
        }
