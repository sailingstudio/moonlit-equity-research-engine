"""Offline transport controls: no live Yahoo requests."""
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from datetime import datetime, timezone
from email.utils import format_datetime
from unittest.mock import patch, Mock
import pandas as pd

from src.yahoo_transport import (
    ProviderGate, ProviderCircuitOpen, ProviderRateLimited,
    ProviderPermanentFailure, ProviderUnclassifiedFailure, ProviderTransientFailure,
    ProviderEmptyResponse, yahoo_history, isolated_download, _retry_after,
)


class FakeClock:
    def __init__(self): self.t = 0.0
    def now(self): return self.t
    def sleep(self, seconds): self.t += seconds


class HttpError(Exception):
    def __init__(self, status, headers=None):
        self.response = SimpleNamespace(status_code=status, headers=headers or {})


def fail(exc):
    raise exc


class ProviderReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.clock=FakeClock()
        self.gate=ProviderGate(clock=self.clock.now,sleeper=self.clock.sleep)

    def test_global_start_spacing_on_distinct_operations(self):
        starts=[]
        for _ in range(3): self.gate.call(lambda:starts.append(self.clock.now()))
        self.assertEqual(starts,[0.,1.,2.])

    def test_429_cooldown_shared_and_retry_after(self):
        attempts=[]
        def limited():
            attempts.append(self.clock.now())
            raise HttpError(429,{"Retry-After":"120"})
        with self.assertRaises(ProviderRateLimited) as error:self.gate.call(limited)
        self.assertEqual(error.exception.retry_after,120)
        self.assertEqual(len(attempts),1)
        with self.assertRaises(ProviderCircuitOpen) as blocked:self.gate.call(lambda: self.fail("provider was invoked"))
        self.assertEqual(blocked.exception.retry_after,120)
        self.clock.t=119.99
        with self.assertRaises(ProviderCircuitOpen):self.gate.call(lambda:self.fail("provider was invoked"))
        self.clock.t=120
        self.assertEqual(self.gate.call(lambda:7),7)

    def test_one_transient_retry_and_permanent_unclassified_not_retried(self):
        calls=[]
        def temporary():
            calls.append(self.clock.now())
            if len(calls)==1: raise HttpError(503)
            return "ok"
        self.assertEqual(self.gate.call(temporary),"ok")
        self.assertEqual(calls,[0.,1.])
        for error,kind in ((HttpError(404),ProviderPermanentFailure),
                           (RuntimeError("unknown parsing problem"),ProviderUnclassifiedFailure)):
            with self.assertRaises(kind): self.gate.call(fail,error)
        self.assertEqual(self.clock.now(),3)

    def test_transient_threshold_circuit_blocks_all_calls(self):
        calls=[]
        def unavailable():
            calls.append(self.clock.now())
            raise TimeoutError()
        with self.assertRaises(ProviderTransientFailure): self.gate.call(unavailable)
        with self.assertRaises(ProviderCircuitOpen): self.gate.call(unavailable)
        self.assertEqual(len(calls),3)
        with self.assertRaises(ProviderCircuitOpen):self.gate.call(lambda:self.fail("provider was invoked"))
        self.clock.t+=30
        self.assertEqual(self.gate.call(lambda:1),1)

    def test_inflight_success_does_not_close_shared_circuit(self):
        # Real threads, deterministic scheduling using events; no live I/O.
        gate=ProviderGate(min_interval=0)
        entered=threading.Event(); release=threading.Event()
        def slow_success():
            entered.set()
            if not release.wait(5):raise RuntimeError("test timed out")
            return True
        with ThreadPoolExecutor(max_workers=2) as pool:
            future=pool.submit(gate.call,slow_success)
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(ProviderRateLimited):gate.call(fail,HttpError(429))
            finally:
                release.set()
            self.assertTrue(future.result(timeout=5))
            with self.assertRaises(ProviderCircuitOpen):gate.call(lambda:self.fail("provider was invoked"))

    def test_empty_history_does_not_retry(self):
        with patch("src.yahoo_transport._GATE",self.gate),patch("src.yahoo_transport.yf.Ticker") as ticker:
            ticker.return_value.history.return_value=pd.DataFrame()
            with self.assertRaises(ProviderEmptyResponse):yahoo_history("TEST")
            ticker.return_value.history.assert_called_once()

    def test_isolated_download_records_failure_and_known_future_duplicates_ignored(self):
        data=pd.DataFrame({"Close":[100.,999.,999.],"Adj Close":[100.,999.,999.]},
                          index=pd.DatetimeIndex(["2026-12-24","2026-12-28","2026-12-28"]))
        def provider(symbol,**kw):
            if symbol=="MISSING":raise ProviderCircuitOpen()
            return data.copy()
        with patch("src.yahoo_transport.yahoo_history",side_effect=provider):
            result=isolated_download(["TEST","MISSING"],completed_session="2026-12-24")
        self.assertEqual(len(result),1)
        self.assertEqual(result.attrs["provider_failures"],{"MISSING":"circuit_open"})
        self.assertEqual(result["TEST"]["Adj Close"].iloc[0],100.)

    def test_explicit_transient_retry_after_opens_shared_circuit(self):
        with self.assertRaises(ProviderCircuitOpen):
            self.gate.call(fail,HttpError(503,{"Retry-After":"45"}))
        with self.assertRaises(ProviderCircuitOpen) as blocked:
            self.gate.call(lambda:self.fail("provider was invoked"))
        self.assertEqual(blocked.exception.retry_after,45)

    def test_stock_data_does_not_repeat_failed_price_request(self):
        from src.data_provider import fetch_stock_data
        fetch_stock_data.cache_clear()
        with patch("src.data_provider.yf.Ticker"),patch("src.data_provider.yahoo_history",
                side_effect=ProviderRateLimited()) as history,patch("src.data_provider.yahoo_call",
                side_effect=ProviderCircuitOpen()):
            data=fetch_stock_data("TEST")
        self.assertTrue(data.prices.empty)
        history.assert_called_once()
        self.assertEqual(data.provenance["prices"]["note"],"rate_limited")
        self.assertEqual(data.provenance["profile"]["note"],"circuit_open")
        fetch_stock_data.cache_clear()

    def test_bad_or_unrealistic_retry_after_holds_without_earlier_retry(self):
        for raw in ("nan","inf","-1","invalid",str(10**300),True):
            gate=ProviderGate(clock=self.clock.now,sleeper=self.clock.sleep)
            with self.assertRaises(ProviderRateLimited) as error:gate.call(fail,HttpError(429,{"Retry-After":raw}))
            self.assertIn("manual_hold",str(error.exception))
            self.clock.t+=365*24*60*60
            with self.assertRaises(ProviderCircuitOpen) as blocked:
                gate.call(lambda:self.fail("provider was invoked"))
            self.assertIn("manual_hold",str(blocked.exception))
        gate=ProviderGate(clock=self.clock.now,sleeper=self.clock.sleep)
        with self.assertRaises(ProviderRateLimited) as err:gate.call(fail,ProviderRateLimited(retry_after=float("nan")))
        self.assertIn("malformed",str(err.exception))
        with self.assertRaises(ProviderCircuitOpen):gate.call(lambda:self.fail("provider was invoked"))

    def test_http_date_retry_after_and_absent_header(self):
        now=datetime(2026,12,25,14,0,tzinfo=timezone.utc)
        future=datetime(2026,12,25,14,2,tzinfo=timezone.utc)
        self.assertEqual(_retry_after(HttpError(429,{"Retry-After":format_datetime(future,usegmt=True)}),wall_clock=lambda:now),(120.,None))
        self.assertEqual(_retry_after(HttpError(429),wall_clock=lambda:now),(None,None))

    def test_queued_worker_rechecks_circuit_after_semaphore(self):
        gate=ProviderGate(min_interval=0,concurrency=1)
        entered=threading.Event(); release=threading.Event(); waiting=threading.Event()
        slots=gate._slots
        class ObservedSlots:
            def __enter__(self):
                if entered.is_set():waiting.set()
                return slots.__enter__()
            def __exit__(self,*args):return slots.__exit__(*args)
        gate._slots=ObservedSlots()
        def first():
            entered.set()
            if not release.wait(5):raise RuntimeError("test timed out")
            raise HttpError(429)
        with ThreadPoolExecutor(max_workers=2) as pool:
            one=pool.submit(gate.call,first)
            try:
                self.assertTrue(entered.wait(5))
                two=pool.submit(gate.call,lambda:self.fail("queued provider was invoked"))
                self.assertTrue(waiting.wait(5))
            finally:release.set()
            with self.assertRaises(ProviderRateLimited):one.result(timeout=5)
            with self.assertRaises(ProviderCircuitOpen):two.result(timeout=5)

    def test_spacing_waiter_rechecks_circuit(self):
        entered=threading.Event(); release_first=threading.Event()
        waiting=threading.Event(); release_waiter=threading.Event()
        def sleep_for(seconds):
            waiting.set()
            if not release_waiter.wait(5):raise RuntimeError("test timed out")
        gate=ProviderGate(min_interval=10,concurrency=2,clock=lambda:0.,sleeper=sleep_for)
        def first():
            entered.set()
            if not release_first.wait(5):raise RuntimeError("test timed out")
            raise HttpError(429)
        with ThreadPoolExecutor(max_workers=2) as pool:
            one=pool.submit(gate.call,first)
            try:
                self.assertTrue(entered.wait(5))
                two=pool.submit(gate.call,lambda:self.fail("spacing waiter invoked provider"))
                self.assertTrue(waiting.wait(5))
                release_first.set()
                with self.assertRaises(ProviderRateLimited):one.result(timeout=5)
            finally:
                release_first.set();release_waiter.set()
            with self.assertRaises(ProviderCircuitOpen):two.result(timeout=5)


