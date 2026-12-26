"""Moonlit current relative P/E evidence; not fair value or a return model.

Uses same completed-date provider per-share ratios with arithmetic validation,
never combines a foreign reporting-currency aggregate with USD market cap.
Fixed named economic reference groups are not index constituents or fully
comparable businesses; no selection by low multiples or user holdings.
"""
from __future__ import annotations
from datetime import datetime,timezone
from math import isfinite
from statistics import median
from src.path_statistics import robust_reference
from zoneinfo import ZoneInfo
from typing import Any
from collections.abc import Mapping
from src.business_model import EXTRA_GROUPS, peer_members, model_group, REFERENCE_VERSION

VERSION="moonlit-valuation-reference-v1"
LIVE_COMPARISON_VERSION="moonlit-valuation-live-reference-v2-inclusive-band"
# Numerical boundary correction only. The ±20% policy and frozen v1 stay fixed.
GAP_BOUNDARY_EPSILON=1e-12
MIN_PEERS=3
COVERAGE=.75
GAP_REFERENCE=.20
# Named, explicit economic contexts. Mixed models are disclosed rather than
# passed off as exact comparables. Target is always excluded.
GROUPS={
 "foundry":("Foundry operators",("TSM","UMC","GFS","TSEM"),"Manufacturing nodes, capacity, customer mix and margins differ."),
 "equipment":("Semiconductor process equipment",("ASML","AMAT","LRCX","KLAC","ONTO","ACLS"),"Lithography, deposition, etch and metrology differ; ASML has no exact EUV peer."),
 "packaging":("Packaging / test ecosystem",("AMKR","ASX","TER","FORM","COHU","KLIC"),"Mixed OSAT, test and packaging-equipment businesses; not direct OSAT peers."),
 "process":("Process components / materials",("MKSI","ENTG","COHR","ICHR","UCTT","AEIS"),"Process, materials and component businesses have different leverage and end markets."),
 "fabless":("Large semiconductor designers",("AMD","NVDA","AVGO","QCOM","MRVL","MPWR"),"Compute, connectivity and power have different growth and cyclicality."),
 "software":("Enterprise software / infrastructure",("ORCL","MSFT","IBM","SAP","NOW","CRM","ADBE"),"Cloud, databases, software and consulting have different growth and cash-flow mix."),
 "discount_retail":("Large discount retailers",("WMT","COST","TGT","BJ","DG","DLTR"),"Warehouse membership and mass/discount retail models differ."),
 "banks":("Large US commercial banks",("JPM","BAC","C","WFC","USB","PNC"),"Capital, credit and deposit mix differ; bank capital model is separate."),
 "pharma":("Large diversified pharmaceutical companies",("PFE","MRK","BMY","ABBV","JNJ","AMGN"),"Patent cliffs, therapeutic mix, R&D and product pipeline differ."),
 "utilities":("US electric utilities",("NEE","DUK","SO","AEP","D","EXC","SRE"),"Regulated and nonregulated operations, rate base and funding differ."),
}
FALLBACK={"semiconductor equipment & materials":"equipment","software - infrastructure":"software","discount stores":"discount_retail","banks - diversified":"banks","drug manufacturers - general":"pharma","utilities - regulated electric":"utilities"}

def _num(v:Any)->float|None:
    try:
        if isinstance(v,bool):return None
        x=float(v);return x if isfinite(x) else None
    except (TypeError,ValueError,OverflowError):return None

def _positive(v:Any)->float|None:
    n=_num(v);return n if n is not None and n>0 else None

def group_for(ticker:str,industry:str|None, *, business_aware:bool=False)->str|None:
    if business_aware:
        model=model_group(ticker,industry)
        if model:return model
    symbol=ticker.strip().upper()
    for k,(_,members,_) in GROUPS.items():
        if symbol in members:return k
    # For an unmapped company, the exact provider industry maps a broad
    # economic reference only, not an assertion of a direct comparable.
    return FALLBACK.get(str(industry or "").casefold())

