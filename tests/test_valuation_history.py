import unittest
import pandas as pd
from src.market_hours import _calendar
from src.valuation_history import (VERSION,LIVE_HISTORY_VERSION,BAND,BAND_BOUNDARY_EPSILON,empty_history,_filed_bridge,_filed_eps_rows,_events,_four,self_valuation,filed_self_valuation)
DAY="2026-12-24"
def quote(**kw):return {"ticker":"XYZ","status":"available","quote_currency":"USD","financial_currency":"USD","quote_session":DAY,"price":80,"trailing_eps":4,"trailing":20,**kw}
def prices():
    index=_calendar("XNYS").sessions_in_range("2022-01-03",DAY)
    p=pd.DataFrame({"Close":120.,"Stock Splits":0.},index=index)
    p.iloc[-1,p.columns.get_loc("Close")]=80.
    return p
def events():
    dates=pd.date_range("2022-01-15","2027-01-15",freq=pd.DateOffset(months=3),tz="America/New_York")
    return pd.DataFrame({"Reported EPS":1.,"EPS Estimate":200.},index=dates)
def row(a,b,f,v,accn="0000000001-26-000001",form="10-Q"):
    return {"start":a,"end":b,"filed":f,"val":v,"accn":accn,"form":form}
def facts(rows):return {"cik":1,"facts":{"us-gaap":{"EarningsPerShareDiluted":{"units":{"USD/shares":rows}}}}}
class HistoryTests(unittest.TestCase):
    def test_36_prior_months_no_future_or_estimates(self):
        r=self_valuation(quote(),prices(),events(),"now")
        self.assertEqual(r["status"],"available");self.assertEqual(r["available"],36)
        self.assertEqual(r["median"],30);self.assertEqual(r["current"],20)
        self.assertEqual(r["class"],"below");self.assertEqual(r["percentile"],0)
        self.assertEqual(r["first_date"],"2023-12-29");self.assertEqual(r["last_date"],"2026-11-30")
        self.assertTrue(all(x["earnings_date"]<x["date"] for x in r["samples"]))
        self.assertTrue(all(x["date"]<DAY for x in r["current_events"]))
    def test_inconsistent_eps_and_splits_withheld(self):
        self.assertEqual(self_valuation(quote(trailing_eps=9),prices(),events(),"now")["status"],"unavailable")
        p=prices();p.loc["2025-12-01","Stock Splits"]=2
        self.assertEqual(self_valuation(quote(),p,events(),"now")["status"],"unavailable")
        p=prices().drop(columns=["Stock Splits"])
        self.assertEqual(self_valuation(quote(),p,events(),"now")["status"],"unavailable")
        self.assertEqual(self_valuation(quote(price=81),prices(),events(),"now")["status"],"unavailable")
    def test_missing_report_not_interpolated(self):
        e=events();e.loc["2026-10-15","Reported EPS"]=float("nan")
        self.assertEqual(self_valuation(quote(),prices(),e,"now")["status"],"unavailable")
        e=events().tz_localize(None)
        self.assertEqual(self_valuation(quote(),prices(),e,"now")["status"],"unavailable")
    def test_same_day_or_future_eps_excluded(self):
        ev={pd.Timestamp("2026-01-15"):1.,pd.Timestamp("2026-04-15"):1.,pd.Timestamp("2026-07-15"):1.,pd.Timestamp("2026-10-15"):1.,pd.Timestamp("2026-12-24"):99.}
        self.assertEqual(_four(ev,pd.Timestamp(DAY),None)[0],4.)
    def test_exact_month_end_coverage(self):
        p=prices();p=p.drop(index=[pd.Timestamp(x["date"]) for x in self_valuation(quote(),p,events(),"now")["samples"][:10]])
        r=self_valuation(quote(),p,events(),"now")
        self.assertEqual(r["available"],26);self.assertEqual(r["class"],"unknown")
    def test_filed_bridge_availability_and_matching_fiscal(self):
        annual=row("2025-01-01","2025-12-31","2026-02-01",4,"0000000001-26-000011","10-K")
        cur=row("2026-01-01","2026-09-30","2026-11-01",3)
        prior=row("2025-01-01","2025-09-30","2026-11-01",2)
        bad=row("2026-01-01","2026-09-30","2027-01-01",100,"0000000001-27-000001")
        rr=_filed_eps_rows(facts([annual,cur,prior,bad]))
        self.assertEqual(_filed_bridge(rr,pd.Timestamp("2026-12-24"),None)[0],5)
        self.assertIsNone(_filed_bridge(rr,pd.Timestamp("2026-11-01"),None)) # annual stale, same-day report unavailable
        self.assertIsNone(_filed_bridge(_filed_eps_rows(facts([annual,cur])),pd.Timestamp(DAY),None))
        self.assertIsNone(_filed_bridge(rr,pd.Timestamp(DAY),pd.Timestamp("2026-01-01")))
    def test_filed_source_cross_currency_blocked(self):
        self.assertEqual(filed_self_valuation(quote(financial_currency="EUR"),prices(),facts([]),"now")["status"],"unavailable")

