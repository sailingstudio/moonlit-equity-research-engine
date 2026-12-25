from __future__ import annotations

import os
from tempfile import NamedTemporaryFile
from threading import RLock
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yfinance as yf

from src.model_identity import PRICE_BASIS
from src.evidence_store import private_data_directory, _private_file
from src.data_spine import ttl_lru_cache, RESEARCH_TTL, utc_now, refresh_requested
from src.completed_bar_cache import (cache_enabled, cache_path_token, configured_store, current_listing, listing_identity, key_at,
                                     quarantine_configured_store)
from src.yahoo_transport import yahoo_call, yahoo_history, provider_failure_note
from src.market_hours import latest_daily_volume_context, _calendar


# First-install editable local examples, not recommendations. Initializing
# the CSV makes no provider request or automatic refresh.
DEFAULT_WATCHLIST: list[dict[str,str]] = [
    {"ticker":"TSM","name":"Taiwan Semiconductor Manufacturing"},
    {"ticker":"ASML","name":"ASML Holding"},
    {"ticker":"AAPL","name":"Apple"},
    {"ticker":"PFE","name":"Pfizer"},
    {"ticker":"BN","name":"Brookfield Corporation"},
    {"ticker":"CRH","name":"CRH plc"},
]


@dataclass
class StockData:
    ticker: str
    info: dict[str, Any]
    prices: pd.DataFrame
    financials: pd.DataFrame
    balance_sheet: pd.DataFrame
    cashflow: pd.DataFrame
    warnings: list[str]
    provenance: dict[str, Any] = field(default_factory=dict)


def normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def profile_symbol_conflict(ticker:str,info:dict[str,Any])->bool:
    """An explicitly returned, different symbol contradicts the request.

    Absent/blank symbol metadata is not evidence of a conflicting identity.
    Canonical symbol resolution belongs to an explicit instrument mapping.
    """
    symbol=info.get("symbol")
    return isinstance(symbol,str) and bool(symbol.strip()) and normalize_ticker(symbol)!=normalize_ticker(ticker)


# Trusted single-process app mitigation. A public multi-worker deployment
# still requires transactional, tenant-isolated persistence.
_WATCHLIST_LOCK = RLock()


