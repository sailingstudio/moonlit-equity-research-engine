"""Synthetic full-window and actual-adapter tests; no real provider data."""
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

import numpy as np
import pandas as pd

from src.completed_bar_cache import (CompletedBarStore, SnapshotKey, key_at, ENV_PATH,
                                     REQUIRED, configured_store)
from src.market_hours import _calendar
from src.data_provider import fetch_stock_data
from src.yahoo_transport import ProviderGate, ProviderRateLimited

STAMP="2026-12-25T10:00:00+00:00"
LATER="2026-12-27T18:00:00+00:00"
ROLLED="2026-12-28T22:00:00+00:00"
DAY="2026-12-24"
PROFILE={"symbol":"TEST","currency":"USD","quoteType":"EQUITY",
         "exchangeTimezoneName":"America/New_York","exchange":"NMS","uuid":"fictional-id"}


def frame_for(period="5y",day=DAY):
    years={"1y":1,"2y":2,"5y":5}[period]
    # Synthetic history spans at least requested relative period including all sessions.
    start=pd.Timestamp(day)-pd.DateOffset(years=years)
    idx=_calendar("XNYS").sessions_in_range(start,pd.Timestamp(day))
    vals=np.arange(len(idx),dtype=float)/100+100
    f=pd.DataFrame({k:vals.copy() if k not in ("Dividends","Stock Splits") else np.zeros(len(idx))
                    for k in REQUIRED},index=idx)
    f.attrs["adjusted_close_source"]="provider"
    return f


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"bars.sqlite3"
        self.store=CompletedBarStore(self.path,max_entries=3)
        self.key=SnapshotKey("TEST","5y",DAY)
        self.frame=frame_for()

    def publish(self,frame=None,key=None,stamp=STAMP,profile=None):
        key=key or self.key
        return self.store.publish(self.store.begin(key),self.frame if frame is None else frame,
                                  retrieved_at=stamp,profile=profile or PROFILE)

    def test_exact_key_clock_basis_original_receipt_and_private_permissions(self):
        revision,previous=self.publish()
        self.assertIsNone(previous)
        other=CompletedBarStore(self.path)
        result=other.read(self.key,now=LATER)
        self.assertEqual(result.retrieved_at,STAMP)
        self.assertEqual(result.revision,revision)
        pd.testing.assert_frame_equal(result.frame,self.frame,check_freq=False)
        self.assertEqual(result.listing,PROFILE)
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        self.assertIsNone(other.read(self.key,now=ROLLED))
        self.assertIsNone(other.read(SnapshotKey("TEST","2y",DAY),now=LATER))
        self.assertIsNone(other.read(SnapshotKey("OTHER","5y",DAY),now=LATER))
        self.assertIsNone(other.read(self.key,now="2026-12-25T09:00:00+00:00"))

    def test_full_history_and_actions_validated_before_publication(self):
        for bad in (self.frame.iloc[-252:],
                    self.frame.drop(self.frame.index[10]),
                    self.frame.drop(columns=["Stock Splits"]),
                    self.frame.assign(**{"Adj Close":float("nan")})):
            lease=self.store.begin(self.key)
            with self.assertRaises(ValueError):
                self.store.publish(lease,bad,retrieved_at=STAMP,profile=PROFILE)
            self.store.fail(lease)
            self.assertIsNone(self.store.read(self.key,now=LATER))
        fallback=self.frame.copy();fallback.attrs["adjusted_close_source"]="close_fallback"
        with self.assertRaises(ValueError):
            self.publish(fallback)
        with self.assertRaises(ValueError):
            self.publish(stamp="2026-12-24T18:09:00+00:00")

    def test_revision_uses_full_window_and_lease_fences_stale_writes(self):
        first,_=self.publish()
        same,prior=self.publish(stamp=LATER)
        self.assertEqual(first,same);self.assertEqual(prior,first)
        old=self.store.begin(self.key);new=self.store.begin(self.key)
        self.assertIsNone(self.store.read(self.key,now=LATER))
        changed=self.frame.copy();changed.iloc[1,changed.columns.get_loc("Dividends")]=.2
        revision,prior=self.store.publish(new,changed,retrieved_at=LATER,profile=PROFILE)
        self.assertNotEqual(first,revision);self.assertEqual(first,prior)
        self.assertIsNone(self.store.publish(old,self.frame,retrieved_at=STAMP,profile=PROFILE))
        result=self.store.read(self.key,now=LATER)
        pd.testing.assert_frame_equal(result.frame,changed,check_freq=False)
        self.assertEqual(result.previous_revision,first)

    def test_failed_refresh_does_not_restore_previous_snapshot(self):
        self.publish()
        stale=self.store.read(self.key,now=LATER)
        lease=self.store.begin(self.key)
        self.assertFalse(self.store.still_current(stale))
        self.store.fail(lease)
        self.assertIsNone(CompletedBarStore(self.path).read(self.key,now=LATER))
        self.assertIsNone(self.store.publish(lease,self.frame,retrieved_at=LATER,profile=PROFILE))
        self.assertIsNotNone(self.publish(stamp=LATER))

    def test_corruption_and_wrong_listing_rejected(self):
        self.publish()
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE completed_v1 SET payload=replace(payload,'2026-12-24','2026-12-23')")
        self.assertIsNone(self.store.read(self.key,now=LATER))
        with self.assertRaises(ValueError):self.publish(profile={**PROFILE,"currency":"EUR"})

    def test_capacity_and_refuse_other_database(self):
        for symbol in ("A","B","C","D"):
            key=SnapshotKey(symbol,"5y",DAY)
            self.publish(key=key,profile={**PROFILE,"symbol":symbol})
        self.assertIsNone(self.store.read(SnapshotKey("A","5y",DAY),now=LATER))
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM completed_v1").fetchone()[0],3)
        foreign=Path(self.temp.name)/"foreign.sqlite3"
        fd=os.open(foreign,os.O_CREAT|os.O_WRONLY,0o600);os.close(fd)
        with sqlite3.connect(foreign) as db: db.execute("CREATE TABLE unrelated(a INTEGER)")
        with self.assertRaises(ValueError):CompletedBarStore(foreign)
        with sqlite3.connect(foreign) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[("unrelated",)])


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"completed.sqlite3"
        self.raw=frame_for()
        self.fake=SimpleNamespace(history=Mock(return_value=self.raw),info=dict(PROFILE),
            financials=pd.DataFrame({"year":[1.]}),balance_sheet=pd.DataFrame({"year":[1.]}),
            cashflow=pd.DataFrame({"year":[1.]}))
        self.addCleanup(fetch_stock_data.cache_clear)
        fetch_stock_data.cache_clear()
        self.env=patch.dict(os.environ,{ENV_PATH:str(self.path)})
        self.env.start();self.addCleanup(self.env.stop)
        self.tick=patch("src.data_provider.yf.Ticker",return_value=self.fake)
        self.tick.start();self.addCleanup(self.tick.stop)
        self.gate=patch("src.yahoo_transport._GATE",ProviderGate(min_interval=0))
        self.gate.start();self.addCleanup(self.gate.stop)

    def stock(self,stamp,*,refresh=False):
        # Force a fresh in-memory aggregate/source generation, just like live
        # Research View. Only history persistence is selectively reusable.
        with patch("src.data_provider.utc_now",return_value=stamp):
            return fetch_stock_data("TEST","5y",_refresh=True,completed_cache_refresh=refresh)

    def test_live_reuse_preserves_receipt_and_fresh_profile_revision(self):
        first=self.stock(STAMP)
        self.assertEqual(self.fake.history.call_count,1)
        self.assertIn("Fresh provider completed snapshot",first.provenance["prices"]["note"])
        revision=key_at("TEST","5y",STAMP)
        old=configured_store().read(revision,now=LATER)
        second=self.stock(LATER)
        self.assertEqual(self.fake.history.call_count,1)
        self.assertIn("reused",second.provenance["prices"]["note"])
        self.assertEqual(second.provenance["prices"]["retrieved_at"],STAMP)
        self.assertEqual(second.provenance["profile"]["retrieved_at"],LATER)
        pd.testing.assert_frame_equal(first.prices,second.prices,check_dtype=False,check_freq=False)
        data=self.raw.copy();data.iloc[4,data.columns.get_loc("Stock Splits")]=2.
        self.fake.history.return_value=data
        third=self.stock(LATER,refresh=True)
        self.assertEqual(self.fake.history.call_count,2)
        self.assertIn("Full-window revision changed",third.provenance["prices"]["note"])
        new=configured_store().read(revision,now=LATER)
        self.assertNotEqual(old.revision,new.revision)
        self.assertEqual(new.previous_revision,old.revision)

    def test_failed_explicit_refresh_cannot_substitute_old_cache(self):
        self.stock(STAMP)
        self.fake.history.side_effect=ProviderRateLimited()
        failed=self.stock(LATER,refresh=True)
        self.assertTrue(failed.prices.empty)
        self.assertIsNone(configured_store().read(key_at("TEST","5y",STAMP),now=LATER))
        # Deliberately reset the fake provider gate (only this test, not production).
        self.fake.history.side_effect=None
        with patch("src.yahoo_transport._GATE",ProviderGate(min_interval=0)):
            recovered=self.stock(LATER)
        self.assertFalse(recovered.prices.empty)
        self.assertEqual(self.fake.history.call_count,3)
        self.assertIn("Fresh provider",recovered.provenance["prices"]["note"])

    def test_changed_listing_profile_withholds_reuse_without_extra_fetch(self):
        self.stock(STAMP)
        self.fake.info={**PROFILE,"uuid":"different"}
        changed=self.stock(LATER)
        self.assertTrue(changed.prices.empty)
        self.assertEqual(self.fake.history.call_count,1)
        self.assertIsNone(configured_store().read(key_at("TEST","5y",STAMP),now=LATER))

    def test_session_rollover_never_reuses_previous_window(self):
        self.stock(STAMP)
        self.fake.history.return_value=frame_for(day="2026-12-28")
        fresh=self.stock(ROLLED)
        self.assertEqual(self.fake.history.call_count,2)
        self.assertEqual(fresh.prices.index[-1],pd.Timestamp("2026-12-28"))
        self.assertEqual(fresh.provenance["prices"]["retrieved_at"],ROLLED)

    def test_default_disabled_no_disk_or_history_reuse(self):
        with patch.dict(os.environ,{ENV_PATH:""}):
            self.stock(STAMP);self.stock(LATER)
        self.assertEqual(self.fake.history.call_count,2)
        self.assertFalse(self.path.exists())

    def test_live_research_refresh_flag_routes_to_history(self):
        from server.research_service import research_payload
        research_payload.cache_clear()
        try:
            with patch("server.research_service._benchmarks",return_value={}),patch(
                    "server.research_service.fetch_stock_data",side_effect=RuntimeError("stop after route")) as load:
                for force in (False,True):
                    with self.assertRaises(RuntimeError):research_payload("TEST",_refresh=force)
                    self.assertIs(load.call_args.kwargs["completed_cache_refresh"],force)
                    self.assertIs(load.call_args.kwargs["_refresh"],True)
        finally:research_payload.cache_clear()


    def test_explicit_refresh_during_cached_reuse_starts_new_source_generation(self):
        self.stock(STAMP)
        entered=threading.Event();release=threading.Event()
        data=self.fake
        class BlockingProfile:
            history=data.history
            financials=data.financials
            balance_sheet=data.balance_sheet
            cashflow=data.cashflow
            calls=0
            @property
            def info(self):
                self.calls+=1
                if self.calls==1:
                    entered.set()
                    if not release.wait(5):
                        raise RuntimeError("test timed out")
                return dict(PROFILE)
        fake=BlockingProfile()
        # Clear the short in-memory flight counters but preserve the disk cache.
        fetch_stock_data.cache_clear()
        with patch("src.data_provider.yf.Ticker",return_value=fake),patch("src.data_provider.utc_now",return_value=LATER),ThreadPoolExecutor(max_workers=2) as pool:
            one=pool.submit(fetch_stock_data,"TEST","5y",_refresh=True,completed_cache_refresh=False)
            try:
                self.assertTrue(entered.wait(5))
                two=pool.submit(fetch_stock_data,"TEST","5y",_refresh=True,completed_cache_refresh=True)
                until=time.monotonic()+5
                while fetch_stock_data.cache_info().hits<1 and time.monotonic()<until:
                    time.sleep(.001)
                self.assertGreaterEqual(fetch_stock_data.cache_info().hits,1)
                self.assertEqual(data.history.call_count,1)
            finally:release.set()
            reuse=one.result(timeout=5);fresh=two.result(timeout=5)
        self.assertIn("reused",reuse.provenance["prices"]["note"])
        self.assertIn("Fresh provider",fresh.provenance["prices"]["note"])
        self.assertEqual(data.history.call_count,2)

    def test_direct_short_ttl_key_includes_session_and_configured_path(self):
        with patch("src.data_provider.utc_now",return_value=STAMP):
            first=fetch_stock_data("TEST","5y")
        self.assertEqual(self.fake.history.call_count,1)
        self.fake.history.return_value=frame_for(day="2026-12-28")
        with patch("src.data_provider.utc_now",return_value=ROLLED):
            second=fetch_stock_data("TEST","5y")
        self.assertEqual(second.prices.index[-1],pd.Timestamp("2026-12-28"))
        self.assertEqual(first.prices.index[-1],pd.Timestamp(DAY))
        self.assertEqual(self.fake.history.call_count,2)
        with patch.dict(os.environ,{ENV_PATH:str(self.path.parent/"other.sqlite3")}),patch("src.data_provider.utc_now",return_value=ROLLED):
            third=fetch_stock_data("TEST","5y")
        self.assertIn("Fresh provider",third.provenance["prices"]["note"])
        self.assertEqual(self.fake.history.call_count,3)

    def test_superseded_cached_window_is_withheld_after_slow_optional_statements(self):
        self.stock(STAMP)
        data=self.fake
        class SupersedingProfile:
            history=data.history
            info=dict(PROFILE)
            balance_sheet=data.balance_sheet
            cashflow=data.cashflow
            @property
            def financials(self):
                configured_store().begin(key_at("TEST","5y",STAMP))
                return data.financials
        with patch("src.data_provider.yf.Ticker",return_value=SupersedingProfile()):
            withheld=self.stock(LATER)
        self.assertTrue(withheld.prices.empty)
        self.assertIn("superseded",withheld.provenance["prices"]["note"])
        self.assertEqual(data.history.call_count,1)

    def test_automatic_watchlist_refresh_uses_cache_and_manual_pending_followup_forces(self):
        import asyncio
        from server.moonlit_refresh import SequentialWatchlistResearchRefresher
        entered=threading.Event(); release=threading.Event(); calls=[]
        data={"ticker":"TEST","data_spine":{"market_status":"current","completed_market_date":DAY,"sources":[]}}
        def research(t,**kwargs):
            calls.append(kwargs)
            if len(calls)==1:
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("test timed out")
            return data
        async def run():
            manager=SequentialWatchlistResearchRefresher(Path(self.temp.name))
            await manager.start()
            try:
                with patch("server.moonlit_refresh.research_payload",side_effect=research),patch(
                    "server.moonlit_refresh.revalidate_market_date",side_effect=lambda x:x),patch(
                    "server.moonlit_refresh.load_latest_research_evidence",return_value=pd.DataFrame()),patch(
                    "server.moonlit_refresh.research_evidence_row",return_value={"Ticker":"TEST"}),patch(
                    "server.moonlit_refresh.normalize_research_frame",return_value=pd.DataFrame({"Ticker":["TEST"]})),patch(
                    "server.moonlit_refresh.save_research_evidence",return_value=True):
                    await manager.enqueue(["TEST"],automatic=True)
                    try:
                        self.assertTrue(await asyncio.to_thread(entered.wait,3))
                        self.assertEqual(await manager.enqueue(["TEST"],automatic=False),["TEST"])
                        self.assertEqual(await manager.enqueue(["TEST"],automatic=False),[])
                    finally:release.set()
                    await asyncio.wait_for(manager.queue.join(),4)
                    self.assertEqual(manager.status()["pending"],[])
                    self.assertEqual(manager.status()["jobs"][0]["status"],"complete")
            finally:await manager.stop()
        with patch.dict("os.environ",{"MOONLIT_ENABLE_RESEARCH_HISTORY":"1"}):
            asyncio.run(run())
        self.assertEqual(calls,[{"_refresh":True,"completed_cache_refresh":False},{"_refresh":True}])
