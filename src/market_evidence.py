"""Observed market evidence, not forecasts or portfolio decisions.

The lifecycle is an explicit reimplementation of the Phase II frozen chronological
state rules. It is a *descriptive* replay over the supplied historical bars;
the finite starting date is not a point-in-time vendor archive. All prices
are cut to the verified completed session and calendar gaps are never filled.
"""
from __future__ import annotations

import math
from typing import Any, Mapping
import numpy as np
import pandas as pd

from src.entry_context import current_stock_evidence, wilder_rsi, completed_date_prefix, native_ohlcv_valid
from src.path_statistics import risk_context
from src.path_evidence import path_evidence
from src.market_hours import _calendar

VERSION = "second-gate-market-v2-completed-prefix"
LIFECYCLE_VERSION = "observed-recovery-v2-bounded-history"
# Keep this immutable key for the unchanged historical builders/artifacts.
RISK_VERSION = "second-gate-observed-risk-v1"
LIVE_RISK_VERSION = "second-gate-observed-risk-v2-inclusive-boundary"
RISK_BAND_EPSILON = 1e-12
RISK_GRADES = ("R1","R2","R3","R4")
STATE_NAMES = {
    0: "outside_pullback", 1: "initial_or_mixed", 2: "accelerating",
    3: "panic", 4: "decay", 5: "stable", 6: "early_repair",
    7: "confirmed_observation", 8: "extended", 9: "retest", 10: "continuing",
}
TIMING_MAP = {
    0: "outside_pullback", 1: "initial_or_mixed", 2: "active_pressure",
    3: "active_pressure", 4: "stabilizing", 5: "stabilizing",
    6: "early_repair", 7: "confirmed_observation",
    8: "extended_or_continuing", 9: "active_pressure", 10: "extended_or_continuing",
}
FIELDS = ("Open", "High", "Low", "Close", "Adj Close", "Volume")
BASIS = "provider-adjusted completed closes on XNYS; native OHLCV for liquidity"
CORE_MIN_RETURNS = 126

def finite(x: Any) -> float | None:
    if isinstance(x, (bool, np.bool_)):
        return None
    try:
        z = float(x)
        return z if math.isfinite(z) else None
    except (ValueError, TypeError, OverflowError):
        return None

def _aligned(prices: pd.DataFrame, market: pd.DataFrame | None, day: str):
    if prices.attrs.get("adjusted_close_source") != "provider":
        raise ValueError("Verified provider-adjusted close history required.")
    raw = completed_date_prefix(prices, day).loc[:, list(FIELDS)]
    if raw.empty or raw.index[-1] != pd.Timestamp(day):
        raise ValueError("Completed adjusted stock date not present.")
    cal = _calendar("XNYS")
    if raw.index[0] < cal.first_session or pd.Timestamp(day) > cal.last_session:
        raise ValueError("Exchange calendar does not cover supplied history.")
    expected = cal.sessions_in_range(cal.date_to_session(raw.index[0], direction="next"), pd.Timestamp(day))
    # A duplicate, off-calendar bar, or future partial row is not a session.
    if len(raw.index.difference(expected)):
        raise ValueError("Stock history contains an off-calendar completed row.")
    raw_aligned = raw.reindex(expected)
    aligned = raw_aligned.apply(pd.to_numeric,errors="coerce")
    valid = native_ohlcv_valid(raw_aligned) & np.isfinite(aligned["Adj Close"]) & aligned["Adj Close"].gt(0)
    c = aligned["Adj Close"].where(valid)
    n = aligned["Close"].where(valid)
    v = aligned["Volume"].where(valid)
    spy = pd.Series(np.nan, index=expected, dtype=float)
    if isinstance(market, pd.DataFrame) and market.attrs.get("price_kind") == "adjusted_close":
        try:
            m = completed_date_prefix(market, day)["Close"]
            m = pd.to_numeric(m, errors="coerce")
            if not len(m.index.difference(expected)) == 0:
                # Older reference dates may predate listing. Only check the
                # overlap, and never silently compress an actual gap.
                m = m.loc[expected[0]:]
            if m.index[-1] == pd.Timestamp(day) and not len(m.index.difference(expected)):
                spy = m.reindex(expected).where(lambda x: np.isfinite(x) & x.gt(0))
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            pass
    return c, n, v, valid, spy

