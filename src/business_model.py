"""Independent, dated business-model evidence for current equity research.

This is a descriptive adapter, never a quality score, valuation forecast, or
replacement for frozen research. Model-aware current-market references are
versioned separately from earlier relative and valuation research. Issuer-specific
metrics require exact period, unit, filing provenance and strict prior dates.
"""
from __future__ import annotations

from datetime import date,timedelta
import calendar
import math
import re
from collections.abc import Mapping
from typing import Any
from src.gfs_interim import gfs_interim_eps
from src.issuer_release import release_metrics

VERSION = "business-model-evidence-v1"
REFERENCE_VERSION = "business-model-live-references-v1"

# Fixed named economic comparison groups, *not* ETF constituents. These lists
# are used only for current market research observations, not historical replay.
HOME_BUILDERS = ("LEN", "DHI", "PHM", "NVR", "TOL", "KBH", "MTH", "TMHC", "MHO")
ASSET_MANAGERS = ("BLK", "TROW", "BEN", "IVZ", "AMG", "JHG", "APO", "ARES", "KKR")
EXTRA_GROUPS = {
    "homebuilding": ("US residential homebuilders", HOME_BUILDERS,
        "Named comparable issuers, not ETF constituents. Land-heavy versus asset-light models, luxury exposure, geography, financial services and repurchases differ."),
    "asset_management": ("Public asset managers", ASSET_MANAGERS,
        "Traditional, index and alternative asset managers differ in fee mix, carried interest, net flows, acquisition accounting and leverage. Provider P/E is arithmetic context, not a standardized earnings comparison."),
}
EXTRA_FALLBACK = {"residential construction": "homebuilding", "homebuilding": "homebuilding",
                  "asset management": "asset_management"}
HOME_ETF_SOURCE = "https://www.ishares.com/us/products/239512/ishares-us-home-construction-etf-itb"
HOME_ALT_SOURCE = "https://www.ssga.com/us/en/individual/etfs/state-street-spdr-sp-homebuilders-etf-xhb"
FINANCE_ETF_SOURCE = "https://www.ssga.com/us/en/individual/etfs/state-street-financial-select-sector-spdr-etf-xlf"
BLK_CIK = 2012383
GFS_CIK = 1709048
ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}
QUARTER_FORMS = {"10-Q", "10-Q/A"}
ACC = re.compile(r"\d{10}-\d{2}-\d{6}")


def issuer_key(symbol: str) -> str:
    """Exclude another listed share class of the *same* issuer from a peer set."""
    t = str(symbol).strip().upper().replace(".", "-")
    return "LEN" if t in {"LEN", "LEN-B"} else t


def peer_members(members: tuple[str, ...], target: str) -> tuple[str, ...]:
    seen = {issuer_key(target)}
    result = []
    for t in members:
        k = issuer_key(t)
        if k not in seen:
            result.append(t)
            seen.add(k)
    return tuple(result)


def model_group(ticker: str, industry: str | None) -> str | None:
    symbol = issuer_key(ticker)
    for key, (_, members, _) in EXTRA_GROUPS.items():
        if symbol in members:
            return key
    return EXTRA_FALLBACK.get(str(industry or "").strip().casefold())


def live_reference(info: Mapping[str, Any]) -> dict | None:
    """Return a present-day reference override; old frozen routing stays intact."""
    ticker = str(info.get("ticker") or "")
    group = model_group(ticker, info.get("industry"))
    if group not in EXTRA_GROUPS:
        return None
    label, members, caveat = EXTRA_GROUPS[group]
    result = {"version": REFERENCE_VERSION,"group": group,"group_label": label,
              "peers": list(peer_members(members, ticker)),"caveat": caveat,
              "purpose": "Live named comparisons only. Not a historical constituent universe or a new predictor."}
    if group == "homebuilding":
        return {**result,"proxy":"ITB","proxy_scope":"US residential construction and related industries (not pure homebuilders).",
                "proxy_source": HOME_ETF_SOURCE,"alternative":"XHB","alternative_source":HOME_ALT_SOURCE,
                "alternative_note":"XHB includes related building products and other housing-related sub-industries. ITB is the fixed primary proxy; no fallback is selected after observing returns."}
    return {**result,"proxy":"XLF","proxy_scope":"Broad US financial sector ETF, not a pure asset-manager benchmark.",
            "proxy_source": FINANCE_ETF_SOURCE,
            "alternative":None,"alternative_note":"Broad financial-sector adjusted-price comparison only; a narrower verified asset-manager proxy is not assumed."}


def _mapping(x: Any) -> Mapping:
    return x if isinstance(x, Mapping) else {}


def _day(x: Any) -> date | None:
    try:
        return date.fromisoformat(x) if isinstance(x,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",x) else None
    except ValueError:
        return None


def _number(x: Any) -> float | None:
    # SEC numeric facts are JSON numbers. Strings and bools can conceal unit or
    # formatting mistakes and are deliberately not coerced here.
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return None
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError,OverflowError):
        return None


