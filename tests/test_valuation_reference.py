import unittest
from datetime import datetime,timezone
from src.valuation_reference import valuation_quote,compare_valuation,group_for

DAY="2026-12-24"
TS=datetime(2026,12,24,18,0,tzinfo=timezone.utc).timestamp()
def info(s,p=100,teps=5,feps=10,**kw):
    base={"symbol":s,"quoteType":"EQUITY","currency":"USD","financialCurrency":"TWD",
          "regularMarketPrice":p,"regularMarketTime":TS,"trailingEps":teps,"forwardEps":feps,
          "trailingPE":p/teps if teps>0 else None,"forwardPE":p/feps if feps>0 else None}
    return {**base,**kw}
def q(s,p=100,teps=5,feps=10,**kw):return valuation_quote(info(s,p,teps,feps,**kw),s,DAY,"now")
class ValuationTests(unittest.TestCase):
    def test_cross_currency_per_share_arithmetic_only(self):
        v=q("TSM")
        self.assertEqual(v["status"],"available");self.assertEqual(v["trailing"],20);self.assertEqual(v["forward"],10)
        self.assertEqual(v["eps_assumption_shift"],1)
        self.assertEqual(v,q("TSM",enterpriseToEbitda=999,marketCap=1e99,financialCurrency="TWD"))
    def test_unsafe_multiples_withheld(self):
        self.assertIsNone(q("TSM",trailingPE=40)["trailing"])
        self.assertIsNone(q("TSM",epsTrailingTwelveMonths=1)["trailing"])
        self.assertIsNone(q("TSM",teps=-5)["trailing"])
        self.assertEqual(q("TSM",currency="TWD")["status"],"unavailable")
        self.assertEqual(q("TSM",quoteType="ETF")["status"],"unavailable")
        self.assertEqual(valuation_quote(info("OTHER"),"TSM",DAY,"now")["status"],"unavailable")
    def test_exact_completed_close_and_timestamp(self):
        self.assertEqual(valuation_quote(info("TSM"),"TSM",DAY,"now",101)["status"],"unavailable")
        self.assertEqual(valuation_quote(info("TSM"),"TSM",DAY,"now",100.1)["status"],"available")
        self.assertEqual(valuation_quote(info("TSM"),"TSM","2026-12-23","now")["status"],"unavailable")
        self.assertEqual(q("TSM",regularMarketTime=TS-3600)["status"],"unavailable")
    def test_mixed_forward_and_trailing_no_composite(self):
        target=q("TSM",100,10,4)
        peers={s:q(s,100,5,5) for s in ("UMC","GFS","TSEM")}
        v=compare_valuation(target,peers,"foundry")
        self.assertEqual(v["label"],"Mixed peer valuation")
        self.assertEqual(v["comparisons"]["trailing"]["gap"],-.5)
        self.assertEqual(v["comparisons"]["forward"]["gap"],.25)
        self.assertEqual(v["group"]["expected"],3)
        self.assertNotIn("TSM",v["group"]["members"])
    def test_coverage_and_date_no_silent_fallback(self):
        peers={"UMC":q("UMC"),"GFS":q("GFS")}
        t=q("TSM",50)
        v=compare_valuation(t,peers,"foundry")
        self.assertEqual(v["status"],"unavailable");self.assertIsNone(v["comparisons"]["forward"]["gap"])
        peers["TSEM"]={**q("TSEM"),"quote_session":"2026-12-23"}
        self.assertIsNone(compare_valuation(t,peers,"foundry")["comparisons"]["forward"]["peer_median"])
        peers["TSEM"]={**q("TSEM"),"ticker":"WRONG"}
        self.assertEqual(compare_valuation(t,peers,"foundry")["comparisons"]["forward"]["available"],2)
    def test_forward_only_forecast_dependency(self):
        target=q("TSM",100,-5,20);peers={s:q(s) for s in ("UMC","GFS","TSEM")}
        r=compare_valuation(target,peers,"foundry")
        self.assertEqual(r["status"],"partial");self.assertIn("forward only",r["label"])
    def test_deliberate_scope_and_no_fair_value(self):
        self.assertEqual(group_for("TSM","Semiconductors"),"foundry")
        self.assertIsNone(group_for("UNKNOWN","Semiconductors"))
        self.assertEqual(compare_valuation({"ticker":"EUV","status":"not_applicable"},{} ,None)["status"],"not_applicable")
if __name__=="__main__":unittest.main()
