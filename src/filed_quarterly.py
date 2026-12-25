"""Dated SEC US-GAAP USD facts; separate from annual financial health and relative valuation.

Adapted from Moonlit Phase II's frozen quarterly bridge as a deliberately
conservative, experimental observation. No substitute for missing or
ambiguous inputs. Facts are eligible only if filed before the market-date
cutoff; no current forecast or new quality score.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import date
import math,re
from typing import Any

VERSION="second-gate-filed-period-v1"
FLOWS={"revenue":("RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet"),
       "operating_income":("OperatingIncomeLoss",),"net_income":("ProfitLoss","NetIncomeLoss"),
       "cfo":("NetCashProvidedByUsedInOperatingActivities",),"capex":("PaymentsToAcquirePropertyPlantAndEquipment","PaymentsToAcquireProductiveAssets")}
BALS={"assets":("Assets",),"liability":("Liabilities",),"equity_including_minority":("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",)}
ANNUAL={"10-K","10-K/A","20-F","20-F/A","40-F","40-F/A"}
QUARTER={"10-Q","10-Q/A"}

def _days(a,b):return (a-b).days
def _parse(payload,cutoff):
    data=defaultdict(list)
    for key,tags in {**FLOWS,**BALS}.items():
        for tag in tags:
            by=defaultdict(set)
            for v in payload.get("facts",{}).get("us-gaap",{}).get(tag,{}).get("units",{}).get("USD",[]):
                try:
                    e=date.fromisoformat(v["end"]);f=date.fromisoformat(v["filed"])
                    s=date.fromisoformat(v["start"]) if "start" in v else None
                    value=float(v["val"]);acc=v["accn"];form=v["form"]
                    if isinstance(v["val"],bool) or not math.isfinite(value) or not e<=f<cutoff or not re.fullmatch(r"\d{10}-\d{2}-\d{6}",acc) or form not in ANNUAL|QUARTER:continue
                    if (key in FLOWS)!=(s is not None) or (s is not None and not 60<=_days(e,s)<=400):continue
                    by[(e,f,s,acc,form)].add(value)
                except (ValueError,TypeError,KeyError,OverflowError):continue
            for (e,f,s,acc,form),vals in by.items():
                if len(vals)==1:data[key].append((tag,e,f,s,acc,form,next(iter(vals))))
    return data
def _receipt(x,role):
    if not x:return None
    tag,e,f,s,acc,form,val=x
    return {"role":role,"tag":tag,"period_end":e.isoformat(),"period_start":s.isoformat() if s else None,
            "filed":f.isoformat(),"accession":acc,"form":form,"value":val,"unit":"USD"}
def filed_period(payload:dict|None, *, currency:str|None, scope:str|None, cutoff:str|None)->dict[str,Any]:
    base={"version":VERSION,"status":"unavailable","as_of":cutoff,"currency":currency,"period_end":None,"max_filed":None,
          "basis":None,"metrics":{},"receipts":{},"reason":"","note":"Experimental filed facts only. Strictly before completed session; no estimated forecast, no weighted investment score."}
    if scope!="operating_company" or currency!="USD":
        return {**base,"status":"not_applicable","reason":"The experimental bridge requires an applicable operating company with verified USD reporting."}
    try:day=date.fromisoformat(cutoff)
    except (ValueError,TypeError):return {**base,"reason":"Cutoff unverified."}
    if not isinstance(payload,dict):return {**base,"reason":"SEC Company Facts unavailable."}
    d=_parse(payload,day);rev=[r for r in d["revenue"] if (r[5] in ANNUAL and _days(r[1],r[3])>=330) or (r[5] in QUARTER and _days(r[1],r[3])<=310)]
    if not rev:return {**base,"reason":"No eligible matching annual or interim revenue filing."}
    rev.sort(key=lambda r:(r[1],r[2],_days(r[1],r[3]),-FLOWS["revenue"].index(r[0])),reverse=True)
    cur=rev[0];tag,end,file,start,acc,form,_=cur;annual=form in ANNUAL
    # If latest matching tag/period is ambiguous across equally dated accessions,
    # do not select one depending on provider order.
    same=[x for x in rev if (x[0],x[1],x[2],x[3])==(tag,end,file,start)]
    if len({x[6] for x in same})>1:return {**base,"reason":"Latest equivalent revenue anchors disagree."}
    age=_days(day,end);base.update(period_end=end.isoformat(),max_filed=file.isoformat(),age_days=age,anchor_accession=acc,
                                  basis="filed_annual" if annual else "annual_plus_current_ytd_minus_prior_ytd")
    if age>(550 if annual else 180):return {**base,"status":"stale","reason":"Latest eligible fiscal period exceeds its age limit."}
    pa=[r for r in rev if r[0]==tag and r[5] in ANNUAL and _days(r[1],r[3])>=330 and 0<_days(start,r[1])<=7]
    a=pa[0] if pa else None
    prev=[r for r in rev if r[0]==tag and r[4]==acc and 330<=_days(end,r[1])<=400 and abs(_days(end,start)-_days(r[1],r[3]))<=7 and (annual or (a is not None and r[3]==a[3]))]
    pr=prev[0] if prev else None
    if not annual and (a is None or pr is None):
        return {**base,"status":"unbridged_quarter","reason":"Latest interim revenue filing cannot be bridged to exact prior annual and matching prior YTD. Older annual facts are not passed off as current TTM."}
    vals={};period={};prior={};receipts={};used=[file]
    for key,tags in FLOWS.items():
        def exact(anchor,t):
            if not anchor:return None
            candidates=[r for r in d[key] if r[0]==t and r[4]==anchor[4] and r[1]==anchor[1] and r[3]==anchor[3]]
            return candidates[0] if len(candidates)==1 else None
        for t in tags:
            x,z,y=exact(cur,t),exact(pr,t),exact(a,t)
            if x is None:continue
            if not annual and (z is None or y is None):continue
            if key=="capex" and any(r[6]<0 for r in (x,z,y) if r):continue
            val=x[6] if annual else y[6]+x[6]-z[6]
            if not math.isfinite(val) or (key in ("revenue","capex") and val<0):continue
            vals[key]=val;period[key]=x[6];prior[key]=z[6] if z else None
            receipt_pairs=[(x,"current"),(z,"prior_ytd"),(y,"annual_bridge")] if not annual else [(x,"current_annual"),(z,"prior_annual")]
            receipts[key]=[_receipt(r,role) for r,role in receipt_pairs if r]
            used.extend(r[2] for r,role in receipt_pairs if r);break
    for key in BALS:
        x=[r for r in d[key] if r[4]==acc and r[1]==end]
        if len(x)==1:
            vals[key]=x[0][6];receipts[key]=[_receipt(x[0],"current_balance")];used.append(x[0][2])
    g=lambda k:vals.get(k)
    def divide(x,y):
        if x is None or y is None or y<=0:return None
        z=x/y
        return z if math.isfinite(z) else None
    def minus(x,y):
        if x is None or y is None:return None
        z=x-y
        return z if math.isfinite(z) else None
    liab=g("liability");derived=False
    if liab is None and g("assets") is not None and g("equity_including_minority") is not None and g("assets")>=g("equity_including_minority"):
        liab=g("assets")-g("equity_including_minority");derived=True
    if liab is not None and liab<0:liab=None
    growth=divide(period.get("revenue"),prior.get("revenue"))
    metrics={"operating_margin":divide(g("operating_income"),g("revenue")),
             "fcf_margin":divide(minus(g("cfo"),g("capex")),g("revenue")),
             "cash_earnings_assets":divide(minus(g("cfo"),g("net_income")),g("assets")),
             "liabilities_assets":divide(liab,g("assets")),
             "revenue_change":None if growth is None else growth-1,
             "operating_margin_change":minus(divide(period.get("operating_income"),period.get("revenue")),divide(prior.get("operating_income"),prior.get("revenue")))}
    available=sum(v is not None for v in metrics.values())
    assert all(t<day for t in used)
    return {**base,"status":"observed" if available==len(metrics) else "partial","max_filed":max(used).isoformat(),
            "metrics":metrics,"receipts":receipts,"coverage":available,"required":len(metrics),"liability_derived":derived,
            "reason":"" if available==len(metrics) else "One or more exact-period filing facts are missing; no proxy or assumed score."}