def valuation_quote(info:dict[str,Any],ticker:str,expected_session:str|None,retrieved_at:str|None,completed_close:float|None=None)->dict[str,Any]:
    """Validate current matched quote date and arithmetic from one vendor.
    Per-share EPS listing unit/currency isn't independently audited.
    """
    symbol=str(info.get("symbol") or "").upper();price=_positive(info.get("regularMarketPrice"))
    currency=str(info.get("currency") or "").upper()
    ts=_num(info.get("regularMarketTime"));when=None
    try:
        if ts is not None:when=datetime.fromtimestamp(ts,timezone.utc)
    except (ValueError,OverflowError,OSError):pass
    session=when.astimezone(ZoneInfo("America/New_York")).date().isoformat() if when else None
    base={"ticker":ticker,"name":info.get("shortName") or ticker,"quote_currency":currency or None,"financial_currency":info.get("financialCurrency"),
          "industry":info.get("industry"),"price":price,"quote_session":session,"quote_time":when.isoformat() if when else None,"retrieved_at":retrieved_at,
          "trailing":None,"forward":None,"trailing_eps":None,"forward_eps":None,"eps_assumption_shift":None,"status":"unavailable","reason":""}
    if symbol!=ticker.upper() or str(info.get("quoteType") or "").upper()!="EQUITY" or currency!="USD" or not price or not when:
        return {**base,"reason":"Verified USD equity, symbol, price or timestamp missing."}
    if not expected_session or session!=expected_session:
        return {**base,"reason":"Provider quote date is not the matched completed market session."}
    # Verify the same session's closing time. Some feeds stamp the final
    # regular quote a few minutes after the scheduled close.
    try:
        from src.market_hours import _calendar
        close=_calendar("XNYS").session_close(session).to_pydatetime()
        if abs((when-close).total_seconds())>600:return {**base,"reason":"Regular quote timestamp not within ten minutes of scheduled close."}
    except Exception:
        return {**base,"reason":"Completed NYSE/Nasdaq close schedule could not be verified."}
    if completed_close is not None:
        c=_positive(completed_close)
        if c is None or abs(price/c-1)>.005:
            return {**base,"reason":"Profile price does not reconcile with target completed native close."}
    # A stated P/E must reconcile with the provider's same-snapshot EPS.
    # No synthesis when EPS <=0; no division by local-currency annual profit.
    for name,pekey,epskeys in (("trailing","trailingPE",("trailingEps","epsTrailingTwelveMonths")),
                              ("forward","forwardPE",("forwardEps","epsForward"))):
        vals=[x for key in epskeys if (x:=_num(info.get(key))) is not None]
        eps=vals[0] if vals else None
        if len(vals)>1 and abs(vals[0]-vals[1])>.02*max(abs(vals[0]),abs(vals[1]),1e-6):eps=None
        pe=_positive(info.get(pekey))
        base[name+"_eps"]=eps
        if eps is not None and eps>0 and pe is not None:
            derived=price/eps
            if abs(derived/pe-1)<=.02:base[name]=derived
    a,b=base["trailing_eps"],base["forward_eps"]
    if _positive(a) and _positive(b):base["eps_assumption_shift"]=b/a-1
    base["status"]="available" if base["forward"] is not None and base["trailing"] is not None else "partial" if base["forward"] is not None or base["trailing"] is not None else "unavailable"
    base["reason"]="" if base["status"]=="available" else "Positive same-snapshot EPS and arithmetically consistent P/E not available for every horizon."
    return base

