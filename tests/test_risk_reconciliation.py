"""Reconcile the historical observed-risk rubric independently of current risk."""
import unittest
from src.risk_reconciliation import risk_grade_reconciliation, VERSION
DAY="2026-12-24"
def spine(**kw):return {"market_status":"current","expected_completed_date":DAY,"completed_market_date":DAY,"history_integrity":{"status":"verified"},**kw}
def setup(**kw):
    return {"ticker":"T","as_of":DAY,"status":"observed",
            "price_risk":{"sessions":20,"stock_drawdown":{"value":-.158},"stock_downside_vol":.35},**kw}

class RiskReconciliationTests(unittest.TestCase):
    def test_exact_frozen_worst_risk_band(self):
        for loss,vol,grade,a,b in [(.049,.149,"R1",0,0),(.05,.1,"R2",1,0),(.10,.01,"R3",2,0),(.20,0,"R4",3,0),(.01,.50,"R4",0,3)]:
            p=setup(price_risk={"sessions":20,"stock_drawdown":{"value":-loss},"stock_downside_vol":vol})
            r=risk_grade_reconciliation(spine(),p)
            self.assertEqual(r["version"],VERSION)
            self.assertEqual(r["risk"],{"grade":grade,"drawdown_band":a,"downside_vol_band":b})
        self.assertIsNone(risk_grade_reconciliation(spine(),None)["risk"]["grade"])
    def test_withhold_stale_or_bad_history(self):
        for s in (spine(market_status="behind"),spine(expected_completed_date="2026-12-23"),spine(history_integrity={"status":"limited"})):
            self.assertIsNone(risk_grade_reconciliation(s,setup())["risk"]["grade"])
    def test_nonfinite_and_missing_inputs_withheld(self):
        for loss,vol,sessions in [(None,.1,20),(float("nan"),.1,20),(-1,.1,20),(.05,.1,20),(-.1,float("inf"),20),(-.1,-.1,20),(-.1,.1,19)]:
            p=setup(price_risk={"sessions":sessions,"stock_drawdown":{"value":loss},"stock_downside_vol":vol})
            self.assertIsNone(risk_grade_reconciliation(spine(),p)["risk"]["grade"])
