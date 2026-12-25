"""On-demand same-date peer and self-history valuation, separate from core I/O."""
from __future__ import annotations

import yfinance as yf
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


def valuation_payload(ticker:str)->dict:
    ticker=normalize_ticker(ticker)
    p=revalidate_market_date(research_payload(ticker))
    return valuation_for_snapshot(ticker,p)

def valuation_for_snapshot(ticker:str,p:dict)->dict:
    ticker=normalize_ticker(ticker)
    spine=p.get("data_spine") or {}
    result=_valuation_payload(ticker,p.get("fetched_at","unverified"),spine.get("expected_completed_date"),p)
    # Bind the asynchronous interpretation to the exact stock generation.
    return {**result,"research_generation":p.get("fetched_at"),"market_as_of":spine.get("expected_completed_date")}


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
    historical=source_task(own_reference,ticker,session,t) if t.get("trailing") is not None else None
    groups={**GROUPS,**EXTRA_GROUPS}
    tasks={s:source_task(peer_quote,s,session) for s in peer_members(groups[group][1],ticker)} if group else {}
    result={}
    for s,task in tasks.items():
        try:result[s]=task.result()
        except Exception:result[s]={"ticker":s,"status":"unavailable","reason":"Reference read failed."}
    try:history=historical.result() if historical else empty_history("Positive validated current trailing P/E unavailable.",live_comparison=True)
    except Exception:history=empty_history("Historical reference read failed.",live_comparison=True)
    return _result(t,result,group,history)
