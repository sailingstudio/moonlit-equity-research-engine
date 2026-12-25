"""Conservative GlobalFoundries interim IFRS filing adapter (public, issuer-specific).

SEC Company Facts currently omits this issuer's interim 6-K facts; the filed
inline XBRL primary and exhibit do contain them. This adapter does not treat an
arbitrary 6-K as earnings disclosure or parse EPS from unaudited press prose.
"""
from __future__ import annotations

from datetime import date
import calendar
import re
import math
from typing import Mapping

CIK=1709048
ACC=re.compile(r"\d{10}-\d{2}-\d{6}")
IX="http://www.xbrl.org/2013/inlineXBRL"
XBRLI="http://www.xbrl.org/2003/instance"
XSI="http://www.w3.org/2001/XMLSchema-instance"
VERSION="gfs-interim-ifrs-v1"


def _mapping(x):return x if isinstance(x,Mapping) else {}
def _day(x):
    try:return date.fromisoformat(x) if isinstance(x,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",x) else None
    except ValueError:return None

def latest_gfs_interim(submission:Mapping,cutoff:str)->dict|None:
    day=_day(cutoff)
    if day is None or str(submission.get("cik","")).lstrip("0")!=str(CIK):return None
    r=_mapping(_mapping(submission.get("filings")).get("recent"))
    cols=[r.get(k) for k in ("form","reportDate","filingDate","accessionNumber","primaryDocument")]
    if not all(isinstance(x,list) for x in cols) or len({len(x) for x in cols})!=1:return None
    candidates=[]
    for form,report,filed,accn,doc in zip(*cols):
        e,f=_day(report),_day(filed)
        if form not in ("6-K","6-K/A") or e is None or f is None or not e<=f<day:continue
        if e.month not in (3,6,9) or e.day!=calendar.monthrange(e.year,e.month)[1]:continue
        if not isinstance(accn,str) or not ACC.fullmatch(accn):continue
        # GFS-specific naming convention, paired with explicit inline filing
        # identity and statement period verification after fetch. A release-only
        # 6-K or an acquisition document is not a financial statement.
        if not isinstance(doc,str) or not re.fullmatch(r"gfs-"+e.strftime("%Y%m%d")+r"(?:_d\d+)?\.html?",doc):continue
        candidates.append((e,f,form,accn,doc))
    if not candidates:return None
    latest=max((x[0],x[1]) for x in candidates);same=[x for x in candidates if x[:2]==latest]
    if len(same)!=1:return None
    e,f,form,accn,doc=same[0]
    if (day-e).days>180 or form!="6-K":return None
    base=f"https://www.sec.gov/Archives/edgar/data/{CIK}/{accn.replace('-','')}/"
    return {"version":VERSION,"cik":CIK,"period_end":e.isoformat(),"filing_date":f.isoformat(),
            "form":form,"accession":accn,"source":base+doc}


def _parse(b):
    from lxml import etree
    if not isinstance(b,bytes) or len(b)>20_000_000:return None
    # No DTD/resource expansion or external entity/file access.
    if b"<!DOCTYPE" in b.upper():return None
    try:return etree.fromstring(b,parser=etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False,huge_tree=False))
    except (etree.XMLSyntaxError,ValueError,TypeError):return None


def _path(f):
    accn=f.get("accession"); src=f.get("source"); end=_day(f.get("period_end")); filed=_day(f.get("filing_date"))
    if (f.get("cik")!=CIK or f.get("form")!="6-K" or end is None or filed is None or not end<=filed or
        not isinstance(accn,str) or not ACC.fullmatch(accn) or not isinstance(src,str)):
        return None
    base=f"https://www.sec.gov/Archives/edgar/data/{CIK}/{accn.replace('-','')}/"
    if not re.fullmatch(re.escape(base)+r"gfs-"+end.strftime("%Y%m%d")+r"(?:_d\d+)?\.html?",src):return None
    return base


def _text(e):return " ".join("".join(e.itertext()).split())

def _identity(root,filing):
    if root is None or _path(filing) is None:return False
    ns={"ix":IX}; vals={}
    for tag in ("dei:EntityCentralIndexKey","dei:DocumentPeriodEndDate","dei:DocumentType"):
        cand={_text(x) for x in root.xpath("//ix:nonNumeric[@name=$tag]",namespaces=ns,tag=tag)}
        if len(cand)!=1:return False
        vals[tag]=next(iter(cand))
    end=_day(filing["period_end"])
    return (vals["dei:EntityCentralIndexKey"]==f"{CIK:010d}" and vals["dei:DocumentType"]=="6-K" and
            vals["dei:DocumentPeriodEndDate"] in {end.isoformat(),f"{end.month}/{end.day}/{end.year}",
                                                   f"{end.month:02d}/{end.day:02d}/{end.year}",f"{calendar.month_name[end.month]} {end.day}, {end.year}"})


def gfs_exhibit_url(primary:bytes,filing:Mapping)->str|None:
    """Return the same-accession statement exhibit explicitly linked by its cover.

    If the primary itself contains the inline financial statements, return the
    primary URL; never guess exhibit filenames or follow cross-domain links.
    """
    r=_parse(primary)
    if not _identity(r,filing):return None
    if r.xpath("//ix:nonFraction[@name='ifrs-full:DilutedEarningsLossPerShare']",namespaces={"ix":IX}):
        return filing["source"]
    base=_path(filing);day=_day(filing["period_end"])
    links={e.get("href") for e in r.xpath("//*[local-name()='a'][@href]")
           if re.fullmatch(r"gfs-"+day.strftime("%Y%m%d")+r"_d\d+\.html?",e.get("href",""))}
    return base+next(iter(links)) if len(links)==1 else None


