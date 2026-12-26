"""Generate a complete, explicitly fictional operating-company example.

All values originate from deterministic synthetic inputs. The example uses
the production arithmetic and validation functions, including the independent
risk grade reconciliation. No real company, issuer filing, peer quote,
benchmark price, account, vendor request or retrospective cohort is used.
"""
from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.market_hours import _calendar
from src.market_evidence import compute_market
from src.entry_context import compute_entry_context
from src.risk_reconciliation import risk_grade_reconciliation
from src.financial_health import analyze_financial_health
from src.valuation_reference import GROUPS, compare_valuation, valuation_quote
from src.valuation_history import self_valuation
from src.relative_evidence import industry_excess
from src.filed_quarterly import filed_period
from src.business_model import business_model_context
from src.research_evidence import build_evidence, brief, CONTEXTS
from src.evidence_registry import registry
from server.evidence_passport import attach_passport

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-12-24"
GENERATED = "2026-12-25T01:00:00+00:00"
SYMBOL = "DEMO-E"
PEERS = ("DEMO-P1", "DEMO-P2", "DEMO-P3", "DEMO-P4")


def _generate_fictional_prices():
    """Original synthetic generator, retained as provenance (not replay input).

    Transcendental functions and linspace can differ slightly across CPU/NumPy
    implementations. The released teaching case freezes those raw inputs once;
    actual calculations still run through the production arithmetic.
    """
    idx = _calendar("XNYS").sessions_in_range("2022-01-03", DATE)
    t = np.arange(len(idx))
    baseline = 90 * np.exp(.00023*t + .012*np.sin(t/8) + .004*np.sin(t/2))
    price = baseline.copy()
    # Plausible deterministic pullback, followed by a rebound, not a forecast.
    price[-45:-13] = np.linspace(baseline[-46],baseline[-46]*.70,32)
    price[-13:] = np.linspace(price[-14],baseline[-46]*.79,13)
    a = pd.DataFrame({k:price for k in ("Open","High","Low","Close","Adj Close")},index=idx)
    a["Volume"] = 1_000_000 + (t%7)*20_000
    a["Stock Splits"] = 0.0
    a.attrs["adjusted_close_source"] = "provider"  # emulate the validator's input contract
    # Fictional paths stand in for the named market reference and a fictional industry proxy.
    market_values=100*np.exp(.00023*t+.007*np.sin(t/8)+.002*np.sin(t/2))
    industry_values=100*np.exp(.00022*t+.009*np.sin(t/8)+.003*np.sin(t/2))
    for values,low,rebounded in ((market_values,.94,.963),(industry_values,.88,.910)):
        pre=values[-46]
        values[-45:-13]=np.linspace(pre,pre*low,32)
        values[-13:]=np.linspace(values[-14],pre*rebounded,13)
    market = pd.DataFrame({"Close":market_values},index=idx)
    market.attrs["price_kind"] = "adjusted_close"
    industry = pd.Series(industry_values,index=idx)
    return a, market, industry


# Exact round-trippable JSON decimals produced by the original fictional generator.
# This is a raw input fixture, never a recorded provider/issuer data set.
FICTIONAL_INPUT_SHA256 = "f0ce4d8403f08dab508c88340ad34aa813d54896e1537fb288ce4d3dfff7993a"


def _frozen_inputs():
    raw = Path(__file__).with_name("showcase_fictional_inputs.json").read_bytes()
    if sha256(raw).hexdigest() != FICTIONAL_INPUT_SHA256:
        raise ValueError("Frozen fictional input bytes changed")
    result = json.loads(raw)
    if result["schema"] != "fictional-showcase-raw-v1":
        raise ValueError("Unexpected fictional input schema")
    return result


def _fictional_prices():
    frozen = _frozen_inputs()
    idx = _calendar("XNYS").sessions_in_range("2022-01-03", DATE)
    if [str(d.date()) for d in idx] != frozen["dates"]:
        raise ValueError("Fictional input session calendar changed")
    t = np.arange(len(idx))
    price = np.array(frozen["stock"], dtype=np.float64)
    a = pd.DataFrame({k:price for k in ("Open","High","Low","Close","Adj Close")},index=idx)
    a["Volume"] = 1_000_000 + (t%7)*20_000
    a["Stock Splits"] = 0.0
    a.attrs["adjusted_close_source"] = "provider"
    market = pd.DataFrame({"Close":np.array(frozen["market"], dtype=np.float64)},index=idx)
    market.attrs["price_kind"] = "adjusted_close"
    industry = pd.Series(np.array(frozen["industry"], dtype=np.float64),index=idx)
    return a, market, industry