def compare_valuation(target:dict[str,Any],peers:dict[str,dict[str,Any]],group:str|None, *, business_aware:bool=False)->dict[str,Any]:
    if business_aware:
        target=target if isinstance(target,Mapping) else {}
        peers=peers if isinstance(peers,Mapping) else {}
    base={"version":LIVE_COMPARISON_VERSION if business_aware else VERSION,"status":"unavailable","label":"Valuation unassessed","target":target,"group":None,"peers":[],"comparisons":{},
          "note":"Relative per-share P/E against an explicit named reference group; not intrinsic value, fair price, expected return, or an independently verified ADR conversion.",
          "reason":"","threshold":GAP_REFERENCE,"large_eps_assumption":False}
    shift=target.get("eps_assumption_shift")
    if business_aware:
        shift=_num(shift) if isinstance(shift,(int,float)) and not isinstance(shift,bool) else None
    base["large_eps_assumption"]=bool(shift is not None and isfinite(shift) and shift>=.5)
    groups={**GROUPS,**EXTRA_GROUPS} if business_aware else GROUPS
    if business_aware:
        base.update(reference_version=REFERENCE_VERSION,
                    comparison_policy={"threshold":GAP_REFERENCE,"inclusive_boundary_epsilon":GAP_BOUNDARY_EPSILON,
                                       "note":"Numerical boundary correction only; raw gap is not rounded and the reference band is not an intrinsic-value or predictive threshold."},
                    note=base["note"]+" Provider EPS statutory/adjusted basis and fiscal period are not standardized across issuers.")
        if target.get("status")=="not_applicable":
            return {**base,"status":"not_applicable","label":"Not applicable","reason":target.get("reason")}
        day=target.get("quote_session")
        try:
            verified_day=isinstance(day,str) and datetime.strptime(day,"%Y-%m-%d").date().isoformat()==day
        except ValueError:
            verified_day=False
        if target.get("status") not in ("available","partial") or target.get("quote_currency")!="USD" or not verified_day or not isinstance(target.get("ticker"),str) or not target["ticker"]:
            return {**base,"reason":"Matched USD target equity multiple and exact completed-session date required for live peer comparison."}
    if target.get("status")=="not_applicable":
        return {**base,"status":"not_applicable","label":"Not applicable","reason":target.get("reason")}
    if not group or group not in groups:
        return {**base,"status":"partial" if target.get("status") in {"available","partial"} else "unavailable","reason":"No designated economic reference group. Verified provider multiples, if any, remain unclassified."}
    name,members,caveat=groups[group];requested=peer_members(members,target["ticker"]) if business_aware else tuple(x for x in members if x!=target["ticker"])
    base["group"]={"id":group,"name":name,"expected":len(requested),"members":list(requested),"caveat":caveat}
    rows=[]
    for s in requested:
        r=peers.get(s)
        if not r or (business_aware and not isinstance(r,Mapping)) or r.get("ticker")!=s:
            rows.append({"ticker":s,"status":"unavailable","reason":"Provider profile missing or symbol mismatched."})
        else:rows.append(r)
    base["peers"]=rows
    for horizon in ("trailing","forward"):
        if business_aware:
            # The live path consumes already validated numeric quote outputs;
            # an external string/boolean or wrong-session peer is not evidence.
            def observed_multiple(v):
                return _positive(v) if isinstance(v,(int,float)) and not isinstance(v,bool) else None
            values=[v for r in rows if r.get("status") in ("available","partial") and r.get("quote_currency")=="USD" and r.get("quote_session")==target.get("quote_session")
                    and (v:=observed_multiple(r.get(horizon))) is not None]
            ratio=observed_multiple(target.get(horizon))
        else:
            values=[r[horizon] for r in rows if r.get("status") in {"available","partial"} and r.get("quote_currency")=="USD" and _positive(r.get(horizon)) and r.get("quote_session")==target.get("quote_session")]
            ratio=_positive(target.get(horizon))
        count=len(values)
        mid=None
        if count>=MIN_PEERS and count>=len(requested)*COVERAGE and ratio is not None:
            if business_aware:
                # A safe midpoint for two positive central values avoids
                # overflow from adding two extreme finite peer multiples.
                ordered=sorted(values)
                mid=ordered[count//2] if count%2 else ordered[count//2-1]+(ordered[count//2]-ordered[count//2-1])/2
                mid=_positive(mid)
            else:
                mid=median(values)
        gap=ratio/mid-1 if ratio is not None and mid is not None else None
        if business_aware:
            gap=_num(gap)
        eps=GAP_BOUNDARY_EPSILON if business_aware else 0.
        classification="below" if gap is not None and gap<=-GAP_REFERENCE+eps else "above" if gap is not None and gap>=GAP_REFERENCE-eps else "near" if gap is not None else "unknown"
        base["comparisons"][horizon]={**(robust_reference(values,ratio) if mid is not None else {}),"value":ratio,"peer_median":mid,"gap":gap,"available":count,"expected":len(requested),"class":classification}
    a=base["comparisons"]["trailing"]["class"];b=base["comparisons"]["forward"]["class"]
    if a=="unknown" and b=="unknown":return {**base,"reason":"Target or same-date peer coverage insufficient (minimum 3 and 75%)."}
    words={"below":"Below peers","near":"Near peers","above":"Above peers"}
    if a==b:label=words[a]
    elif "unknown" in (a,b):label=words[b if a=="unknown" else a]+(" · forward only" if a=="unknown" else " · trailing only")
    else:label="Mixed peer valuation"
    return {**base,"status":"complete" if "unknown" not in (a,b) else "partial","label":label,"reason":"Relative multiple gaps use a ±20% reference band, not a calibrated fair-value threshold."}
