"""Reconstructed self-relative valuation; not archived historical P/E.

Use provider reported EPS events, never estimates; each monthly native close
uses the last four events strictly before that date. Historical values may
have been revised by the vendor; do not use this series as backtest evidence.
"""
from __future__ import annotations
from math import isfinite
from datetime import date
from collections.abc import Mapping
from statistics import median
from src.path_statistics import robust_reference
import numpy as np
import pandas as pd
from src.market_hours import _calendar
from src.entry_context import completed_date_prefix

VERSION="moonlit-self-valuation-v1"
LIVE_HISTORY_VERSION="moonlit-self-valuation-live-v2-inclusive-band"
MONTHS=36
MIN_MONTHS=27
MIN_WINDOWS=8
MAX_EPS_GAP=.05
BAND=.20
BAND_BOUNDARY_EPSILON=1e-12


def _strict_session(value):
    """Date labels are exact ISO local exchange dates, not guessed timestamps."""
    if not isinstance(value,str):raise ValueError("Invalid completed session")
    parsed=date.fromisoformat(value)
    if value!=parsed.isoformat():raise ValueError("Invalid completed session")
    day=pd.Timestamp(parsed)
    if pd.isna(day) or not _calendar("XNYS").is_session(day):raise ValueError("Invalid completed session")
    return day

def _live_filed_rows(facts):
    """Shape and date guard, without changing frozen filing selection rules."""
    if not isinstance(facts,Mapping):raise ValueError("Invalid filing data")
    node=facts
    for key in ("facts","us-gaap","EarningsPerShareDiluted","units"):
        node=node.get(key,{})
        if not isinstance(node,Mapping):raise ValueError("Invalid filing data")
    raw=node.get("USD/shares",[])
    if not isinstance(raw,list):raise ValueError("Invalid filing data")
    for row in raw:
        if not isinstance(row,Mapping):raise ValueError("Invalid filing row")
        if row.get("form") not in {"10-K","10-K/A","10-Q","10-Q/A"}:continue
        for key in ("start","end","filed"):
            # Only duration facts: point-in-time rows are not EPS bridge candidates.
            value=row.get(key)
            if value is None and key=="start":continue
            if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
                raise ValueError("Invalid filing date")
    return _filed_eps_rows(facts)

def _num(x):
    try:
        v=float(x)
        return v if not isinstance(x,bool) and isfinite(v) else None
    except (TypeError,ValueError,OverflowError):return None

def empty_history(reason:str,*,live_comparison:bool=False,**kw)->dict:
    policy={"comparison_policy":{"threshold":BAND,"inclusive_boundary_epsilon":BAND_BOUNDARY_EPSILON}} if live_comparison else {}
    return {"version":LIVE_HISTORY_VERSION if live_comparison else VERSION,**policy,"status":"unavailable","class":"unknown","label":"History unassessed",
          "current":None,"median":None,"gap":None,"percentile":None,"p25":None,"p75":None,
          "available":0,"expected":MONTHS,"earnings_windows":0,"samples":[],"current_events":[],
          "method":"reported_events","source":"Yahoo Finance reported EPS dates + native USD closes",
          "reason":reason,"note":"Reconstructed historical reported-EPS multiples; provider revisions and accounting basis are not independently audited. No historical forward estimates; not fair value or backtest evidence.",**kw}

def _events(frame:pd.DataFrame,cutoff:pd.Timestamp)->dict:
    if not isinstance(frame,pd.DataFrame) or "Reported EPS" not in frame or not isinstance(frame.index,pd.DatetimeIndex) or frame.index.tz is None:return {}
    result={}
    for stamp,value in frame["Reported EPS"].items():
        if pd.isna(stamp):continue
        day=stamp.tz_convert("America/New_York").tz_localize(None).normalize()
        if day>=cutoff:continue
        v=_num(value)
        if day in result and result[day]!=v:result[day]=None
        else:result[day]=v
    return dict(sorted(result.items()))