def _ratio(x: float | None, y: float | None) -> float | None:
    if x is None or y is None or y <= 0:
        return None
    return _number(x/y)


def _fact_rows(facts: Mapping, namespace: str, tag: str, unit: str, cutoff: date,
               forms: set[str], *, instant: bool=False) -> list[dict]:
    """Accept only known-date, exact-unit, date-typed facts with valid receipts.

    Duplicate numeric facts are consolidated only when identical. Any conflicting
    values under the same period, filing date and accession are
    withheld rather than selecting whichever appears last in a provider array.
    """
    values = _mapping(_mapping(_mapping(_mapping(facts.get("facts")).get(namespace)).get(tag)).get("units")).get(unit)
    if not isinstance(values, list):
        return []
    grouped: dict[tuple, set[float]] = {}
    for row in values:
        if not isinstance(row, Mapping):
            continue
        start, end, filed = (_day(row.get(k)) for k in ("start","end","filed"))
        form, accn, value = row.get("form"),row.get("accn"),_number(row.get("val"))
        if (value is None or end is None or filed is None or not end <= filed < cutoff or
            not isinstance(accn,str) or not ACC.fullmatch(accn) or not isinstance(form,str) or form not in forms):
            continue
        if instant:
            if row.get("start") is not None:
                continue
        elif start is None or not 60 <= (end-start).days <= 400:
            continue
        grouped.setdefault((start,end,filed,form,accn),set()).add(value)
    rows = []
    # Retain conflict receipts as missing facts, rather than permitting a
    # fallback to an apparently older period when the latest value disagrees.
    for (start,end,filed,form,accn),vals in grouped.items():
        rows.append({"start":start,"end":end,"filed":filed,"form":form,"accn":accn,
                     "tag":tag,"namespace":namespace,"unit":unit,
                     "value":next(iter(vals)) if len(vals)==1 else None})
    return rows


def _anchor(rows: list[dict], *, annual_only: bool=False) -> dict | None:
    eligible = []
    for r in rows:
        duration = (r["end"]-r["start"]).days
        if r["form"] in ANNUAL_FORMS and 330 <= duration <= 400:
            eligible.append(r)
        elif not annual_only and r["form"] in QUARTER_FORMS and 60 <= duration <= 110:
            # Current quarter only, not YTD values disguised as one quarter.
            eligible.append(r)
    if not eligible:
        return None
    # If a newer reporting period has YTD only or an ambiguous fact, do not
    # silently fall back to an older complete quarter or annual record.
    latest = max((x["end"],x["filed"]) for x in rows)
    same = [x for x in eligible if (x["end"],x["filed"]) == latest]
    return same[0] if len(same)==1 and same[0]["value"] is not None else None


def _exact(rows: list[dict], anchor: Mapping, *, prior: bool=False, instant: bool=False) -> dict | None:
    matches = []
    for r in rows:
        if (r["filed"],r["form"],r["accn"]) != (anchor["filed"],anchor["form"],anchor["accn"]):
            continue
        if prior:
            if not 330 <= (anchor["end"]-r["end"]).days <= 400:
                continue
            if not instant and abs((r["end"]-r["start"]).days-(anchor["end"]-anchor["start"]).days)>7:
                continue
        elif r["end"] != anchor["end"] or (not instant and r["start"] != anchor["start"]):
            continue
        matches.append(r)
    return matches[0] if len(matches)==1 and matches[0]["value"] is not None else None


def _receipt(r: Mapping) -> dict:
    return {"namespace":r["namespace"],"tag":r["tag"],"unit":r["unit"],"value":r["value"],
            "period_start":r["start"].isoformat() if r["start"] else None,
            "period_end":r["end"].isoformat(),"filed":r["filed"].isoformat(),
            "accession":r["accn"],"form":r["form"]}


def _source(cik: int) -> str:
    return f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"


def _metric(key: str,label: str,unit: str,value: float | None, *, anchor: Mapping | None=None,
            receipts: list[Mapping] | None=None, source: str | None=None,basis: str="",reason: str="") -> dict:
    v = _number(value)
    rows = receipts or []
    return {"id":key,"label":label,"unit":unit,"value":v,"status":"observed" if v is not None else "unavailable",
            "period_start":anchor["start"].isoformat() if anchor and anchor.get("start") else None,
            "period_end":anchor["end"].isoformat() if anchor else None,
            "filing_date":anchor["filed"].isoformat() if anchor else None,
            "accession":anchor.get("accn") if anchor else None,"form":anchor.get("form") if anchor else None,
            "source":source,"basis":basis,"receipts":[_receipt(r) for r in rows],
            "reason":"" if v is not None else (reason or "Exact dated input unavailable; no substitution.")}


