"""Adversarial arithmetic/independence checks; synthetic prices, no provider calls.

These tests do not establish forecasting validity. Frozen default behavior is
compared with the opt-in live changes where applicable.
"""
from datetime import date
import math
import statistics
import numpy as np
import pandas as pd
import pytest

from src.entry_context import wilder_rsi
from src.market_evidence import observed_risk_grade, risk_metrics, lifecycle_features, replay_lifecycle
from src.relative_evidence import industry_excess, LIVE_RELATIVE_VERSION
from src.valuation_reference import compare_valuation, VERSION as VAL_VERSION, LIVE_COMPARISON_VERSION
from src.financial_health import analyze_financial_health
from src.evidence_registry import registry
from moonlit_sdk.claims import metric_specs


def test_rsi_constant_up_down_and_gap():
    index=pd.RangeIndex(35)
    flat=pd.Series(np.repeat(100.,len(index)),index=index)
    up=pd.Series(np.arange(100.,135.),index=index)
    down=pd.Series(np.arange(135.,100.,-1),index=index)
    assert wilder_rsi(flat).iloc[:14].isna().all()
    assert wilder_rsi(flat).iloc[-1]==50
    assert wilder_rsi(up).iloc[-1]==100
    assert wilder_rsi(down).iloc[-1]==0
    up.iloc[10]=np.nan
    assert wilder_rsi(up).isna().all() # no fill into a seeded recursion


def test_same_return_multiset_different_path_and_units():
    alternating=[.025,-.025]*9+[0.]
    clustered=[.025]*9+[-.025]*9+[0.]
    def path(returns):
        # 21 closes: leading extra close adds a zero return to vol20, while
        # drawdown20/downside20 use precisely the last 20 closes/19 returns.
        return pd.Series(np.r_[100.,100.,100*np.cumprod(1+np.asarray(returns))])
    c1,c2=path(alternating),path(clustered)
    one,two=(risk_metrics(c,pd.Series(np.repeat(100.,len(c)))) for c in (c1,c2))
    assert c1.iloc[-1]==pytest.approx(c2.iloc[-1])
    assert one["vol20"]==pytest.approx(statistics.stdev([0.]+alternating)*math.sqrt(252))
    assert one["vol20"]==pytest.approx(two["vol20"])
    assert one["downside20"]==pytest.approx(two["downside20"])
    assert one["downside20"]==pytest.approx(math.sqrt(sum(min(x,0)**2 for x in alternating)/19)*math.sqrt(252))
    assert one["drawdown20"]==pytest.approx(.029864,abs=1e-6)
    assert two["drawdown20"]==pytest.approx(.203764,abs=1e-6)
    assert (one["grade"],two["grade"])==("R2","R4")
    assert one["beta126"] is None and one["vol63"] is None
    # 20 closes are sufficient for 20-close drawdown/downside but not vol20.
    short=risk_metrics(c1.iloc[-20:],pd.Series(np.repeat(100.,len(c1)),index=c1.index).iloc[-20:])
    assert short["vol20"] is None
    assert short["drawdown20"]==pytest.approx(one["drawdown20"])


def test_stock_risk_scale_invariance_and_independent_benchmark_missingness():
    rng=np.random.default_rng(42);idx=pd.RangeIndex(200)
    m=rng.normal(.0001,.01,len(idx));e=rng.normal(0,.006,len(idx))
    c=pd.Series(100*np.exp(np.cumsum(1.2*m+e)),index=idx)
    spy=pd.Series(200*np.exp(np.cumsum(m)),index=idx)
    original=risk_metrics(c,spy);scaled=risk_metrics(10*c,3*spy)
    for k in ("vol20","vol63","vol126","beta126","drawdown20","downside20"):
        assert scaled[k]==pytest.approx(original[k],abs=1e-12)
    assert scaled["grade"]==original["grade"]
    constant=risk_metrics(c,pd.Series(np.repeat(100.,len(c)),index=idx))
    assert constant["beta126"] is None
    for k in ("vol20","vol63","vol126","drawdown20","downside20"):
        assert constant[k]==pytest.approx(original[k])
    assert constant["grade"]==original["grade"]
    assert risk_metrics(pd.Series(np.repeat(100.,len(c)),index=idx),spy)["vol63"]==0


