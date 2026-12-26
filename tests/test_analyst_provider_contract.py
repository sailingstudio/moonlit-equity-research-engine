"""Exercise the actual service adapter and shared gate without network access."""
from copy import deepcopy
from json import JSONDecodeError
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from server import analyst_intelligence_service as service
from src.yahoo_transport import ProviderGate

NOW = "2026-12-26T14:00:00+00:00"
TARGET = {"price": 30.58, "quote_currency": "USD", "quote_share_basis": "ordinary-share"}


def response():
    return {"quoteSummary": {"error": None, "result": [{"earningsTrend": {
        "defaultMethodology": "nongaap", "trend": [
            {"period": "0y", "endDate": "2026-12-31", "shareBasis": "ordinary-share",
             "earningsEstimate": {"avg": {"raw": 2.5}, "numberOfAnalysts": {"raw": 4}, "earningsCurrency": "USD"}},
            {"period": "+1y", "endDate": "2027-12-31", "shareBasis": "ordinary-share",
             "earningsEstimate": {"avg": {"raw": 2.76}, "numberOfAnalysts": {"raw": 3}, "earningsCurrency": "USD"}},
        ]
    }}]}}


@pytest.fixture
def adapter(monkeypatch):
    # All endpoints are inaccessible: only the fake pinned fetch is permitted.
    # Exercise the actual ProviderGate (no sleeping/no network).
    fetch = Mock(return_value=response())
    ticker_obj = SimpleNamespace(_analysis=SimpleNamespace(_fetch=fetch))
    ticker = Mock(return_value=ticker_obj)
    monkeypatch.setattr(service.yf, "Ticker", ticker)
    monkeypatch.setattr(service, "utc_now", lambda: NOW)
    gate = ProviderGate(min_interval=0, max_attempts=1)
    monkeypatch.setattr(service, "yahoo_call", gate.call)
    return fetch, ticker, ticker_obj


def run():
    return service.earnings_reference("AMKR", TARGET)


def test_pinned_contract_no_alternative_request_and_no_share_basis_inference(adapter):
    fetch, ticker, _ = adapter
    r = run()
    ticker.assert_called_once_with("AMKR")
    fetch.assert_called_once_with(["earningsTrend"])
    assert r["status"] == "observed_estimates"
    assert r["growth"] == pytest.approx(.104)
    assert r["diagnostics"]["kind"] == "ok"
    assert r["market_multiple"] is None
    assert "no trusted quote share basis" in r["diagnostics"]["market_multiple_reason"]


@pytest.mark.parametrize("value", [None, 42, "not callable"])
def test_missing_or_moved_private_interface(adapter, value):
    fetch, ticker, obj = adapter
    obj._analysis = SimpleNamespace(_fetch=value)
    r = run()
    assert r["diagnostics"]["kind"] == "interface_unavailable"
    ticker.assert_called_once_with("AMKR")
    fetch.assert_not_called()


class HttpFailure(RuntimeError):
    def __init__(self, status):
        super().__init__("DO NOT LEAK session-secret upstream-body")
        self.response = SimpleNamespace(status_code=status, headers={})


@pytest.mark.parametrize("status,expected", [(401, "permission_denied"), (403, "permission_denied"),
    (429, "rate_limited"), (503, "transient"), (404, "permanent")])
def test_provider_failure_typed_and_sanitized(adapter, status, expected):
    fetch, ticker, _ = adapter
    fetch.side_effect = HttpFailure(status)
    r = run()
    assert r["status"] == "unavailable"
    assert r["diagnostics"]["kind"] == expected
    assert "session-secret" not in str(r) and "upstream-body" not in str(r)
    ticker.assert_called_once_with("AMKR")
    fetch.assert_called_once_with(["earningsTrend"])


def test_shared_gate_pauses_after_rate_limit(adapter):
    fetch, ticker, _ = adapter
    fetch.side_effect = HttpFailure(429)
    assert run()["diagnostics"]["kind"] == "rate_limited"
    assert run()["diagnostics"]["kind"] == "circuit_open"
    ticker.assert_called_once_with("AMKR")
    fetch.assert_called_once_with(["earningsTrend"])


