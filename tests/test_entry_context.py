import unittest
import numpy as np
import pandas as pd
from src.entry_context import wilder_rsi,compute_entry_context
from src.market_hours import _calendar

DAY="2026-12-24"
def stock(**kw):
    idx=_calendar("XNYS").sessions_in_range("2025-12-01",DAY)[-252:]
    values=np.r_[np.linspace(80,100,len(idx)-20),np.linspace(100,70,20)]
    p=pd.DataFrame({"Adj Close":values,"Close":values*1.2},index=idx);p.attrs["adjusted_close_source"]="provider";return p
def spine(**kw):return {"calendar":"XNYS","market_status":"current","expected_completed_date":DAY,"completed_market_date":DAY,"history_integrity":{"status":"verified","completed_rows_checked":252},**kw}
def result(p,s=None):return compute_entry_context(p,s or spine(),ticker="TEST",instrument_scope="full_equity",currency="USD")
class EntryTests(unittest.TestCase):
    def test_wilder_seed_and_edges(self):
        a=pd.Series(np.arange(1,40,dtype=float));b=a.iloc[::-1].reset_index(drop=True);c=pd.Series([5.]*39)
        self.assertTrue(wilder_rsi(a).iloc[:14].isna().all())
        self.assertEqual(wilder_rsi(a).iloc[-1],100);self.assertEqual(wilder_rsi(b).iloc[-1],0);self.assertEqual(wilder_rsi(c).iloc[-1],50)
        d=pd.Series([100.,101.,100.,101.,100.])
        self.assertAlmostEqual(wilder_rsi(d,2).iloc[2],50)
        self.assertAlmostEqual(wilder_rsi(d,2).iloc[3],75)
        self.assertAlmostEqual(wilder_rsi(d,2).iloc[4],37.5)
    def test_stock_only_no_benchmark_no_intraday(self):
        p=stock();r=result(p)
        self.assertEqual(r["status"],"observed")
        self.assertAlmostEqual(r["entry"]["depth"],.30)
        self.assertAlmostEqual(r["price_risk"]["stock_drawdown"]["value"],-.30)
        self.assertEqual(r["entry"]["rsi_pressure"],"oversold")
        nextrow=p.iloc[-1:].copy();nextrow.index=pd.DatetimeIndex(["2026-12-28"]);nextrow["Adj Close"]=999.
        with_partial=pd.concat([p,nextrow]);with_partial.attrs=p.attrs.copy()
        self.assertEqual(result(with_partial),r)
    def test_missing_duplicate_invalid_mismatched_basis(self):
        p=stock();self.assertEqual(result(p.iloc[:-1])["status"],"unavailable")
        bad=p.copy();bad.iloc[-4,0]=np.nan;self.assertEqual(result(bad)["status"],"unavailable")
        dup=pd.concat([p,p.iloc[-1:]]);dup.attrs=p.attrs.copy();self.assertEqual(result(dup)["status"],"unavailable")
        no=p.copy();no.attrs={};self.assertEqual(result(no)["status"],"unavailable")
        self.assertEqual(result(p,spine(market_status="behind"))["status"],"unavailable")
        self.assertEqual(result(p,spine(history_integrity={"status":"verified","completed_rows_checked":200}))["status"],"unavailable")

    def test_exact_calendar_and_200_row_contract(self):
        p=stock()
        for missing in (-150,-199,-249):
            bad=p.drop(p.index[missing]);bad.attrs=p.attrs.copy()
            state=spine(history_integrity={"status":"verified","completed_rows_checked":len(bad)})
            self.assertEqual(result(bad,state)["status"],"unavailable")
        for size in (199,200):
            suffix=p.tail(size).copy()
            state=spine(history_integrity={"status":"verified","completed_rows_checked":size})
            self.assertEqual(result(suffix,state)["status"],"observed" if size==200 else "unavailable")
        holiday=p.iloc[-1:].copy();holiday.index=pd.DatetimeIndex(["2026-12-19"])
        bad=pd.concat([p,holiday]).sort_index();bad.attrs=p.attrs.copy()
        self.assertEqual(result(bad)["status"],"unavailable")

    def test_known_future_rows_are_ignored_but_ambiguous_dates_fail(self):
        p=stock();expected=result(p)
        extra=p.iloc[-3:].copy();extra.index=pd.DatetimeIndex(["2026-12-29","2026-12-28","2026-12-29"])
        extra["Adj Close"]=np.nan
        f=pd.concat([extra,p]);f.attrs=p.attrs.copy()
        self.assertEqual(result(f),expected)
        f.index=f.index.astype(str).to_list()[:-1]+["12/24/26"]
        self.assertEqual(result(f)["status"],"unavailable")
