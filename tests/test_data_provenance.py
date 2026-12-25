from __future__ import annotations
import asyncio
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.data_spine import ttl_lru_cache
from src.market_hours import latest_daily_volume_context, recent_session_gaps, _calendar
from src.data_provider import _normalize_prices, _ticker_frame_from_download, StockData
from src.yahoo_transport import isolated_download
from src.evidence_store import save_research_evidence, normalize_research_frame, load_latest_research_evidence
from src.model_identity import model_identity
from server.research_service import revalidate_market_date, _spine_manifest
from server.moonlit_refresh import SequentialWatchlistResearchRefresher


class CacheTests(unittest.TestCase):
    def test_six_concurrent_calls_one_fetch_and_normalized_defaults(self):
        entered=threading.Event(); release=threading.Event();calls=[]
        @ttl_lru_cache(maxsize=2,ttl_seconds=90)
        def fetch(ticker,period="5y"):
            calls.append((ticker,period));entered.set();release.wait(2);return {"one":1}
        with ThreadPoolExecutor(max_workers=6) as ex:
            jobs=[ex.submit(fetch,"tsm" if i%2==0 else "TSM",period="5y") for i in range(6)]
            self.assertTrue(entered.wait(1))
            time.sleep(.05);release.set()
            result=[j.result(2) for j in jobs]
        self.assertEqual(calls,[("TSM","5y")])
        self.assertTrue(all(v is result[0] for v in result))
        self.assertEqual(fetch.cache_info().misses,1)
        self.assertEqual(fetch.cache_info().hits,5)

    def test_key_expiry_and_force_leave_other_key_intact(self):
        now=[0]; calls=[]
        @ttl_lru_cache(maxsize=3,ttl_seconds=10,clock=lambda:now[0])
        def get(ticker):calls.append(ticker);return len(calls)
        self.assertEqual(get("A"),1);now[0]=6;self.assertEqual(get("B"),2)
        now[0]=11;self.assertEqual(get("B"),2);self.assertEqual(get("A"),3)
        self.assertEqual(get("A",_refresh=True),4);self.assertEqual(get("B"),2)

    def test_negative_cache_short_and_no_stale_on_failure(self):
        now=[0]; values=iter([{"ok":True},{},RuntimeError("provider"),{"ok":True}])
        @ttl_lru_cache(maxsize=2,ttl_seconds=90,failure_ttl=5,clock=lambda:now[0])
        def get(ticker):
            v=next(values)
            if isinstance(v,Exception):raise v
            return v
        self.assertTrue(get("A"))
        self.assertEqual(get("A",_refresh=True),{})
        self.assertEqual(get("A"),{})
        now[0]=6
        with self.assertRaises(RuntimeError):get("A")
        self.assertTrue(get("A"))

    def test_force_joins_inflight_and_does_not_return_old_entry(self):
        calls=[];started=threading.Event();release=threading.Event()
        @ttl_lru_cache(maxsize=2,ttl_seconds=90)
        def get(ticker):
            calls.append(ticker)
            if len(calls)>1:started.set();release.wait(2)
            return len(calls)
        self.assertEqual(get("X"),1)
        with ThreadPoolExecutor(max_workers=3) as ex:
            a=ex.submit(get,"X",_refresh=True);self.assertTrue(started.wait(1))
            b=ex.submit(get,"x");c=ex.submit(get,"X",_refresh=True)
            time.sleep(.05);release.set()
            self.assertEqual([a.result(),b.result(),c.result()],[2,2,2])
        self.assertEqual(len(calls),2)

    def test_clear_during_fetch_never_repopulates_old_generation(self):
        a=threading.Event();b=threading.Event();n=[]
        @ttl_lru_cache(maxsize=1,ttl_seconds=90)
        def get(ticker):
            n.append(1)
            if len(n)==1:a.set();b.wait(2);return "old"
            return "new"
        with ThreadPoolExecutor(max_workers=2) as ex:
            first=ex.submit(get,"X");self.assertTrue(a.wait(1))
            get.cache_clear()
            self.assertEqual(get("X"),"new");b.set();self.assertEqual(first.result(),"old")
        self.assertEqual(get("X"),"new")

    def test_lru_bound_and_generation_key(self):
        @ttl_lru_cache(maxsize=2,ttl_seconds=90,key_fn=lambda a:(a["ticker"],a["generation"]))
        def read(ticker,generation,payload):return payload
        self.assertEqual(read("A","1",{"a":1}),{"a":1})
        self.assertEqual(read("A","1",{"a":2}),{"a":1})
        self.assertEqual(read("A","2",{"a":2}),{"a":2})
        read("B","1",{});self.assertEqual(read.cache_info().currsize,2)


