"""Bounded provider adapter for the optional analyst research lane."""

from collections.abc import Mapping
from inspect import signature
from json import JSONDecodeError

import yfinance as yf

from src.analyst_intelligence import annual_expectations
from src.data_spine import utc_now
from src.yahoo_transport import ProviderFailure, yahoo_call


class _MissingEarningsInterface(RuntimeError):
    """The pinned yfinance private interface is missing or incompatible."""


def _fetch_earnings_trend(ticker):
    # The pinned 1.2.1 public dataframe omits fiscal end, currency and
    # defaultMethodology. Use its own private earningsTrend fetch, same provider
    # transport and rate gate; no session monkeypatch or alternate endpoint.
    analysis = getattr(yf.Ticker(ticker), "_analysis", None)
    fetch = getattr(analysis, "_fetch", None)
    if not callable(fetch):
        raise _MissingEarningsInterface()
    try:
        signature(fetch).bind(["earningsTrend"])
    except (TypeError, ValueError):
        raise _MissingEarningsInterface() from None
    return fetch(["earningsTrend"])


def _failure_kind(exc):
    """Inspect typed failures and their causes, never expose error messages."""
    chain = [exc]
    while chain[-1].__cause__ is not None and chain[-1].__cause__ not in chain:
        chain.append(chain[-1].__cause__)
    if any(isinstance(e, _MissingEarningsInterface) for e in chain):
        return "interface_unavailable"
    for e in chain:
        response = getattr(e, "response", None)
        status = getattr(response, "status_code", None)
        if status is None:
            status = getattr(e, "status_code", None)
        if status in (401, 403):
            return "permission_denied"
        if status == 429 or type(e).__name__ == "YFRateLimitError":
            return "rate_limited"
        if isinstance(e, JSONDecodeError) or type(e).__name__ == "JSONDecodeError":
            return "raw_parse_error"
    if isinstance(exc, ProviderFailure):
        # Only known gate categories; never return a provider-supplied reason.
        return {
            "rate_limited": "rate_limited",
            "circuit_open": "circuit_open",
            "transient": "transient",
            "permanent": "permanent",
            "empty_response": "empty_response",
        }.get(exc.kind, "provider_failure")
    return "provider_failure"


_MESSAGES = {
    "ok": "Annual earnings estimates parsed.",
    "interface_unavailable": "Pinned earningsTrend interface missing; no alternate request attempted.",
    "permission_denied": "Provider denied this request.",
    "rate_limited": "Provider rate limit reached.",
    "circuit_open": "Shared provider request gate is paused.",
    "transient": "Provider request failed temporarily.",
    "permanent": "Provider rejected the request.",
    "provider_failure": "Provider request failed without a classified cause.",
    "empty_response": "Provider returned no result.",
    "unclassified_empty_response": "Provider returned no response; the pinned library may suppress HTTP errors, so the cause cannot be established.",
    "schema_error": "Provider response does not match the pinned earningsTrend structure.",
    "raw_parse_error": "Provider response could not be decoded or parsed.",
    "missing_eps_metadata": "Annual EPS rows or required fiscal, currency, accounting or share-basis metadata are incomplete.",
}


def _extract_earnings_trend(response):
    if response is None:
        # yfinance 1.2.1 may suppress HTTP errors and return None. Do not
        # report this as rate-limit or permission evidence without a status.
        return None, "unclassified_empty_response"
    if not isinstance(response, Mapping):
        return None, "schema_error"
    summary = response.get("quoteSummary")
    if not isinstance(summary, Mapping):
        return None, "schema_error"
    error = summary.get("error")
    if isinstance(error, Mapping):
        code = error.get("code")
        if code in ("Unauthorized", "Forbidden"):
            return None, "permission_denied"
        if code == "Too Many Requests":
            return None, "rate_limited"
        return None, "provider_failure"
    if error is not None:
        return None, "schema_error"
    rows = summary.get("result")
    if rows is None or rows == []:
        return None, "empty_response"
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], Mapping):
        return None, "schema_error"
    raw = rows[0].get("earningsTrend")
    if not isinstance(raw, Mapping) or not isinstance(raw.get("trend"), list):
        return None, "schema_error"
    return raw, "ok"


def earnings_reference(ticker, target):
    raw = None
    try:
        response = yahoo_call(lambda: _fetch_earnings_trend(ticker))
        raw, kind = _extract_earnings_trend(response)
    except Exception as exc:
        kind = _failure_kind(exc)

    stamp = utc_now()
    try:
        result = annual_expectations(
            raw, retrieved_at=stamp, spot=target.get("price"),
            quote_currency=target.get("quote_currency"),
        )
    except Exception:
        result = annual_expectations(None, retrieved_at=stamp)
        kind = "raw_parse_error"

    missing = []
    if raw is not None and kind == "ok":
        periods = {p["period"]: p for p in result["periods"]}
        for period in ("0y", "+1y"):
            p = periods.get(period)
            if p is None:
                missing.append(f"{period}.eligible_annual_eps")
            else:
                for field in ("currency", "methodology", "share_basis"):
                    if not p.get(field):
                        missing.append(f"{period}.{field}")
        if missing:
            kind = "missing_eps_metadata"

    # The valuation target does not supply verified quote-per-share units.
    # A ticker/currency match or a provider share label alone is insufficient:
    # ordinary-share vs ADR/share-class denomination can differ.
    result["diagnostics"] = {
        "kind": kind,
        "message": _MESSAGES[kind],
        "missing_eps_metadata": missing,
        "market_multiple_reason": "Next-fiscal-year P/E withheld: no trusted quote share basis is available for comparison with the EPS share basis.",
    }
    return result
