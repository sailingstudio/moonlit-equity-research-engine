"""Optional named-industry context with exact completed-session source receipts."""
from __future__ import annotations
import pandas as pd
from server.serialization import json_value
from server.research_service import research_payload, revalidate_market_date
from src.data_provider import normalize_ticker
from src.data_spine import ttl_lru_cache, PRICE_TTL
from src.market_hours import latest_daily_volume_context, exact_xnys_sessions
from src.entry_context import completed_date_prefix, current_stock_evidence
from src.price_history import fetch_batch_price_history
from src.relative_evidence import VERSION,reference_for,industry_excess
from src.model_identity import INSTRUMENT_SCOPE_EQUITY
from src.business_model import live_reference

@ttl_lru_cache(maxsize=32,ttl_seconds=PRICE_TTL,valid=lambda v: bool(v))
def reference_prices(symbol:str|None,session_key:str|None=None)->dict[str,pd.Series]:
    if not symbol or not session_key:return {}
    context=latest_daily_volume_context(pd.DatetimeIndex([session_key]))
    if context.get("calendar")!="XNYS" or context.get("expected_completed_date")!=session_key:return {}
    try:
        batch=fetch_batch_price_history((symbol,),benchmark_ticker=None,period="2y",min_observations=20,completed_session=session_key)
        if symbol not in batch.coverage.loc[batch.coverage.price_kind.eq("adjusted_close"),"ticker"].tolist():return {}
        s=completed_date_prefix(batch.series_by_ticker[symbol],session_key)
        exact_xnys_sessions(s.index,session_key,20)
        s.attrs.update(price_kind="adjusted_close", ticker=symbol)
        s.attrs["retrieved_at"]=batch.provenance.get("retrieved_at")
        return {symbol:s}
    except (ValueError,TypeError,IndexError,KeyError,ImportError,OverflowError,AttributeError):return {}
    except Exception:return {}

def relative_payload(ticker:str)->dict:
    t=normalize_ticker(ticker)
    return relative_for_snapshot(t,revalidate_market_date(research_payload(t)))

def relative_for_snapshot(ticker:str,p:dict)->dict:
    t=normalize_ticker(ticker)
    return _relative_payload(t,p.get("fetched_at","unverified"),p)

@ttl_lru_cache(maxsize=32,ttl_seconds=PRICE_TTL,valid=lambda v:v.get("status")=="observed",key_fn=lambda a:(a["ticker"],a["generation"]))
def _relative_payload(ticker:str,generation:str,p:dict)->dict:
    t=normalize_ticker(ticker)
    out={"version":VERSION,"live_data_contract":"moonlit-relative-xnys-20-close-v1","ticker":t,"status":"unavailable",
         "date":None,"reason":"","benchmark":None,"market":None,"data_spine":{"research_prepared_at":p.get("fetched_at"),"market_sources":[]}}
    if p.get("instrument_scope")!=INSTRUMENT_SCOPE_EQUITY or p.get("quote_currency")!="USD":
        return {**out,"reason":"USD-listed individual equities required."}
    detail=live_reference({**p,"ticker":t})
    symbol=detail["proxy"] if detail else reference_for(p)
    # Named peers are relevant to valuation, not a second selection vote or breadth measure.
    if detail:detail={k:v for k,v in detail.items() if k not in ("peers","alternative_note")}
    out.update(benchmark=symbol,reference_detail=detail)
    spine=p.get("data_spine") or {};day=spine.get("completed_market_date")
    if spine.get("calendar")!="XNYS" or not current_stock_evidence(spine,day):
        return {**out,"reason":"Current verified XNYS completed stock session is required."}
    out["date"]=day
    if not symbol:return {**out,"reason":"No named industry or sector price proxy for this security."}
    try:
        f=completed_date_prefix(pd.DataFrame(p.get("price_history",[])).set_index("date"),day)
        f=f.loc[f.completed.eq(True)]
        exact_xnys_sessions(f.index,day,20)
        ref=reference_prices(symbol,day).get(symbol)
        if ref is None:return {**out,"reason":"Adjusted named proxy reference unavailable."}
        m=industry_excess(f.adjusted_close,ref,day)
    except (ValueError,KeyError,TypeError,IndexError,ImportError,OverflowError,AttributeError):
        return {**out,"reason":"Exact 20-session completed stock and proxy comparison unavailable."}
    status=m["relative_method"]["industry_excess"]["status"]
    out["market"]=m
    out["data_spine"]["market_sources"]=[{"ticker":symbol,"observation":ref.index[-1].date().isoformat(),
        "retrieved_at":ref.attrs.get("retrieved_at"),"basis":"adjusted_close"}]
    out.update(status=status,reason=m["relative_method"]["industry_excess"]["reason"])
    from src.native_tracking import enabled as native_tracking_enabled, readout as native_tracking_readout
    if native_tracking_enabled():
        out["industry_tracking"]=native_tracking_readout(p,symbol,ref)
    return json_value(out)

relative_payload.cache_clear=_relative_payload.cache_clear