@pytest.mark.parametrize("cut",(.05,.10,.20))
def test_exact_inclusive_live_drawdown_boundary_is_not_frozen_threshold_tuning(cut):
    grade=observed_risk_grade(cut,0.,corrected=True)
    assert observed_risk_grade(cut-1e-14,0.,corrected=True)==grade
    assert observed_risk_grade(cut-2e-12,0.,corrected=True)!=grade
    assert observed_risk_grade(cut-1e-14,0.,corrected=False)!=grade


@pytest.mark.parametrize("cut",(.15,.30,.50))
def test_exact_inclusive_live_downside_boundary_is_not_frozen_threshold_tuning(cut):
    grade=observed_risk_grade(0.,cut,corrected=True)
    assert observed_risk_grade(0.,cut-1e-14,corrected=True)==grade
    assert observed_risk_grade(0.,cut-2e-12,corrected=True)!=grade
    assert observed_risk_grade(0.,cut-1e-14,corrected=False)!=grade


def test_lifecycle_prefix_causal_and_eligibility_gap_resets():
    values=np.r_[np.repeat(100.,260),np.linspace(100,75,20),np.linspace(75,90,20),np.linspace(90,81,8)]
    idx=pd.bdate_range("2020-01-01",periods=len(values))
    c=pd.Series(values,index=idx);v=pd.Series(1e6,index=idx);spy=pd.Series(100*np.exp(.0001*np.arange(len(idx))),index=idx)
    valid=pd.Series(True,index=idx)
    def states(c,v,valid,spy):
        f=lifecycle_features(c,c,v,valid,spy)
        f["eligible"] &= spy.rolling(20,min_periods=20).count().eq(20) # live calendar-matched gate
        return replay_lifecycle(c,f)
    full=states(c,v,valid,spy)
    cut=idx[-8];part=states(c.loc[:cut],v.loc[:cut],valid.loc[:cut],spy.loc[:cut])
    pd.testing.assert_frame_equal(full.loc[:cut],part,check_dtype=False)
    assert (full["state"]==2).any() # accelerating pressure
    assert full["state"].isin([6,7,8,10]).any() # at least one descriptive repair phase
    assert (full["state"]==9).any() # explicitly observed retest; not predictive
    for dt,row in full.dropna(subset=["episode_start"]).iterrows():
        for col in ("peak_date","known_trough_date","episode_start"):
            assert pd.Timestamp(row[col])<=dt
    broken=valid.copy();broken.iloc[-3]=False
    assert pd.isna(states(c,v,broken,spy)["state"].iloc[-1])
    # Interior benchmark gap in the 20-close comparison must not masquerade as
    # a confirmed repair even when both endpoint prices exist.
    bad_spy=spy.copy();bad_spy.iloc[-5]=np.nan
    assert pd.isna(states(c,v,valid,bad_spy)["state"].iloc[-1])


def relative_fixture():
    from src.market_hours import _calendar
    idx=_calendar("XNYS").sessions_in_range("2024-01-02","2026-12-24")[-300:]
    rng=np.random.default_rng(7)
    a=rng.normal(0,.01,len(idx));b=rng.normal(0,.012,len(idx))
    proxy=pd.Series(100*np.exp((a+b).cumsum()),index=idx)
    stock=1.3*a+.7*b;stock[-19:]+=.003
    c=pd.Series(100*np.exp(stock.cumsum()),index=idx)
    return idx,c,proxy