def _annual():
    m=1_000_000
    columns=pd.to_datetime(["2025-12-31","2024-12-31"])
    table=lambda rows:pd.DataFrame({k:[x*m for x in v] for k,v in rows.items()},index=columns).T
    return (
        table({"Total Revenue":[2400,2150],"Operating Income":[432,344],"Net Income":[330,258]}),
        table({"Total Assets":[2800,2500],"Total Debt":[650,700],"Current Assets":[1100,990],
               "Current Liabilities":[600,580],"Stockholders Equity":[1650,1450]}),
        table({"Operating Cash Flow":[470,405],"Capital Expenditure":[-150,-145]})
    )


def _filings():
    """Fictional SEC-format inputs; no SEC issuer or link is asserted."""
    m=1_000_000
    f={}
    quarter="0000000000-26-000001"
    annual="0000000000-26-000002"
    def item(start,end,filed,acc,form,value):
        return dict(start=start,end=end,filed=filed,accn=acc,form=form,val=value*m)
    def flow(tag,current,prior,fy):
        f[tag]={"units":{"USD":[item("2026-01-01","2026-09-30","2026-10-20",quarter,"10-Q",current),
            item("2025-01-01","2025-09-30","2026-10-20",quarter,"10-Q",prior),
            item("2025-01-01","2025-12-31","2026-02-20",annual,"10-K",fy)]}}
    flow("RevenueFromContractWithCustomerExcludingAssessedTax",2000,1750,2400)
    flow("OperatingIncomeLoss",390,310,432)
    flow("NetIncomeLoss",290,237,330)
    flow("NetCashProvidedByUsedInOperatingActivities",380,335,470)
    flow("PaymentsToAcquirePropertyPlantAndEquipment",115,110,150)
    for tag,val in (("Assets",3050),("Liabilities",1200)):
        f[tag]={"units":{"USD":[dict(end="2026-09-30",filed="2026-10-20",accn=quarter,form="10-Q",val=val*m)]}}
    return {"facts":{"us-gaap":f}}


def _quote(symbol, price, trailing, forward, info):
    close_time=_calendar("XNYS").session_close(DATE).timestamp()
    profile={**info,"symbol":symbol,"shortName":symbol,"quoteType":"EQUITY",
        "currency":"USD","financialCurrency":"USD","regularMarketPrice":price,"regularMarketTime":close_time,
        "trailingPE":trailing,"forwardPE":forward,"trailingEps":price/trailing,"forwardEps":price/forward}
    return valuation_quote(profile,symbol,DATE,GENERATED,price)


