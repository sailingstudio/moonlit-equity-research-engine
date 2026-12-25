"""Small, issuer-specific SEC furnished earnings-release evidence adapters.

Only selected Form 8-K Item 2.02 covers and their linked earnings exhibits are
accepted. Exact issuer/period/table/unit schema guards fail closed if an issuer
changes presentation. These are not audited financial statements or forecasts.
"""
from __future__ import annotations
from datetime import date
from typing import Mapping
import calendar, math, re
from lxml import html

VERSION="issuer-release-evidence-v1"
LEN=920760
BLK=2012383
ACC=re.compile(r"\d{10}-\d{2}-\d{6}")

def _day(x):
    try:return date.fromisoformat(x) if isinstance(x,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",x) else None
    except ValueError:return None

def _map(x):return x if isinstance(x,Mapping) else {}

def latest_results_release(submission:Mapping,*,cik:int,cutoff:str)->dict|None:
    day=_day(cutoff)
    if cik not in (LEN,BLK) or day is None or str(submission.get("cik","")).lstrip("0")!=str(cik):return None
    r=_map(_map(submission.get("filings")).get("recent"))
    cols=[r.get(k) for k in ("form","reportDate","filingDate","accessionNumber","primaryDocument","items")]
    if not all(isinstance(x,list) for x in cols) or len({len(x) for x in cols})!=1:return None
    candidates=[]
    for form,report,filed,accn,doc,items in zip(*cols):
        e,f=_day(report),_day(filed)
        if form not in ("8-K","8-K/A") or e is None or f is None or not e<=f<day:continue
        if not isinstance(items,str) or "2.02" not in [x.strip() for x in items.split(",")]:continue
        if not isinstance(accn,str) or not ACC.fullmatch(accn):continue
        candidates.append((e,f,form,accn,doc))
    if not candidates:return None
    last=max((x[0],x[1]) for x in candidates);same=[x for x in candidates if x[:2]==last]
    if len(same)!=1:return None
    e,f,form,accn,doc=same[0]
    if form!="8-K" or (day-e).days>180 or not isinstance(doc,str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*\.html?",doc):return None
    base=f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-','')}/"
    return {"version":VERSION,"cik":cik,"report_date":e.isoformat(),"filing_date":f.isoformat(),"form":form,"accession":accn,
            "source":base+doc,"basis":"SEC Form 8-K Item 2.02 furnished earnings release"}

def _read(b):
    if not isinstance(b,bytes) or len(b)>20_000_000:return None
    try:return html.fromstring(b,parser=html.HTMLParser(no_network=True))
    except (ValueError,TypeError,html.etree.ParserError):return None

def _text(x):return " ".join(x.text_content().split())
def _long_date(d):return f"{calendar.month_name[d.month]} {d.day}, {d.year}"

def _base(f):
    cik=f.get("cik");accn=f.get("accession");src=f.get("source");e,fd=_day(f.get("report_date")),_day(f.get("filing_date"))
    if cik not in (LEN,BLK) or f.get("form")!="8-K" or e is None or fd is None or not e<=fd or not isinstance(accn,str) or not ACC.fullmatch(accn):return None
    b=f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-','')}/"
    return b if isinstance(src,str) and re.fullmatch(re.escape(b)+r"[A-Za-z0-9][A-Za-z0-9_.-]*\.html?",src) else None

def release_exhibit_url(primary:bytes,filing:Mapping)->str|None:
    base=_base(filing);r=_read(primary)
    if base is None or r is None:return None
    def one(name):
        vals={_text(x) for x in r.xpath("//*[@name=$n]",n=name)}
        return next(iter(vals)) if len(vals)==1 else None
    e=_day(filing["report_date"]);cik=filing["cik"]
    if one("dei:EntityCentralIndexKey")!=f"{cik:010d}" or one("dei:DocumentType")!="8-K" or one("dei:DocumentPeriodEndDate")!=_long_date(e):
        return None
    matches=set()
    for a in r.xpath("//a[@href]"):
        h=a.get("href");t=_text(a)
        if cik==LEN and re.fullmatch(r"ex991-\d{8}x8kq[1-4]\.html?",h) and t.startswith("Press Release issued by Lennar Corporation"):
            matches.add(h)
        if cik==BLK and re.fullmatch(r"blk-ex99_1\.html?",h) and t.startswith("Earnings release dated ") and _long_date(e) in t:
            matches.add(h)
    return base+next(iter(matches)) if len(matches)==1 else None

def _table_rows(root):
    for t in root.xpath("//table"):
        r=[[_text(c) for c in row.xpath("./td|./th") if _text(c)] for row in t.xpath("./tr|./tbody/tr")]
        caption={_text(x) for x in list(t.getparent().itersiblings(preceding=True))[:3]}
        yield [a for a in r if a],caption

def _nums(cells,percent=False):
    """No labels or missing/dash imputation; exact integer/decimal rows only."""
    a=[];pending=None
    for s in cells:
        if s=="$" or (percent and s=="%"):continue
        if pending is not None:
            if s!=")":return None
            a.append(-pending);pending=None;continue
        if not re.fullmatch(r"\(?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\)?",s):return None
        val=float(s.strip("()").replace(",",""))
        if not math.isfinite(val):return None
        if s.startswith("("):
            if s.endswith(")"):a.append(-val)
            else:pending=val
        elif s.endswith(")"):return None
        else:a.append(val)
    return a if pending is None else None

def _find_row(rows,label,n,percent=False):
    rr=[_nums(r[1:],percent) for r in rows if r[0]==label]
    return rr[0] if len(rr)==1 and rr[0] is not None and len(rr[0])==n else None

def _len_period(url,filing):
    m=re.search(r"/ex991-(\d{4})(\d{2})(\d{2})x8kq([1-4])\.html?$",url)
    if not m:return None
    try:e=date(*(int(x) for x in m.groups()[:3]));q=int(m.group(4))
    except ValueError:return None
    if e.month!={1:2,2:5,3:8,4:11}[q] or e.day!=calendar.monthrange(e.year,e.month)[1]:return None
    return e if 0<=(_day(filing["report_date"])-e).days<=120 else None

def _prefix(d):return f"{calendar.month_name[d.month]} {d.day},"

def _len_quarter_header(rows,end):
    if len(rows)<4 or rows[0][0]!="Three Months Ended" or len(rows[0]) not in (1,2):return None
    if len(rows[0])==2 and rows[0][1] not in ("Six Months Ended","Nine Months Ended","Years Ended"):return None
    n=len(rows[0])*2
    if rows[1]!=[_prefix(end)]*len(rows[0]) or rows[2]!=[str(end.year),str(end.year-1)]*len(rows[0]):return None
    return n

def _len_metrics(root,end):
    rows=list(_table_rows(root));out={}
    # Currency cancels in sales/cost and debt/capital ratios. Require the exact
    # homebuilding row labels, periods and order-count units; do not infer
    # segment metrics from company-wide values or future guidance.
    segment=[];consolidated=[];orders=[];debts=[]
    for r,caption in rows:
        n=_len_quarter_header(r,end)
        if n:
            if ["Homebuilding revenues:"] in r and ["Homebuilding costs and expenses:"] in r and "(In thousands)" in caption:
                sales=_find_row(r,"Sales of homes",n);cost=_find_row(r,"Costs of homes sold",n)
                if sales and cost and sales[0]>0 and cost[0]>=0:segment.append({"sales_of_homes":sales[0],"costs_of_homes_sold":cost[0]})
            if ["Revenues:"] in r and any(x[0]=="Net earnings attributable to Lennar" for x in r) and "(In thousands, except per share amounts)" in caption:
                eps=_find_row(r,"Basic and diluted earnings per share",n)
                if eps is not None:consolidated.append(eps[0])
        if len(r)>4 and r[0]==["At "+_prefix(end),"For the Three Months Ended "+_prefix(end)] and r[1]==[str(end.year),str(end.year-1)]*4 and r[2]==["New Orders:","Active Communities","Homes","Dollar Value","Average Sales Price"]:
            total=_find_row(r[3:],"Total",8)
            detail=[_nums(x[1:]) for x in r[3:] if x[0]!="Total"]
            if total and detail and all(x is not None and len(x)==8 for x in detail):
                if all(abs(sum(x[k] for x in detail)-total[k])<.001 for k in (2,3)) and total[2]>=0 and total[3]>0 and all(float(total[k]).is_integer() for k in (2,3)):
                    orders.append({"current_orders":total[2],"prior_orders":total[3]})
        if len(r)>4 and r[0]==[_prefix(end)] and r[1]==[str(end.year),str(end.year-1)] and "(Dollars in thousands)" in caption:
            cut=next((i for i,x in enumerate(r) if x[0]=="Homebuilding debt to total capital"),None)
            if cut is not None:
                section=r[:cut+1]
                a,e,t,p=(_find_row(section,k,2,percent=(k=="Homebuilding debt to total capital")) for k in
                         ("Homebuilding debt","Stockholders' equity","Total capital","Homebuilding debt to total capital"))
                if a and e and t and p and section[-1].count("%")==2 and all(t[k]>0 and a[k]>=0 and abs(t[k]-a[k]-e[k])<=1 and abs(a[k]/t[k]-p[k]/100)<.0006 for k in (0,1)):
                    debts.append({"debt":a[0],"equity":e[0],"capital":t[0],"reported_ratio":p[0]/100})
    if len(segment)==1:
        x=segment[0];out["home_sales_margin"]={"value":1-x["costs_of_homes_sold"]/x["sales_of_homes"],"inputs":x,
             "basis":"Exact current-quarter home sales and cost of homes sold rows (USD thousands, same scale); gross margin includes impairments."}
    if len(orders)==1:
        x=orders[0];out["new_orders_growth"]={"value":x["current_orders"]/x["prior_orders"]-1,"inputs":x,
             "basis":"Current-quarter new-order home units / same quarter prior-year units − 1; region totals reconcile."}
    if len(debts)==1:
        x=debts[0];out["homebuilding_debt_to_capital"]={"value":x["debt"]/x["capital"],"inputs":x,"instant":True,
             "basis":"Issuer homebuilding debt / (homebuilding debt + stockholders' equity), USD thousands, exact period-end reconciliation. Not total group leverage."}
    if len(consolidated)==1:
        out["release_quarter_eps"]={"value":consolidated[0],"inputs":{"reported_diluted_eps":consolidated[0]},
             "basis":"Exact current-quarter basic and diluted earnings per share from issuer release table; not excluding one-time items or annual EPS."}
    return out

def _blk_metrics(root,filing):
    """Only issuer-specific *annualized quarterly* organic base-fee growth."""
    text=_text(root)[:5000];e=_day(filing["report_date"])
    if "BlackRock, Inc. (NYSE: BLK) today reported financial results" not in text or _long_date(e) not in text:return None,{}
    period=re.findall(r"reported financial results for the three(?: and (?:six|nine|twelve))? months ended ([A-Za-z]+ \d{1,2}, \d{4})",text)
    if len(set(period))!=1:return None,{}
    end=None
    for month in (3,6,9,12):
        for year in (e.year,e.year-1):
            d=date(year,month,calendar.monthrange(year,month)[1])
            if period[0]==_long_date(d):end=d
    if end is None or not 0<=(e-end).days<=120:return None,{}
    # Block text keeps boundaries intact and exposes contradictory duplicates.
    fragments=[_text(n) for n in root.xpath("//p|//div|//li") if "annualized organic base fee growth" in _text(n) and len(_text(n))<1000]
    values={float(x)/100 for f in fragments for x in re.findall(r"(?<![\d.])(-?\d+(?:\.\d+)?)% annualized organic base fee growth in the quarter\b",f)}
    if len(values)!=1:return end,{}
    v=next(iter(values))
    return end,{"organic_base_fee_growth":{"value":v,"inputs":{"reported_annualized_quarterly_pct":v*100},
               "basis":"Issuer-reported annualized organic base-fee growth for this quarter. Not an AUM change or a Moonlit calculation."}}

def release_metrics(primary:bytes,exhibit:bytes,filing:Mapping,*,exhibit_url:str,cutoff:str)->dict:
    out={"status":"unavailable","version":VERSION,"metrics":{},"reason":"","period_end":None}
    d=_day(cutoff);f=_day(filing.get("filing_date"))
    if d is None or f is None or not f<d or not isinstance(exhibit_url,str) or release_exhibit_url(primary,filing)!=exhibit_url:
        return {**out,"reason":"Furnished release cover, exhibit link or filing cutoff unverified."}
    root=_read(exhibit)
    if root is None:return {**out,"reason":"Earnings release HTML unavailable."}
    cik=filing.get("cik")
    if cik==LEN:
        end=_len_period(exhibit_url,filing);txt=_text(root)[:10000]
        if end is None or "Lennar Corporation (NYSE: LEN" not in txt or _long_date(_day(filing["report_date"])) not in txt or not re.search(r"quarter(?: and fiscal year)? ended "+re.escape(_long_date(end)),txt,re.I):
            return {**out,"reason":"Lennar earnings release issuer or reported fiscal quarter not verified."}
        m=_len_metrics(root,end)
    elif cik==BLK:
        end,m=_blk_metrics(root,filing)
    else:return {**out,"reason":"No designated release adapter."}
    if end is None or not end<=f<d or (d-end).days>180:return {**out,"reason":"Reported period is unverified or stale."}
    for x in m.values():
        # LEN starts its fiscal quarters in Dec/Mar/Jun/Sep, BLK Jan/Apr/Jul/Oct.
        month=end.month-2;year=end.year
        if month<=0:month+=12;year-=1
        x.update(period_start=None if x.get("instant") else date(year,month,1).isoformat(),
                 period_end=end.isoformat(),filing_date=f.isoformat(),accession=filing["accession"],form="8-K",
                 source=exhibit_url,cover_source=filing["source"],
                 basis="Issuer furnished Form 8-K earnings release, not formal audited financial statements. "+x["basis"])
    return {**out,"status":"observed" if m else "unavailable","metrics":m,"period_end":end.isoformat(),
            "reason":"" if m else "Issuer report present, but exact KPI table/phrase schema not verified."}
