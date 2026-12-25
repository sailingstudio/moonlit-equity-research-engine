from __future__ import annotations
import unittest
from datetime import date
import pandas as pd
import numpy as np
from src.financial_health import analyze_financial_health, _score, METRICS, VERSION
from server.research_service import research_evidence_row
from src.evidence_store import normalize_research_frame, save_research_evidence, load_latest_research_evidence
from src.model_identity import model_identity
from tempfile import TemporaryDirectory
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

DATE=date(2026,12,25)
INFO={"sector":"Technology","industry":"Semiconductors","financialCurrency":"TWD","currency":"USD","marketCap":100,"trailingPE":12,"regularMarketPrice":15}
D=["2025-12-31","2024-12-31"]
def frame(rows, dates=D):
    return pd.DataFrame.from_dict(rows,orient="index",columns=pd.to_datetime(dates))
def fixture():
    return [
        frame({"Total Revenue":[120,100],"Operating Income":[24,15],"Net Income Including Noncontrolling Interests":[18,12]}),
        frame({"Total Assets":[160,140],"Total Debt":[30,35],"Current Assets":[75,60],"Current Liabilities":[40,40],
               "Total Non Current Assets":[85,80],"Total Liabilities Net Minority Interest":[80,75],"Total Equity Gross Minority Interest":[80,65]}),
        frame({"Operating Cash Flow":[30,22],"Capital Expenditure":[-8,-6]})
    ]
def run(f=None,info=None,scope="full_equity",asof=DATE):
    return analyze_financial_health(info or INFO,*(f or fixture()),instrument_scope=scope,as_of=asof)
def check(r,k):
    return next(c for c in r["checks"] if c["id"]==k)