def _four(events:dict,day:pd.Timestamp,split:pd.Timestamp|None):
    prior=[(d,v) for d,v in events.items() if d<day][-4:]
    if len(prior)!=4 or any(v is None for _,v in prior):return None
    dates=[d for d,_ in prior]
    if not all(60<=(b-a).days<=125 for a,b in zip(dates,dates[1:])) or (day-dates[-1]).days>135:return None
    if split is not None and dates[0]<=split:return None
    eps=sum(v for _,v in prior)
    return (eps,prior) if eps>0 else None

def self_valuation(target:dict,prices:pd.DataFrame,events:pd.DataFrame,retrieved_at:str|None,*,live_comparison:bool=False)->dict:
    out=empty_history("No compatible reconstructed history.",retrieved_at=retrieved_at,live_comparison=live_comparison)
    if live_comparison and not isinstance(target,Mapping):return {**out,"reason":"Invalid target quotation."}
    if target.get("status") not in {"available","partial"} or target.get("quote_currency")!="USD" or not target.get("quote_session"):
        return {**out,"reason":"Matched USD equity quote unavailable."}
    price=_num(target.get("price"));eps=_num(target.get("trailing_eps"));pe=_num(target.get("trailing"))
    if price is None or price<=0 or eps is None or eps<=0 or pe is None or pe<=0:
        return {**out,"reason":"Positive and validated current trailing P/E required to check earnings units."}
    try:
        day=_strict_session(target["quote_session"]) if live_comparison else pd.Timestamp(target["quote_session"]).normalize()
        if not isinstance(prices,pd.DataFrame) or not {"Close","Stock Splits"}.issubset(prices):raise ValueError()
        if live_comparison:
            f=completed_date_prefix(prices,day.date().isoformat())
            if not f.columns.is_unique:raise ValueError("Duplicate price columns")
        else:
            f=prices.copy();f.index=pd.DatetimeIndex(f.index).tz_localize(None).normalize()
            if f.index.has_duplicates or f.index.hasnans:raise ValueError()
            f=f.sort_index().loc[:day]
        close=pd.to_numeric(f["Close"],errors="coerce");splits=pd.to_numeric(f["Stock Splits"],errors="coerce")
        if day not in close or not isfinite(close.loc[day]) or close.loc[day]<=0 or abs(close.loc[day]/price-1)>.005:raise ValueError()
        if splits.isna().any() or not np.isfinite(splits).all() or (splits<0).any():raise ValueError()
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,ImportError):
        return {**out,"reason":"Native close or split history fails reconciliation."}
    split=splits[splits.ne(0)].index.max() if splits.ne(0).any() else None
    ev=_events(events,day)
    current=_four(ev,day,split)
    if current is None:return {**out,"reason":"Four consecutive positive-in-aggregate reported EPS events on a consistent post-split basis are not available."}
    current_eps,records=current
    if live_comparison and (not isfinite(current_eps) or current_eps<=0 or not isfinite(current_eps/eps-1)):
        return {**out,"reason":"Reconstructed EPS or profile reconciliation is nonfinite."}
    out.update(current_events=[{"date":d.date().isoformat(),"eps":v} for d,v in records],
               reconstructed_eps=current_eps,profile_eps=eps,eps_gap=current_eps/eps-1,
               split_date=split.date().isoformat() if split is not None else None)
    if abs(current_eps/eps-1)>MAX_EPS_GAP:
        return {**out,"reason":"Latest four reported EPS sum differs from current profile EPS by more than 5%; accounting or listing basis is unverified."}
    current_pe=price/current_eps
    if live_comparison and (not isfinite(current_pe) or current_pe<=0):return {**out,"reason":"Current reconstructed trailing multiple is not finite and positive."}
    # Use prior completed calendar months only and require the actual scheduled
    # last exchange session of each month. No shorter missing-data window.
    months=pd.period_range(end=day.to_period("M")-1,periods=MONTHS,freq="M")
    out.update(reference_start=months[0].start_time.date().isoformat(),reference_end=months[-1].end_time.date().isoformat())
    windows=set();samples=[]
    for month in months:
        try:
            dates=_calendar("XNYS").sessions_in_range(month.start_time.normalize(),month.end_time.normalize())
            expected=pd.Timestamp(dates[-1]).tz_localize(None).normalize()
        except (ValueError,IndexError):continue
        if expected not in close:continue
        p=_num(close.loc[expected])
        four=_four(ev,expected,split)
        if p is None or p<=0 or four is None:continue
        ttm,rec=four;value=p/ttm
        if not isfinite(value) or value<=0:continue
        last=rec[-1][0];windows.add(last)
        samples.append({"date":expected.date().isoformat(),"value":value,"close":p,"reported_eps_sum":ttm,
            "earnings_date":last.date().isoformat()})
    out.update(current=current_pe,available=len(samples),earnings_windows=len(windows),samples=samples,
               first_date=samples[0]["date"] if samples else None,last_date=samples[-1]["date"] if samples else None)
    if len(samples)<MIN_MONTHS or len(windows)<MIN_WINDOWS:
        return {**out,"reason":"At least 27 of 36 completed month-ends and 8 distinct earnings windows are required."}
    values=[s["value"] for s in samples]
    if live_comparison:
        ordered=sorted(values);n=len(ordered)
        mid=ordered[n//2] if n%2 else ordered[n//2-1]+(ordered[n//2]-ordered[n//2-1])/2
        if not isfinite(current_pe) or current_pe<=0 or not isfinite(mid) or mid<=0:
            return {**out,"current":None,"reason":"Current or median trailing multiple is not finite and positive."}
    else:mid=median(values)
    gap=current_pe/mid-1
    if live_comparison and not isfinite(gap):
        return {**out,"reason":"Relative trailing multiple gap is not finite."}
    epsilon=BAND_BOUNDARY_EPSILON if live_comparison else 0
    cls="below" if gap<=-BAND+epsilon else "above" if gap>=BAND-epsilon else "near"
    pct=(sum(v<current_pe for v in values)+.5*sum(v==current_pe for v in values))/len(values)
    return {**out,"status":"available","class":cls,"label":{"below":"Below own history","near":"Near own history","above":"Above own history"}[cls],
        **robust_reference(values,current_pe),"median":mid,"gap":gap,"percentile":pct,"p25":float(np.quantile(values,.25)),"p75":float(np.quantile(values,.75)),
        "reason":"Current reconstructed trailing P/E compared with median of earlier month-end values; ±20% reference band."}

def _filed_eps_rows(facts:dict)->list[dict]:
    import re
    rows=[]
    for r in facts.get("facts",{}).get("us-gaap",{}).get("EarningsPerShareDiluted",{}).get("units",{}).get("USD/shares",[]):
        try:
            f=r["form"];a=pd.Timestamp(r["start"]);b=pd.Timestamp(r["end"]);filed=pd.Timestamp(r["filed"]);v=_num(r["val"]);accn=r["accn"]
            if f not in {"10-K","10-K/A","10-Q","10-Q/A"} or v is None or b<a or b>filed or not re.fullmatch(r"\d{10}-\d{2}-\d{6}",accn):continue
            duration=(b-a).days
            if f.startswith("10-K") and not 330<=duration<=400:continue
            if f.startswith("10-Q") and not (60<=duration<=110 or 150<=duration<=210 or 235<=duration<=310):continue
            rows.append({"start":a,"end":b,"filed":filed,"eps":v,"form":f,"accn":accn,"duration":duration})
        except (KeyError,ValueError,TypeError):continue
    return rows

def _unique_latest(rows:list[dict])->dict|None:
    if not rows:return None
    filed=max(r["filed"] for r in rows)
    choices=[r for r in rows if r["filed"]==filed]
    if len({(r["start"],r["end"],r["eps"]) for r in choices})!=1:return None
    return sorted(choices,key=lambda r:r["accn"])[-1]

def _filed_bridge(rows:list[dict],day:pd.Timestamp,split:pd.Timestamp|None):
    """Latest GAAP annual plus matching current YTD minus prior YTD.

    Per-share EPS is not perfectly additive when weighted shares differ;
    this approximate bridge is independently checked against current profile.
    Exclude same-day filings, amendments filed later and incompatible fiscal
    periods. No foreign issuer ADR conversion or historical forecast.
    """
    known=[r for r in rows if r["filed"]<day]
    if not known:return None
    end=max(r["end"] for r in known)
    latest=[r for r in known if r["end"]==end]
    if (day-end).days>160:return None
    duration=max(r["duration"] for r in latest)
    curr=_unique_latest([r for r in latest if r["duration"]==duration])
    if not curr:return None
    if curr["form"].startswith("10-K"):
        parts=[(curr,1)]
    else:
        annual=_unique_latest([r for r in known if r["form"].startswith("10-K") and (curr["start"]-r["end"]).days==1])
        if annual is None:return None
        prev=_unique_latest([r for r in known if r["form"].startswith("10-Q") and r["accn"]==curr["accn"]
                           and r["start"]==annual["start"] and 330<=(curr["end"]-r["end"]).days<=400
                           and abs(curr["duration"]-r["duration"])<=7])
        if prev is None:return None
        parts=[(annual,1),(curr,1),(prev,-1)]
    if split is not None and any(r["start"]<=split for r,_ in parts):return None
    value=sum(r["eps"]*sign for r,sign in parts)
    if value<=0 or not isfinite(value):return None
    return value,parts

def filed_self_valuation(target:dict,prices:pd.DataFrame,facts:dict|None,retrieved_at:str|None,*,live_comparison:bool=False)->dict:
    """Fallback for US GAAP USD/share filings only. Never mix history bases."""
    out=empty_history("SEC filed diluted EPS bridge unavailable.",retrieved_at=retrieved_at,live_comparison=live_comparison)
    out.update(source="SEC Company Facts · US GAAP USD/share + Yahoo native USD closes",
               method="filed_eps_bridge",
               note="Reconstructed filed EPS bridge: last fiscal-year diluted EPS + current YTD diluted EPS − prior comparable YTD diluted EPS. EPS is not exactly additive when weighted shares differ. No same-day filings or foreign ADR conversion. Reference only, not fair value or backtest evidence.")
    if live_comparison and not isinstance(target,Mapping):return {**out,"reason":"Invalid target quotation."}
    if target.get("quote_currency")!="USD" or target.get("financial_currency")!="USD":return {**out,"reason":"USD report and listing plus US-GAAP USD/share filings required."}
    if live_comparison and not isinstance(facts,Mapping):return {**out,"reason":"SEC filing source unavailable or malformed."}
    if not facts:return {**out,"reason":"SEC filing source unavailable."}
    price=_num(target.get("price"));eps=_num(target.get("trailing_eps"));pe=_num(target.get("trailing"))
    if target.get("status") not in {"available","partial"} or not price or price<=0 or not eps or eps<=0 or not pe or pe<=0:return {**out,"reason":"Validated positive current trailing P/E required."}
    try:
        day=_strict_session(target["quote_session"]) if live_comparison else pd.Timestamp(target["quote_session"]).normalize()
        if not isinstance(prices,pd.DataFrame) or not {"Close","Stock Splits"}.issubset(prices):raise ValueError()
        if live_comparison:
            f=completed_date_prefix(prices,day.date().isoformat())
            if not f.columns.is_unique:raise ValueError("Duplicate price columns")
        else:
            f=prices.copy();f.index=pd.DatetimeIndex(f.index).tz_localize(None).normalize()
            if f.index.has_duplicates or f.index.hasnans:raise ValueError()
            f=f.sort_index().loc[:day]
        close=pd.to_numeric(f["Close"],errors="coerce");splits=pd.to_numeric(f["Stock Splits"],errors="coerce")
        if day not in close or not isfinite(close.loc[day]) or close.loc[day]<=0 or abs(close.loc[day]/price-1)>.005:raise ValueError()
        if splits.isna().any() or not np.isfinite(splits).all() or (splits<0).any():raise ValueError()
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,ImportError):return {**out,"reason":"Native close or split history fails reconciliation."}
    split=splits[splits.ne(0)].index.max() if splits.ne(0).any() else None
    if live_comparison:
        try:rows=_live_filed_rows(facts)
        except (ValueError,TypeError,AttributeError,OverflowError,KeyError):return {**out,"reason":"Invalid or ambiguous SEC filing records."}
    else:rows=_filed_eps_rows(facts)
    current=_filed_bridge(rows,day,split)
    if current is None:return {**out,"reason":"Compatible filed fiscal-year and YTD EPS not available."}
    current_eps,parts=current
    if live_comparison and (not isfinite(current_eps) or current_eps<=0 or not isfinite(current_eps/eps-1)):
        return {**out,"reason":"Reconstructed EPS or profile reconciliation is nonfinite."}
    out.update(current_events=[{"date":r["filed"].date().isoformat(),"eps":r["eps"],"sign":sign,"end":r["end"].date().isoformat(),"accn":r["accn"]} for r,sign in parts],
               reconstructed_eps=current_eps,profile_eps=eps,eps_gap=current_eps/eps-1,
               split_date=split.date().isoformat() if split is not None else None,
               filing_source="https://data.sec.gov/api/xbrl/companyfacts/CIK"+str(facts.get("cik")).zfill(10)+".json")
    if abs(current_eps/eps-1)>MAX_EPS_GAP:return {**out,"reason":"Filed EPS bridge differs from current profile EPS by more than 5%."}
    current_pe=price/current_eps
    if live_comparison and (not isfinite(current_pe) or current_pe<=0):return {**out,"reason":"Current reconstructed trailing multiple is not finite and positive."}
    months=pd.period_range(end=day.to_period("M")-1,periods=MONTHS,freq="M")
    out.update(reference_start=months[0].start_time.date().isoformat(),reference_end=months[-1].end_time.date().isoformat())
    windows=set();samples=[]
    for month in months:
        try:
            dates=_calendar("XNYS").sessions_in_range(month.start_time.normalize(),month.end_time.normalize())
            expected=pd.Timestamp(dates[-1]).tz_localize(None).normalize()
        except (ValueError,IndexError):continue
        if expected not in close:continue
        p=_num(close.loc[expected]);bridge=_filed_bridge(rows,expected,split)
        if p is None or p<=0 or bridge is None:continue
        ttm,parts=bridge;value=p/ttm
        if not isfinite(value) or value<=0:continue
        last=max(r["end"] for r,_ in parts);filed=max(r["filed"] for r,_ in parts);windows.add(last)
        samples.append({"date":expected.date().isoformat(),"value":value,"close":p,"reported_eps_sum":ttm,"earnings_date":filed.date().isoformat(),"fiscal_end":last.date().isoformat()})
    out.update(current=current_pe,available=len(samples),earnings_windows=len(windows),samples=samples,
               first_date=samples[0]["date"] if samples else None,last_date=samples[-1]["date"] if samples else None)
    if len(samples)<MIN_MONTHS or len(windows)<MIN_WINDOWS:return {**out,"reason":"At least 27 of 36 completed month-ends and 8 distinct filed earnings windows required."}
    values=[s["value"] for s in samples]
    if live_comparison:
        ordered=sorted(values);n=len(ordered)
        mid=ordered[n//2] if n%2 else ordered[n//2-1]+(ordered[n//2]-ordered[n//2-1])/2
        if not isfinite(current_pe) or current_pe<=0 or not isfinite(mid) or mid<=0:
            return {**out,"current":None,"reason":"Current or median trailing multiple is not finite and positive."}
    else:mid=median(values)
    gap=current_pe/mid-1
    if live_comparison and not isfinite(gap):
        return {**out,"reason":"Relative trailing multiple gap is not finite."}
    epsilon=BAND_BOUNDARY_EPSILON if live_comparison else 0
    cls="below" if gap<=-BAND+epsilon else "above" if gap>=BAND-epsilon else "near"
    pct=(sum(v<current_pe for v in values)+.5*sum(v==current_pe for v in values))/len(values)
    return {**out,"status":"available","class":cls,"label":{"below":"Below own history","near":"Near own history","above":"Above own history"}[cls],
        **robust_reference(values,current_pe),"median":mid,"gap":gap,"percentile":pct,"p25":float(np.quantile(values,.25)),"p75":float(np.quantile(values,.75)),
        "reason":"Current reconstructed filed EPS multiple vs earlier completed month-end median; ±20% reference band."}