class ProviderIngressTests(unittest.TestCase):
    """Actual live adapters with fake Yahoo ticker responses, no vendor I/O."""
    def setUp(self):
        from src.market_hours import _calendar
        self.dates=_calendar("XNYS").sessions_in_range("2025-01-02","2026-12-24")[-252:]
        self.raw=pd.DataFrame({k:100. for k in ("Open","High","Low","Close","Adj Close","Volume")},
                              index=pd.Index([str(d.date()) for d in self.dates]))
        self.info={"symbol":"TEST","currency":"USD","quoteType":"EQUITY",
                   "exchangeTimezoneName":"America/New_York","marketState":"CLOSED",
                   "regularMarketPrice":100.,"regularMarketTime":1798135200}
    def stock(self,raw,*,times=None):
        from src.data_provider import fetch_stock_data
        fetch_stock_data.cache_clear()
        fake=SimpleNamespace(history=Mock(return_value=raw),info=self.info,
                             financials=pd.DataFrame(),balance_sheet=pd.DataFrame(),cashflow=pd.DataFrame())
        with patch("src.data_provider.yf.Ticker",return_value=fake),patch("src.yahoo_transport._GATE",ProviderGate(min_interval=0)),patch("src.data_provider.utc_now",side_effect=times or ["2026-12-25T10:00:00+00:00"]*8):
            data=fetch_stock_data("TEST")
        fetch_stock_data.cache_clear()
        fake.history.assert_called_once()
        return data

    def test_original_invalid_completed_labels_rejected_before_drop_or_sort(self):
        raw=self.raw.copy()
        dup=raw.iloc[-150:-149].copy();dup["Close"]=float("nan")
        duplicate=pd.concat([raw,dup]).sort_index()
        unordered=pd.concat([raw.iloc[1:2],raw.iloc[:1],raw.iloc[2:]])
        ambiguous=raw.copy();labels=list(ambiguous.index);labels[-150]="12/24/26";ambiguous.index=labels
        ambiguous.iloc[-150,ambiguous.columns.get_loc("Close")]=float("nan")
        for bad in (duplicate,unordered,ambiguous):
            data=self.stock(bad)
            self.assertTrue(data.prices.empty)
            self.assertEqual(data.provenance["prices"]["note"],"invalid_price_history")

    def test_future_duplicate_rows_and_invalid_prices_do_not_poison_completed_ingress(self):
        extra=self.raw.iloc[:3].copy();extra.index=["2026-12-29","2026-12-28","2026-12-29"]
        extra.iloc[:]=float("nan")
        expected=self.stock(self.raw).prices
        actual=self.stock(pd.concat([extra,self.raw])).prices
        pd.testing.assert_frame_equal(actual,expected)
        self.assertEqual(len(actual),252)

    def test_price_receipt_before_close_buffer_remains_prior_day_after_profile_crosses(self):
        from src.market_hours import latest_daily_volume_context
        from server.research_service import _spine_manifest
        before="2026-12-24T18:09:00+00:00"; after="2026-12-24T18:11:00+00:00"
        data=self.stock(self.raw,times=[before]+[after]*8)
        self.assertEqual(data.prices.index[-1],pd.Timestamp("2026-12-23"))
        self.assertEqual(data.provenance["prices"]["retrieved_at"],before)
        now=datetime.fromisoformat(after)
        ctx=latest_daily_volume_context(data.prices.index,now)
        self.assertEqual(_spine_manifest(data,{},ctx,now,"5y")["market_status"],"behind")

    def test_missing_adjusted_close_not_recreated_from_profile(self):
        raw=self.raw.copy();raw.iloc[-1,raw.columns.get_loc("Close")]=float("nan")
        raw.iloc[-1,raw.columns.get_loc("Adj Close")]=float("nan")
        data=self.stock(raw)
        self.assertEqual(data.prices.index[-1],pd.Timestamp("2026-12-23"))
        self.assertEqual(len(data.prices),251)

    def test_reference_core_uses_cutoff_and_original_unambiguous_labels(self):
        from server.research_service import _benchmark_snapshot
        extra=self.raw.iloc[:2].copy();extra.index=["2026-12-28","2026-12-28"]
        good=pd.concat([extra,self.raw])
        bad=self.raw.copy();labels=list(bad.index);labels[10]="12/24/26";bad.index=labels
        def fake(ticker):
            return SimpleNamespace(history=Mock(return_value=good if ticker=="SPY" else bad))
        _benchmark_snapshot.cache_clear()
        with patch("src.yahoo_transport.yf.Ticker",side_effect=fake),patch("src.yahoo_transport._GATE",ProviderGate(min_interval=0)):
            frames=_benchmark_snapshot("5y","2026-12-24")
        _benchmark_snapshot.cache_clear()
        self.assertEqual(len(frames["SPY"]),252)
        self.assertEqual(frames["SPY"].index[-1],pd.Timestamp("2026-12-24"))
        self.assertEqual(set(frames),{"SPY"})
        # The same reference must fail closed on ambiguous completed labels.
        with patch("src.yahoo_transport.yf.Ticker",return_value=SimpleNamespace(history=Mock(return_value=bad))),patch("src.yahoo_transport._GATE",ProviderGate(min_interval=0)):
            frames=_benchmark_snapshot("5y","2026-12-24")
        _benchmark_snapshot.cache_clear()
        self.assertTrue(frames["SPY"].empty)

    def test_intraday_native_rail_remains_separate(self):
        from server.research_service import intraday_price_payload
        marks=pd.DataFrame({"Close":[100.,101.]},index=pd.DatetimeIndex(
            ["2026-12-24 12:45","2026-12-24 12:50"],tz="America/New_York"))
        intraday_price_payload.cache_clear()
        fake=SimpleNamespace(history=Mock(return_value=marks))
        with patch("src.yahoo_transport.yf.Ticker",return_value=fake),patch("src.yahoo_transport._GATE",ProviderGate(min_interval=0)):
            payload=intraday_price_payload("TEST")
        intraday_price_payload.cache_clear()
        self.assertEqual(payload["interval"],"5m")
        self.assertEqual(payload["price"],101.)
        self.assertIn("native Close",payload["source"])
        self.assertEqual(fake.history.call_args.kwargs["interval"],"5m")

    def test_unknown_calendar_history_not_current(self):
        from src.market_hours import latest_daily_volume_context
        from server.research_service import _spine_manifest
        self.info.pop("exchangeTimezoneName")
        data=self.stock(self.raw)
        now=datetime.fromisoformat("2026-12-25T10:00:00+00:00")
        ctx=latest_daily_volume_context(data.prices.index,now,exchange_timezone=None)
        manifest=_spine_manifest(data,{},ctx,now,"5y")
        self.assertEqual(manifest["market_status"],"unverified")
        self.assertEqual(manifest["history_integrity"]["status"],"limited")


    def test_off_calendar_row_cannot_disappear_via_missing_close(self):
        holiday=self.raw.iloc[:1].copy()
        holiday.index=["2026-12-19"]  # a Saturday inside the retained prefix
        holiday["Close"]=float("nan")
        bad=pd.concat([self.raw,holiday]).sort_index()
        data=self.stock(bad)
        self.assertTrue(data.prices.empty)
        self.assertEqual(data.provenance["prices"]["note"],"invalid_price_history")
