"""Batch historical-price retrieval for independent equity and reference evidence.

This module deliberately fetches prices only.  It does not instantiate
``yfinance.Ticker`` objects or request profiles, statements, or other company
fundamentals.  The return contract keeps data coverage and provenance beside
the Series so a UI can distinguish complete, partial, and unavailable risk
evidence.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Optional, Union

import numpy as np
import pandas as pd
from src.yahoo_transport import isolated_download

from src.data_provider import _ticker_frame_from_download, normalize_ticker
from src.data_spine import utc_now


PRICE_HISTORY_COVERAGE_COLUMNS = [
    "ticker",
    "role",
    "status",
    "price_kind",
    "observations",
    "first_market_date",
    "latest_market_date",
    "source",
]


@dataclass
class BatchPriceHistory:
    """Deterministic result contract for one batch history request.

    ``series_by_ticker`` contains every normalized requested symbol, including
    unavailable symbols (as empty Series).  ``security_histories`` and
    ``benchmark_history`` are convenience views for security and named reference evidence.
    """

    series_by_ticker: dict[str, pd.Series]
    coverage: pd.DataFrame
    status: str
    security_tickers: tuple[str, ...]
    benchmark_ticker: Optional[str]
    requested_symbols: tuple[str, ...]
    available_symbols: tuple[str, ...]
    coverage_ratio: float
    provenance: dict[str, Any]
    warnings: tuple[str, ...]

    @property
    def security_histories(self) -> dict[str, pd.Series]:
        """Return histories for explicitly requested securities, preserving order."""
        return {ticker: self.series_by_ticker[ticker] for ticker in self.security_tickers}

    @property
    def benchmark_history(self) -> pd.Series:
        """Return the benchmark Series, or a stable empty Series when omitted."""
        if self.benchmark_ticker is None:
            return _empty_price_series(None)
        return self.series_by_ticker.get(
            self.benchmark_ticker,
            _empty_price_series(self.benchmark_ticker),
        )


def _empty_price_series(ticker: Optional[str]) -> pd.Series:
    return pd.Series(dtype="float64", name=ticker)


def _normalize_symbols(
    tickers: Union[str, Sequence[str]],
    benchmark_ticker: Optional[str],
) -> tuple[tuple[str, ...], Optional[str], tuple[str, ...]]:
    raw_tickers = [tickers] if isinstance(tickers, str) else list(tickers or [])
    security_tickers: list[str] = []
    for ticker in raw_tickers:
        if ticker is None:
            continue
        normalized = normalize_ticker(str(ticker))
        if normalized and normalized not in security_tickers:
            security_tickers.append(normalized)

    normalized_benchmark = (
        normalize_ticker(str(benchmark_ticker))
        if benchmark_ticker is not None and str(benchmark_ticker).strip()
        else None
    )
    requested_symbols = security_tickers.copy()
    if normalized_benchmark and normalized_benchmark not in requested_symbols:
        requested_symbols.append(normalized_benchmark)
    return tuple(security_tickers), normalized_benchmark, tuple(requested_symbols)


def _role_for_symbol(
    ticker: str,
    security_tickers: tuple[str, ...],
    benchmark_ticker: Optional[str],
) -> str:
    is_security = ticker in security_tickers
    is_benchmark = ticker == benchmark_ticker
    if is_security and is_benchmark:
        return "security_and_benchmark"
    if is_benchmark:
        return "benchmark"
    return "security"


def _normalized_price_series(values: pd.Series, ticker: str) -> pd.Series:
    prices = pd.to_numeric(values, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    prices = prices[prices > 0]
    if prices.empty:
        return _empty_price_series(ticker)

    try:
        index = pd.to_datetime(prices.index, errors="coerce", utc=True).tz_convert(None)
    except (TypeError, ValueError, AttributeError):
        return _empty_price_series(ticker)
    prices = pd.Series(prices.to_numpy(dtype=float), index=index, name=ticker)
    prices = prices[~prices.index.isna()]
    if prices.index.has_duplicates:
        return _empty_price_series(ticker)
    prices = prices.sort_index()
    return prices.astype("float64")


def _series_from_download_frame(
    history: pd.DataFrame,
    ticker: str,
) -> tuple[pd.Series, str]:
    """Prefer adjusted closes; use unadjusted closes only when absent."""
    if history is None or history.empty:
        return _empty_price_series(ticker), "unavailable"

    frame = history.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        # Extraction should normally have removed the ticker level.  Flatten
        # any remaining singleton level defensively without mixing symbols.
        for level in range(frame.columns.nlevels):
            values = frame.columns.get_level_values(level).unique()
            if len(values) == 1:
                try:
                    frame = frame.xs(values[0], axis=1, level=level, drop_level=True)
                    break
                except (KeyError, TypeError, ValueError):
                    continue

    column_lookup = {
        str(column).strip().replace("_", " ").casefold(): column
        for column in frame.columns
    }
    adjusted_column = column_lookup.get("adj close") or column_lookup.get("adjusted close")
    close_column = column_lookup.get("close")

    if adjusted_column is not None:
        adjusted = _normalized_price_series(frame[adjusted_column], ticker)
        if not adjusted.empty:
            return adjusted, "adjusted_close"
    if close_column is not None:
        close = _normalized_price_series(frame[close_column], ticker)
        if not close.empty:
            return close, "close_unadjusted_fallback"
    return _empty_price_series(ticker), "unavailable"


def _market_date(series: pd.Series, first: bool) -> Optional[str]:
    if series.empty:
        return None
    value = series.index[0 if first else -1]
    try:
        timestamp = pd.Timestamp(value)
        return None if pd.isna(timestamp) else timestamp.date().isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def fetch_batch_price_history(
    tickers: Union[str, Sequence[str]],
    benchmark_ticker: Optional[str] = "SPY",
    *,
    period: str = "2y",
    interval: str = "1d",
    min_observations: int = 60,
    downloader: Optional[Callable[..., pd.DataFrame]] = None,
    completed_session: str | None = None,
) -> BatchPriceHistory:
    """Fetch security and benchmark histories in one price-only request.

    Parameters are intentionally scalar/tuple-friendly so callers can wrap
    this function in their own cache.  Tests and offline callers may inject a
    downloader with the same call shape as ``yfinance.download``.

    The service requests raw and adjusted columns with ``auto_adjust=False``.
    Each returned Series prefers ``Adj Close`` (corporate-action adjusted) and
    falls back to the entire ``Close`` series only when adjusted history is
    unavailable.  It never stitches adjusted and unadjusted observations.
    """
    if min_observations < 1:
        raise ValueError("min_observations must be at least 1")
    if not str(period).strip():
        raise ValueError("period must not be empty")
    if not str(interval).strip():
        raise ValueError("interval must not be empty")

    security_tickers, normalized_benchmark, requested_symbols = _normalize_symbols(
        tickers,
        benchmark_ticker,
    )
    source = "Yahoo Finance isolated per-symbol history" if downloader is None else "Injected history downloader"
    provenance = {
        "provider": "Yahoo Finance",
        "request_method": "isolated Ticker.history" if downloader is None else "injected downloader",
        "period": str(period),
        "interval": str(interval),
        "auto_adjust": False,
        "price_selection": "Adj Close preferred; whole Close series fallback when adjusted history is unavailable",
        "usage": "Security and named-reference price evidence; no holdings or weights",
    }

    if not requested_symbols:
        return BatchPriceHistory(
            series_by_ticker={},
            coverage=pd.DataFrame(columns=PRICE_HISTORY_COVERAGE_COLUMNS),
            status="empty",
            security_tickers=security_tickers,
            benchmark_ticker=normalized_benchmark,
            requested_symbols=requested_symbols,
            available_symbols=(),
            coverage_ratio=0.0,
            provenance=provenance,
            warnings=("No price-history symbols were requested.",),
        )

    download = downloader or isolated_download
    warnings: list[str] = []
    try:
        raw = download(
            requested_symbols[0] if len(requested_symbols) == 1 else list(requested_symbols),
            period=str(period),
            interval=str(interval),
            group_by="ticker",
            auto_adjust=False,
            progress=False,
            threads=4,
            **({"completed_session": completed_session} if completed_session is not None else {}),
        )
        if not isinstance(raw, pd.DataFrame):
            warnings.append("Price-history provider returned a non-tabular response.")
            raw = pd.DataFrame()
    except Exception as exc:
        warnings.append(f"Price-history download failed: {exc}")
        raw = pd.DataFrame()

    provenance["retrieved_at"] = utc_now()
    if raw.attrs.get("provider_failures"):
        for symbol, failure in raw.attrs["provider_failures"].items():
            warnings.append(f"{symbol}: {failure}")
        provenance["provider_failures"] = dict(raw.attrs["provider_failures"])
    series_by_ticker: dict[str, pd.Series] = {}
    coverage_rows: list[dict[str, Any]] = []
    for ticker in requested_symbols:
        frame = _ticker_frame_from_download(raw, ticker, len(requested_symbols))
        series, price_kind = _series_from_download_frame(frame, ticker)
        observations = int(series.size)
        if observations == 0:
            symbol_status = "unavailable"
        elif observations < min_observations:
            symbol_status = "insufficient"
        else:
            symbol_status = "available"

        series_by_ticker[ticker] = series
        coverage_rows.append(
            {
                "ticker": ticker,
                "role": _role_for_symbol(ticker, security_tickers, normalized_benchmark),
                "status": symbol_status,
                "price_kind": price_kind,
                "observations": observations,
                "first_market_date": _market_date(series, first=True),
                "latest_market_date": _market_date(series, first=False),
                "source": source if observations else "Yahoo Finance unavailable",
            }
        )

    coverage = pd.DataFrame(coverage_rows, columns=PRICE_HISTORY_COVERAGE_COLUMNS)
    available_symbols = tuple(coverage.loc[coverage["status"].eq("available"), "ticker"].tolist())
    covered_count = int(coverage["status"].ne("unavailable").sum())
    if len(available_symbols) == len(requested_symbols):
        status = "complete"
    elif covered_count > 0:
        status = "partial"
    else:
        status = "unavailable"

    unadjusted = coverage.loc[
        coverage["price_kind"].eq("close_unadjusted_fallback"),
        "ticker",
    ].tolist()
    if unadjusted:
        warnings.append(
            "Adjusted history was unavailable; unadjusted Close was used for: "
            + ", ".join(unadjusted)
            + "."
        )
    insufficient = coverage.loc[coverage["status"].eq("insufficient"), "ticker"].tolist()
    if insufficient:
        warnings.append(
            f"Fewer than {min_observations} observations were available for: "
            + ", ".join(insufficient)
            + "."
        )
    unavailable = coverage.loc[coverage["status"].eq("unavailable"), "ticker"].tolist()
    if unavailable:
        warnings.append("No usable price history was available for: " + ", ".join(unavailable) + ".")

    return BatchPriceHistory(
        series_by_ticker=series_by_ticker,
        coverage=coverage,
        status=status,
        security_tickers=security_tickers,
        benchmark_ticker=normalized_benchmark,
        requested_symbols=requested_symbols,
        available_symbols=available_symbols,
        coverage_ratio=len(available_symbols) / len(requested_symbols),
        provenance=provenance,
        warnings=tuple(warnings),
    )


__all__ = [
    "BatchPriceHistory",
    "PRICE_HISTORY_COVERAGE_COLUMNS",
    "fetch_batch_price_history",
]