def observed_risk_grade(dd: Any, downside: Any, *, corrected: bool=False) -> str|None:
    """The frozen v1 grade or v2 inclusive numerical boundary correction.

    This does not change the empirical study. v2 differs only within 1e-12
    of a stated inclusive threshold, protecting against binary rounding.
    """
    d,v = finite(dd), finite(downside)
    if d is None or v is None or not 0 <= d < 1 or v < 0:
        return None
    eps = RISK_BAND_EPSILON if corrected else 0.
    return "R"+str(1+max(sum(d+eps>=a for a in (.05,.10,.20)),
                         sum(v+eps>=a for a in (.15,.30,.50))))


def valid_live_grade_fields(risk: Mapping) -> bool:
    """Recompute both versioned grades; do not trust a compatibility marker alone."""
    legacy=observed_risk_grade(risk.get("drawdown20"),risk.get("downside20"))
    corrected=observed_risk_grade(risk.get("drawdown20"),risk.get("downside20"),corrected=True)
    return bool(legacy in RISK_GRADES and corrected in RISK_GRADES and risk.get("grade_version")==LIVE_RISK_VERSION
                and risk.get("legacy_grade_version")==RISK_VERSION and risk.get("legacy_grade")==legacy and risk.get("grade")==corrected
                and risk.get("historical_grade_compatible") is (legacy==corrected))


def historical_risk_compatible(market: Mapping) -> bool:
    """Allow frozen v1 references only when the actual grade assignment matches.

    Direct v1 exports keep their original interpretation. A v2 live record
    must independently reproduce both categorical assignments and agree with
    v1; recalibration of the old empirical study is never implied.
    """
    cur=market.get("current")
    risk=cur.get("risk") if isinstance(cur,Mapping) else None
    if not isinstance(risk,Mapping) or risk.get("grade") not in RISK_GRADES:
        return False
    if market.get("risk_version")==RISK_VERSION and market.get("version") in (None,"second-gate-market-v1") and risk.get("grade_version") in (None,RISK_VERSION):
        return True
    if market.get("risk_version")==LIVE_RISK_VERSION:
        return (market.get("historical_risk_version")==RISK_VERSION and valid_live_grade_fields(risk)
                and risk.get("historical_grade_compatible") is True)
    return False


def risk_metrics(c: pd.Series, spy: pd.Series) -> dict:
    """The raw six-factor risk basis from Phase II (not a mixed risk score)."""
    ret = c.pct_change(fill_method=None)
    vols = {}
    for k in (20, 63, 126):
        x = ret.iloc[-k:]
        vols[f"vol{k}"] = finite(x.std(ddof=1) * np.sqrt(252)) if len(x) == k and x.notna().all() else None
    sx = ret.iloc[-126:]
    sr = spy.pct_change(fill_method=None).reindex(sx.index)
    beta = finite(sx.cov(sr) / sr.var()) if len(sx)==126 and sx.notna().all() and sr.notna().all() and sr.var()>0 else None
    p = c.iloc[-20:]; rr = p.pct_change(fill_method=None).iloc[1:]
    dd = float(-(p / p.cummax() - 1).min()) if len(p)==20 and p.notna().all() else None
    down = float(np.sqrt(np.mean(np.minimum(rr, 0)**2))*np.sqrt(252)) if len(rr)==19 and rr.notna().all() else None
    legacy = observed_risk_grade(dd,down)
    grade = observed_risk_grade(dd,down,corrected=True)
    return {**vols,"context":risk_context(c,dd,down),"beta126":beta,"downside20":down,"drawdown20":dd,"grade":grade,
            "grade_version":LIVE_RISK_VERSION,"legacy_grade":legacy,"legacy_grade_version":RISK_VERSION,
            "historical_grade_compatible":grade is not None and legacy==grade,
            "grade_basis":"20 completed closes / 19 returns; max drawdown band and annualized downside RMS band; v2 inclusive numerical boundary tolerance 1e-12. Frozen v1 references require identical v1 grade assignment.",
            "volatility_basis":"Annualized sample standard deviation of 20, 63 or 126 simple return intervals.",
            "beta_basis":"126 matched stock and SPY simple-return intervals.",
            "status":"observed" if all(x is not None for x in [*vols.values(),beta,dd,down]) else "partial"}

