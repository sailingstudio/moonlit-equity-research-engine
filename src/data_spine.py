"""Data Spine: bounded, coalesced provider reads and explicit provenance.

No prediction weights live here. Cache age and observation date are separate.
A failed read never silently replaces the failure with an earlier observation.
"""
from __future__ import annotations

from collections import OrderedDict, namedtuple
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
from inspect import signature
from threading import RLock
from time import monotonic
from typing import Any

VERSION = "moonlit-data-spine-v2-exact-prefix"
RESEARCH_TTL = 900
PRICE_TTL = 300
FAILURE_TTL = 45
CacheInfo = namedtuple("CacheInfo", "hits misses maxsize currsize")
_refresh: ContextVar[bool] = ContextVar("moonlit_refresh", default=False)
# Provider work uses a separate bounded pool from the server's request threads.
_PROVIDER_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="moonlit-source")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def refresh_requested() -> bool:
    return _refresh.get()


def source_task(function, *args, **kwargs):
    return _PROVIDER_POOL.submit(function, *args, **kwargs)


def ttl_lru_cache(*, maxsize: int, ttl_seconds: int, valid=None, failure_ttl: int = FAILURE_TTL, clock=monotonic, key_fn=None, refresh_barrier=None):
    """Per-key monotonic expiry, LRU eviction, one in-flight read per key.

    Explicit _refresh=True bypasses the stored value, but joins any active
    read. Concurrent ordinary readers also join rather than getting old data.
    Exceptions propagate to all waiters and are not cached. A bounded short
    TTL is used for explicitly incomplete values; no stale-on-error substitution.
    cache_clear invalidates in-flight writes, without abandoning their waiters.
    Optional refresh_barrier(force, bound_arguments) isolates a declared
    forced source refresh from an ordinary in-flight cache-reuse generation.
    Explicit barrier callers wait for an ordinary flight then start or join
    one barrier flight. Default callers retain the original join behavior.
    """
    if maxsize < 1 or ttl_seconds <= 0 or failure_ttl <= 0:
        raise ValueError("Invalid cache limits")

    def decorate(function):
        sig = signature(function)
        lock = RLock()
        values: OrderedDict = OrderedDict()
        inflight: dict = {}
        epoch = 0
        hits = misses = 0

        def key_for(args, kwargs):
            bound = sig.bind(*args, **kwargs)
            bound.apply_defaults()
            # All current cached APIs accept hashable scalars/tuples.
            if isinstance(bound.arguments.get("ticker"), str):
                bound.arguments["ticker"] = bound.arguments["ticker"].strip().upper()
            return (key_fn(bound.arguments) if key_fn else tuple(bound.arguments.items())), bound

        @wraps(function)
        def wrapper(*args, **kwargs):
            nonlocal hits, misses
            force = bool(kwargs.pop("_refresh", False))
            key, bound = key_for(args, kwargs)
            barrier = bool(refresh_barrier(force,bound.arguments)) if refresh_barrier else False
            force = force or barrier
            while True:
                with lock:
                    flight = inflight.get(key)
                    if flight is not None:
                        hits += 1
                        future, _, flight_barrier = flight
                        owner = False
                        wait_for_new = barrier and not flight_barrier
                    else:
                        saved = values.get(key)
                        if not force and saved is not None and clock() < saved[0]:
                            hits += 1
                            values.move_to_end(key)
                            return saved[1]
                        if saved is not None:
                            values.pop(key, None)
                        misses += 1
                        future = Future()
                        generation = epoch
                        inflight[key] = (future, generation, barrier)
                        owner = True
                        wait_for_new = False
                if owner:
                    break
                if not wait_for_new:
                    return future.result()
                try:
                    future.result()
                except Exception:
                    # An explicit barrier caller may make its own fresh
                    # attempt; the provider request limiter still decides admission.
                    pass
                # Result publication occurred before resolving the Future.
                # Remove only the resolved prior flight; an owner finally
                # block will not remove a new generation (identity check).
                with lock:
                    if inflight.get(key,(None,))[0] is future:
                        inflight.pop(key,None)
            token = _refresh.set(force)
            try:
                result = function(*bound.args, **bound.kwargs)
                usable = valid(result) if valid else result is not None and not (
                    isinstance(result, (dict, list, tuple)) and not result
                )
                lifetime = ttl_seconds if usable else min(ttl_seconds, failure_ttl)
                with lock:
                    if generation == epoch:
                        values[key] = (clock() + lifetime, result)
                        values.move_to_end(key)
                        while len(values) > maxsize:
                            values.popitem(last=False)
                    future.set_result(result)
                return result
            except BaseException as exc:
                with lock:
                    future.set_exception(exc)
                raise
            finally:
                _refresh.reset(token)
                with lock:
                    if inflight.get(key, (None,))[0] is future:
                        inflight.pop(key, None)

        def cache_clear():
            nonlocal epoch, hits, misses
            with lock:
                epoch += 1
                values.clear()
                inflight.clear()
                hits = misses = 0

        def cache_info():
            with lock:
                return CacheInfo(hits, misses, maxsize, len(values))

        wrapper.cache_clear = cache_clear
        wrapper.cache_info = cache_info
        return wrapper
    return decorate


def evidence_source(*, name: str, provider: str, basis: str, retrieved_at: str | None,
                    observation: str | None, status: str, currency: str | None = None,
                    observations: int | None = None, note: str | None = None) -> dict[str, Any]:
    return {"name": name, "provider": provider, "basis": basis, "retrieved_at": retrieved_at,
            "observation": observation, "status": status, "currency": currency,
            "observations": observations, "note": note}

# Bounded, transient progress for the currently requested public security.
# No provider URLs, error details, Watchlist or user/account data.
_PROGRESS: OrderedDict = OrderedDict()
_PROGRESS_LOCK = RLock()

def mark_progress(ticker: str, stage: str) -> None:
    with _PROGRESS_LOCK:
        _PROGRESS[ticker] = (monotonic(), {"stage":stage,"changed_at":utc_now()})
        _PROGRESS.move_to_end(ticker)
        while len(_PROGRESS)>96:
            _PROGRESS.popitem(last=False)

def research_progress(ticker: str) -> dict:
    with _PROGRESS_LOCK:
        value=_PROGRESS.get(ticker.strip().upper())
        if value is None or monotonic()-value[0]>240:
            return {"stage":"idle","changed_at":None}
        return dict(value[1])