def test_live_industry_simple_excess_not_vetoed_by_prior_fit_gap():
    idx,c,proxy=relative_fixture()
    day=str(idx[-1].date())
    observed=float(proxy.iloc[-1]/proxy.loc[idx[-20]]-1)
    live=industry_excess(c,proxy.drop(idx[-100]),day)
    assert live["industry_return20"]==pytest.approx(observed)
    assert live["industry_excess20"]==pytest.approx(float(c.iloc[-1]/c.iloc[-20]-1)-observed)
    assert live["relative_method"]["version"]==LIVE_RELATIVE_VERSION
    assert live["relative_method"]["industry_excess"]["status"]=="observed"
    assert "residual_repair" not in live
    incomplete=industry_excess(c,proxy.drop(idx[-5]),day)
    assert incomplete["industry_return20"] is None and incomplete["industry_excess20"] is None
    assert incomplete["relative_method"]["industry_excess"]["status"]=="unavailable"


def test_live_full_relative_matches_incumbent_formula_and_ambiguous_proxy_isolated():
    idx,c,proxy=relative_fixture()
    day=str(idx[-1].date())
    observed=float(proxy.iloc[-1]/proxy.iloc[-20]-1)
    live=industry_excess(c,proxy,day)
    assert live["industry_return20"]==pytest.approx(observed,abs=1e-12)
    assert live["industry_excess20"]==pytest.approx(float(c.iloc[-1]/c.iloc[-20]-1)-observed,abs=1e-12)
    for bad in (pd.concat([proxy,proxy.iloc[-1:]]),proxy.drop(idx[-5]),proxy.mask(proxy.index==idx[-5])):
        partial=industry_excess(c,bad,day)
        assert partial["industry_excess20"] is None
    same=industry_excess(c,c,day)
    assert same["industry_excess20"]==0


def quote(t,trail=20.,forward=20.,**kw):
    return {"ticker":t,"status":"available","quote_currency":"USD","quote_session":"2026-12-24",
            "trailing":trail,"forward":forward,**kw}


def test_live_valuation_boundary_does_not_change_frozen_rule():
    target=quote("TSM",16.,24.)
    peers={s:quote(s) for s in ("UMC","GFS","TSEM")}
    frozen=compare_valuation(target,peers,"foundry")
    live=compare_valuation(target,peers,"foundry",business_aware=True)
    assert frozen["version"]==VAL_VERSION
    assert live["version"]==LIVE_COMPARISON_VERSION
    assert live["comparison_policy"]["inclusive_boundary_epsilon"]==1e-12
    assert live["comparisons"]["trailing"]["gap"]==frozen["comparisons"]["trailing"]["gap"]
    assert live["comparisons"]["forward"]["gap"]==frozen["comparisons"]["forward"]["gap"]
    assert live["comparisons"]["trailing"]["class"]=="below"
    assert live["comparisons"]["forward"]["class"]=="above"
    near=compare_valuation(quote("TSM",20*(.8+1e-8),20*(1.2-1e-8)),peers,"foundry",business_aware=True)
    assert near["comparisons"]["trailing"]["class"]=="near"
    assert near["comparisons"]["forward"]["class"]=="near"


def test_live_valuation_requires_valid_target_and_current_numeric_peers():
    peers={s:quote(s) for s in ("UMC","GFS","TSEM")}
    for bad in (quote("TSM",status="unavailable"),quote("TSM",quote_currency="TWD"),quote("TSM",quote_session=None)):
        assert compare_valuation(bad,peers,"foundry",business_aware=True)["status"]=="unavailable"
    peers["GFS"]=quote("GFS",trail="20.0") # external string cannot silently enter median
    r=compare_valuation(quote("TSM",trail=16),peers,"foundry",business_aware=True)
    assert r["comparisons"]["trailing"]["available"]==2
    assert r["comparisons"]["trailing"]["peer_median"] is None
    assert r["comparisons"]["forward"]["available"]==3
    assert r["comparisons"]["forward"]["class"]=="near"
    peers["GFS"]=quote("GFS",quote_session="2026-12-23")
    r=compare_valuation(quote("TSM"),peers,"foundry",business_aware=True)
    assert r["comparisons"]["forward"]["available"]==2
    assert r["comparisons"]["forward"]["peer_median"] is None
    peers["GFS"]=["malformed peer row"]
    r=compare_valuation(quote("TSM"),peers,"foundry",business_aware=True)
    assert r["comparisons"]["forward"]["available"]==2
    assert r["comparisons"]["forward"]["peer_median"] is None
    na=compare_valuation({"ticker":"EUV","status":"not_applicable"},{} ,None,business_aware=True)
    assert na["status"]=="not_applicable" and na["version"]==LIVE_COMPARISON_VERSION