def lifecycle_features(c: pd.Series, native: pd.Series, volume: pd.Series, valid: pd.Series, spy: pd.Series) -> pd.DataFrame:
    r = c.pct_change(fill_method=None)
    r5 = c/c.shift(5)-1
    r20 = c/c.shift(19)-1
    # The published study used one million USD median *previous* 20 sessions.
    eligible = valid.rolling(253,min_periods=253).sum().eq(253) & ((native*volume).shift(1).rolling(20,min_periods=20).median()>=1e6) & spy.notna()
    return pd.DataFrame(dict(eligible=eligible,depth126=1-c/c.rolling(126,min_periods=126).max(),
        r5=r5,prev5=r5.shift(5),r20=r20,ex20=r20-(spy/spy.shift(19)-1),
        volume_ratio=volume/volume.shift(1).rolling(20,min_periods=20).mean(),r1=r,
        sigma20prior=r.shift(1).rolling(20,min_periods=20).std()),index=c.index)

def replay_lifecycle(c: pd.Series, features: pd.DataFrame) -> pd.DataFrame:
    """Versioned replay derived from Phase II (onset=.10, early=.02).

    States can recur, reverse and skip. The running trough is only known at t.
    Missing rows end the active episode. Episodes are bounded by this history.
    The app deliberately withholds the current state if benchmark comparisons
    needed for its classification are missing; no fabricated fallback rank.
    """
    vals=features[["eligible","depth126","r5","prev5","r20","ex20","volume_ratio","r1","sigma20prior"]].to_numpy()
    cc=np.asarray(c,float)
    rows=[]; ep=0; active=False; armed=True; seen=set()
    anchored = False
    eps = 1e-12
    for j,(valid,d,r5,prev5,r20,ex20,vr,r1,sig) in enumerate(vals):
        # Original eligible includes SPY at t; require the exact 20-close SPY
        # path comparison when categorizing 7 v 6 in the live description.
        if not valid or not np.isfinite(d):
            active=False;armed=True;anchored=False
            rows.append({"state":None,"eligible":False});continue
        if not np.isfinite([r5,prev5,r20,ex20,vr,r1,sig]).all():
            active=False;armed=True;anchored=False
            rows.append({"state":None,"eligible":False});continue
        # A first eligible bar already in drawdown cannot establish prior repairs.
        if not anchored:
            if d >= .10-eps:
                rows.append({"state":None,"eligible":True,"left_censored":True})
                continue
            anchored = True
        if not active:
            if d<.10-eps:armed=True
            if not armed or d<.10-eps:
                rows.append({"state":0,"eligible":True});continue
            seg=cc[j-125:j+1];peak_j=j-125+int(np.argmax(seg));peak=cc[peak_j]
            trough_j=peak_j+int(np.argmin(cc[peak_j:j+1]));trough=cc[trough_j]
            p_since_trough=np.max(cc[trough_j:j+1]);repair_peak=-np.inf;repaired=False;extended=False
            ep+=1;start=j;active=True;armed=False;seen=set()
        if cc[j]<trough:
            trough_j=j;trough=cc[j];p_since_trough=cc[j]
        else:p_since_trough=max(p_since_trough,cc[j])
        if repaired:repair_peak=max(repair_peak,cc[j])
        depth=1-cc[j]/peak; reb=cc[j]/trough-1
        if extended and reb>=.15-eps and cc[j]/p_since_trough>=.98-eps and r20>0:state=10
        elif repaired and r5<0 and cc[j]/repair_peak-1<=-.05+eps:state=9
        elif reb>=.15-eps or (depth<=.05+eps and reb>=.10-eps):state=8
        elif r20>0 and ex20>0 and reb>=.05-eps:state=7
        elif r5>.02+eps and reb>=.03-eps:state=6
        elif depth>=.20-eps and reb<=.02+eps and r5<=-.05+eps and (vr>=1.5-eps or r1<=-2*sig):state=3
        elif r5<=-.05+eps or (depth>=.15-eps and r5<=prev5-.02+eps):state=2
        elif r5<=0 and r5>=prev5+.02-eps and reb>.005+eps:state=4
        elif depth>=.10-eps and abs(r5)<=.02+eps and j-trough_j>=3:state=5
        else:state=1
        if state in (6,7,8,10):repaired=True;repair_peak=max(repair_peak,cc[j])
        if state in (8,10):extended=True
        first=state not in seen;seen.add(state)
        ended=depth<=.05+eps or j-start+1>=252
        rows.append(dict(state=state,eligible=True,episode=ep,first_visit=first,ended=ended,
            fixed_depth=float(depth),rebound=float(reb),peak_date=str(c.index[peak_j].date()),
            known_trough_date=str(c.index[trough_j].date()),episode_start=str(c.index[start].date()),
            age_sessions=j-start,trough_age=j-trough_j,peak_age=j-peak_j))
        if ended:active=False
    return pd.DataFrame(rows,index=c.index)