class HealthTests(unittest.TestCase):
    def test_clean_score_and_formula(self):
        r=run()
        self.assertEqual(r["status"],"complete");self.assertEqual(r["checks_available"],8)
        self.assertEqual(r["coverage"],1);self.assertEqual(r["version"],VERSION)
        self.assertEqual(sum(c["weight"] for c in r["checks"]),100)
        self.assertAlmostEqual(check(r,"operating_margin")["value"],24/120)
        self.assertAlmostEqual(check(r,"operating_roa")["value"],24/150)
        self.assertAlmostEqual(check(r,"cash_earnings")["value"],12/150)
        self.assertAlmostEqual(check(r,"fcf_margin")["value"],22/120)
        self.assertAlmostEqual(check(r,"debt_service")["value"],1)
        self.assertAlmostEqual(check(r,"current_ratio")["value"],75/40)
        self.assertAlmostEqual(check(r,"revenue_change")["value"],.2)
        self.assertAlmostEqual(check(r,"margin_change")["value"],.05)
        self.assertEqual(r["score"],round(sum(c["points"] for c in r["checks"])))
        self.assertLessEqual(r["weight_sensitivity"]["lower"],r["score"]+.5)
        self.assertGreaterEqual(r["weight_sensitivity"]["upper"],r["score"]-.5)

    def test_no_market_price_contamination(self):
        r=run()
        q=run(info={**INFO,"currency":"EUR","marketCap":1e20,"trailingPE":600,"regularMarketPrice":10000,"profitMargins":.01,"totalDebt":1e14})
        self.assertEqual(r,q)
        self.assertEqual(r["financial_currency"],"TWD")

    def test_missing_data_is_range_not_midpoint(self):
        f=fixture();f[2]=f[2].drop(index="Capital Expenditure")
        r=run(f)
        self.assertIsNone(r["score"]);self.assertEqual(r["checks_available"],7)
        self.assertAlmostEqual(r["upper"]-r["lower"],12.5)
        self.assertIsNone(check(r,"fcf_margin")["points"])
        self.assertIsNone(r["weight_sensitivity"])

    def test_no_stale_statement_fallback(self):
        f=fixture();f[2]=f[2].iloc[:,1:]
        r=run(f)
        self.assertEqual(r["period"],"2025-12-31");self.assertEqual(r["source_dates"]["cashflow"],"2024-12-31")
        self.assertIsNone(check(r,"fcf_margin")["value"]);self.assertIsNone(r["score"])

    def test_no_missing_prior_year_jump(self):
        f=fixture()
        for i in range(3):f[i].columns=pd.to_datetime(["2025-12-31","2023-12-31"])
        r=run(f);self.assertIsNone(r["prior_period"]);self.assertIsNone(check(r,"revenue_change")["value"]);self.assertIsNone(r["score"])

    def test_newest_dates_not_column_order(self):
        f=fixture()
        for i in range(3):f[i]=f[i].iloc[:,::-1]
        self.assertEqual(run(f),run())

    def test_annual_staleness_and_future_date(self):
        r=run(asof=date(2028,1,1));self.assertEqual(r["status"],"stale");self.assertIsNone(r["score"])
        r=run(asof=date(2025,12,1));self.assertEqual(r["period"],"2024-12-31");self.assertIsNone(r["prior_period"]);self.assertIsNone(r["score"])

    def test_same_period_accounting_identity_and_disagreement(self):
        f=fixture();f[1]=f[1].drop(index="Total Assets")
        r=run(f);self.assertEqual(r["score"],run()["score"])
        self.assertEqual(r["facts"]["assets"]["field"],"Current Assets + Total Non Current Assets")
        f[1].loc["Total Equity Gross Minority Interest",pd.Timestamp(D[0])]=20
        r=run(f);self.assertIsNone(r["score"]);self.assertIsNone(check(r,"operating_roa")["points"])
        self.assertEqual(r["facts"]["assets"]["field"],"Conflicting same-period accounting identities")

    def test_no_ambiguity_from_duplicate_columns(self):
        f=fixture();f[0]=pd.concat([f[0],f[0].iloc[:,:1]],axis=1)
        r=run(f);self.assertIsNone(r["score"]);self.assertIsNone(check(r,"operating_margin")["value"])

    def test_debt_with_nonpositive_cash_flow_noncompensatory(self):
        f=fixture();f[2].loc["Operating Cash Flow",pd.Timestamp(D[0])]=-20
        r=run(f);self.assertEqual(r["label"],"Review required")
        self.assertEqual(check(r,"debt_service")["score"],0);self.assertIsNone(check(r,"debt_service")["value"])
        self.assertEqual(check(r,"cash_earnings")["score"],0)
        self.assertIn("debt_without_cash",[x["id"] for x in r["flags"]])

    def test_high_composite_does_not_hide_failed_cash_check(self):
        f=fixture();f[2].loc["Capital Expenditure",pd.Timestamp(D[0])]=-65
        r=run(f)
        self.assertTrue(r["score"]>=65)
        self.assertEqual(check(r,"fcf_margin")["score"],0)
        self.assertIn("Uneven",r["label"])
        self.assertIn("negative_fcf",[v["id"] for v in r["flags"]])

    def test_explicit_zero_debt_and_liability_not_missing(self):
        f=fixture();f[1].loc["Total Debt",pd.Timestamp(D[0])]=0;f[1].loc["Current Liabilities",pd.Timestamp(D[0])]=0
        r=run(f)
        self.assertEqual(check(r,"debt_service")["score"],100)
        self.assertEqual(check(r,"current_ratio")["score"],100);self.assertIsNone(check(r,"current_ratio")["value"])
        self.assertEqual(r["checks_available"],8)

    def test_book_loss_cash_backing_cap(self):
        f=fixture();f[0].loc["Net Income Including Noncontrolling Interests",pd.Timestamp(D[0])]=-25
        r=run(f);self.assertEqual(check(r,"cash_earnings")["score"],60)
        self.assertIn("book_loss",[v["id"] for v in r["flags"]])

    def test_capex_sign_and_continuing_cfo(self):
        f=fixture();f[2].loc["Capital Expenditure"]=[8,6]
        self.assertEqual(run(f)["score"],run()["score"])
        f[2]=f[2].rename(index={"Operating Cash Flow":"Cash Flow From Continuing Operating Activities"})
        self.assertEqual(run(f)["score"],run()["score"])
        f[2].loc["Cash From Discontinued Operating Activities"]=[4,0]
        self.assertIsNone(run(f)["score"])

    def test_financials_reit_utility_and_fund_not_scored(self):
        for sector in ("Financial Services","Real Estate","Utilities"):
            r=run(info={**INFO,"sector":sector});self.assertEqual(r["status"],"not_applicable");self.assertIsNone(r["score"])
        self.assertEqual(run(scope="price_only_etf")["status"],"not_applicable")
        self.assertEqual(run(info={**INFO,"sector":None})["status"],"limited")
        self.assertEqual(run(info={**INFO,"financialCurrency":None})["status"],"limited")

    def test_anchors_and_monotonic_properties(self):
        for ident,pillar,label,unit,formula,anchors in METRICS:
            for x,y in anchors:self.assertEqual(_score(x,anchors),y)
            values=[_score(float(x),anchors) for x in np.linspace(anchors[0][0],anchors[-1][0],50)]
            self.assertTrue(all(0<=x<=100 for x in values))
            self.assertTrue(all(a>=b if ident=="debt_service" else a<=b for a,b in zip(values,values[1:])))

    def test_concurrent_first_open_health_evidence_store(self):
        for _ in range(3):
            with TemporaryDirectory() as d:
                base=Path(d)
                def write(i):
                    row={"Ticker":"H","computed_at":f"2026-12-25T05:01:{i:02d}+00:00","market_as_of":"2026-12-24",
                         "analysis_status":"complete","financial_health_score":i,"financial_health_version":VERSION,
                         **model_identity(period="5y",instrument_scope="full_equity")}
                    return save_research_evidence(base,pd.DataFrame([row]))
                with ThreadPoolExecutor(max_workers=6) as ex:list(ex.map(write,range(12)))
                self.assertEqual(load_latest_research_evidence(base,["H"]).iloc[0]["financial_health_score"],11)

    def test_new_compact_fields_independent_and_old_records_not_fabricated(self):
        p={"ticker":"TEST","financial_health":run(),"instrument_scope":"full_equity"}
        r=normalize_research_frame([research_evidence_row(p)]).iloc[0]
        self.assertEqual(r["financial_health_score"],run()["score"])
        self.assertEqual(r["financial_health_period"],"2025-12-31")
        old=normalize_research_frame([{"Ticker":"OLD"}]).iloc[0]
        self.assertTrue(pd.isna(old["financial_health_score"]))

if __name__=="__main__":unittest.main()
