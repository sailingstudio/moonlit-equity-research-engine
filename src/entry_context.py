"""Stock-only entry and price-risk observations, independent of benchmark repair.

Fixed 126-session peak and 14-period seeded Wilder RSI over up to 252 verified
completed adjusted closes. The 20-session minimum RSI captures recent pressure
without using its slope or any subsequent recovery outcome.
"""
from __future__ import annotations
from typing import Any

import numpy as np
from datetime import date, datetime
import re
import pandas as pd
from src.market_hours import exact_xnys_sessions

VERSION="moonlit-entry-context-v3-exact-xnys-prefix"


def completed_date_prefix(obj:pd.DataFrame|pd.Series, day:str):
    """Keep only dated rows at or before the completed session.

    An unparseable/ambiguous date cannot be assigned to future or past, so
    reject it before cutoff. Known future timestamps may be duplicate or
    out of order; they cannot invalidate an independently verified prefix.
    Validate the retained completed dates without reordering or compression.
    """
    idx=exchange_date_index(obj.index)
    end=pd.Timestamp(day)
    if pd.isna(end):
        raise ValueError("Invalid completed exchange date")
    f=obj.copy()
    f.index=idx
    f=f.loc[idx<=end]
    if f.index.has_duplicates or not f.index.is_monotonic_increasing:
        raise ValueError("Invalid exchange dates in completed prefix")
    return f


def exchange_date_index(idx):
    """Validate labels before any conversion, dropping, or chronological sort."""
    if not isinstance(idx,pd.DatetimeIndex):
        for d in idx:
            if isinstance(d,str):
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[ T].+)?",d):
                    raise ValueError("Invalid or ambiguous exchange date")
            elif not isinstance(d,(date,datetime,np.datetime64)):
                raise ValueError("Invalid or ambiguous exchange date")
    idx=pd.DatetimeIndex(idx).tz_localize(None).normalize()
    if idx.hasnans:
        raise ValueError("Invalid or ambiguous exchange date")
    return idx


NATIVE_OHLCV_FIELDS=("Open","High","Low","Close","Volume")

def native_ohlcv_valid(frame:pd.DataFrame)->pd.Series:
    """Finite positive native fields, with exact same-basis bar geometry.

    No price-unit tolerance or cross-basis adjusted-close comparisons: native
    high/low must bound the native open and close, including a flat bar.
    Invalid rows stay in the date index instead of compressing history.
    """
    if not frame.columns.is_unique:return pd.Series(False,index=frame.index,dtype=bool)
    source=frame.reindex(columns=NATIVE_OHLCV_FIELDS)
    booleans=source.apply(lambda col:col.map(lambda v:isinstance(v,(bool,np.bool_)))).any(axis=1)
    native=source.apply(pd.to_numeric,errors="coerce").astype(float)
    low,high=native["Low"],native["High"]
    return (~booleans&np.isfinite(native).all(axis=1)&native.gt(0).all(axis=1)&
            low.le(high)&native["Open"].ge(low)&native["Open"].le(high)&
            native["Close"].ge(low)&native["Close"].le(high))


def wilder_rsi(close:pd.Series,window:int=14)->pd.Series:
    """SMA seed, then Wilder recursion. No warm-up or missing-data fill."""
    out=pd.Series(np.nan,index=close.index,dtype=float)
    if len(close)<=window or not np.isfinite(close).all() or not (close>0).all():return out
    delta=np.diff(close.to_numpy(dtype=float))
    gains=np.maximum(delta,0);losses=np.maximum(-delta,0)
    g=float(gains[:window].mean());l=float(losses[:window].mean())
    def value(g,l):
        return 50.0 if g==l==0 else 100.0 if l==0 else 100-100/(1+g/l)
    out.iloc[window]=value(g,l)
    for i in range(window,len(delta)):
        g=(g*(window-1)+gains[i])/window;l=(l*(window-1)+losses[i])/window
        out.iloc[i+1]=value(g,l)
    return out


def current_stock_evidence(spine:dict|None,as_of:str|None)->bool:
    s=spine or {}
    return bool(as_of and s.get("market_status")=="current" and
        s.get("expected_completed_date")==s.get("completed_market_date")==as_of and
        (s.get("history_integrity") or {}).get("status")=="verified")