class MarketSessionTests(unittest.TestCase):
    def context(self, dates, moment, zone="America/New_York"):
        return latest_daily_volume_context(pd.DatetimeIndex(dates),datetime.fromisoformat(moment),exchange_timezone=zone)

    def test_holiday_and_early_close(self):
        a=self.context(["2026-12-23","2026-12-24"],"2026-12-24T13:05:00-05:00")
        self.assertTrue(a["is_intraday_volume"]);self.assertEqual(a["scoring_row_position"],0)
        b=self.context(["2026-12-23","2026-12-24"],"2026-12-24T13:11:00-05:00")
        self.assertFalse(b["is_intraday_volume"]);self.assertEqual(b["expected_completed_date"],"2026-12-24")
        c=self.context(["2026-12-24"],"2026-12-25T13:00:00-05:00")
        self.assertEqual(c["expected_completed_date"],"2026-12-24")
        self.assertFalse(c["is_intraday_volume"])
        d=self.context(["2026-12-24"],"2026-12-27T22:00:00-05:00")
        self.assertEqual(d["expected_completed_date"],"2026-12-24")

    def test_dst_and_unknown_venue(self):
        a=self.context(["2026-03-06","2026-03-09"],"2026-03-09T20:11:00+00:00")
        self.assertEqual(a["expected_completed_date"],"2026-03-09")
        b=self.context(["2026-12-24"],"2026-12-25T13:00:00+00:00",None)
        self.assertEqual(b["calendar"],"unverified")
        self.assertIsNone(b["expected_completed_date"])

    def test_calendar_gap_distinct_from_holiday(self):
        full=pd.DatetimeIndex(["2026-12-23","2026-12-24","2026-12-28"])
        self.assertEqual(recent_session_gaps(full,"XNYS"),0)
        self.assertEqual(recent_session_gaps(full.delete(1),"XNYS"),1)
        self.assertIsNone(recent_session_gaps(full,"unverified"))

    def test_spine_does_not_verify_hidden_gap_beyond_126(self):
        dates=_calendar("XNYS").sessions_in_range("2025-01-02","2026-12-24")[-252:]
        now=datetime.fromisoformat("2026-12-25T10:00:00+00:00")
        def manifest(index):
            p=pd.DataFrame({k:np.full(len(index),100.) for k in ("Open","High","Low","Close","Adj Close","Volume")},index=index)
            p.attrs["adjusted_close_source"]="provider"
            data=StockData("TEST",{"quoteType":"EQUITY","currency":"USD","exchangeTimezoneName":"America/New_York"},
                           p,pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),[])
            ctx=latest_daily_volume_context(index,now)
            return _spine_manifest(data,{},ctx,now,"5y")["history_integrity"]
        self.assertEqual(manifest(dates)["status"],"verified")
        self.assertEqual(manifest(dates[-200:])["status"],"verified")
        self.assertEqual(manifest(dates[-199:])["status"],"limited")
        for missing in (-150,-199,-249):
            self.assertEqual(manifest(dates.delete(missing))["status"],"limited")
    
    def test_multiple_unverified_rows(self):
        a=self.context(["2026-12-23","2026-12-24","2026-12-25"],"2026-12-24T12:00:00-05:00")
        self.assertEqual(a["scoring_row_position"],0)

    def test_revalidate_cache_crosses_next_close_without_mutation(self):
        p={"data_spine":{"completed_market_date":"2026-12-24","exchange_timezone":"America/New_York","market_status":"current"},
           "second_gate_market":{"current":{"risk":{"grade":"R1"}}},"availability":{"status":"complete","reasons":[]}}
        with patch("server.research_service.latest_daily_volume_context",return_value={"expected_completed_date":"2026-12-28"}):
            r=revalidate_market_date(p)
        self.assertEqual(r["data_spine"]["market_status"],"behind")
        self.assertIsNone(r["second_gate_market"]["current"])
        self.assertEqual(p["second_gate_market"]["current"]["risk"]["grade"],"R1")