IFRS_METRICS = (
    ("annual_revenue","Annual IFRS revenue","USD"),
    ("annual_revenue_growth","Annual IFRS revenue change","ratio"),
    ("annual_operating_margin","Annual IFRS operating margin","ratio"),
    ("annual_ppe_cash_flow_margin","Annual CFO minus PP&E purchases / revenue","ratio"),
    ("annual_liabilities_assets","Year-end IFRS liabilities / assets","ratio"),
    ("annual_statutory_eps","Annual IFRS diluted EPS","USD/share"),
    ("current_quarter_statutory_eps","Latest interim IFRS diluted EPS","USD/share"),
    ("eps_bridge_approx","Approximate trailing-period IFRS EPS diagnostic","USD/share"),
)
CORE_PERIOD_METRICS = (
    ("reported_revenue","Reported total revenue","USD"),
    ("reported_revenue_growth","Reported revenue change vs prior equivalent period","ratio"),
    ("reported_operating_margin","Reported GAAP operating margin","ratio"),
    ("reported_operating_margin_change","GAAP operating margin change vs prior equivalent period","ratio"),
    ("reported_diluted_eps","Reported GAAP diluted EPS","USD/share"),
)
ASSET_METRICS = (
    ("aum","Period-end client AUM","USD"),
    ("aum_growth_12m","Client AUM change over 12 months","ratio"),
    ("net_flows_quarter","Quarterly net client flows","USD"),
    ("net_flows_quarter_rate","Quarterly net flows / beginning AUM","ratio"),
    ("net_flows_12m","12-month net client flows","USD"),
    ("net_flows_12m_rate","12-month net flows / beginning AUM","ratio"),
    ("organic_base_fee_growth","Issuer-reported quarterly organic base-fee growth (annualized)","ratio"),
)
HOME_METRICS = (
    ("home_sales_margin","Home-sales gross margin","ratio"),
    ("new_orders_growth","New-order unit growth","ratio"),
    ("homebuilding_debt_to_capital","Homebuilding debt / capital","ratio"),
    ("release_quarter_eps","Latest issuer release quarterly diluted EPS","USD/share"),
)


def _missing(specs, reason, *, basis="No verified model-specific filing adapter."):
    return [_metric(k,l,u,None,basis=basis,reason=reason) for k,l,u in specs]


def _ifrs_annual(facts: Mapping, cutoff: date) -> list[dict]:
    """Strict annual 20-F USD IFRS bridge; never relabel old annual as TTM."""
    ns="ifrs-full"; forms={"20-F","20-F/A","40-F","40-F/A"}
    def rows(tag,unit="USD",instant=False):
        return _fact_rows(facts,ns,tag,unit,cutoff,forms,instant=instant)
    rev=rows("Revenue"); a=_anchor(rev,annual_only=True)
    if not a or a["value"]<=0:
        return _missing(IFRS_METRICS,"Exact positive annual IFRS total revenue anchor unavailable or ambiguous.")
    if (cutoff-a["end"]).days>550:
        return _missing(IFRS_METRICS,"Annual IFRS report exceeds 550-day age limit.")
    source=_source(GFS_CIK); prev=_exact(rev,a,prior=True)
    op=_exact(rows("ProfitLossFromOperatingActivities"),a)
    cash=_exact(rows("CashFlowsFromUsedInOperatingActivities"),a)
    ppe=_exact(rows("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"),a)
    assets=_exact(rows("Assets",instant=True),a,instant=True)
    liab=_exact(rows("Liabilities",instant=True),a,instant=True)
    eps=_exact(rows("DilutedEarningsLossPerShare","USD/shares"),a)
    val=lambda r: r["value"] if r else None
    growth=_ratio(val(a),val(prev)); ppem=(val(cash)-val(ppe)) if cash and ppe and val(ppe)>=0 else None
    liability=val(liab) if liab and val(liab)>=0 else None
    vals=[val(a),growth-1 if growth is not None else None,_ratio(val(op),val(a)),_ratio(ppem,val(a)),
          _ratio(liability,val(assets)),val(eps)]
    receipts=[[a],[a,prev],[op,a],[cash,ppe,a],[liab,assets],[eps]]
    bases=["Total annual IFRS revenue, consolidated USD.","Same accession, comparable prior fiscal year. Not TTM.",
           "IFRS profit from operating activities / total revenue, same annual period.",
           "Annual IFRS operating cash flow minus purchases of PP&E, divided by revenue; excludes intangible purchases, government-grant normalization and issuer adjusted FCF.",
           "IFRS consolidated liabilities and assets at fiscal year-end, not current leverage.",
           "Statutory IFRS diluted EPS for fiscal year only; not a current trailing or adjusted metric."]
    result=[_metric(k,l,u,z,anchor={**a,"start":None} if k=="annual_liabilities_assets" else a,receipts=[r for r in rec if r],source=source,basis=basis)
             for (k,l,u),z,rec,basis in zip(IFRS_METRICS,vals,receipts,bases)]
    result.extend(_missing(IFRS_METRICS[len(vals):],"SEC annual IFRS facts do not verify interim or trailing statutory EPS. Do not infer this from provider earnings or add annual and quarterly figures.",
                           basis="Independent current-period IFRS evidence needed."))
    return result