def _state(row:pd.Series)->dict:
    k=finite(row.get("state"))
    out={"version":LIFECYCLE_VERSION,"state":None,"timing_state":"unknown","status":"unavailable",
        "reason":"253 contiguous valid sessions, prior liquidity and matched SPY evidence required.",
        "note":"Chronological rule-based classification of the observed price path; no buy signal or future probability."}
    if k is None:
        if pd.notna(row.get("left_censored")) and row.get("left_censored"):
            out.update(history_limited=True, reason="History begins inside a pullback. Earlier recovery is unknown.")
        return out
    i=int(k)
    out.update(state=STATE_NAMES[i],timing_state=TIMING_MAP[i],status="observed",reason="")
    for name in ("fixed_depth","rebound","age_sessions","trough_age","peak_age"):
        out[name]=finite(row.get(name))
    for name in ("peak_date","known_trough_date","episode_start"):
        val=row.get(name);out[name]=val if isinstance(val,str) else None
    out["episode_ended"]=bool(row.get("ended")) if pd.notna(row.get("ended")) else False
    return out

def _context(c:pd.Series, spy:pd.Series, state:pd.Series)->dict|None:
    if len(c)<127 or c.iloc[-127:].isna().any():return None
    z=c.iloc[-1];depth=float(1-z/c.iloc[-126:].max());rs=wilder_rsi(c.iloc[-252:])
    r20=float(z/c.iloc[-20]-1);r5=float(z/c.iloc[-6]-1)
    m=spy.iloc[-20:];excess=finite(r20-(m.iloc[-1]/m.iloc[0]-1)) if len(m)==20 and m.notna().all() else None
    quadrant=None if excess is None else ("A" if r20>0 and excess>0 else "B" if r20>0 else "C" if excess>0 else "D")
    return {"as_of":str(c.index[-1].date()),"depth126":depth,"rsi14":finite(rs.iloc[-1]),"rsi20_min":finite(rs.iloc[-20:].min()),
            "return5":r5,"return20":r20,"spy_excess20":excess,"quadrant":quadrant,
            "risk":risk_metrics(c,spy),"lifecycle":_state(state)}

def unavailable_market(spine:dict|None, *, reason:str)->dict:
    s=spine or {}
    return {"version":VERSION,"status":"unavailable","as_of":s.get("completed_market_date"),"expected_session":s.get("expected_completed_date"),
        "reason":reason,"basis":BASIS,"risk_version":LIVE_RISK_VERSION,"historical_risk_version":RISK_VERSION,"current":None,"prior":{}}

