"""On-demand same-date peer and self-history valuation, separate from core I/O."""
from __future__ import annotations

import yfinance as yf
import pandas as pd
from src.analyst_targets import target_series, yahoo_events, VERSION as TARGET_VERSION
from src.analyst_intelligence import target_intelligence, assemble, local_research_registry, research_event_currency_status
from server.analyst_intelligence_service import earnings_reference
from src.market_hours import _calendar
from src.research_evidence import company_readout
from src.data_provider import normalize_ticker
from src.data_spine import ttl_lru_cache, source_task, utc_now, PRICE_TTL
from src.yahoo_transport import yahoo_call, yahoo_history
from src.valuation_reference import valuation_quote, compare_valuation, group_for, GROUPS
from src.business_model import EXTRA_GROUPS, peer_members
from src.valuation_history import self_valuation, empty_history, filed_self_valuation
from server.moonlit_sec_service import companyfacts
from server.research_service import research_payload, revalidate_market_date


@ttl_lru_cache(maxsize=128,ttl_seconds=900,valid=lambda v:v.get("status") in {"available","partial"})
def peer_quote(ticker:str,session:str)->dict:
    try:
        t=yf.Ticker(ticker)
        info=dict(yahoo_call(lambda:t.info) or {})
        return valuation_quote(info,ticker,session,utc_now())
    except Exception:
        return {"ticker":ticker,"status":"unavailable","reason":"Provider peer profile unavailable."}


@ttl_lru_cache(maxsize=24,ttl_seconds=900,
               valid=lambda v:v.get("status")=="available",
               key_fn=lambda a:(a["ticker"],a["session"],a["target"].get("price"),a["target"].get("trailing_eps")))
def own_reference(ticker:str,session:str,target:dict)->dict:
    try:
        # Same provider and listing symbol, but the history call owns its own
        # data object; no shared yfinance download state or implied GAAP basis.
        t=yf.Ticker(ticker)
        prices=yahoo_history(ticker,period="5y")
        # Prefer filed USD GAAP EPS when the listing and financial currency
        # agree. Never mix this bridge with event-derived history.
        alternative=None
        if target.get("financial_currency")=="USD":
            try:
                filed=filed_self_valuation(target,prices,companyfacts(ticker),utc_now(),live_comparison=True)
                if filed["status"]=="available":return filed
                alternative=filed["reason"]
            except Exception:alternative="SEC filing reference temporarily unavailable."
        events=yahoo_call(lambda:t.get_earnings_dates(limit=32))
        result=self_valuation(target,prices,events,utc_now(),live_comparison=True)
        if alternative:result["alternate_source_reason"]=alternative
        return result
    except Exception:
        return empty_history("Historical reported EPS or native prices unavailable.",live_comparison=True)


def _analyst_references(ticker, session, target):
    missing = dict(version=TARGET_VERSION,ticker=ticker,as_of=session,status="unavailable",
                   source="Yahoo Finance via yfinance",weight=0.,reason="Firm-level targets unavailable.")
    if target.get("quote_currency") != "USD" or target.get("ticker") != ticker:
        return missing, None
    try:
        feed = yahoo_call(lambda: yf.Ticker(ticker).upgrades_downgrades)
        if feed.empty or not {"Firm","currentPriceTarget"}.issubset(feed.columns):
            return missing, None
        # A separate listing-history check guards against pre-split price targets.
        bars = yahoo_history(ticker,period="2y")
        idx = pd.DatetimeIndex(bars.index).tz_localize(None).normalize()
        actions = pd.Series(bars["Stock Splits"].to_numpy(),index=idx)
        start = (pd.Timestamp(session).to_period("M")-5).end_time.normalize()-pd.DateOffset(months=6,days=7)
        expected = _calendar("XNYS").sessions_in_range(start,session)
        actions = actions.reindex(expected)
        if actions.isna().any() or (actions<0).any():
            return {**missing,"reason":"Incomplete split coverage."}, None
        splits = [str(d.date()) for d in actions[actions>0].index]
        events = yahoo_events(feed,session)
        retrieved = utc_now()
        production = target_series(events,ticker,session,target["price"],splits,retrieved,source=missing["source"])
        try:
            research_events = research_event_currency_status(feed,session,events)
            registry = local_research_registry()
            research = target_intelligence(research_events,session=session,spot=target["price"],
                                           splits=splits,registry=registry)
            research.update(retrieved_at=retrieved, source=missing["source"], as_of=session,
                            close=target["price"], split_coverage="verified")
        except ValueError:
            research = {"status": "unavailable", "reason": "Research reference unavailable; verify the local research configuration and eligible data.",
                        "score_effect": False, "count": 0}
        except Exception:
            research = None
        return production, research
    except Exception:
        return missing, None