def showcase_inputs():
    a, market, industry=_fictional_prices()
    price=float(a["Close"].iloc[-1])
    last=float(a["Close"].iloc[-2])
    info={"sector":"Technology","industry":"Scientific instruments","financialCurrency":"USD"}
    annual=_annual()
    health=analyze_financial_health(info,*annual,instrument_scope="full_equity",as_of=date.fromisoformat(DATE))
    assert health["status"]=="complete" and health["checks_available"]==8
    target=_quote(SYMBOL,price,24.0,19.0,info)
    peers={s:_quote(s,80.+n*9,tr,fw,info) for n,(s,tr,fw) in enumerate(zip(PEERS,(27.,32.,29.,31.),(22.,25.,23.,24.)))}
    # Inject a fictional reference group ONLY while generating this offline fixture.
    # The production named economic reference universe remains unchanged.
    with patch.dict(GROUPS,{"fictional_instruments":("Fictional instrument-company peers",PEERS,"Fictional peers; not actual securities or vendor quotes.")}):
        valuation=compare_valuation(target,peers,"fictional_instruments",business_aware=True)
    # Construct a historical reported-EPS series whose latest four values sum to
    # the current trailing EPS. It exercises the full 36-month reference calculation.
    # Align to quarterly release months February, May, August and November.
    dates=pd.DatetimeIndex([pd.Timestamp(year=y,month=m,day=15,tz="America/New_York")
        for y in range(2021,2027) for m in (2,5,8,11)])
    eps=float(target["trailing_eps"])
    # Original EPS construction: linspace(eps*.15, eps*.25, len(dates));
    # final four values eps/4. Freeze that raw input for exact replay.
    values=np.array(_frozen_inputs()["reported_eps"], dtype=np.float64)
    events=pd.DataFrame({"Reported EPS":values},index=dates)
    history=self_valuation(target,a,events,GENERATED,live_comparison=True)
    history["source"]="Synthetic reported EPS events and fictional USD closes"
    history["note"]="Illustrative reconstructed trailing P/E using generated earnings events; no actual issuer or historical forecast."
    from src.analyst_targets import target_series
    policy={f"Demo Research {n}":(weight,()) for n,weight in enumerate([1.25,1.25,.75,.75],1)}
    calls=[dict(firm=firm, date=f"2026-{month:02d}-10",currency="USD",
                target=round(price*(1.04+index*.04+(month-7)*.01),2))
           for index,firm in enumerate(policy) for month in range(7,13)]
    valuation["analyst_targets"]=target_series(calls,SYMBOL,DATE,price,[],GENERATED,
        source="Fictional research firms",policy=policy)
    from src.analyst_intelligence import target_intelligence, annual_expectations, assemble
    synthetic_targets=target_intelligence(calls+[
        {"firm":"Demo Research 5","date":"2026-12-15","currency":"USD","target":None,"withdrawn":True}
        ],session=DATE,spot=price)
    synthetic_targets.update(close=price,source="Fictional research firms",retrieved_at=GENERATED)
    synthetic_eps=annual_expectations({"defaultMethodology":"nongaap","trend":[
        {"period":"0y","endDate":"2026-12-31","earningsEstimate":{"avg":4., "numberOfAnalysts":4,"earningsCurrency":"USD"}},
        {"period":"+1y","endDate":"2027-12-31","earningsEstimate":{"avg":4.60,"numberOfAnalysts":3,"earningsCurrency":"USD"},
         "epsTrend":{"current":4.60,"7daysAgo":4.55,"30daysAgo":4.50,"60daysAgo":4.65,"90daysAgo":4.80,"epsTrendCurrency":"USD"}}]},retrieved_at=GENERATED)
    synthetic_eps.update(source="Fictional earnings estimates",diagnostics={
        "kind":"missing_eps_metadata","message":"Fictional EPS observations omit a verified share basis.",
        "missing_eps_metadata":["0y.share_basis","+1y.share_basis"],
        "market_multiple_reason":"Next-fiscal-year P/E withheld: no trusted quote share basis is available for comparison with the EPS share basis."})
    valuation["analyst_intelligence"]=assemble(ticker=SYMBOL,session=DATE,generation=GENERATED,
        targets=synthetic_targets,expectations=synthetic_eps)
    valuation.update(self_history=history,research_generation=GENERATED,market_as_of=DATE)
    assert valuation["status"]=="complete" and history["status"]=="available", (valuation["status"],history["reason"])
    spine={"version":"synthetic-showcase-v1","prepared_at":GENERATED,
        "completed_market_date":DATE,"expected_completed_date":DATE,"market_status":"current","calendar":"XNYS",
        "latest_row_partial":False,"history_integrity":{"status":"verified","completed_rows_checked":252,
          "invalid_native_rows":0,"missing_scheduled_sessions":0,"adjusted_complete":True},
        "reference_status":"matched","reference_completed_dates":{"market":DATE,"industry":DATE},
        "policy":"All inputs are fictional, deterministic and generated offline; no market-data provider was contacted.",
        "sources":[{"name":name,"provider":"Synthetic showcase generator","basis":basis,"observation":obs,
          "retrieved_at":GENERATED,"status":"synthetic","currency":"USD","observations":count}
          for name,basis,obs,count in [
           ("Fictional daily bars","Generated USD native and adjusted closes",DATE,len(a)),
           ("Fictional SPY reference","Generated SPY-equivalent adjusted closes",DATE,len(market)),
           ("Fictional industry reference","Generated DEMO-IND adjusted closes",DATE,len(industry)),
           ("Fictional company profile","Generated same-date per-share profile inputs",DATE,1),
           ("Fictional annual statements","Generated annual reporting periods","2025-12-31",2),
           ("Fictional valuation references","Generated same-date per-share inputs",DATE,len(PEERS)+1),
           ("Fictional reported earnings events","Generated quarterly earnings observations","2026-11-15",len(dates)),
           ("Fictional filing-format facts","Generated prior-filed period inputs","2026-09-30",3)]]}
    timeline={}
    core=compute_market(a,{"SPY":market},spine,instrument_scope="full_equity",currency="USD",presentation=timeline)
    old=compute_entry_context(a,spine,ticker=SYMBOL,instrument_scope="full_equity",currency="USD")
    ratings=risk_grade_reconciliation(spine,old)
    assert ratings["risk"]["grade"] is not None
    p={"ticker":SYMBOL,"name":"Illustrative Instruments","sector":info["sector"],"industry":info["industry"],
        "quote_currency":"USD","instrument_scope":"full_equity","quote_type":"EQUITY","is_etf":False,
        "fetched_at":GENERATED,"expires_at":GENERATED,"as_of":DATE,"price":price,"change":price/last-1,
        "data_mode":"synthetic_demo","data_spine":spine,"financial_health":health,
        "valuation_target":target,"second_gate_market":core,"risk_reconciliation":ratings,
        "market_presentation":{"version":"workbench-presentation-v1","ticker":SYMBOL,"research_generation":GENERATED,"as_of":DATE,"timeline":timeline,"risk_explanation":None},
        "price_history":[{"date":str(d.date()),"close":float(row["Close"]),"adjusted_close":float(row["Adj Close"]),
          "volume":int(row["Volume"]),"completed":True} for d,row in a.iterrows()]}
    relative={"ticker":SYMBOL,"date":DATE,"status":"observed","benchmark":"DEMO-IND",
        "market":industry_excess(a["Adj Close"],industry,DATE),
        "data_spine":{"research_prepared_at":GENERATED,"market_sources":[
            {"ticker":SYMBOL,"observation":DATE,"retrieved_at":GENERATED,"basis":"fictional adjusted close"},
            {"ticker":"DEMO-IND","observation":DATE,"retrieved_at":GENERATED,"basis":"fictional adjusted close"}]},
        "reference_detail":{"group_label":"Fictional instrument-company industry","proxy_scope":"Synthetic industry reference",
            "caveat":"Neither the industry path nor the market reference represents actual ETF prices."}}
    filed=filed_period(_filings(),currency="USD",scope="operating_company",cutoff=DATE)
    assert filed["status"]=="observed",filed["reason"]
    filed.update(ticker=SYMBOL,research_generation=GENERATED,source=None,
        note="Fictional dated filing-format facts, processed by the ordinary period bridge. No actual regulator filing.")
    model=business_model_context(p)  # general operating company: specialized model-specific adapter not applicable
    return p, relative, valuation, filed, model