def _constant_eps_facts():
    """Synthetic 4 EPS per year, consistent 1/2/3 cumulative quarter EPS."""
    rows=[]
    for year in range(2021,2027):
        a,b=f"{year}-01-01",f"{year}-12-31"
        rows.append(row(a,b,f"{year+1}-01-25",4,f"0000000001-{str(year+1)[-2:]}-000001","10-K"))
        for q,(m,d,fm) in enumerate(((3,31,4),(6,30,7),(9,30,10)),start=1):
            filing=f"{year}-{fm:02d}-25"
            accn=f"0000000001-{str(year)[-2:]}-00000{q+1}"
            rows.append(row(a,f"{year}-{m:02d}-{d}",filing,q,accn))
            rows.append(row(f"{year-1}-01-01",f"{year-1}-{m:02d}-{d}",filing,q,accn))
    return facts(rows)

def test_live_history_inclusive_edges_and_frozen_default_for_both_sources():
    # Earlier monthly prices 80 / EPS 4 = 20; today prices 64 or 96
    # produce exact mathematical gaps +/-20%, represented asymmetrically in IEEE floats.
    for evaluator,source in ((self_valuation,events()),(filed_self_valuation,_constant_eps_facts())):
        for px,expected in ((64.,"below"),(96.,"above"),(64.000001,"near"),(95.999999,"near")):
            p=prices();p.loc[:,"Close"]=80.;p.iloc[-1,p.columns.get_loc("Close")]=px
            t=quote(price=px,trailing=px/4)
            legacy=evaluator(t,p,source,"now")
            live=evaluator(t,p,source,"now",live_comparison=True)
            assert legacy["status"]==live["status"]=="available"
            assert legacy["version"]==VERSION and "comparison_policy" not in legacy
            assert live["version"]==LIVE_HISTORY_VERSION
            assert live["comparison_policy"]=={"threshold":BAND,"inclusive_boundary_epsilon":BAND_BOUNDARY_EPSILON}
            assert legacy["samples"]==live["samples"] and legacy["gap"]==live["gap"]
            assert live["class"]==expected
            assert legacy["class"]==("below" if legacy["gap"]<=-BAND else "above" if legacy["gap"]>=BAND else "near")
        unavailable=evaluator(quote(status="unavailable"),prices(),source,"now",live_comparison=True)
        assert unavailable["status"]=="unavailable" and unavailable["version"]==LIVE_HISTORY_VERSION
        assert unavailable["class"]=="unknown" and unavailable["comparison_policy"]["inclusive_boundary_epsilon"]==1e-12
    empty=empty_history("not applicable",live_comparison=True)
    assert empty["version"]==LIVE_HISTORY_VERSION and empty["gap"] is None


def test_live_history_prefix_and_session_reject_malformed_completed_dates_only():
    for evaluator,source in ((self_valuation,events()),(filed_self_valuation,_constant_eps_facts())):
        p=prices();good=evaluator(quote(),p,source,"now",live_comparison=True)
        assert good["status"]=="available"
        future=p.iloc[[-1]].copy()
        future.index=pd.DatetimeIndex(["2027-01-04"]).tz_localize(p.index.tz)
        expanded=pd.concat([p,future,future])
        with_future=evaluator(quote(),expanded,source,"now",live_comparison=True)
        assert with_future==good
        # The frozen path keeps its original stricter full-container duplicate check.
        assert evaluator(quote(),expanded,source,"now")["status"]=="unavailable"
        unsorted=pd.concat([p.iloc[[1]],p.iloc[[0]],p.iloc[2:]])
        assert evaluator(quote(),unsorted,source,"now",live_comparison=True)["status"]=="unavailable"
        duplicate=pd.concat([p.iloc[[0]],p])
        assert evaluator(quote(),duplicate,source,"now",live_comparison=True)["status"]=="unavailable"
        ambiguous=p.copy();idx=list(ambiguous.index);idx[0]="01/02/2022";ambiguous.index=pd.Index(idx,dtype=object)
        assert evaluator(quote(),ambiguous,source,"now",live_comparison=True)["status"]=="unavailable"
        for day in ("NaT","12/24/2026","2026-12-24T00:00:00","2026-12-25",None):
            assert evaluator(quote(quote_session=day),p,source,"now",live_comparison=True)["status"]=="unavailable"

def test_live_history_nonfinite_current_eps_and_malformed_filing_shapes_withheld():
    e=events();e.loc[:,"Reported EPS"]=1e308
    r=self_valuation(quote(),prices(),e,"now",live_comparison=True)
    assert r["status"]=="unavailable" and r["current"] is None
    assert "reconstructed_eps" not in r and "eps_gap" not in r
    for malformed in (["bad"],{"facts":[]},facts(["bad"]),facts([row("2026-01-01","09/30/2026","2026-11-01",3)])):
        r=filed_self_valuation(quote(),prices(),malformed,"now",live_comparison=True)
        assert r["status"]=="unavailable" and r["version"]==LIVE_HISTORY_VERSION
        assert r["current"] is None
