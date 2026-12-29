from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import os
import pandas as pd
from src.range_risk import attach_outlook
import numpy as np
from src.market_evidence import compute_market as compute_market_evidence, unavailable_market as unavailable_market_evidence
from src.yahoo_transport import yahoo_history

from server.serialization import json_value
from src.data_spine import (ttl_lru_cache, source_task, evidence_source, utc_now, VERSION as SPINE_VERSION, RESEARCH_TTL, mark_progress, refresh_requested)
from src.completed_bar_cache import cache_enabled
from src.data_provider import fetch_stock_data, normalize_ticker, price_control_metadata, profile_symbol_conflict
from src.financial_health import analyze_financial_health
from src.valuation_reference import valuation_quote
from src.risk_reconciliation import risk_grade_reconciliation
from src.entry_context import compute_entry_context, native_ohlcv_valid
from src.market_hours import latest_daily_volume_context, recent_session_gaps, exact_xnys_sessions
from src.model_identity import (
    INSTRUMENT_SCOPE_EQUITY,
    INSTRUMENT_SCOPE_ETF,
    INSTRUMENT_SCOPE_UNCLASSIFIED,
    model_identity,
)
from src.price_history import fetch_batch_price_history


def _finite_value(value: Any) -> float | None:
    try:
        number = float(value)
        return number if np.isfinite(number) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _series_return(indicators: pd.DataFrame, days: int) -> float | None:
    if len(indicators) <= days:
        return None
    previous = float(indicators["Close"].iloc[-days - 1])
    return float(indicators["Close"].iloc[-1] / previous - 1) if previous else None


@ttl_lru_cache(maxsize=8, ttl_seconds=300, valid=lambda v: "SPY" in v and not v["SPY"].empty)
def _benchmark_snapshot(period: str, session_key:str|None) -> dict[str, pd.DataFrame]:
    if not session_key:
        return {"SPY": pd.DataFrame()}
    try:
        batch = fetch_batch_price_history(("SPY",), benchmark_ticker=None, period=period, min_observations=2, completed_session=session_key)
    except Exception:
        return {"SPY": pd.DataFrame()}
    frames = {}
    for ticker, series in batch.security_histories.items():
        frame = pd.DataFrame({"Close": series}) if not series.empty else pd.DataFrame()
        rows = batch.coverage.loc[batch.coverage["ticker"].eq(ticker), "price_kind"]
        frame.attrs["price_kind"] = str(rows.iloc[0]) if not rows.empty else "unknown"
        frame.attrs["retrieved_at"] = batch.provenance.get("retrieved_at")
        frames[ticker] = frame
    return frames


def us_session_key()->str|None:
    return latest_daily_volume_context(pd.DatetimeIndex([datetime.now(timezone.utc).date()])).get("expected_completed_date")

def _benchmarks(period:str)->dict[str,pd.DataFrame]:
    # A new scheduled completed US session creates a new cache key even if
    # the old time-based entry has not yet expired.
    return _benchmark_snapshot(period,us_session_key())

_benchmarks.cache_clear=_benchmark_snapshot.cache_clear
_benchmarks.cache_info=_benchmark_snapshot.cache_info


def _instrument_scope(info: dict[str, Any]) -> tuple[str, str]:
    quote_type = str(info.get("quoteType") or info.get("typeDisp") or "").strip().upper()
    if "ETF" in quote_type or "MUTUAL" in quote_type or "FUND" in quote_type:
        return INSTRUMENT_SCOPE_ETF, quote_type or "FUND"
    if quote_type in {"EQUITY", "COMMON STOCK", "STOCK"}:
        return INSTRUMENT_SCOPE_EQUITY, quote_type
    return INSTRUMENT_SCOPE_UNCLASSIFIED, quote_type or "UNKNOWN"


