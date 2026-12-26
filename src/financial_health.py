"""Moonlit annual financial health: an independent, auditable accounting rubric.

Not a price factor, prediction, peer percentile, credit rating or Piotroski/
Altman implementation. All eight checks have identical fixed budgets. Unknown
checks contribute an explicit possible range, never a fabricated midpoint.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from math import isfinite
from typing import Any

import pandas as pd

VERSION = "moonlit-financial-health-v1"
WEIGHT = 12.5
MAX_AGE_DAYS = 550
PILLARS = {
    "profitability": "Earning power",
    "cash": "Cash generation",
    "balance": "Financial capacity",
    "resilience": "Business direction",
}

# Engineering reference anchors, not fitted coefficients or industry percentiles.
# Scores interpolate between anchors and saturate at the ends.
METRICS = (
    ("operating_margin", "profitability", "Operating margin", "percent", "Operating income / revenue",
     ((-.10,0),(0,35),(.05,55),(.15,80),(.25,100))),
    ("operating_roa", "profitability", "Operating return on assets", "percent", "Operating income / average beginning and ending assets",
     ((-.05,0),(0,35),(.04,55),(.08,75),(.15,100))),
    ("fcf_margin", "cash", "Free cash flow margin", "percent", "(Operating cash flow − absolute capital expenditure) / revenue",
     ((-.10,0),(0,40),(.05,65),(.12,85),(.20,100))),
    ("cash_earnings", "cash", "(Operating cash flow − net income) / average assets", "percent", "(Operating cash flow − net income) / average assets",
     ((-.10,0),(-.03,30),(0,70),(.05,100))),
    ("debt_service", "balance", "Gross debt / annual operating cash flow", "multiple", "Gross debt / annual operating cash flow; debt with nonpositive cash flow fails this check",
     ((0,100),(1,90),(3,60),(5,30),(8,0))),
    ("current_ratio", "balance", "Current ratio", "multiple", "Current assets / current liabilities",
     ((.5,0),(1,50),(1.5,80),(2,100))),
    ("revenue_change", "resilience", "Revenue change", "percent", "Latest annual revenue / adjacent prior annual revenue − 1",
     ((-.20,0),(-.05,30),(0,55),(.05,75),(.15,100))),
    ("margin_change", "resilience", "Operating margin change", "pp", "Current minus adjacent prior annual operating margin",
     ((-.10,0),(-.03,30),(0,60),(.03,85),(.08,100))),
)
FIELDS = {
    "revenue": ("income", ("Total Revenue", "Operating Revenue")),
    "operating_income": ("income", ("Operating Income",)),
    "net_income": ("income", ("Net Income Including Noncontrolling Interests", "Net Income")),
    "assets": ("balance", ("Total Assets",)),
    "debt": ("balance", ("Total Debt",)),
    "current_assets": ("balance", ("Current Assets",)),
    "current_liabilities": ("balance", ("Current Liabilities",)),
    "equity": ("balance", ("Total Equity Gross Minority Interest", "Stockholders Equity")),
    "cashflow": ("cashflow", ("Operating Cash Flow", "Total Cash From Operating Activities")),
    "capex": ("cashflow", ("Capital Expenditure", "Capital Expenditures")),
}


def _number(v:Any)->float|None:
    try:
        if isinstance(v,bool):return None
        n=float(v)
        return n if isfinite(n) else None
    except (TypeError,ValueError,OverflowError):
        return None


def _annual_columns(frame:pd.DataFrame)->dict[date,Any]:
    """Only unique date-labelled columns with at least one finite observation."""
    if frame is None or frame.empty:return {}
    cols:dict[date,Any]={};ambiguous=set()
    for i,label in enumerate(frame.columns):
        # Prevent integer labels from being interpreted as Unix ns.
        if isinstance(label,(int,float)):continue
        try:
            dt=pd.Timestamp(label)
            if pd.isna(dt):continue
            d=dt.date()
        except (TypeError,ValueError,OverflowError):
            continue
        if not any(_number(v) is not None for v in frame.iloc[:,i]):
            continue
        if d in cols:
            ambiguous.add(d)
        cols[d]=label
    return {d:label for d,label in cols.items() if d not in ambiguous}


def _read(frame:pd.DataFrame, cols:dict[date,Any], period:date|None, labels:tuple[str,...])->tuple[float|None,str|None]:
    if period is None or period not in cols:return None,None
    for name in labels:
        if name not in frame.index:continue
        val=frame.loc[name,cols[period]]
        # Ambiguous duplicated rows are not silently selected.
        if isinstance(val,(pd.Series,pd.DataFrame)):continue
        n=_number(val)
        if n is not None:return n,name
    return None,None


def _score(v:float,anchors:tuple)->float:
    if v<=anchors[0][0]:return float(anchors[0][1])
    if v>=anchors[-1][0]:return float(anchors[-1][1])
    for (x0,y0),(x1,y1) in zip(anchors,anchors[1:]):
        if x0<=v<=x1:return y0+(v-x0)/(x1-x0)*(y1-y0)
    raise ValueError("Unscorable metric")


def _grade(score:float)->str:
    return "Strong" if score>=80 else "Sound" if score>=65 else "Mixed" if score>=45 else "Strained"


def _scope(info:dict, instrument_scope:str)->tuple[str,str]:
    if instrument_scope!="full_equity":
        return "not_applicable","This rubric measures an operating company, not an ETF or an unverified security type."
    sector=str(info.get("sector") or "").casefold()
    industry=str(info.get("industry") or "").casefold()
    if not sector or not industry or sector=="unavailable" or industry=="unavailable":
        return "limited","Business classification is unverified; applicability cannot be established."
    if sector in {"financial services","financials","real estate","utilities"} or any(x in industry for x in ("reit","banks","insurance","mortgage finance","asset management","regulated electric","regulated gas","regulated water","diversified utilities")):
        return "not_applicable","Financial institutions, real estate and utilities require sector-specific definitions of capital, liquidity or cash flow."
    return "operating_company","General nonfinancial operating-company rubric; not sector-normalized."


def analyze_financial_health(info:dict[str,Any], financials:pd.DataFrame, balance_sheet:pd.DataFrame,
                             cashflow:pd.DataFrame, *, instrument_scope:str, as_of:date|None=None)->dict[str,Any]:
    """Read exact, matched provider annual periods, using no quote/valuation inputs."""
    today=as_of or datetime.now(timezone.utc).date()
    scope,reason=_scope(info,instrument_scope)
    ccy=str(info.get("financialCurrency") or "").strip().upper() or None
    base={"version":VERSION,"status":"unavailable","scope":scope,"reason":reason,"score":None,
          "label":"Not scored","lower":None,"upper":None,"coverage":0.0,"checks_available":0,"checks_total":8,
          "period":None,"prior_period":None,"age_days":None,"financial_currency":ccy,
          "pillars":[],"checks":[],"flags":[],"source_dates":{},"facts":{},
          "method":"Eight checks × 12.5 fixed points. Linear reference anchors, not fitted forecasts; no market price or valuation. Missing checks widen the possible score range.",
          "limitations":"Annual reported-period provider data; not a credit rating or a prediction. No quarterly, peer, industry-normalized, filing-date or forward-looking claim."}
    if scope!="operating_company":
        return {**base,"status":scope}
    if not ccy or len(ccy)!=3 or not ccy.isalpha():
        return {**base,"status":"limited","reason":"Financial statement currency is unverified."}
    tables={"income":financials,"balance":balance_sheet,"cashflow":cashflow}
    columns={k:_annual_columns(v) for k,v in tables.items()}
    all_dates=sorted({d for col in columns.values() for d in col if d<=today},reverse=True)
    source_dates={k:max((d for d in col if d<=today),default=None) for k,col in columns.items()}
    base["source_dates"]={k:d.isoformat() if d else None for k,d in source_dates.items()}
    if not all_dates:return {**base,"status":"limited","reason":"No date-labelled annual statement data."}
    current=all_dates[0]
    # Use the next dated row only within an actual adjacent annual interval;
    # don't jump across a missing year or a stub.
    prior=all_dates[1] if len(all_dates)>1 and 330<=(current-all_dates[1]).days<=400 else None
    age=(today-current).days
    base.update(period=current.isoformat(),prior_period=prior.isoformat() if prior else None,age_days=age)
    vals={};facts={};flags=[]
    def field(key,period):
        table,labels=FIELDS[key]
        n,field_name=_read(tables[table],columns[table],period,labels)
        if key=="assets":
            # Exact-date accounting identity when Yahoo omits the Total
            # Assets row. If both independent identities exist, check them
            # against each other before using either. Never infer from price.
            a,_=_read(tables[table],columns[table],period,("Current Assets",))
            b,_=_read(tables[table],columns[table],period,("Total Non Current Assets",))
            l,_=_read(tables[table],columns[table],period,("Total Liabilities Net Minority Interest",))
            e,_=_read(tables[table],columns[table],period,("Total Equity Gross Minority Interest",))
            totals=[(n,field_name)] if n is not None and n>0 else []
            if a is not None and b is not None and a>=0 and b>=0 and a+b>0:totals.append((a+b,"Current Assets + Total Non Current Assets"))
            if l is not None and e is not None and l>=0 and l+e>0:totals.append((l+e,"Total Liabilities Net Minority Interest + Total Equity Gross Minority Interest"))
            if totals:
                if max(t[0] for t in totals)-min(t[0] for t in totals) > .01*max(t[0] for t in totals):
                    return None,"Conflicting same-period accounting identities"
                n,field_name=totals[0]
        if key=="cashflow" and n is None:
            # A provider sometimes exposes only continuing operating cash
            # flow. Never silently omit an identified nonzero discontinued flow.
            discontinued,_=_read(tables[table],columns[table],period,("Cash From Discontinued Operating Activities",))
            if discontinued is None or discontinued==0:
                n,field_name=_read(tables[table],columns[table],period,("Cash Flow From Continuing Operating Activities",))
        return n, field_name
    for key in FIELDS:
        for tag,period in (("current",current),("prior",prior)):
            v,field_name=field(key,period)
            vals[key,tag]=v
            facts[key+("_prior" if tag=="prior" else "")]={"value":v,"field":field_name,"table":FIELDS[key][0],"period":period.isoformat() if period else None,"currency":ccy}
    def cv(k):return vals[k,"current"]
    def pv(k):return vals[k,"prior"]
    def positive(v):return v is not None and v>0
    def nonnegative(v):return v is not None and v>=0
    def divide(a,b):return a/b if a is not None and positive(b) else None
    rev,op,net,assets,old_assets,debt,ca,cl,equity,cfo,capex=(cv(k) if k!="old_assets" else pv("assets") for k in ("revenue","operating_income","net_income","assets","old_assets","debt","current_assets","current_liabilities","equity","cashflow","capex"))
    avg_assets=(assets+old_assets)/2 if positive(assets) and positive(old_assets) else None
    fcf=cfo-abs(capex) if cfo is not None and capex is not None else None
    om=divide(op,rev)
    old_om=divide(pv("operating_income"),pv("revenue"))
    raw={
        "operating_margin":om,
        "operating_roa":divide(op,avg_assets),
        "fcf_margin":divide(fcf,rev),
        "cash_earnings":divide(cfo-net,avg_assets) if cfo is not None and net is not None else None,
        "debt_service":divide(debt,cfo) if nonnegative(debt) else None,
        "current_ratio":divide(ca,cl) if nonnegative(ca) and nonnegative(cl) else None,
        "revenue_change":divide(rev,pv("revenue"))-1 if nonnegative(rev) and positive(pv("revenue")) else None,
        "margin_change":om-old_om if om is not None and old_om is not None else None,
    }
    exceptional={}
    if debt==0 and cfo is not None:
        raw["debt_service"]=0.0
        exceptional["debt_service"]="Reported debt is zero."
    elif positive(debt) and cfo is not None and cfo<=0:
        raw["debt_service"]=None
        exceptional["debt_service"]="Debt exists and annual operating cash flow is nonpositive."
    if cl==0 and positive(ca):
        raw["current_ratio"]=None
        exceptional["current_ratio"]="Reported current liabilities are zero and current assets are positive."
    if net is not None and net<=0:flags.append({"id":"book_loss","title":"Nonpositive annual net income","severity":"review"})
    if fcf is not None and fcf<0:flags.append({"id":"negative_fcf","title":"Negative cash flow after capital expenditure; assess investment intensity and funding","severity":"review"})
    if raw["debt_service"] is not None and raw["debt_service"]>=5:flags.append({"id":"high_debt","title":"Gross debt exceeds five years of annual operating cash flow","severity":"review"})
    if cfo is not None and cfo<=0:flags.append({"id":"nonpositive_cfo","title":"Nonpositive operating cash flow","severity":"review"})
    if positive(debt) and cfo is not None and cfo<=0:flags.append({"id":"debt_without_cash","title":"Reported debt with no positive annual operating cash flow","severity":"critical"})
    if equity is not None and equity<=0:flags.append({"id":"nonpositive_equity","title":"Nonpositive reported equity; investigate buybacks, losses and capital structure","severity":"review"})
    if raw["debt_service"] is not None and raw["debt_service"]>=5 and raw["current_ratio"] is not None and raw["current_ratio"]<1:
        flags.append({"id":"debt_liquidity","title":"High debt / cash flow with current liabilities above current assets","severity":"critical"})
    if rev is not None and rev<=0:flags.append({"id":"nonpositive_revenue","title":"Nonpositive revenue; ratio interpretation limited","severity":"review"})
    if age>MAX_AGE_DAYS:flags.append({"id":"stale","title":"Latest annual period older than 550 days","severity":"review"})
    checks=[]
    for key,pillar,label,unit,formula,anchors in METRICS:
        v=_number(raw[key]);s=_score(v,anchors) if v is not None else None
        if key=="debt_service" and key in exceptional and positive(debt):s=0.0
        if key=="cash_earnings" and s is not None and cfo is not None and cfo<=0:
            s=0.0
            exceptional[key]="Nonpositive CFO cannot support positive cash-backing points."
        elif key=="cash_earnings" and s is not None and net is not None and net<=0:
            s=min(s,60)
            exceptional[key]="Positive CFO offsets a book loss but does not verify positive earnings; check capped at 60/100."
        if key=="current_ratio" and key in exceptional:s=100.0
        checks.append({"id":key,"pillar":pillar,"label":label,"unit":unit,"formula":formula,
                       "value":v,"score":round(s,4) if s is not None else None,
                       "points":round(s*WEIGHT/100,4) if s is not None else None,"weight":WEIGHT,
                       "status":"available" if s is not None else "unknown",
                       "note":exceptional.get(key) or ("Missing or incompatible exact-period inputs; no assumed score." if s is None else None),
                       "anchors":[{"value":x,"score":y} for x,y in anchors]})
    n=sum(c["points"] is not None for c in checks)
    lower=sum(c["points"] for c in checks if c["points"] is not None)
    upper=lower+(8-n)*WEIGHT
    pillars=[]
    for key,title in PILLARS.items():
        items=[c for c in checks if c["pillar"]==key]
        points=sum(c["points"] for c in items if c["points"] is not None)
        count=sum(c["points"] is not None for c in items)
        pillars.append({"id":key,"label":title,"score":round(points/25*100) if count==2 else None,
                        "lower":round(points/25*100,1),"upper":round((points+(2-count)*WEIGHT)/25*100,1),
                        "points":round(points,2),"coverage":count/2,"checks_available":count})
    score=round(lower) if n==8 and age<=MAX_AGE_DAYS else None
    if score is not None:
        for check in checks:
            check["score_without_check"] = round((lower-check["points"])*8/7, 2)
    # The composite cannot hide a weak pillar. Classification is separate from
    # arithmetic: the user's visible score is not invisibly capped or reweighted.
    weakest=min((x for x in pillars if x["score"] is not None),key=lambda x:x["score"],default=None)
    if score is None:
        label="Stale annual evidence" if age>MAX_AGE_DAYS else "Incomplete evidence"
    elif any(f["severity"]=="critical" for f in flags):
        label="Review required"
    elif weakest and weakest["score"]<40:
        label="Uneven · weak "+weakest["label"].lower()
    elif min((c["score"] for c in checks if c["score"] is not None),default=100)<20:
        weakest_check=min((c for c in checks if c["score"] is not None),key=lambda c:c["score"])
        label="Uneven · "+PILLARS[weakest_check["pillar"]].lower()+" watch"
    else:
        label=_grade(score)+(" · review flags" if flags else "")
    sensitivity=None
    if score is not None:
        # Extremal convex mixtures under all four pillar weights in [15%,35%]
        # and sum 100%. This is policy sensitivity, not a confidence interval.
        ps=sorted(sum(c["points"] for c in checks if c["pillar"]==key)*4 for key in PILLARS)
        sensitivity={"lower":round(.35*(ps[0]+ps[1])+.15*(ps[2]+ps[3]),1),"upper":round(.15*(ps[0]+ps[1])+.35*(ps[2]+ps[3]),1),"weight_min":.15,"weight_max":.35,"note":"Sensitivity to alternative pillar weights only; no statistical or future-outcome interval."}
    return {**base,"status":"complete" if score is not None else "stale" if age>MAX_AGE_DAYS else "limited",
            "reason":"Latest matching annual fiscal period; no market data enters the score." if score is not None else "A single health score is withheld until all eight exact-period checks are available and the annual date is within the freshness limit.",
            "score":score,"label":label,"lower":round(lower,4),"upper":round(upper,4),"coverage":n/8,
            "checks_available":n,"checks":checks,"pillars":pillars,"flags":flags,"facts":facts,
            "weakest_pillar":weakest["id"] if weakest else None,"weight_sensitivity":sensitivity}
