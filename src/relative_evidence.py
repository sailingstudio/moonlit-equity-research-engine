"""Independent same-window named-industry return comparison.

Only 20 exact completed adjusted closes are needed for the simple excess
return. No residual regression, peer breadth, earnings proxy or liquidity
score is computed. The old frozen method and its study stay in the backup.
"""
from __future__ import annotations
from typing import Any
import numpy as np
import pandas as pd
from src.market_hours import exact_xnys_sessions
from src.entry_context import completed_date_prefix

VERSION = "moonlit-relative-evidence-v3-industry-only"
LIVE_RELATIVE_VERSION = VERSION
SECTOR = {
    "technology":"XLK","financial services":"XLF","healthcare":"XLV",
    "industrials":"XLI","consumer cyclical":"XLY","consumer defensive":"XLP",
    "utilities":"XLU","energy":"XLE","real estate":"XLRE",
    "basic materials":"XLB","communication services":"XLC",
}
def finite(v: Any) -> float | None:
    try:
        n=float(v)
    except (ValueError,TypeError,OverflowError):
        return None
    return n if np.isfinite(n) else None

def reference_for(info: dict[str,Any]) -> str | None:
    industry=str(info.get("industry") or "").casefold()
    sector=str(info.get("sector") or "").casefold()
    if "semiconductor" in industry:
        return "SOXX"
    if "software" in industry:
        return "IGV"
    return SECTOR.get(sector)


def industry_excess(close:pd.Series,industry:pd.Series,day:str)->dict:
    result={"industry_return20":None,"industry_excess20":None}
    def observed(series):
        s=pd.to_numeric(completed_date_prefix(series,day),errors="coerce").tail(20)
        exact_xnys_sessions(s.index,day,20)
        if len(s)!=20 or not np.isfinite(s).all() or not (s>0).all():
            raise ValueError("20 exact matched positive finite closes required.")
        return float(s.iloc[-1]/s.iloc[0]-1)
    try:
        stock_return=observed(close); proxy_return=observed(industry); excess=stock_return-proxy_return
        if not np.isfinite((stock_return,proxy_return,excess)).all():raise ValueError("Computed return is not finite.")
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,ImportError):
        return {**result,"relative_method":{"version":VERSION,"industry_excess":{"status":"unavailable","required_closes":20,
            "reason":"20 exact matched positive finite adjusted stock and proxy closes required."}}}
    return {"industry_return20":proxy_return,"industry_excess20":excess,
        "relative_method":{"version":VERSION,"industry_excess":{"status":"observed","required_closes":20,"reason":""}}}
