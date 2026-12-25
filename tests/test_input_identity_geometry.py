"""Offline reproductions of explicit source identity and native bar geometry contradictions."""
from datetime import datetime,timezone
from types import SimpleNamespace
from unittest.mock import patch
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from scripts.build_moonlit_showcase import _fictional_prices,_annual
from src.data_provider import StockData,fetch_stock_data,profile_symbol_conflict
from src.entry_context import native_ohlcv_valid,compute_entry_context
from src.market_evidence import compute_market
from src.completed_bar_cache import CompletedBarStore,SnapshotKey
from server import research_service as service,moonlit_main,agent_api

DAY="2026-12-24";NOW="2026-12-25T01:00:00+00:00"
def snapshot():
    a,m,_=_fictional_prices()
    m.attrs["retrieved_at"]=NOW
    info={"symbol":"TEST","longName":"Test issuer","quoteType":"EQUITY","currency":"USD","financialCurrency":"USD","exchangeTimezoneName":"America/New_York","sector":"Technology"}
    d=StockData("TEST",info,a,*_annual(),[],{k:{"retrieved_at":NOW} for k in ("prices","profile","financials","balance_sheet","cashflow")})
    return d,m

def spine():
    return {"calendar":"XNYS","market_status":"current","completed_market_date":DAY,"expected_completed_date":DAY,"history_integrity":{"status":"verified","completed_rows_checked":252}}

def test_explicit_mismatched_fresh_profile_withheld_before_statements(monkeypatch):
    d,m=snapshot()
    monkeypatch.delenv("MOONLIT_COMPLETED_BAR_CACHE_PATH",raising=False)
    fake=SimpleNamespace(info={**d.info,"symbol":"WRONG"})
    with patch("src.data_provider.yf.Ticker",return_value=fake),patch("src.data_provider.yahoo_history",return_value=d.prices),patch("src.data_provider.yahoo_call",side_effect=lambda f,*a:f(*a)) as call:
        fetch_stock_data.cache_clear()
        out=fetch_stock_data("TEST")
        assert call.call_count==1 and out.prices.empty and out.info=={} and out.financials.empty
        assert out.provenance["profile"]["note"]=="profile_symbol_mismatch"
        fetch_stock_data.cache_clear()
    assert not profile_symbol_conflict("TEST",{})
    assert not profile_symbol_conflict("TEST",{"symbol":""})
    assert not profile_symbol_conflict("TEST",{"symbol":"test"})

def test_orchestration_rejects_mismatched_returned_identity():
    d,m=snapshot();d.info["symbol"]="WRONG"
    with patch.object(service,"fetch_stock_data",return_value=d),patch.object(service,"_benchmarks",return_value={"SPY":m}):
        with pytest.raises(ValueError,match="identity contradicts"):
            service._build_research_payload("TEST","5y")
    d.info["symbol"]="TEST";d.ticker="WRONG"
    with patch.object(service,"fetch_stock_data",return_value=d),patch.object(service,"_benchmarks",return_value={"SPY":m}):
        with pytest.raises(ValueError,match="identity contradicts"):
            service._build_research_payload("TEST","5y")

@pytest.mark.parametrize("column,direction",[("High",.5),("Open",1.5),("Close",.5)])
def test_invalid_native_geometry_is_not_a_verified_observation(column,direction,tmp_path):
    d,m=snapshot();a=d.prices.copy()
    a.loc[a.index[-1],column]*=direction
    assert not native_ohlcv_valid(a).iloc[-1]
    direct=compute_market(a,{"SPY":m},spine(),instrument_scope="full_equity",currency="USD")
    assert direct["status"]=="unavailable" and direct["current"] is None
    entry=compute_entry_context(a,spine(),ticker="TEST",instrument_scope="full_equity",currency="USD")
    assert entry["status"]=="unavailable"
    d.prices=a
    # Patch only source transport, no live request. Fixed historical date
    # remains a geometry failure whether or not today's session is current.
    with patch.object(service,"fetch_stock_data",return_value=d),patch.object(service,"_benchmarks",return_value={"SPY":m}):
        result=service._build_research_payload("TEST","5y")
    assert result["data_spine"]["history_integrity"]["status"]=="limited"
    assert result["data_spine"]["history_integrity"]["invalid_native_rows"]>=1
    assert result["second_gate_market"]["status"]=="unavailable"
    # Cache must independently validate the same geometry, including old rows.
    a["Dividends"]=0.;a["Stock Splits"]=0.
    key=SnapshotKey("TEST","2y",DAY);store=CompletedBarStore(tmp_path/"bars.sqlite3")
    with pytest.raises(ValueError,match="geometry"):
        store.publish(store.begin(key),a,retrieved_at=NOW,profile=d.info)

def test_adjusted_close_is_not_compared_against_native_range():
    d,m=snapshot();a=d.prices.copy()
    a["Adj Close"]*=0.5
    assert native_ohlcv_valid(a).all()
    result=compute_market(a,{"SPY":m},spine(),instrument_scope="full_equity",currency="USD")
    assert result["status"]=="observed"

def test_provider_facing_main_api_reserved_and_invalid_symbols(monkeypatch):
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    with patch.object(moonlit_main,"timing_payload") as timing,patch.object(moonlit_main,"intraday_price_payload") as intraday,patch.object(moonlit_main,"valuation_payload") as valuation:
        c=TestClient(moonlit_main.app,base_url="http://127.0.0.1")
        for path in ("/api/research/DEMO-E/timing","/api/research/DEMO-E/valuation","/api/research/NOT%20A%20TICKER/intraday","/api/research/DEMO-E"):
            assert c.get(path).status_code==400
        timing.assert_not_called();intraday.assert_not_called();valuation.assert_not_called()
        a=TestClient(agent_api.app,base_url="http://127.0.0.1")
        assert a.get("/api/research/DEMO-E/timing").status_code==400


def test_watchlist_refresh_never_queues_reserved_or_invalid_local_rows(tmp_path):
    import asyncio
    from server.moonlit_refresh import SequentialWatchlistResearchRefresher
    async def verify():
        r=SequentialWatchlistResearchRefresher(tmp_path)
        assert await r.enqueue(["DEMO-E","NOT A TICKER","..","test","BRK-B"])==["TEST","BRK-B"]
        assert set(r.pending)=={"TEST","BRK-B"}
    asyncio.run(verify())


def test_boolean_native_fields_are_not_numeric_bars():
    d,m=snapshot();a=d.prices.copy()
    # Positive numeric conversion of True would otherwise leave a bar valid.
    a["Volume"]=a["Volume"].astype(object)
    a.loc[a.index[-1],"Volume"]=True
    assert not native_ohlcv_valid(a).iloc[-1]
    result=compute_market(a,{"SPY":m},spine(),instrument_scope="full_equity",currency="USD")
    assert result["status"]=="unavailable"
    from src.data_provider import _normalize_prices
    normalized=_normalize_prices(a)
    assert pd.isna(normalized["Volume"].iloc[-1])