def test_json_failure_is_sanitized(adapter):
    fetch, _, _ = adapter
    fetch.side_effect = JSONDecodeError("sensitive payload", "abc", 0)
    r = run()
    assert r["diagnostics"]["kind"] == "raw_parse_error"
    assert "sensitive payload" not in str(r)


@pytest.mark.parametrize("value,kind", [
    (None, "unclassified_empty_response"),
    ([], "schema_error"), ({}, "schema_error"),
    ({"quoteSummary": {"result": []}}, "empty_response"),
    ({"quoteSummary": {"result": [{"earningsTrend": {}}]}}, "schema_error"),
    ({"quoteSummary": {"error": {"code": "Unauthorized", "description": "secret"}}}, "permission_denied"),
])
def test_response_structure_distinguished(adapter, value, kind):
    fetch, ticker, _ = adapter
    fetch.return_value = value
    r = run()
    assert r["diagnostics"]["kind"] == kind
    assert r["status"] == "unavailable"
    assert "secret" not in str(r)
    ticker.assert_called_once_with("AMKR")
    fetch.assert_called_once_with(["earningsTrend"])


def test_partial_metadata_preserves_observations_and_explains_why_not_pe(adapter):
    fetch, _, _ = adapter
    value = deepcopy(response())
    raw = value["quoteSummary"]["result"][0]["earningsTrend"]
    raw.pop("defaultMethodology")
    raw["trend"][1].pop("shareBasis")
    raw["trend"][0]["earningsEstimate"].pop("earningsCurrency")
    fetch.return_value = value
    r = run()
    assert r["status"] == "observed_estimates" and len(r["periods"]) == 2
    assert r["growth"] is None and r["market_multiple"] is None
    assert r["diagnostics"]["kind"] == "missing_eps_metadata"
    assert set(r["diagnostics"]["missing_eps_metadata"]) == {
        "0y.currency", "0y.methodology", "+1y.methodology", "+1y.share_basis",
    }


def test_empty_annual_rows_not_fabricated(adapter):
    fetch, _, _ = adapter
    value = response()
    value["quoteSummary"]["result"][0]["earningsTrend"]["trend"] = []
    fetch.return_value = value
    r = run()
    assert r["status"] == "unavailable"
    assert r["diagnostics"]["missing_eps_metadata"] == ["0y.eligible_annual_eps", "+1y.eligible_annual_eps"]


def test_unexpected_parser_failure_sanitized(adapter, monkeypatch):
    actual = service.annual_expectations
    def parser(raw, **kwargs):
        if raw is not None:
            raise ValueError("private upstream text")
        return actual(raw, **kwargs)
    monkeypatch.setattr(service, "annual_expectations", parser)
    r = run()
    assert r["diagnostics"]["kind"] == "raw_parse_error"
    assert "private upstream text" not in str(r)


def test_installed_private_fetch_contract_without_network(adapter, monkeypatch):
    # Exercise yfinance 1.2.1's real _fetch implementation, replacing only
    # its data object with a closed mock; no URL is actually requested.
    from yfinance.scrapers.analysis import Analysis

    _, ticker, obj = adapter
    get_raw_json = Mock(return_value=response())
    obj._analysis = Analysis(SimpleNamespace(get_raw_json=get_raw_json), "AMKR")
    result = run()
    assert result["diagnostics"]["kind"] == "ok"
    ticker.assert_called_once_with("AMKR")
    get_raw_json.assert_called_once()
    args, kwargs = get_raw_json.call_args
    assert args[0].endswith("/quoteSummary/AMKR")
    assert kwargs["params"]["modules"] == "earningsTrend"


def test_private_fetch_signature_change_is_not_a_provider_retry(adapter):
    fetch, ticker, obj = adapter

    def moved_interface(modules, mandatory_new_arg):
        pytest.fail("incompatible interface must not be called")

    obj._analysis._fetch = moved_interface
    r = run()
    assert r["diagnostics"]["kind"] == "interface_unavailable"
    ticker.assert_called_once_with("AMKR")
    fetch.assert_not_called()