def chronological_drawdown(series:pd.Series)->dict[str,Any]:
    """Worst peak-to-subsequent-trough close-to-close move within the window.
    Zero means no decline, with no fabricated peak/trough event dates.
    """
    if len(series)<2 or not np.isfinite(series).all() or not (series>0).all() or not series.index.is_monotonic_increasing or series.index.has_duplicates:
        return {"value":None,"peak_date":None,"trough_date":None}
    peak=float(series.iloc[0]);peak_date=series.index[0]
    best=0.0;best_peak=None;best_trough=None
    for d,v in series.iloc[1:].items():
        v=float(v)
        if v>=peak:
            peak=v;peak_date=d
        else:
            loss=v/peak-1
            if loss<best:
                best=loss;best_peak=peak_date;best_trough=d
    return {"value":best,"peak_date":str(best_peak.date()) if best_peak is not None else None,"trough_date":str(best_trough.date()) if best_trough is not None else None}

def compute_entry_context(prices:pd.DataFrame,spine:dict,*,ticker:str,instrument_scope:str,currency:str|None)->dict:
    base={"version":VERSION,"ticker":ticker,"status":"unavailable","as_of":None,"reason":"","entry":None,"price_risk":None}
    if instrument_scope!="full_equity" or str(currency or "").upper()!="USD":
        return {**base,"reason":"USD-listed individual equity required for this research rubric."}
    day=spine.get("completed_market_date")
    if not current_stock_evidence(spine,day) or spine.get("calendar")!="XNYS":return {**base,"reason":"Current verified XNYS stock price history required."}
    try:
        if prices.attrs.get("adjusted_close_source")!="provider" or "Adj Close" not in prices:raise ValueError()
        prefix=completed_date_prefix(prices,day).tail(252)
        # Direct stock-only consumers may supply adjusted closes and a validated
        # provenance record. If OHLCV are present, never ignore a contradiction.
        if set(NATIVE_OHLCV_FIELDS)<=set(prefix.columns) and not native_ohlcv_valid(prefix).all():raise ValueError()
        series=pd.to_numeric(prefix["Adj Close"],errors="coerce")
        if len(series)<200 or series.index[-1].date().isoformat()!=day or not np.isfinite(series).all() or not (series>0).all():raise ValueError()
        if len(series)!=spine["history_integrity"]["completed_rows_checked"]:raise ValueError()
        exact_xnys_sessions(series.index,day,len(series))
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError,ImportError):
        return {**base,"reason":"Completed adjusted close sequence could not be reconciled."}
    look=series.iloc[-126:];peak=float(look.max());current=float(look.iloc[-1])
    peak_date=str(look[look.eq(peak)].index[-1].date())
    rs=wilder_rsi(series);recent=rs.iloc[-20:];low=float(recent.min())
    if not np.isfinite(recent).all():return {**base,"reason":"RSI history unavailable."}
    pressure="oversold" if low<=30 else "pressured" if low<=40 else "none"
    entry={"depth":1-current/peak,"peak_date":peak_date,"price_ratio_to_peak":current/peak,
        "return_to_peak":peak/current-1,"peak_sessions":126,
        "rsi14":float(rs.iloc[-1]),"rsi20_min":low,"rsi20_min_date":str(recent.idxmin().date()),
        "rsi_pressure":pressure,"rsi_sessions":len(series),
        "basis":"Provider-adjusted closes; seeded Wilder RSI(14), minimum across last 20 completed closes."}
    window=series.iloc[-20:];dr=window.pct_change().iloc[1:];start=float(window.iloc[0])
    risk={"sessions":20,"window_start":str(window.index[0].date()),"stock_drawdown":chronological_drawdown(window),
        "stock_downside_vol":float(np.sqrt(np.mean(np.minimum(dr,0)**2))*np.sqrt(252)),
        "adverse_path":float(window.min()/start-1),"start_low_index":float(window.min()/start*100),
        "start_low_date":str(window.idxmin().date()),"end_index":float(window.iloc[-1]/start*100),
        "basis":"Last 20 completed adjusted closes; 19 daily returns. Downside RMS uses min(return,0), annualized by sqrt(252)."}
    return {**base,"status":"observed","as_of":day,"entry":entry,"price_risk":risk}