def _price_rows(prices: pd.DataFrame, volume_context: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Chart transport: preserve missing native and adjusted values.
    Native closes are kept apart from provider-adjusted prices."""
    rows = []
    start = max(0, len(prices)-365)
    completed_end = len(prices)-1
    if volume_context and volume_context.get("is_intraday_volume"):
        completed_end = int(volume_context.get("scoring_row_position", completed_end-1))
        if completed_end == len(prices)-1: completed_end=-1
    adjusted_verified = prices.attrs.get("adjusted_close_source") == "provider"
    for position, (index, row) in enumerate(prices.iloc[start:].iterrows(), start):
        def value(key: str, minimum_rows: int = 1) -> float | None:
            return _finite_value(row.get(key)) if position+1 >= minimum_rows else None
        native_open, native_close, adj_close = value("Open"), value("Close"), value("Adj Close")
        adjusted_open = (native_open * adj_close / native_close if adjusted_verified and all(v is not None and v > 0 for v in (native_open, native_close, adj_close)) else None)
        rows.append({
            "date": pd.Timestamp(index).date().isoformat(),
            "adjusted_open": _finite_value(adjusted_open),
            "close": value("Close"), "adjusted_close": value("Adj Close") if adjusted_verified else None,
            "volume": value("Volume"), "completed": position <= completed_end,
        })
    return rows


@ttl_lru_cache(maxsize=64, ttl_seconds=300, valid=lambda v: bool(v.get("points")))
def intraday_price_payload(ticker: str) -> dict[str, Any]:
    """Return a separately cached five-minute trend for the quote rail."""
    symbol = normalize_ticker(ticker)
    empty = {
        "ticker": symbol,
        "interval": "5m",
        "as_of": None,
        "price": None,
        "change": None,
        "points": [],
        "source": "Yahoo Finance · 5-minute native Close",
        "retrieved_at": None,
    }
    if not symbol:
        return empty
    try:
        frame = yahoo_history(symbol, period="5d", interval="5m")
    except Exception:
        return empty
    if frame is None or frame.empty:
        return empty
    if isinstance(frame.columns, pd.MultiIndex):
        for level in range(frame.columns.nlevels):
            if symbol in frame.columns.get_level_values(level):
                frame = frame.xs(symbol, axis=1, level=level, drop_level=True)
                break
        if isinstance(frame.columns, pd.MultiIndex):
            frame = frame.copy()
            frame.columns = frame.columns.get_level_values(0)
    close = frame.get("Close")
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    if close is None:
        return empty
    close = pd.to_numeric(close, errors="coerce").dropna()
    close = close[close > 0]
    if close.empty:
        return empty

    if close.index.tz is None or close.index.has_duplicates:
        return empty
    close=close.sort_index()
    session_dates = pd.Index([pd.Timestamp(index).date() for index in close.index])
    latest_session = session_dates[-1]
    latest_close = close[session_dates == latest_session].tail(96)
    earlier_sessions = close[session_dates < latest_session]
    previous_close = float(earlier_sessions.iloc[-1]) if not earlier_sessions.empty else None
    price = float(latest_close.iloc[-1])
    change = round(price / previous_close - 1, 8) if previous_close else None
    points = [{"time": pd.Timestamp(index).isoformat(), "price": float(value)} for index, value in latest_close.items()]
    return {
        **empty,
        "as_of": points[-1]["time"] if points else None,
        "price": price,
        "change": change,
        "points": points,
        "retrieved_at": utc_now(),
    }


def _spine_manifest(data, benchmarks, context, fetched_at, period):
    """Source receipts are independent of interpretation/model scores."""
    p = data.prices
    receipts = getattr(data, "provenance", {}) or {}
    currency = data.info.get("currency")
    def receipt(key, frame, title, basis, currency=None):
        r = receipts.get(key, {})
        if key == "prices":
            obs = p.index[-1].date().isoformat() if not p.empty else None
        elif key == "profile":
            obs = None  # Yahoo profile is a current snapshot, not date-stamped fiscal evidence.
        else:
            usable_columns=frame.columns[frame.apply(lambda col:pd.to_numeric(col,errors="coerce").notna().any())] if not frame.empty else []
            dates = pd.to_datetime(usable_columns, errors="coerce")
            dates = [d.date().isoformat() for d in dates if not pd.isna(d)]
            obs = max(dates) if dates else None
        available = bool(data.info) if key == "profile" else not frame.empty if key=="prices" else bool(obs)
        applicable=key in {"prices","profile"} or str(data.info.get("quoteType","")).upper() not in {"ETF","MUTUALFUND"}
        return evidence_source(name=title,provider=r.get("provider","Yahoo Finance"),
            basis=basis,retrieved_at=r.get("retrieved_at") if available else None, observation=obs,
            status=("available" if available else "unavailable" if applicable else "not_applicable"),currency=currency,
            observations=(len(frame) if key=="prices" else None),note=r.get("note"))
    sources = [
        receipt("prices",p,"Daily prices",p.attrs.get("adjusted_close_source","unknown")+" · native Close / independent adjusted Close",currency),
        receipt("profile",p,"Company profile","Provider snapshot; effective time not verified",currency),
        receipt("financials",data.financials,"Income statement","Annual fiscal period; not filing date",data.info.get("financialCurrency")),
        receipt("balance_sheet",data.balance_sheet,"Balance sheet","Annual fiscal period; not filing date",data.info.get("financialCurrency")),
        receipt("cashflow",data.cashflow,"Cash flow","Annual fiscal period; not filing date",data.info.get("financialCurrency")),
    ]
    for ticker in ("SPY",):
        frame=benchmarks.get(ticker,pd.DataFrame())
        sources.append(evidence_source(name=ticker+" reference",provider="Yahoo Finance isolated per-symbol history",
            basis=frame.attrs.get("price_kind","unknown"),retrieved_at=frame.attrs.get("retrieved_at") if not frame.empty else None,
            observation=frame.index[-1].date().isoformat() if not frame.empty else None,
            status="available" if not frame.empty else "unavailable",currency="USD",observations=len(frame)))
    completed_pos=context.get("scoring_row_position",len(p)-1)
    complete = None if (context.get("is_intraday_volume") and (len(p)<2 or completed_pos==len(p)-1)) else p.index[completed_pos].date().isoformat()
    finished=p.iloc[:completed_pos+1].tail(252) if complete else p.iloc[:0]
    fields=["Open","High","Low","Close","Volume"]
    native=finished.reindex(columns=fields)
    invalid=int((~native_ohlcv_valid(native)).sum())
    adj=pd.to_numeric(finished.get("Adj Close",pd.Series(dtype=float)),errors="coerce")
    adjusted_complete=bool(len(finished) and p.attrs.get("adjusted_close_source")=="provider" and len(adj)==len(finished) and np.isfinite(adj).all() and (adj>0).all())
    gaps=recent_session_gaps(finished.index,context.get("calendar"),limit=252)
    exact_prefix=False
    if complete and context.get("calendar")=="XNYS":
        try:
            exact_xnys_sessions(finished.index,complete,len(finished))
            exact_prefix=True
        except (ValueError,TypeError,KeyError,IndexError,ImportError,OverflowError):
            pass
    elif context.get("calendar") not in (None,"unverified"):
        # Non-XNYS price-only displays retain their existing calendar-gap check;
        # the USD individual-stock exact claim contract is XNYS only.
        exact_prefix=gaps==0
    integrity={"completed_rows_checked":len(finished),"invalid_native_rows":invalid,"adjusted_complete":adjusted_complete,"missing_scheduled_sessions":gaps,
               "status":"verified" if len(finished)>=200 and invalid==0 and adjusted_complete and gaps==0 and exact_prefix else "limited"}
    if integrity["status"]!="verified":
        sources[0]["status"]="limited"
        sources[0]["note"]="Recent completed OHLCV (including native high/low bounds), adjusted basis, calendar or history coverage is incomplete."
    expected=context.get("expected_completed_date")
    reference_dates={}
    for t in ("SPY",):
        f=benchmarks.get(t,pd.DataFrame())
        c=latest_daily_volume_context(f.index)
        pos=c.get("scoring_row_position",len(f)-1)
        reference_dates[t]=f.index[pos].date().isoformat() if len(f) and not (c.get("is_intraday_volume") and pos==len(f)-1) else None
    reference_status="aligned" if complete and all(d==complete for d in reference_dates.values()) else "unmatched"
    state=("unverified" if not expected or not complete else "current" if complete==expected else "behind" if complete<expected else "unverified")
    return {"version":SPINE_VERSION,"prepared_at":fetched_at.isoformat(timespec="seconds"),
        "period":period,"completed_market_date":complete,"expected_completed_date":expected,
        "calendar":context.get("calendar","unverified"),"exchange_timezone":data.info.get("exchangeTimezoneName"),"market_status":state,
        "latest_row_partial":bool(context.get("is_intraday_volume")), "sources":sources,
        "reference_status":reference_status,"reference_completed_dates":reference_dates,"history_integrity":integrity,
        "policy":"No stale-on-error substitution. Retrieval time is not the market observation time."}


def revalidate_market_date(payload:dict)->dict:
    spine=dict(payload.get("data_spine") or {})
    if not spine or not spine.get("completed_market_date"):
        return payload
    context=latest_daily_volume_context(pd.DatetimeIndex([spine["completed_market_date"]]),
                                        exchange_timezone=spine.get("exchange_timezone"))
    expected=context.get("expected_completed_date")
    spine["expected_completed_date"]=expected
    spine["market_status"]="unverified" if not expected else "current" if spine["completed_market_date"]==expected else "behind" if spine["completed_market_date"]<expected else "unverified"
    result={**payload,"data_spine":spine,"risk_reconciliation":risk_grade_reconciliation(spine,payload.get("price_setup"))}
    if spine["market_status"]!="current" and "second_gate_market" in payload:
        result["second_gate_market"]=unavailable_market_evidence(spine,reason="A newer completed session is expected or the exchange date is unverified.")
        result.pop("market_presentation",None)
    if spine["market_status"]!="current":
        availability=payload.get("availability") or {}
        result["availability"]={**availability,"status":"limited","reasons":[*availability.get("reasons",[]),"Current completed session not verified."]}
    return result


@ttl_lru_cache(maxsize=24, ttl_seconds=RESEARCH_TTL, valid=lambda v: v.get("availability",{}).get("status") == "complete" or v.get("is_etf") is True, key_fn=lambda a:(a["ticker"],a["period"],us_session_key()), refresh_barrier=lambda force,a:cache_enabled() and (force if a["completed_cache_refresh"] is None else a["completed_cache_refresh"]))
def research_payload(ticker: str, period: str = "5y", *, completed_cache_refresh: bool | None=None) -> dict[str, Any]:
    symbol=normalize_ticker(ticker)
    mark_progress(symbol,"sources")
    try:
        result=_build_research_payload(symbol,period,completed_cache_refresh=completed_cache_refresh)
    except Exception:
        mark_progress(symbol,"failed")
        raise
    mark_progress(symbol,"prepared")
    if not (result.get("availability",{}).get("status")=="complete" or result.get("is_etf") is True):
        result["expires_at"]=(datetime.now(timezone.utc)+timedelta(seconds=45)).isoformat()
    return result


def _build_research_payload(ticker: str, period: str, *, completed_cache_refresh: bool | None=None) -> dict[str, Any]:
    symbol = normalize_ticker(ticker)
    # Every new research generation re-requests target data; derived views
    # reuse that exact source snapshot. The shared references have their own
    # short TTL and completed-session key.
    benchmark_task = source_task(_benchmarks, period)
    # In-memory aggregate refresh and optional persistent history refresh are
    # distinct. An ordinary new generation may reuse an exact-session local
    # bar snapshot; explicit research refresh always bypasses it.
    history_options={"completed_cache_refresh":refresh_requested() if completed_cache_refresh is None else completed_cache_refresh} if cache_enabled() else {}
    data_task = source_task(fetch_stock_data, symbol, period, _refresh=True, **history_options)
    data = data_task.result()
    benchmarks = benchmark_task.result()
    fetched_at = datetime.now(timezone.utc)
    mark_progress(symbol,"computing")
    if normalize_ticker(data.ticker)!=symbol or profile_symbol_conflict(symbol,data.info):
        raise ValueError("Source security identity contradicts the requested symbol.")
    if data.prices.empty:
        raise ValueError(f"Yahoo Finance returned no usable price history for {symbol}.")
    indicators = data.prices
    scope, quote_type = _instrument_scope(data.info)
    is_etf = scope == INSTRUMENT_SCOPE_ETF
    volume_context = latest_daily_volume_context(indicators.index, exchange_timezone=data.info.get("exchangeTimezoneName"))
    price_controls = price_control_metadata(data.prices)
    latest = indicators.iloc[-1]
    identity = model_identity(period=period, instrument_scope=scope)
    spine = _spine_manifest(data, benchmarks, volume_context, fetched_at, period)
    health = analyze_financial_health(data.info,data.financials,data.balance_sheet,data.cashflow,instrument_scope=scope,as_of=fetched_at.date())
    price_setup=compute_entry_context(data.prices,spine,ticker=symbol,instrument_scope=scope,currency=data.info.get("currency"))
    expected=spine.get("expected_completed_date")
    pos=int(volume_context.get("scoring_row_position",len(data.prices)-1))
    matched_native_bar=(spine.get("market_status")=="current" and len(data.prices)>0 and
                        bool(native_ohlcv_valid(data.prices.iloc[pos:pos+1]).all()))
    completed_close=float(data.prices["Close"].iloc[pos]) if matched_native_bar else None
    if scope!=INSTRUMENT_SCOPE_EQUITY or str(data.info.get("sector") or "").casefold()=="real estate":
        valuation={"ticker":symbol,"status":"not_applicable","reason":"Funds, unverified securities and real estate need different valuation metrics."}
    else:
        valuation=valuation_quote(data.info,symbol,expected if matched_native_bar else None,
            (getattr(data,"provenance",{}) or {}).get("profile",{}).get("retrieved_at"),completed_close)
    timeline={};risk_explanation={}
    try:
        market_evidence=compute_market_evidence(data.prices,benchmarks,spine,instrument_scope=scope,currency=str(data.info.get("currency") or "").upper(),presentation=timeline)
    except (ValueError,KeyError,TypeError,IndexError,ArithmeticError,AttributeError,ImportError):
        market_evidence=unavailable_market_evidence(spine,reason="Verified security evidence could not be computed.")
    challenger = os.getenv("MOONLIT_RISK_CHALLENGER")
    primary = os.getenv("MOONLIT_RISK_PRIMARY", "24plus6" if challenger else "level")
    attach_outlook(
        market_evidence, data.prices, benchmarks.get("SPY"), os.getenv("MOONLIT_RISK_MODEL"),
        presentation=risk_explanation, challenger_path=challenger, primary_blend=primary=="24plus6",
    )
    common = {
        "second_gate_market":market_evidence,
        "market_presentation":{"version":"workbench-presentation-v1","ticker":symbol,"research_generation":fetched_at.isoformat(),"as_of":spine.get("completed_market_date"),"timeline":timeline or None,"risk_explanation":risk_explanation or None},
        "financial_health":health,
        "valuation_target":valuation,
        "data_spine": spine,
        "price_setup": price_setup,
        "risk_reconciliation": risk_grade_reconciliation(spine,price_setup),
        "ticker": symbol,
        "name": data.info.get("longName") or data.info.get("shortName") or symbol,
        "sector": data.info.get("sector"),
        "industry": data.info.get("industry"),
        "quote_type": quote_type,
        "is_etf": is_etf,
        "instrument_scope": scope,
        "as_of": pd.Timestamp(indicators.index[-1]).date().isoformat(),
        "fetched_at": fetched_at.isoformat(),
        "expires_at": (fetched_at + timedelta(seconds=RESEARCH_TTL)).isoformat(timespec="seconds"),
        "price": _finite_value(latest.get("Close")),
        "change": _series_return(indicators, 1),
        "model_identity": identity,
        "price_controls": price_controls,
        "price_history": _price_rows(indicators, volume_context),
        "quote_currency": str(data.info.get("currency") or "").upper() or None,
    }

    from src.native_tracking import enabled as native_tracking_enabled, prepare_basis
    if native_tracking_enabled():
        common["industry_tracking_basis"]=prepare_basis(common,data.prices,benchmarks.get("SPY"))

    reasons=[]
    if market_evidence["status"]!="observed":
        reasons.append(market_evidence["reason"] or "Current market evidence is incomplete.")
    if health.get("status")!="complete":
        reasons.append("Annual financial health evidence is incomplete or not applicable.")
    status="complete" if not reasons else "limited"
    return json_value({**common,"research_scope":scope,
        "availability":{"status":status,"reasons":reasons},
        "warnings":[*data.warnings,*reasons]})

def research_evidence_row(payload: dict[str, Any]) -> dict[str, Any]:
    """Bounded, independent current evidence only; no aggregate ranking."""
    from src.research_evidence import build_evidence
    from moonlit_sdk.verdict import interpret
    evidence=build_evidence(payload)
    verdict=interpret(evidence)
    spine=payload.get("data_spine") or {}
    current=(evidence.get("market") or {}).get("current") or {}
    risk=current.get("risk") or {}
    lifecycle=current.get("lifecycle") or {}
    health=payload.get("financial_health") or {}
    identity=payload.get("model_identity") or {}
    price=_finite_value(payload.get("price"))
    currency=payload.get("quote_currency")
    return {
        "Ticker":payload.get("ticker"),"Company":payload.get("name"),
        "Latest Price":f"{currency or 'currency unverified'} {price:,.2f}" if price is not None else "—",
        "Evidence Date":payload.get("as_of"),"market_as_of":spine.get("completed_market_date"),
        "completed_market_date":spine.get("completed_market_date"),"expected_market_date":spine.get("expected_completed_date"),
        "exchange_timezone":spine.get("exchange_timezone"),"market_data_status":spine.get("market_status"),
        "analysis_status":"complete" if payload.get("availability",{}).get("status")=="complete" else "partial",
        "coverage_scope":payload.get("instrument_scope"),"computed_at":payload.get("fetched_at"),
        "financial_health_version":health.get("version"),"financial_health_status":health.get("status"),
        "financial_health_period":health.get("period"),"financial_health_score":health.get("score"),
        "financial_health_coverage":health.get("coverage"),"financial_health_lower":health.get("lower"),
        "financial_health_upper":health.get("upper"),"timing_state":lifecycle.get("timing_state"),
        "research_summary": verdict["summary"] if verdict["status"] == "observed" else None,
        "risk_grade":risk.get("grade"),"depth126":current.get("depth126"),"rsi14":current.get("rsi14"),
        "return20":current.get("return20"),"spy_excess20":current.get("spy_excess20"),"quadrant":current.get("quadrant"),
        "spine_version":spine.get("version"),**{k:identity.get(k) for k in ("model_version","control_version","component_manifest_hash","price_basis","instrument_scope")},
    }