def build_showcase():
    p,relative,valuation,filed,model=showcase_inputs()
    from src.research_evidence import company_readout
    valuation["company_readout"]=company_readout(p,valuation)
    core=build_evidence(p)
    evidence=build_evidence(p,relative=relative,valuation=valuation,filed=filed,business_model=model,detail_requested=True)
    factors=registry()
    briefs={k:brief(evidence,k) for k in CONTEXTS}
    passport=attach_passport(evidence,core,briefs,factors,data_mode="synthetic_demo")
    bundle={"evidence":evidence,"brief":briefs["entry"],"briefs":briefs,"factor_registry":factors,"passport":passport}
    assert evidence["market"]["current"]["risk"]["grade"] is not None
    assert evidence["relative"]["status"]=="observed" and evidence["valuation"]["references"]["history"]["class"]!="unknown"
    # Sidecar supplies the exact fixture inputs for the existing browser workbench.
    return bundle, {"research":p,"valuation":valuation}


def write_showcase():
    bundle,sidecar=build_showcase()
    dest=ROOT/"moonlit_sdk"/"fixtures"
    (dest/"showcase.json").write_text(json.dumps(bundle,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    (dest/"showcase_workbench.json").write_text(json.dumps(sidecar,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    return bundle

if __name__=="__main__":
    print(write_showcase()["evidence"]["evidence_id"])
