"""Independent optional industry lane, offline provider mocks."""
import unittest
from unittest.mock import patch
import numpy as np,pandas as pd
from src.relative_evidence import industry_excess,reference_for
from server import relative_service
from src.market_hours import _calendar

class TestRelativeEvidence(unittest.TestCase):
    def setUp(self):
        dates=_calendar("XNYS").sessions_in_range("2025-01-02","2026-12-24")[-252:]
        self.dates=dates
        self.day=str(dates[-1].date())
        self.stock=[{"date":str(d.date()),"close":100+i*.1,"adjusted_close":100+i*.1,
                "volume":1000,"completed":True} for i,d in enumerate(dates)]
        self.payload={"instrument_scope":"full_equity","quote_currency":"USD","industry":"Semiconductors",
            "fetched_at":"2026-12-25T01:00:00+00:00","data_spine":{"calendar":"XNYS","market_status":"current",
            "completed_market_date":self.day,"expected_completed_date":self.day,"history_integrity":{"status":"verified"}},
            "price_history":self.stock}
        self.m=pd.Series(np.linspace(100,130,len(dates)),index=dates)
    def tearDown(self):
        relative_service.relative_payload.cache_clear()
    def runf(self,payload,proxy):
        relative_service.relative_payload.cache_clear()
        with patch.object(relative_service,"reference_prices",return_value={"SOXX":proxy}):
            return relative_service.relative_for_snapshot("TEST",payload)
    def test_named_proxy(self):
        self.assertEqual(reference_for({"industry":"Semiconductor Equipment & Materials","sector":"Technology"}),"SOXX")
        self.assertIsNone(reference_for({"sector":"Unknown"}))
    def test_no_etf_or_stale_predictions(self):
        for p in ({"instrument_scope":"etf","quote_currency":"USD"},{**self.payload,"data_spine":{**self.payload["data_spine"],"market_status":"behind"}}):
            relative_service.relative_payload.cache_clear()
            with patch.object(relative_service,"research_payload",return_value=p),patch.object(relative_service,"revalidate_market_date",side_effect=lambda x:x),patch.object(relative_service,"reference_prices") as fetch:
                r=relative_service.relative_payload("TEST")
                self.assertEqual(r["status"],"unavailable")
                self.assertIsNone(r["market"]);fetch.assert_not_called()
    def test_live_exact_xnys_grid_and_future_prefix(self):
        p=self.payload;m=self.m;dates=self.dates;stock=self.stock
        base=self.runf(p,m)
        self.assertEqual(base["status"],"observed")
        self.assertAlmostEqual(base["market"]["industry_excess20"],stock[-1]["adjusted_close"]/stock[-20]["adjusted_close"]-m.iloc[-1]/m.iloc[-20])
        self.assertEqual(self.runf(p,m.drop(dates[-150]))["market"],base["market"])
        self.assertEqual(self.runf(p,m.drop(dates[-5]))["status"],"unavailable")
        self.assertEqual(self.runf({**p,"price_history":stock[:-5]+stock[-4:]},m)["status"],"unavailable")
        extra=pd.Series([np.nan,1.,2.],index=pd.DatetimeIndex(["2026-12-29","2026-12-28","2026-12-29"]))
        future_rows=[{"date":str(d.date()),"close":None,"adjusted_close":None,"volume":None,"completed":True} for d in extra.index]
        r=self.runf({**p,"price_history":future_rows+stock},pd.concat([extra,m]))
        self.assertEqual(r["market"],base["market"])