class TransportTests(unittest.TestCase):
    def test_independent_frames_distinct_symbols_and_failed_missing(self):
        def provider(symbol,**kwargs):
            if symbol=="MISSING":raise RuntimeError("not available")
            value=11 if symbol=="A" else 22
            return pd.DataFrame({"Close":[value],"Adj Close":[value],"Volume":[100]},index=pd.DatetimeIndex(["2026-12-24"],tz="America/New_York"))
        with patch("src.yahoo_transport.yahoo_history",side_effect=provider):
            f=isolated_download(["A","B","MISSING"])
        self.assertEqual(float(f["A"]["Close"].iloc[0]),11)
        self.assertEqual(float(f["B"]["Close"].iloc[0]),22)
        self.assertNotIn("MISSING",f.columns.get_level_values(0))
        self.assertTrue(_ticker_frame_from_download(f,"MISSING",1).empty)

    def test_missing_volume_not_invented_and_no_wrong_singleton(self):
        f=pd.DataFrame({"Close":[10],"Adj Close":[9]},index=pd.DatetimeIndex(["2026-12-24"]))
        result=_normalize_prices(f)
        self.assertTrue(pd.isna(result["Volume"].iloc[0]))
        self.assertTrue(_ticker_frame_from_download(pd.concat({"WRONG":f},axis=1),"RIGHT",1).empty)
        with self.assertRaises(ValueError):_normalize_prices(pd.concat([f,f]))


class PersistenceTests(unittest.TestCase):
    def row(self,date,clock,status="complete"):
        return normalize_research_frame([{"Ticker":"TEST","market_as_of":date,"computed_at":clock,
            "analysis_status":status,**model_identity(period="5y",instrument_scope="full_equity")}])
    def test_no_older_or_inferior_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            self.assertTrue(save_research_evidence(base,self.row("2026-12-24","2026-12-25T05:01:00+00:00")))
            self.assertFalse(save_research_evidence(base,self.row("2026-12-23","2026-12-25T05:02:00+00:00")))
            self.assertFalse(save_research_evidence(base,self.row("2026-12-24","2026-12-25T05:02:00+00:00","partial")))
            self.assertFalse(save_research_evidence(base,self.row("2026-12-24","2026-12-25T05:00:00+00:00")))
            latest=load_latest_research_evidence(base,["TEST"]).iloc[0]
            self.assertEqual(latest["computed_at"],"2026-12-25T05:01:00+00:00")

    def test_concurrent_writes_preserve_newest(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            def write(i):return save_research_evidence(base,self.row("2026-12-24",f"2026-12-25T05:01:{i:02d}+00:00"))
            with ThreadPoolExecutor(max_workers=5) as e:list(e.map(write,range(10)))
            self.assertEqual(load_latest_research_evidence(base,["TEST"]).iloc[0]["computed_at"],"2026-12-25T05:01:09+00:00")

    def test_watchlist_forces_fetch_and_reports_same_market_date(self):
        async def exercise(base):
            sh=SequentialWatchlistResearchRefresher(base)
            await sh.start()
            data={"ticker":"TEST","as_of":"2026-12-24","recovery_observation":{"as_of":"2026-12-24"},"data_spine":{"market_status":"current","completed_market_date":"2026-12-24","sources":[]}}
            with patch("server.moonlit_refresh.research_payload",return_value=data) as fetch,patch("server.moonlit_refresh.revalidate_market_date",side_effect=lambda x:x),patch("server.moonlit_refresh.research_evidence_row",return_value=self.row("2026-12-24","2026-12-25T05:02:00+00:00").iloc[0].to_dict()):
                await sh.enqueue(["TEST"])
                await asyncio.wait_for(sh.queue.join(),3)
                self.assertEqual(sh.status()["jobs"][0]["result"],"same_session")
                fetch.assert_called_once_with("TEST",_refresh=True)
            await sh.stop()
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);save_research_evidence(base,self.row("2026-12-24","2026-12-25T05:01:00+00:00"))
            with patch.dict("os.environ",{"MOONLIT_ENABLE_RESEARCH_HISTORY":"1"}):
                asyncio.run(exercise(base))
if __name__=="__main__":unittest.main()