def _gaap_period(facts: Mapping, cutoff: date, cik: int) -> tuple[list[dict],dict | None]:
    """Dated consolidated GAAP observation. Never score a financial company as an industrial."""
    ns="us-gaap"; forms={"10-K","10-K/A","10-Q","10-Q/A"}
    def rows(tag,unit="USD"):
        return _fact_rows(facts,ns,tag,unit,cutoff,forms)
    # Explicit issuer mapping, verified against the reported consolidated totals
    # in current filings. Do not select or mix alternative tags opportunistically.
    revenue_tag={BLK_CIK:"RevenueFromContractWithCustomerExcludingAssessedTax",920760:"Revenues"}.get(cik)
    rev=rows(revenue_tag) if revenue_tag else []
    a=_anchor(rev)
    if a is None:
        return _missing(CORE_PERIOD_METRICS,"Exact current-quarter or annual designated GAAP revenue anchor unavailable or ambiguous."),None
    annual=a["form"] in ANNUAL_FORMS
    if a["value"]<=0 or (cutoff-a["end"]).days>(550 if annual else 180):
        return _missing(CORE_PERIOD_METRICS,"Nonpositive, stale or unverified period revenue."),None
    prior=_exact(rev,a,prior=True)
    op_rows=rows("OperatingIncomeLoss"); op=_exact(op_rows,a); op_prior=_exact(op_rows,a,prior=True)
    eps=_exact(rows("EarningsPerShareDiluted","USD/shares"),a)
    val=lambda r:r["value"] if r else None
    growth=_ratio(val(a),val(prior)); margin=_ratio(val(op),val(a)); pm=_ratio(val(op_prior),val(prior))
    z=[val(a),growth-1 if growth is not None else None,margin,margin-pm if margin is not None and pm is not None else None,val(eps)]
    receipts=[[a],[a,prior],[op,a],[op,a,op_prior,prior],[eps]]
    period="annual" if annual else "quarter"
    bases=[f"Filed consolidated GAAP {period} revenue; not a homebuilding-segment or base-fee revenue measure.",
           f"Consolidated GAAP {period}, same accession prior comparable period.",
           "GAAP operating income / reported revenue, same exact period.",
           "Current period GAAP operating margin minus the same comparable prior period (percentage-point change).",
           f"GAAP diluted EPS for the filed {period}, not adjusted or trailing EPS."]
    return [_metric(k,l,u,v,anchor=a,receipts=[r for r in rec if r],source=_source(cik),basis=b)
            for (k,l,u),v,rec,b in zip(CORE_PERIOD_METRICS,z,receipts,bases)],a


