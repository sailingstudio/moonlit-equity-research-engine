"""Process-local Yahoo transport: isolated symbol history and bounded retries.

Limits count logical provider operations, not internal HTTP calls of yfinance.
No alternate endpoints, credentials, proxy rotation or stale-on-error replay.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from math import isfinite
from threading import BoundedSemaphore, Lock
from time import monotonic, sleep
from typing import Any

import pandas as pd
import yfinance as yf


class ProviderFailure(RuntimeError):
    """Sanitized, typed provider failure; original exception remains the cause."""
    kind = "unclassified"
    retryable = False
    def __init__(self, *, retry_after: float | None = None, reason: str | None = None):
        self.retry_after = retry_after
        self.reason = reason
        super().__init__(self.kind if reason is None else f"{self.kind}: {reason}")


class ProviderRateLimited(ProviderFailure):
    kind = "rate_limited"


class ProviderCircuitOpen(ProviderFailure):
    kind = "circuit_open"


class ProviderTransientFailure(ProviderFailure):
    kind = "transient"
    retryable = True


class ProviderPermanentFailure(ProviderFailure):
    kind = "permanent"


class ProviderUnclassifiedFailure(ProviderFailure):
    kind = "unclassified"


class ProviderEmptyResponse(ProviderFailure):
    kind = "empty_response"


def classify_provider_error(exc: Exception) -> type[ProviderFailure]:
    """Retry explicit transient failures only. Unknown failures fail closed."""
    if isinstance(exc, ProviderFailure):
        return type(exc)
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status is None:
        status = getattr(exc, "status_code", None)
    name = type(exc).__name__
    if status == 429 or name == "YFRateLimitError":
        return ProviderRateLimited
    if status in {408, 500, 502, 503, 504}:
        return ProviderTransientFailure
    if isinstance(status, int) and 400 <= status < 500:
        return ProviderPermanentFailure
    # yfinance may raise these explicit errors without an HTTP response.
    if name in {"YFTzMissingError", "YFPricesMissingError", "YFInvalidPeriodError"}:
        return ProviderPermanentFailure
    if isinstance(exc, (TimeoutError, ConnectionError)) or name in {
        "ConnectTimeout", "ReadTimeout", "Timeout", "ConnectionError", "ProxyError",
    }:
        return ProviderTransientFailure
    # No retry for generic exceptions, parsing failures, invalid input or auth.
    return ProviderUnclassifiedFailure


# A delay of more than seven days is not safely representable as an
# operational cooldown in this single-process app. Hold instead of truncating
# it or scheduling an earlier retry; operator must verify provider readiness.
MAX_OPERATIONAL_RETRY_AFTER = 7 * 24 * 60 * 60


def _retry_after(exc: Exception, *, wall_clock=None) -> tuple[float | None, str | None]:
    """Return (valid delay, fail-closed reason). Absent is not malformed."""
    if isinstance(exc, ProviderFailure):
        raw = exc.retry_after
        if raw is None:
            return None, None
    else:
        headers = getattr(getattr(exc, "response", None), "headers", {}) or {}
        raw = headers.get("Retry-After")
        if raw is None:
            raw = headers.get("retry-after")
        if raw is None:
            return None, None
    try:
        # Accept ordinary numeric seconds and HTTP-date; never accept bool.
        if isinstance(raw, bool):
            raise TypeError("invalid delay")
        n = float(raw)
    except (ValueError, TypeError, OverflowError):
        try:
            now = wall_clock() if wall_clock else datetime.now(timezone.utc)
            date = parsedate_to_datetime(str(raw))
            if date.tzinfo is None or now.tzinfo is None:
                raise ValueError("unverified HTTP date")
            n = max(0.0, (date - now).total_seconds())
        except (ValueError, TypeError, OverflowError, AttributeError):
            return None, "malformed_retry_after_manual_hold"
    if not isfinite(n) or n < 0:
        return None, "malformed_retry_after_manual_hold"
    if n > MAX_OPERATIONAL_RETRY_AFTER:
        return None, "retry_after_exceeds_operational_window_manual_hold"
    return n, None


def provider_failure_note(exc: Exception) -> str:
    """Safe typed code/reason, without upstream response bodies or secrets."""
    return str(exc) if isinstance(exc, ProviderFailure) else "unclassified_provider_error"


class ProviderGate:
    """One shared process-wide request limiter across history, profiles, search and EPS.

    Start spacing is maintained even across distinct symbols. A 429 opens the
    circuit immediately; new callers fail fast during cooldown; queued callers
    recheck at slot/spacing wake before admission. Three
    consecutive explicit transient failures also trip a shorter circuit.
    Already-running calls cannot be revoked. A successful in-flight response
    never clears a cooldown opened by a different operation.
    """
    def __init__(self, *, min_interval=1.0, concurrency=4, max_attempts=2,
                 rate_cooldown=60.0, transient_cooldown=30.0,
                 transient_threshold=3, retry_delay=1.0, clock=monotonic,
                 sleeper=sleep):
        if min_interval < 0 or concurrency < 1 or max_attempts < 1 or transient_threshold < 1:
            raise ValueError("Invalid provider request-limit settings")
        if min(rate_cooldown, transient_cooldown, retry_delay) < 0:
            raise ValueError("Invalid cooldown/retry duration")
        self.min_interval = min_interval
        self.max_attempts = max_attempts
        self.rate_cooldown = rate_cooldown
        self.transient_cooldown = transient_cooldown
        self.transient_threshold = transient_threshold
        self.retry_delay = retry_delay
        self.clock, self.sleeper = clock, sleeper
        self._lock = Lock()
        self._slots = BoundedSemaphore(concurrency)
        self._next_start = float("-inf")
        self._open_until = float("-inf")
        self._failure_streak = 0
        self._manual_hold_reason = None

    def _check_locked(self, now):
        if self._manual_hold_reason is not None:
            raise ProviderCircuitOpen(reason=self._manual_hold_reason)
        if now < self._open_until:
            raise ProviderCircuitOpen(retry_after=self._open_until-now)

    def _admit(self):
        while True:
            with self._lock:
                now = self.clock()
                self._check_locked(now)
                wait = self._next_start-now
                if wait <= 0:
                    self._next_start = now+self.min_interval
                    return
            self.sleeper(wait)

    def _record_failure(self, failure, delay, hold_reason=None):
        with self._lock:
            now = self.clock()
            if hold_reason is not None:
                self._manual_hold_reason = hold_reason
                self._failure_streak = 0
                return
            if failure is ProviderRateLimited:
                self._open_until = max(self._open_until, now+max(self.rate_cooldown, delay or 0))
                self._failure_streak = 0
            elif failure is ProviderTransientFailure:
                self._failure_streak += 1
                if delay is not None and delay > self.retry_delay:
                    # Explicit provider retry-after is also a shared pause, not
                    # a private sleeping worker issuing retries on another symbol.
                    self._open_until = max(self._open_until, now+delay)
                    self._failure_streak = 0
                elif self._failure_streak >= self.transient_threshold:
                    self._open_until = max(self._open_until, now+self.transient_cooldown)
                    self._failure_streak = 0
            else:
                self._failure_streak = 0

    def call(self, fn, *args, **kwargs):
        for attempt in range(self.max_attempts):
            # Reject an already-open circuit before waiting for a worker slot.
            with self._lock:
                self._check_locked(self.clock())
            with self._slots:
                self._admit()
                try:
                    value = fn(*args, **kwargs)
                except Exception as exc:
                    cls = classify_provider_error(exc)
                    delay, hold_reason = _retry_after(exc) if cls in (ProviderRateLimited, ProviderTransientFailure) else (None,None)
                    self._record_failure(cls, delay, hold_reason)
                    if hold_reason is not None:
                        # An unrealistic/malformed Retry-After is not a license
                        # to retry early. Hold until deliberate operator reset.
                        held = ProviderRateLimited if cls is ProviderRateLimited else ProviderCircuitOpen
                        raise held(reason=hold_reason) from exc
                    if cls is not ProviderTransientFailure or attempt+1 >= self.max_attempts:
                        if cls is ProviderRateLimited:
                            delay = max(self.rate_cooldown, delay or 0)
                        if isinstance(exc, ProviderFailure) and cls is not ProviderRateLimited:
                            raise
                        raise cls(retry_after=delay) from exc
                else:
                    with self._lock:
                        self._failure_streak = 0
                    return value
            # A retry is a new bounded provider operation. Do not retry when
            # the preceding request or an independent caller opened the circuit.
            with self._lock:
                self._check_locked(self.clock())
            self.sleeper(max(self.retry_delay*(2**attempt), delay or 0))
        raise AssertionError("unreachable")


_GATE = ProviderGate()
_BATCH = ThreadPoolExecutor(max_workers=4, thread_name_prefix="yahoo-history")


def yahoo_call(fn, *args, **kwargs):
    return _GATE.call(fn, *args, **kwargs)


def yahoo_history(ticker: str, *, period="5y", interval="1d") -> pd.DataFrame:
    def fetch():
        result = yf.Ticker(ticker).history(period=period, interval=interval,
            auto_adjust=False, timeout=10, raise_errors=True)
        if not isinstance(result, pd.DataFrame) or result.empty:
            raise ProviderEmptyResponse()
        return result
    return yahoo_call(fetch)


def isolated_download(tickers, *, period="5y", interval="1d",
                      completed_session=None, **_: Any) -> pd.DataFrame:
    symbols = (tickers,) if isinstance(tickers, str) else tuple(tickers)
    futures = {symbol: _BATCH.submit(yahoo_history, symbol, period=period, interval=interval)
               for symbol in dict.fromkeys(symbols)}
    frames, failures = {}, {}
    for symbol, work in futures.items():
        try:
            f = work.result()
            if not f.empty:
                if interval == "1d":
                    f = f.copy()
                    if completed_session is not None:
                        # Optional current market evidence: ignore known future rows
                        # BEFORE concatenation or validating completed duplicates.
                        from src.entry_context import completed_date_prefix
                        f = completed_date_prefix(f, completed_session)
                    else:
                        # Legacy price-only display retains its existing labels.
                        f.index = pd.DatetimeIndex(f.index).tz_localize(None)
                if not f.empty:
                    frames[symbol] = f
                else:
                    failures[symbol] = "empty_completed_prefix"
        except Exception as exc:
            failures[symbol] = provider_failure_note(exc) if isinstance(exc, ProviderFailure) else "invalid_or_unclassified"
    result = pd.concat(frames, axis=1, names=["Ticker", "Price"]).sort_index() if frames else pd.DataFrame()
    result.attrs["provider_failures"] = failures
    return result