def _unit_ok(unit):
    ns={"x":XBRLI}
    numerator=unit.xpath("./x:divide/x:unitNumerator/x:measure/text()",namespaces=ns)
    denominator=unit.xpath("./x:divide/x:unitDenominator/x:measure/text()",namespaces=ns)
    return (numerator==["iso4217:USD"] and denominator==["xbrli:shares"] and
            unit.nsmap.get("iso4217")=="http://www.xbrl.org/2003/iso4217" and unit.nsmap.get("xbrli")==XBRLI)


def _value(e):
    if e.get("{"+XSI+"}nil") in ("true","1"):return None
    if e.get("scale") not in (None,"0") or e.get("decimals") not in ("2","INF") or e.get("sign") not in (None,"-"):return None
    fmt=e.get("format");s=_text(e)
    if fmt=="ixt:fixed-zero":return 0.0 if s in ("—","–","-") and e.get("sign") is None else None
    if fmt not in (None,"ixt:num-dot-decimal") or not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.\d+)?",s):return None
    z=float(s);z=-z if e.get("sign")=="-" else z
    return z if math.isfinite(z) else None


def gfs_interim_eps(primary:bytes,exhibit:bytes,filing:Mapping,*,exhibit_url:str,cutoff:str)->dict:
    """Exact USD/share consolidated quarterly and YTD EPS from same 6-K filing.

    primary holds the inline XBRL contexts and units; exhibit facts may be
    separated into another document of the same Inline XBRL document set.
    Duplicate identical facts reconcile; conflicting facts are withheld. Dates
    are checked against issuer-specific calendar-year quarter ends.
    """
    out={"version":VERSION,"status":"unavailable","quarter":None,"current_ytd":None,"prior_ytd":None,"reason":""}
    d=_day(cutoff); end=_day(filing.get("period_end")); fd=_day(filing.get("filing_date"))
    if d is None or end is None or fd is None or not end<=fd<d or (d-end).days>180 or end.month not in (3,6,9) or end.day!=calendar.monthrange(end.year,end.month)[1]:
        return {**out,"reason":"Interim date, maturity or filing age unverified."}
    if not isinstance(exhibit_url,str) or gfs_exhibit_url(primary,filing)!=exhibit_url:return {**out,"reason":"Statement exhibit not verified by matching 6-K cover."}
    p,x=_parse(primary),_parse(exhibit)
    if p is None or x is None:return {**out,"reason":"Inline filing document set invalid."}
    ifrs_uri=x.nsmap.get("ifrs-full","")
    if not re.fullmatch(r"https://xbrl\.ifrs\.org/taxonomy/\d{4}-\d{2}-\d{2}/ifrs-full",ifrs_uri):
        return {**out,"reason":"Expected IFRS taxonomy namespace missing."}
    ns={"ix":IX,"x":XBRLI}
    units={}; seen_units=set(); contexts={};seen_contexts=set()
    for u in list(p.xpath("//x:unit",namespaces=ns))+(list(x.xpath("//x:unit",namespaces=ns)) if exhibit_url!=filing["source"] else []):
        k=u.get("id")
        if k in seen_units:units[k]=False
        else:units[k]=_unit_ok(u);seen_units.add(k)
    for c in list(p.xpath("//x:context",namespaces=ns))+(list(x.xpath("//x:context",namespaces=ns)) if exhibit_url!=filing["source"] else []):
        k=c.get("id"); a=c.xpath("./x:period/x:startDate/text()",namespaces=ns); b=c.xpath("./x:period/x:endDate/text()",namespaces=ns)
        issuer=c.xpath("./x:entity/x:identifier[@scheme='http://www.sec.gov/CIK']/text()",namespaces=ns)
        # Consolidated duration context only; dimensions/segments are excluded.
        ok=(len(a)==len(b)==1 and issuer==[f"{CIK:010d}"] and not c.xpath(".//x:segment|.//x:scenario",namespaces=ns))
        if k in seen_contexts:contexts[k]=None
        else:contexts[k]=(_day(a[0]),_day(b[0])) if ok else None;seen_contexts.add(k)
    vals={}
    for e in x.xpath("//ix:nonFraction[@name='ifrs-full:DilutedEarningsLossPerShare']",namespaces=ns):
        c=contexts.get(e.get("contextRef")); value=_value(e)
        if (c is None or None in c or not units.get(e.get("unitRef")) or
            e.nsmap.get("ifrs-full")!=ifrs_uri):continue
        vals.setdefault(c,set()).add(value)
    def exact(start,end):
        v=vals.get((start,end),set())
        return {"value":next(iter(v)),"period_start":start.isoformat(),"period_end":end.isoformat(),"filed":fd.isoformat(),
                "namespace":"ifrs-full","tag":"DilutedEarningsLossPerShare","unit":"USD/shares","form":"6-K",
                "accession":filing["accession"],"source":exhibit_url,"cover_source":filing["source"]} if len(v)==1 and None not in v else None
    q=exact(date(end.year,end.month-2,1),end)
    cur=exact(date(end.year,1,1),end)
    prior_end=date(end.year-1,end.month,end.day);prev=exact(date(end.year-1,1,1),prior_end)
    n=sum(v is not None for v in (q,cur,prev))
    return {**out,"status":"observed" if n==3 else "partial" if n else "unavailable","quarter":q,"current_ytd":cur,"prior_ytd":prev,
            "reason":"" if n==3 else "One or more exact consolidated EPS facts unavailable or ambiguous."}