def compute_market(prices:pd.DataFrame, benchmarks:dict, spine:dict, *, instrument_scope:str,currency:str|None,presentation:dict|None=None)->dict:
    base=unavailable_market(spine,reason="Current verified adjusted stock history required.")
    if instrument_scope!="full_equity" or currency!="USD" or spine.get("calendar")!="XNYS":
        return {**base,"reason":"Price recovery analysis is currently scoped to USD-listed individual equities on the verified US calendar."}
    day=spine.get("completed_market_date")
    if not current_stock_evidence(spine,day):return base
    try:c,n,v,ok,spy=_aligned(prices,benchmarks.get("SPY"),day)
    except (ValueError,TypeError,AttributeError,KeyError,IndexError,ImportError,OverflowError) as exc:
        return {**base,"reason":str(exc)}
    if len(c)<200 or c.tail(252).isna().any():return {**base,"reason":"At least 200 exact contiguous valid completed stock sessions required; the recent native/adjusted history must be valid."}
    f=lifecycle_features(c,n,v,ok,spy)
    # Refuse to compress missing benchmarks: lifecycle eligible requires the
    # entire 20-close SPY window, not just a single current quote.
    f["eligible"] &= spy.rolling(20,min_periods=20).count().eq(20)
    path=replay_lifecycle(c,f)
    c0=_context(c,spy,path.iloc[-1])
    if c0 is None:return base
    bars = completed_date_prefix(prices, day).reindex(c.index).loc[:, list(FIELDS)].apply(pd.to_numeric, errors="coerce")
    bars = bars.where(ok, axis=0)
    c0["path_evidence"] = path_evidence(bars, path["state"], day)
    if presentation is not None:
        # A bounded, display-only replay from the same chronological calculation.
        # This is deliberately separate from the existing portable evidence schema.
        rows=[]
        stock_count=c.rolling(20,min_periods=20).count()
        market_count=spy.rolling(20,min_periods=20).count()
        for dt in c.index[-252:]:
            state=_state(path.loc[dt]); row=f.loc[dt]
            absolute=finite(row["r20"]); excess=finite(row["ex20"])
            if stock_count.loc[dt]!=20:absolute=excess=None
            elif market_count.loc[dt]!=20:excess=None
            quadrant=None if absolute is None or excess is None else ("A" if absolute>0 and excess>0 else "B" if absolute>0 else "C" if excess>0 else "D")
            rows.append({"date":str(dt.date()),"adjusted_close":finite(c.loc[dt]),
                "depth126":finite(row["depth126"]),"return20":absolute,"spy_excess20":excess,
                "quadrant":quadrant,"lifecycle":state})
        presentation.update(version="market-timeline-v1",as_of=day,lifecycle_version=LIFECYCLE_VERSION,
            rows=rows,note="Chronological replay from the retrieved completed history; earlier vendor vintages are not reproduced.")
    prior={}
    for nlag in (1,5):
        if len(c)>nlag:
            ctx=_context(c.iloc[:-nlag],spy.iloc[:-nlag],path.iloc[-nlag-1])
            if ctx is not None:
                ctx["path_evidence"] = path_evidence(bars.iloc[:-nlag], path["state"].iloc[:-nlag], ctx["as_of"])
                prior[str(nlag)] = ctx
    return {"version":VERSION,"status":"observed" if c0["risk"]["status"]=="observed" and c0["lifecycle"]["status"]=="observed" else "partial",
        "as_of":day,"expected_session":day,"basis":BASIS,"risk_version":LIVE_RISK_VERSION,"historical_risk_version":RISK_VERSION,"current":c0,"prior":prior,
        "history_start":str(c.index[0].date()),"history_sessions":len(c),
        "reason":"" if c0["lifecycle"]["status"]=="observed" else c0["lifecycle"]["reason"],
        "comparison_note":"Earlier completed-day metrics recomputed from the same retrieved history and method; not a previous saved decision or a point-in-time vendor vintage."}