def _atomic_watchlist(path: Path, frame: pd.DataFrame) -> None:
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent,
                                prefix=".watchlist-", suffix=".tmp", delete=False) as fh:
            temporary = Path(fh.name)
            frame.to_csv(fh, index=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def ensure_data_files(base_dir: Path) -> None:
    with _WATCHLIST_LOCK:
        data_dir = private_data_directory(base_dir)
        watchlist = data_dir / "watchlist.csv"
        if not watchlist.exists():
            _atomic_watchlist(watchlist, pd.DataFrame(DEFAULT_WATCHLIST,columns=["ticker","name"]))
        else:
            _private_file(watchlist)


def load_watchlist(base_dir: Path) -> pd.DataFrame:
    with _WATCHLIST_LOCK:
        ensure_data_files(base_dir)
        path = base_dir / "data" / "watchlist.csv"
        df = pd.read_csv(path, dtype=str).fillna("")
        if "ticker" not in df.columns:
            df["ticker"] = ""
        if "name" not in df.columns:
            df["name"] = ""
        df["ticker"] = df["ticker"].map(normalize_ticker)
        df = df[df["ticker"] != ""].drop_duplicates(subset=["ticker"])
        return df[["ticker", "name"]].reset_index(drop=True)


def save_watchlist(base_dir: Path, watchlist: pd.DataFrame) -> None:
    with _WATCHLIST_LOCK:
        ensure_data_files(base_dir)
        cleaned = watchlist.copy()
        cleaned["ticker"] = cleaned["ticker"].map(normalize_ticker)
        cleaned = cleaned[cleaned["ticker"] != ""].drop_duplicates(subset=["ticker"])
        _atomic_watchlist(base_dir / "data" / "watchlist.csv", cleaned)


def add_to_watchlist(base_dir: Path, ticker: str, name: str = "") -> pd.DataFrame:
    with _WATCHLIST_LOCK:
        ticker = normalize_ticker(ticker)
        current = load_watchlist(base_dir)
        if ticker and ticker not in set(current["ticker"]):
            current = pd.concat(
                [current, pd.DataFrame([{"ticker": ticker, "name": name.strip()}])],
                ignore_index=True,
            )
            save_watchlist(base_dir, current)
        return current


def remove_from_watchlist(base_dir: Path, ticker: str) -> pd.DataFrame:
    with _WATCHLIST_LOCK:
        ticker = normalize_ticker(ticker)
        current = load_watchlist(base_dir)
        if ticker:
            current = current[current["ticker"] != ticker].reset_index(drop=True)
            save_watchlist(base_dir, current)
        return current


def _flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = [
            next((str(part) for part in col if str(part) in {"Open", "High", "Low", "Close", "Adj Close", "Volume"}), str(col[-1]))
            for col in df.columns
        ]
    return df


def _normalize_prices(raw: pd.DataFrame) -> pd.DataFrame:
    if raw is None or raw.empty:
        return pd.DataFrame()

    df = _flatten_columns(raw).copy()
    rename_map = {column: str(column).title() for column in df.columns}
    rename_map.update({"Adj close": "Adj Close"})
    df = df.rename(columns=rename_map)

    adjusted_close_source = ("provider_with_repair" if raw.attrs.get("adjusted_close_repaired") else "provider") if "Adj Close" in df.columns else "close_fallback"
    keep = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
    for column in keep:
        if column not in df.columns:
            if column == "Adj Close" and "Close" in df.columns:
                df[column] = df["Close"]
            elif column == "Volume":
                df[column] = float("nan")
            else:
                df[column] = pd.NA

    optional = [column for column in ("Dividends", "Stock Splits", "Capital Gains") if column in df.columns]
    df = df[keep + optional].dropna(subset=["Close"])
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df.loc[~df.index.isna()]
    if df.index.has_duplicates:
        raise ValueError("Duplicate exchange dates in provider history")
    import numpy as np
    for column in keep:
        values=df[column].mask(df[column].map(lambda v:isinstance(v,(bool,np.bool_))))
        df[column] = pd.to_numeric(values, errors="coerce").replace([np.inf,-np.inf],np.nan)
    df = df[df["Close"] > 0]
    df.attrs["adjusted_close_source"] = adjusted_close_source
    return df.sort_index()


def price_control_metadata(prices: pd.DataFrame) -> dict[str, Any]:
    """Return compact price/action controls without persisting another history."""
    if prices is None or prices.empty:
        return {
            "price_basis": PRICE_BASIS,
            "status": "unavailable",
            "observations": 0,
            "has_adjusted_close": False,
            "split_events": 0,
            "dividend_events": 0,
        }
    splits = pd.to_numeric(prices.get("Stock Splits", pd.Series(index=prices.index, dtype=float)), errors="coerce").fillna(0)
    dividends = pd.to_numeric(prices.get("Dividends", pd.Series(index=prices.index, dtype=float)), errors="coerce").fillna(0)
    close = pd.to_numeric(prices["Close"], errors="coerce")
    large_moves = close.pct_change().abs().ge(0.35)
    return {
        "price_basis": PRICE_BASIS,
        "status": "available",
        "observations": int(close.notna().sum()),
        "has_adjusted_close": bool(prices.attrs.get("adjusted_close_source") == "provider" and "Adj Close" in prices and pd.to_numeric(prices["Adj Close"], errors="coerce").notna().any()),
        "adjusted_close_source": prices.attrs.get("adjusted_close_source", "unknown"),
        "split_events": int(splits.ne(0).sum()),
        "dividend_events": int(dividends.ne(0).sum()),
        "large_move_events": int(large_moves.sum()),
        "latest_market_date": pd.Timestamp(prices.index[-1]).date().isoformat(),
        "action_columns_available": bool("Stock Splits" in prices.columns or "Dividends" in prices.columns),
        "note": "Yahoo Close remains the frozen incumbent scoring basis; action fields are retained and audited without duplicating history.",
    }


def _repair_latest_missing_close(
    raw: pd.DataFrame,
    info: dict[str, Any],
    warnings: list[str],
) -> pd.DataFrame:
    """Repair a closed session when Yahoo returns OHLCV with only Close missing."""
    if raw is None or raw.empty:
        return raw

    df = _flatten_columns(raw).copy()
    rename_map = {column: str(column).title() for column in df.columns}
    rename_map.update({"Adj close": "Adj Close"})
    df = df.rename(columns=rename_map)
    if "Close" not in df or pd.notna(df["Close"].iloc[-1]):
        return df

    try:
        quote_price = float(info.get("regularMarketPrice"))
        quote_time = int(info.get("regularMarketTime"))
        timezone_name = str(info.get("exchangeTimezoneName") or "America/New_York")
        market_state = str(info.get("marketState") or "").upper()
        quote_date = pd.to_datetime(quote_time, unit="s", utc=True).tz_convert(timezone_name).date()
        latest_timestamp = pd.Timestamp(df.index[-1])
        latest_date = (
            latest_timestamp.tz_convert(timezone_name).date()
            if latest_timestamp.tzinfo is not None
            else latest_timestamp.date()
        )
    except (TypeError, ValueError, KeyError):
        return df

    if market_state != "CLOSED" or quote_date != latest_date:
        return df

    low = pd.to_numeric(df.get("Low"), errors="coerce").iloc[-1] if "Low" in df else None
    high = pd.to_numeric(df.get("High"), errors="coerce").iloc[-1] if "High" in df else None
    if pd.notna(low) and quote_price < float(low) * 0.995:
        return df
    if pd.notna(high) and quote_price > float(high) * 1.005:
        return df

    df.iloc[-1, df.columns.get_loc("Close")] = quote_price
    if "Adj Close" in df and pd.isna(df["Adj Close"].iloc[-1]):
        df.iloc[-1, df.columns.get_loc("Adj Close")] = quote_price
        df.attrs["adjusted_close_repaired"] = True
    warnings.append(
        f"Yahoo's {latest_date.isoformat()} daily row lacked Close; "
        "the same-day closed regular-market quote was used."
    )
    return df


def _completed_stock_ingress(raw: pd.DataFrame, info: dict[str, Any], retrieved_at: str) -> pd.DataFrame:
    """Validate original provider date labels before legacy normalization.

    Use the *history receipt clock*, not the later profile/statements clock.
    The verified daily price history excludes partial/future bars entirely; intraday
    quote/history retrieval is independent. A later revalidation can deem
    this older receipt stale but cannot retroactively promote a partial bar.
    """
    if raw is None or raw.empty:
        return pd.DataFrame()
    from src.entry_context import completed_date_prefix, exchange_date_index
    now=datetime.fromisoformat(retrieved_at)
    if now.tzinfo is None:
        raise ValueError("Unverified history retrieval time")
    ctx=latest_daily_volume_context(pd.DatetimeIndex([now.date()]),now,
                                  exchange_timezone=info.get("exchangeTimezoneName"))
    day=ctx.get("expected_completed_date")
    if day is not None:
        prefix=completed_date_prefix(raw,day)
        if ctx.get("calendar")=="XNYS" and not prefix.empty:
            # Check *all supplied completed labels* before missing Close rows
            # can disappear during the descriptive normalization.
            calendar=_calendar("XNYS")
            if prefix.index[0]<calendar.first_session or prefix.index[-1]>calendar.last_session:
                raise ValueError("Completed dates outside covered XNYS calendar")
            grid=calendar.sessions_in_range(
                calendar.date_to_session(prefix.index[0],direction="next"),
                calendar.date_to_session(prefix.index[-1],direction="previous"))
            if len(prefix.index.difference(grid)):
                raise ValueError("Off-calendar completed provider row")
        return prefix
    # No mapped calendar: retain descriptive history only, with strict date
    # labels/order. The downstream calendar remains unverified, never current.
    idx=exchange_date_index(raw.index)
    if idx.has_duplicates or not idx.is_monotonic_increasing:
        raise ValueError("Ambiguous unverified exchange history")
    f=raw.copy();f.index=idx
    return f


def _stock_data_cache_key(args):
    base=(args["ticker"],args["period"])
    if not cache_enabled():
        return base
    try:
        key=key_at(*base,utc_now())
        return (*base,"local_completed_cache",cache_path_token(),key.session if key else None)
    except (ValueError,TypeError,ImportError,ArithmeticError):
        return (*base,"local_completed_cache",cache_path_token(),None)


@ttl_lru_cache(maxsize=32, ttl_seconds=RESEARCH_TTL, valid=lambda v: not v.prices.empty and bool(v.info) and (str(v.info.get("quoteType","")).upper()!="EQUITY" or all(not x.empty for x in (v.financials,v.balance_sheet,v.cashflow))), key_fn=_stock_data_cache_key, refresh_barrier=lambda force,a:cache_enabled() and (force if a["completed_cache_refresh"] is None else a["completed_cache_refresh"]))
def fetch_stock_data(ticker: str, period: str = "5y", *, completed_cache_refresh: bool | None=None) -> StockData:
    ticker = normalize_ticker(ticker)
    warnings: list[str] = []
    stock = yf.Ticker(ticker)
    provenance = {}

    # Give the bounded daily-history request first access to the provider.
    # Profile and statements follow independently; failures never trigger a
    # second unclassified price request. Retries live only in yahoo_transport.
    raw_prices = pd.DataFrame()
    store=key=lease=snapshot=None
    if cache_enabled():
        try:
            now=utc_now()
            key=key_at(ticker,period,now)
            if key is not None:
                store=configured_store()
                if store is not None:
                    force=refresh_requested() if completed_cache_refresh is None else completed_cache_refresh
                    snapshot=None if force else store.read(key,now=now)
                    if snapshot is None:
                        lease=store.begin(key)  # invalidate BEFORE a fresh provider operation
        except Exception:
            quarantine_configured_store()
            warnings.append("Local completed-history cache unavailable; using fresh source only.")
            store=key=lease=snapshot=None
    if snapshot is not None:
        raw_prices=snapshot.frame.copy()
        provenance["prices"]={"provider":"Yahoo Finance Ticker.history","retrieved_at":snapshot.retrieved_at,
                              "note":f"Local completed snapshot reused; revision {snapshot.revision}. Original provider retrieval retained."}
    else:
        try:
            raw_prices = yahoo_history(ticker,period=period)
            provenance["prices"] = {"provider":"Yahoo Finance Ticker.history","retrieved_at":utc_now()}
        except Exception as exc:
            warnings.append(f"Primary price history failed: {type(exc).__name__}")
            provenance["prices"] = {"provider":"Yahoo Finance Ticker.history","retrieved_at":utc_now(),
                                    "note":provider_failure_note(exc)}

    info: dict[str, Any] = {}
    try:
        info = dict(yahoo_call(lambda:stock.info) or {})
        provenance["profile"] = {"provider":"Yahoo Finance profile","retrieved_at":utc_now()}
    except Exception as exc:
        warnings.append(f"Company profile unavailable: {type(exc).__name__}")
        provenance["profile"] = {"provider":"Yahoo Finance profile","retrieved_at":utc_now(),
                                 "note":provider_failure_note(exc)}
    if profile_symbol_conflict(ticker,info):
        # Do not let a conflicting listing determine currency, scope, issuer
        # facts, or cache reuse. Do not fetch further facts for this response.
        try:
            if snapshot is not None:store.invalidate(snapshot)
            if lease is not None:store.fail(lease)
        except Exception:
            quarantine_configured_store()
        warnings.append("Provider profile symbol contradicts requested security; evidence withheld.")
        provenance["profile"]["note"]="profile_symbol_mismatch"
        provenance["prices"]["note"]="profile_symbol_mismatch"
        return StockData(ticker,{},pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),warnings,provenance)
    try:
        if snapshot is not None:
            # Fresh profile cross-check is mandatory; a local snapshot cannot
            # create verified listing metadata or survive a superseding refresh.
            if not current_listing(snapshot.key,info) or listing_identity(snapshot.key,info)!=snapshot.listing:
                store.invalidate(snapshot)
                raise ValueError("Current profile does not match local snapshot listing")
            if not store.still_current(snapshot):
                raise ValueError("Local snapshot superseded by a fresh generation")
            prices=snapshot.frame.copy()
        else:
            raw_prices = _completed_stock_ingress(raw_prices,info,provenance["prices"]["retrieved_at"])
            # Never reconstruct missing completed adjusted closes from later quotes.
            prices = _normalize_prices(raw_prices)
    except Exception as exc:
        warnings.append(f"Price history validation failed: {type(exc).__name__}")
        provenance["prices"]["note"]="invalid_or_superseded_local_snapshot" if snapshot is not None else "invalid_price_history"
        if snapshot is not None and not isinstance(exc,ValueError):
            quarantine_configured_store()
        prices = pd.DataFrame()
    if lease is not None:
        try:
            # Do not persist a normalized window if normalization dropped any
            # supplied completed row (including an invalid off-calendar row).
            if prices.empty or not current_listing(lease.key,info) or not raw_prices.index.equals(prices.index):
                store.fail(lease)
            else:
                try:
                    saved=store.publish(lease,prices,retrieved_at=provenance["prices"]["retrieved_at"],profile=info)
                except ValueError:
                    # Ineligible/truncated window remains ordinary live data;
                    # never turn it into a verified on-disk cached snapshot.
                    store.fail(lease)
                    saved=None
                if saved is not None:
                    revision,previous=saved
                    note=f"Fresh provider completed snapshot; revision {revision}."
                    if previous is not None and previous!=revision:
                        note+=f" Full-window revision changed from {previous}; no history splice."
                    provenance["prices"]["note"]=note
        except Exception:
            quarantine_configured_store()
            warnings.append("Local completed-history cache write failed; reuse disabled in this process.")
            try:store.fail(lease)
            except Exception:pass
    if prices.empty:
        warnings.append("No usable price history was returned.")

    def safe_frame(attr: str, label: str) -> pd.DataFrame:
        try:
            value = yahoo_call(getattr,stock,attr)
            return value if isinstance(value, pd.DataFrame) else pd.DataFrame()
        except Exception as exc:
            warnings.append(f"{label} unavailable: {type(exc).__name__}")
            provenance[attr]={"provider":"Yahoo Finance annual statements","retrieved_at":utc_now(),
                              "note":provider_failure_note(exc)}
            return pd.DataFrame()
        finally:
            provenance.setdefault(attr, {"provider":"Yahoo Finance annual statements","retrieved_at":utc_now()})

    financials=safe_frame("financials","Income statement")
    balance_sheet=safe_frame("balance_sheet","Balance sheet")
    cashflow=safe_frame("cashflow","Cash flow statement")
    if snapshot is not None and not prices.empty:
        try:
            if not store.still_current(snapshot):
                raise ValueError("Local snapshot superseded during optional source requests")
        except Exception as exc:
            if not isinstance(exc,ValueError):
                quarantine_configured_store()
            warnings.append("Local completed snapshot superseded or unavailable; price evidence withheld.")
            provenance["prices"]["note"]="invalid_or_superseded_local_snapshot"
            prices=pd.DataFrame()
    return StockData(
        ticker=ticker,
        info=info,
        prices=prices,
        financials=financials,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        warnings=warnings,
        provenance=provenance,
    )


def _ticker_frame_from_download(
    raw: pd.DataFrame,
    ticker: str,
    requested_count: int,
) -> pd.DataFrame:
    """Extract one ticker from either Yahoo MultiIndex column orientation."""
    if raw is None or raw.empty:
        return pd.DataFrame()
    if not isinstance(raw.columns, pd.MultiIndex):
        return raw.copy() if requested_count == 1 else pd.DataFrame()

    normalized_ticker = normalize_ticker(ticker)
    for level in range(raw.columns.nlevels):
        level_values = list(raw.columns.get_level_values(level).unique())
        matching_value = next(
            (
                value
                for value in level_values
                if normalize_ticker(str(value)) == normalized_ticker
            ),
            None,
        )
        if matching_value is not None:
            try:
                return raw.xs(matching_value, axis=1, level=level, drop_level=True).copy()
            except (KeyError, TypeError, ValueError):
                continue

    return pd.DataFrame()