def analyst_reference(ticker, session, target):
    """Existing selected-firm contract, kept byte-compatible."""
    return _analyst_references(ticker,session,target)[0]


def valuation_payload(ticker:str)->dict:
    ticker=normalize_ticker(ticker)
    p=revalidate_market_date(research_payload(ticker))
    return valuation_for_snapshot(ticker,p)

def valuation_for_snapshot(ticker:str,p:dict)->dict:
    ticker=normalize_ticker(ticker)
    spine=p.get("data_spine") or {}
    result=_valuation_payload(ticker,p.get("fetched_at","unverified"),spine.get("expected_completed_date"),p)
    # Bind the asynchronous interpretation to the exact stock generation.
    bound = {**result,"research_generation":p.get("fetched_at"),"market_as_of":spine.get("expected_completed_date")}
    return {**bound,"company_readout":company_readout(p,bound)}


def _result(target,peers,group,history):
    r=compare_valuation(target,peers,group,business_aware=True)
    return {**r,"self_history":history}


@ttl_lru_cache(maxsize=32,ttl_seconds=PRICE_TTL,valid=lambda v:v.get("status")=="not_applicable" or (v.get("status") in {"complete","partial"} and (v.get("self_history") or {}).get("status")=="available"),
               key_fn=lambda a:(a["ticker"],a["generation"],a["session"]))
def _valuation_payload(ticker:str,generation:str,session:str|None,p:dict)->dict:
    t=dict(p.get("valuation_target") or {"ticker":ticker,"status":"unavailable","reason":"Target provider profile not present; refresh research."})
    if t.get("status")=="not_applicable":return _result(t,{},None,empty_history("Different valuation metric required.",live_comparison=True))
    if t.get("quote_session")!=session or (p.get("data_spine") or {}).get("market_status")!="current":
        t.update(status="unavailable",trailing=None,forward=None,reason="Latest completed quote date is unmatched; refresh research.")
    group=group_for(ticker,p.get("industry"),business_aware=True)
    if not session or t.get("status") not in {"available","partial"}:
        return _result(t,{},group,empty_history("Matched completed equity quote unavailable.",live_comparison=True))
    # The independent historical task must not wait for peer work while holding
    # a source-pool slot; bounded source tasks are all scheduled here.
    analyst=source_task(_analyst_references,ticker,session,t)
    earnings=source_task(earnings_reference,ticker,t)
    historical=source_task(own_reference,ticker,session,t) if t.get("trailing") is not None else None
    groups={**GROUPS,**EXTRA_GROUPS}
    tasks={s:source_task(peer_quote,s,session) for s in peer_members(groups[group][1],ticker)} if group else {}
    result={}
    for s,task in tasks.items():
        try:result[s]=task.result()
        except Exception:result[s]={"ticker":s,"status":"unavailable","reason":"Reference read failed."}
    try:history=historical.result() if historical else empty_history("Positive validated current trailing P/E unavailable.",live_comparison=True)
    except Exception:history=empty_history("Historical reference read failed.",live_comparison=True)
    try:
        production, research = analyst.result()
    except Exception:
        production, research = {}, None
    try:
        forward = earnings.result()
    except Exception:
        forward = None
    return {**_result(t,result,group,history),"analyst_targets":production,
            "analyst_intelligence":assemble(ticker=ticker,session=session,generation=generation,
                                             targets=research,expectations=forward)}