def test_live_valuation_even_median_is_finite_with_large_positive_values():
    # Deliberate extreme finite synthetic values exercise arithmetic only,
    # not a plausible issuer valuation or an approval of source quality.
    peers={s:quote(s,trail=1e308,forward=1e308) for s in ("DHI","PHM","NVR","TOL","KBH","MTH")}
    v=compare_valuation(quote("LEN",trail=1e308,forward=1e308,eps_assumption_shift="invalid"),peers,"homebuilding",business_aware=True)
    assert v["comparisons"]["forward"]["available"]==6
    assert v["comparisons"]["forward"]["peer_median"]==1e308
    assert v["comparisons"]["forward"]["gap"]==0
    assert v["comparisons"]["forward"]["class"]=="near"
    assert not v["large_eps_assumption"]


def statement_fixture():
    dates=pd.to_datetime(["2025-12-31","2024-12-31","2026-12-31"])
    fin=pd.DataFrame([[100,80,900],[20,8,800],[15,5,700]],
                     index=["Total Revenue","Operating Income","Net Income"],columns=dates)
    bal=pd.DataFrame([[100,80,900],[30,25,100],[30,24,500],[15,12,10],[55,43,800]],
                     index=["Total Assets","Total Debt","Current Assets","Current Liabilities","Stockholders Equity"],columns=dates)
    cash=pd.DataFrame([[25,15,600],[-5,-4,-1]],index=["Operating Cash Flow","Capital Expenditure"],columns=dates)
    return fin,bal,cash


def test_annual_health_units_period_scope_and_no_price_dependence():
    fin,bal,cash=statement_fixture();info={"sector":"Technology","industry":"Semiconductors","financialCurrency":"USD","regularMarketPrice":10.}
    def measure(f,b,c,opts=info):return analyze_financial_health(opts,f,b,c,instrument_scope="full_equity",as_of=date(2026,12,24))
    raw=measure(fin,bal,cash)
    assert raw["status"]=="complete" and raw["period"]=="2025-12-31" and raw["prior_period"]=="2024-12-31"
    expect={"operating_margin":.20,"operating_roa":20/90,"fcf_margin":.20,"cash_earnings":10/90,
            "debt_service":1.2,"current_ratio":2.,"revenue_change":.25,"margin_change":.10}
    assert {x["id"]:x["value"] for x in raw["checks"]}==pytest.approx(expect)
    changed=measure(fin*1e6,bal*1e6,cash*1e6,{**info,"financialCurrency":"TWD","regularMarketPrice":10000.})
    assert {x["id"]:x["value"] for x in changed["checks"]}==pytest.approx(expect)
    assert changed["score"]==raw["score"] # ratio/price scale invariance, no FX inference
    missing=measure(fin,bal,cash.drop("Operating Cash Flow"))
    assert missing["score"] is None and missing["status"]=="limited" and missing["checks_available"]<8
    for sector in ("Financial Services","Real Estate","Utilities"):
        assert measure(fin,bal,cash,{**info,"sector":sector})["status"]=="not_applicable"


def test_legacy_and_claim_registry_overlap_units_are_explicit_not_extra_votes():
    old=registry();factors={x["id"]:x for x in old["factors"]}
    specs={x["metric_id"]:x for x in metric_specs()["metrics"]}
    for name in set(factors)&set(specs):
        legacy=factors[name]["unit"].replace(" ","_")
        canonical=specs[name]["unit"]
        if name in ("spy_excess20","industry_excess20"):
            assert legacy=="fraction" and canonical=="fraction_difference" # same decimal representation; different interpretation
        else:assert legacy==canonical
    assert old["exact_rank_dependency"]["same_rank_as"]=="return20"
    assert old["timing_score"] is None and "legacy_rank_weights_changed" not in old