def latest_primary_filing(submission: Mapping, *, cik: int, cutoff: str) -> dict | None:
    """Select latest period in SEC submission metadata, strictly prior filing date.

    Never fetch an arbitrary primaryDocument or follow a vendor URL. If the
    latest period has an amendment, the parser must explicitly accept that form
    rather than silently reverting to an older report.
    """
    d=_day(cutoff)
    if d is None or _number(submission.get("cik"))!=float(cik):
        # SEC submissions may encode CIK as a decimal string.
        if (d is None or not isinstance(submission.get("cik"),str) or not submission["cik"].isdigit()
            or int(submission["cik"])!=cik):
            return None
    recent=_mapping(_mapping(submission.get("filings")).get("recent"))
    cols=[recent.get(k) for k in ("form","reportDate","filingDate","accessionNumber","primaryDocument")]
    if not all(isinstance(x,list) for x in cols) or len({len(x) for x in cols})!=1:
        return None
    eligible=[]
    for form,end,filed,accn,doc in zip(*cols):
        e,f=_day(end),_day(filed)
        if (not isinstance(form,str) or form not in {"10-K","10-Q","10-K/A","10-Q/A"} or e is None or f is None or not e<=f<d
            or not isinstance(accn,str) or not ACC.fullmatch(accn)):
            continue
        eligible.append((e,f,form,accn,doc))
    if not eligible:
        return None
    most=max((e,f) for e,f,*_ in eligible)
    same=[x for x in eligible if x[:2]==most]
    if len(same)!=1:
        return None
    e,f,form,accn,doc=same[0]
    if not isinstance(doc,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*\.html?",doc):
        return None
    if (d-e).days>(550 if form.startswith("10-K") else 180):
        return None
    return {"cik":cik,"period_end":e.isoformat(),"filing_date":f.isoformat(),"accession":accn,"form":form,
            "source":f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-','')}/{doc}"}


def _title(s: str) -> str:
    return " ".join(s.split())


def _cell_numbers(cells: list[str]) -> list[int] | None:
    """Read exact integer millions, accounting negative signs split across cells."""
    values=[]; pending=None
    for s in cells:
        s=s.strip()
        if s in ("$", ""):
            continue
        if pending is not None:
            if s!=")":return None
            values.append(-pending);pending=None;continue
        if s in ("—","–","-"):
            # Explicit table accounting dash; sums below must still reconcile.
            values.append(0);continue
        if not re.fullmatch(r"(?:\()?\d{1,3}(?:,\d{3})*(?:\))?|(?:\()?\d+(?:\))?",s):
            return None
        val=int(s.strip("()").replace(",",""))
        if s.startswith("("):
            if s.endswith(")"):values.append(-val)
            else:pending=val
        elif s.endswith(")"):
            return None
        else:values.append(val)
    return values if pending is None else None


def _quarter_dates(end: date) -> tuple[date,date,date]:
    # Calendar reporting is specific to BlackRock and verified against the
    # filing's report date before using table columns.
    if end.month not in (3,6,9,12) or end.day!=calendar.monthrange(end.year,end.month)[1]:
        raise ValueError("Not a supported fiscal quarter-end")
    m=end.month-3; y=end.year
    if m==0:y-=1;m=12
    prev=date(y,m,calendar.monthrange(y,m)[1])
    return prev,date(end.year-1,12,31),date(end.year-1,end.month,end.day)


def _blk_aum(html_bytes: bytes, filing: Mapping) -> tuple[dict[str,float],str]:
    """Parse the issuer's uniquely named product-type AUM table, fail closed.

    Identity, dates, source unit, table headings, column sequence/length and
    long-term+cash totals all reconcile before values are exposed. Broad
    generic balance-sheet assets are never relabeled as clients' AUM.
    """
    from lxml import html
    end=_day(filing.get("period_end")); filed=_day(filing.get("filing_date"))
    if (end is None or filed is None or filing.get("cik")!=BLK_CIK or not end<=filed
        or filing.get("form") not in {"10-Q","10-K"} or not isinstance(html_bytes,bytes) or len(html_bytes)>20_000_000):
        return {},"Unsupported filing identity, type or size."
    try:
        root=html.fromstring(html_bytes,parser=html.HTMLParser(no_network=True))
        def one(name):
            xs={_title(x.text_content()) for x in root.xpath(f'//*[@name="{name}"]')}
            return next(iter(xs)) if len(xs)==1 else None
        if (one("dei:EntityCentralIndexKey")!=f"{BLK_CIK:010d}" or one("dei:DocumentType")!=filing["form"] or
            one("dei:DocumentPeriodEndDate")!=f"{calendar.month_name[end.month]} {end.day}, {end.year}"):
            return {},"Inline filing identity or fiscal period does not reconcile with SEC metadata."
        targets=[]
        for table in root.xpath("//table"):
            rows=[[_title(c.text_content()) for c in r.xpath("./td|./th") if _title(c.text_content())]
                  for r in table.xpath("./tr|./tbody/tr")]
            rows=[r for r in rows if r]
            if rows and re.fullmatch(r"AUM and Net Inflows \(Outflows\) by Product Type(?:\(\d+\))?", " ".join(rows[0])):
                targets.append(rows)
        if len(targets)!=1:
            return {},"No unique issuer product-type AUM table."
        rows=targets[0]
        # Several separately titled issuer tables can share a single HTML
        # <table>. Delimit the first product-type section explicitly.
        stop=next((i for i,r in enumerate(rows[1:],1) if r[0].startswith("AUM and Net Inflows (Outflows) by ")),len(rows))
        rows=rows[:stop]
        if len(rows)<5 or rows[1]!=["AUM","Net inflows (outflows)"]:
            return {},"AUM/flow column headings differ from supported schema."
        annual=filing["form"]=="10-K"
        prev,ye,py=_quarter_dates(end)
        if annual:
            if end.month!=12 or rows[2]!=["(in millions)",str(end.year),str(py.year),str(end.year),str(py.year)]:
                return {},"Annual table USD-million or year columns not verified."
            expected=4; start=3; pos={"aum":0,"py":1,"flows12":2}
        else:
            if end.month==12:return {},"Fourth-quarter table not treated as an interim report."
            md=lambda d:f"{calendar.month_name[d.month]} {d.day},"
            current_dates=[end,prev]+([ye] if prev!=ye else [])+[py]
            labels=[md(d) for d in current_dates]+["Three Months Ended"+md(end)]+(
                [str({6:"Six",9:"Nine"}[end.month])+" Months Ended"+md(end)] if end.month!=3 else [])+["Twelve Months Ended"+md(end)]
            years=[str(d.year) for d in current_dates]+[str(end.year)]*(len(labels)-len(current_dates))
            if rows[2]!=labels or rows[3]!=["(in millions)",*years]:
                return {},"Interim reporting date, year or USD-million column sequence is unverified."
            expected=len(labels); start=4; pos={"aum":0,"previous":1,"py":len(current_dates)-1,"flowsq":len(current_dates),"flows12":expected-1}
        def row(label):
            matching=[_cell_numbers(r[1:]) for r in rows[start:] if r[0]==label]
            return matching[0] if len(matching)==1 and matching[0] is not None and len(matching[0])==expected else None
        total,long_term,cash=row("Total"),row("Long-term"),row("Cash management")
        if any(x is None for x in (total,long_term,cash)) or any(abs(t-l-c)>1 for t,l,c in zip(total,long_term,cash)):
            return {},"Missing or inconsistent Total = Long-term + Cash-management rows."
        if any(total[i]<=0 for i in range(2 if annual else len(current_dates))):
            return {},"Nonpositive reported beginning/ending AUM; ratios withheld."
        x={k:float(total[i])*1e6 for k,i in pos.items()}
        return x,""
    except (ValueError,TypeError,AttributeError,IndexError,KeyError,OverflowError):
        return {},"Malformed or changed issuer table; no guessed KPI."


def _asset_kpis(document: bytes | None, filing: Mapping | None, cutoff: date, anchor: Mapping | None) -> list[dict]:
    f=_mapping(filing)
    end,fd=_day(f.get("period_end")),_day(f.get("filing_date")); source=f.get("source")
    verified=(document is not None and end is not None and fd is not None and
        end<=fd<cutoff and (cutoff-end).days<=(550 if f.get("form")=="10-K" else 180) and
        isinstance(source,str) and f.get("cik")==BLK_CIK and ACC.fullmatch(str(f.get("accession") or "")) and
        re.fullmatch(r"https://www\.sec\.gov/Archives/edgar/data/2012383/"+str(f.get("accession")).replace("-","")+r"/[A-Za-z0-9][A-Za-z0-9_.-]*\.html?",source) is not None)
    # If two sources are available they must identify the same reporting period.
    if not verified or (anchor and (end!=anchor["end"] or f.get("accession")!=anchor["accn"])):
        return _missing(ASSET_METRICS,"Current same-period issuer AUM/flows filing could not be verified.")
    data,why=_blk_aum(document,f)
    if not data:return _missing(ASSET_METRICS,why)
    qrate=_ratio(data.get("flowsq"),data.get("previous")); yrate=_ratio(data.get("flows12"),data.get("py")); growth=_ratio(data.get("aum"),data.get("py"))
    a={"end":end,"filed":fd,"accn":f["accession"],"form":f["form"]}
    z=[data["aum"],growth-1 if growth is not None else None,data.get("flowsq"),qrate,data.get("flows12"),yrate,None]
    bases=["BlackRock SEC filing, product-type AUM table, Total row (USD millions converted to USD). This is client AUM, not balance-sheet assets.",
           "Total ending client AUM / same date one year earlier − 1. Includes market, FX, acquisitions and flows; not organic growth.",
           "Issuer table Total row, net inflows (outflows) during the reported quarter.",
           "Net quarterly flows / previous quarter-end AUM, not annualized and not company-reported organic fee growth.",
           "Issuer table Total row, trailing twelve-month net inflows (outflows).",
           "Twelve-month net flows / comparable year-earlier end AUM. A flow intensity ratio, not organic base-fee growth.",
           "Issuer-specific earnings-release KPI. No validated standardized fact or parsing rule in this adapter; not estimated from AUM."]
    rows=[_metric(k,l,u,v,anchor=a,source=source,basis=b,reason="Verified issuer organic base-fee growth or quarter-specific table not available.")
          for (k,l,u),v,b in zip(ASSET_METRICS,z,bases)]
    # Keep exact table inputs for user-side arithmetic verification, including
    # beginning AUM denominators (rather than citing only the computed figure).
    for r in rows[:6]:
        if r["status"]=="observed":r["table_inputs"]=data.copy()
    return rows


def _with_ifrs_interim(rows,base,docs,cutoff):
    """Add exact interim EPS and a clearly approximate non-additive bridge.

    Diluted EPS depends on each period's weighted-average share denominator.
    The bridge is never a verified TTM statutory EPS, quote basis, or model
    forecast. It is an arithmetic diagnostic only and never feeds P/E.
    """
    parsed=gfs_interim_eps(docs.get("primary"),docs.get("exhibit"),_mapping(docs.get("filing")),
                          exhibit_url=docs.get("exhibit_url"),cutoff=cutoff.isoformat())
    def anchor(rec):
        return {"start":_day(rec["period_start"]),"end":_day(rec["period_end"]),"filed":_day(rec["filed"]),
                "form":rec["form"],"accn":rec["accession"]}
    k,l,u=IFRS_METRICS[-2]; q=parsed.get("quarter")
    if q is not None:
        m=_metric(k,l,u,q["value"],anchor=anchor(q),source=q["source"],
                  basis="Exact statutory IFRS diluted EPS for the filed interim quarter; signed, not adjusted or trailing.")
        m["receipts"]=[q]; rows[-2]=m
    else:
        rows[-2]=_metric(k,l,u,None,basis="Exact consolidated IFRS quarter required.",reason=parsed["reason"])
    cur,prior=parsed.get("current_ytd"),parsed.get("prior_ytd")
    annual=next((x for x in rows if x["id"]=="annual_statutory_eps" and x["status"]=="observed"),None)
    k,l,u=IFRS_METRICS[-1]
    if annual and cur is not None and prior is not None \
       and annual["period_start"]==prior["period_start"] \
       and _day(annual["period_end"]) and _day(cur["period_start"]) \
       and (_day(cur["period_start"])-_day(annual["period_end"])).days==1:
        recs=[{**annual["receipts"][0],"source":annual["source"]},cur,prior]
        v=_number(annual["value"]+cur["value"]-prior["value"])
        a=anchor(cur);a["start"]=_day(prior["period_end"])+timedelta(days=1)
        m=_metric(k,l,u,v,anchor=a,source=cur["source"],
                  basis="Approximate annual + current YTD − prior YTD diluted EPS. Period-weighted share denominators and rounding differ; this is not exact TTM statutory EPS or a verified provider P/E denominator.")
        m["receipts"]=recs;m["diagnostic_only"]=True
        if m["value"] is not None:m["status"]="diagnostic"
        rows[-1]=m
        base={**base,"approximate_ifrs_eps_bridge":v,"comparison_status":"not_reconciled",
              "reason":"The separate, approximate IFRS EPS bridge can explain scale but cannot establish a standardized trailing statutory EPS denominator. Provider ratios and future consensus remain unverified on an accounting basis."}
    elif not annual or cur is None or prior is None:
        rows[-1]=_metric(k,l,u,None,basis="Approximate annual + matching current/prior YTD EPS; not exact trailing EPS.",
                        reason="Compatible annual or exact current/prior YTD diluted EPS missing.")
    else:
        rows[-1]=_metric(k,l,u,None,basis="Approximate annual + matching current/prior YTD EPS; not exact trailing EPS.",
                        reason="Annual and interim periods are not contiguous or comparable.")
    return rows,base


def _with_release(rows,docs,cutoff,anchor=None):
    """Attach independent, dated furnished release KPIs without replacing formal facts."""
    r=release_metrics(docs.get("primary"),docs.get("exhibit"),_mapping(docs.get("filing")),
                      exhibit_url=docs.get("exhibit_url"),cutoff=cutoff.isoformat())
    if not r.get("metrics"):
        return rows
    e=_day(r["period_end"])
    if anchor and (e is None or e<anchor["end"]):
        # Do not silently use older release metrics after a newer formal report.
        return rows
    out=[]
    for metric in rows:
        rec=r["metrics"].get(metric["id"])
        if rec is None:
            out.append(metric);continue
        # Asset-manager organic growth refers to a quarter; any currently
        # observed AUM rows must describe that same fiscal period. The release
        # itself can independently contribute when the 10-Q evidence is missing.
        if metric["id"]=="organic_base_fee_growth" and any(x["id"]=="aum" and x["status"]=="observed" and x["period_end"]!=rec["period_end"] for x in rows):
            out.append(metric);continue
        a={"start":_day(rec["period_start"]),"end":_day(rec["period_end"]),"filed":_day(rec["filing_date"]),
           "form":"8-K","accn":rec["accession"]}
        item=_metric(metric["id"],metric["label"],metric["unit"],rec["value"],anchor=a,source=rec["source"],basis=rec["basis"])
        item.update(source_kind="furnished_earnings_release",table_inputs=rec["inputs"],cover_source=rec["cover_source"])
        out.append(item)
    return out


def business_model_context(p: Mapping, facts: Mapping | None=None, *,
                           filing: Mapping | None=None, document: bytes | None=None,
                           interim_documents: Mapping | None=None,
                           release_documents: Mapping | None=None) -> dict:
    """Build a pure descriptive context from a current snapshot and public filings.

    `filing`/`document` optional injection is used by the independent BlackRock
    adapter. Historical callers must supply as-of-appropriate immutable source
    observations; the application does not reconstruct missing disclosures.
    """
    ticker=str(p.get("ticker") or "").upper(); spine=_mapping(p.get("data_spine")); day=_day(spine.get("completed_market_date"))
    target=_mapping(p.get("valuation_target")); health=_mapping(p.get("financial_health"))
    model=model_group(ticker,p.get("industry"));
    if ticker=="GFS":model="ifrs_foundry"
    label={"ifrs_foundry":"IFRS foundry operator","homebuilding":"Homebuilding","asset_management":"Asset management"}.get(model,"General / unclassified")
    v={"version":VERSION,"ticker":ticker,"research_generation":p.get("fetched_at"),"as_of":day.isoformat() if day else None,
       "model":model or "general","model_label":label,"status":"unavailable","accounting_basis":{},"metrics":[],
       "coverage":{"available":0,"required":0},"reason":"","note":"Independent model-specific business observations; no score, timing or investment conclusion. Missingness is not a negative assessment.","reference":live_reference(p)}
    # Exact current completed session, verified listing scope and generation.
    if (day is None or spine.get("market_status")!="current" or spine.get("expected_completed_date")!=day.isoformat() or _mapping(spine.get("history_integrity")).get("status")!="verified" or
        p.get("instrument_scope")!="full_equity" or p.get("quote_currency")!="USD"):
        return {**v,"reason":"Current matching USD-listed equity snapshot required."}
    if model is None:
        return {**v,"status":"not_applicable","reason":"No additional business-model adapter designated. Independent general evidence remains unchanged."}
    matched=target.get("ticker")==ticker and target.get("quote_session")==day.isoformat() and target.get("status") in {"available","partial"}
    trailing=_number(target.get("trailing_eps")) if matched else None
    forward=_number(target.get("forward_eps")) if matched else None
    base={"provider_trailing_eps":trailing,"provider_forward_eps":forward,"provider_status":"matched" if matched else "unavailable",
          "provider_earnings_basis":"Same-snapshot provider per-listing-share EPS; statutory versus adjusted basis and estimate fiscal period are not independently verified.",
          "forecast_assumption":"Provider forward EPS is a consensus input, not a forecast made or calibrated by Moonlit.",
          "comparison_status":"not_reconciled","reason":"A current, comparable trailing statutory EPS series and confirmed listing unit are not supplied by this adapter."}
    raw=_mapping(facts); raw_cik=raw.get("cik"); cik=_number(raw_cik)
    if isinstance(raw_cik,str) and re.fullmatch(r"\d{1,10}",raw_cik):cik=float(int(raw_cik))
    currencies=[x for x in (target.get("financial_currency"),health.get("financial_currency")) if x is not None]
    usd_reporting=bool(currencies) and all(x=="USD" for x in currencies)
    facts_ok=cik is not None and cik==int(cik) and cik>0 and usd_reporting
    if model=="ifrs_foundry":
        base.update(filing_framework="IFRS",filing_scope="Consolidated SEC annual 20-F/40-F USD facts and separately verified interim 6-K inline XBRL. Annual, quarterly and approximate trailing periods are deliberately separated.")
        specs=IFRS_METRICS
        rows=_ifrs_annual(raw,day) if facts_ok and int(cik)==GFS_CIK else _missing(specs,"Verified GFS USD IFRS annual filing source unavailable.")
        if usd_reporting and interim_documents:
            rows,base=_with_ifrs_interim(rows,base,interim_documents,day)
    else:
        base.update(filing_framework="US GAAP",filing_scope="Consolidated exact quarter or annual facts where the issuer and total-revenue tag are designated.")
        extras=ASSET_METRICS if model=="asset_management" else HOME_METRICS
        # Conservative registry: verify issuer identities before claiming a
        # revenue tag is consolidated total and applying issuer-specific facts.
        allowed={"BLK":BLK_CIK,"LEN":920760,"LEN-B":920760}
        if facts_ok and allowed.get(ticker)==int(cik):
            rows,a=_gaap_period(raw,day,int(cik))
        else:
            rows,a=_missing(CORE_PERIOD_METRICS,"No verified USD issuer-specific consolidated GAAP source or designated total-revenue mapping."),None
        if model=="asset_management" and ticker=="BLK":
            rows.extend(_asset_kpis(document,filing,day,a))
        elif model=="asset_management":
            rows.extend(_missing(extras,"Issuer-specific AUM and flow disclosure adapter not yet designated; no balance-sheet or vendor proxy substituted."))
        else:
            rows.extend(_missing(extras,"Segment-specific homebuilding operating disclosures not standardized in Company Facts; no consolidated ratio substituted."))
        if usd_reporting and release_documents and _mapping(release_documents.get("filing")).get("cik")==allowed.get(ticker):
            rows=_with_release(rows,release_documents,day,a)
    n=sum(r["status"]=="observed" for r in rows); diagnostic=sum(r["status"]=="diagnostic" for r in rows)
    coverage={"available":n,"required":len(rows)}
    if diagnostic:coverage["diagnostic"]=diagnostic
    return {**v,"status":"observed" if n==len(rows)>0 else "partial" if n or diagnostic else "unavailable","accounting_basis":base,"metrics":rows,
            "coverage":coverage,"retrieved_at":raw.get("_moonlit_retrieved_at"),
            "reason":"" if n==len(rows)>0 else ("One or more arithmetic diagnostics are separate from exact observations; coverage excludes them." if n+diagnostic==len(rows)>0 else "Some required model-specific inputs lack compatible period, unit or source evidence; no imputation.")}
