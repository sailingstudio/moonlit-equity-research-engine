"""Read-only, context-independent evidence + context-specific *presentation*.

No portfolio, brokerage, cost basis, user identity, watchlist or trading inputs.
All optional evidence is accepted only when it is linked to the core research
generation, current completed date and requested security. Each missing evidence category
remains independent: valuation absence cannot invalidate verified stock facts.
"""
from __future__ import annotations
from typing import Any, Mapping
import hashlib, json
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
from moonlit_sdk.verdict import interpret
from src.analyst_targets import valuation_balance, VERSION as TARGET_VERSION
from src.market_evidence import (finite, VERSION as MARKET_VERSION, unavailable_market,
    RISK_VERSION, LIVE_RISK_VERSION, valid_live_grade_fields, historical_risk_compatible)
from src.risk_reconciliation import VERSION as RATING_VERSION
from src.entry_context import current_stock_evidence
from src.evidence_registry import VERSION as REGISTRY_VERSION
from src.range_risk import VERSION as OUTLOOK_VERSION
from src.risk_intelligence import risk_intelligence_context
from src.relative_evidence import LIVE_RELATIVE_VERSION
from src.valuation_reference import LIVE_COMPARISON_VERSION, GAP_REFERENCE, GAP_BOUNDARY_EPSILON
from src.valuation_history import LIVE_HISTORY_VERSION, BAND, BAND_BOUNDARY_EPSILON

# Persisted wire version, not a feature or product name.
VERSION="second-gate-evidence-v4"
CONTEXTS=("entry","downside","upside")
LABELS={"entry":"Initial entry review","downside":"Downside review","upside":"Upside review"}

# These are review orderings, not different feature weights or model inputs.
ORDERS={
    "entry":["dislocation","repair","risk","relative","valuation","business","change"],
    "downside":["change","risk","repair","relative","business","dislocation","valuation"],
    "upside":["valuation","change","repair","relative","risk","business","dislocation"],
}
QUESTIONS={
    "entry":["How does the verified completed price compare with your independent valuation?",
             "Is the price path stabilizing, and is relative performance supportive?",
             "What risk remains even if the business thesis is unchanged?"],
    "downside":["Has the observable price and risk path deteriorated compared with a completed earlier session?",
                "Is the observed price decline larger or smaller than the named industry or market proxy?",
                "Has newly disclosed business evidence changed the original thesis?"],
    "upside":["How do the observed price rise and current P/E multiples compare with the separately reviewed valuation references?",
              "Is the observed rally absolute and relative, or is it lagging its reference?",
              "Has the downside / valuation evidence changed, irrespective of any personal gain?"],
}

def _d(v):return v if isinstance(v,Mapping) else {}
def _numeric_fields(v,fields):return {k:finite(_d(v).get(k)) for k in fields}
def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False,ensure_ascii=False).encode()).hexdigest()

def _market_projection(p):
    # Compatibility field name used by existing research clients and saved input.
    spine=_d(p.get("data_spine")); market=_d(p.get("second_gate_market")); day=spine.get("completed_market_date")
    if not current_stock_evidence(spine,day) or market.get("as_of")!=day or market.get("version")!=MARKET_VERSION:
        return unavailable_market(dict(spine),reason="Current matching market evidence unavailable or stale.")
    return dict(market)

def _risk_reference(market,p):
    """Only match a current raw grade that reconciles with the incumbent grade."""
    if p.get("data_mode") == "synthetic_demo":
        return {"status":"not_applicable","reason":"Fictional example: real historical risk cohorts are not attached."}
    cur=_d(market.get("current")); raw=_d(cur.get("risk")).get("grade")
    old=_d(p.get("risk_reconciliation")); grade=_d(old.get("risk")).get("grade")
    if not historical_risk_compatible(market):
        return {"status":"unavailable","reason":"Current grade is absent or not compatible with frozen v1 grade assignment; historical reference withheld."}
    if not raw or raw!=grade:return {"status":"unavailable","reason":"No reconciled current observed grade."}
    return {"status":"unavailable","reason":"Actual historical reference is not included in this public-source edition; no aggregate inferred."}


def _business(p):
    h=_d(p.get("financial_health"))
    fields=("operating_margin","operating_roa","fcf_margin","cash_earnings","debt_service","current_ratio","revenue_change","margin_change")
    checks=[]
    for x in h.get("checks",[]) or []:
        if isinstance(x,Mapping) and x.get("id") in fields:
            checks.append({"id":x["id"],"label":x.get("label"),"value":finite(x.get("value")) if x.get("status")=="available" else None,
                           **({"score_without_check":finite(x.get("score_without_check"))} if h.get("status")=="complete" else {}),
                           "unit":x.get("unit"),"status":x.get("status"),"note":x.get("note")})
    flags=[{"id":x.get("id"),"title":x.get("title"),"severity":x.get("severity")} for x in h.get("flags",[]) or [] if isinstance(x,Mapping)]
    return {"version":h.get("version"),"status":h.get("status","unavailable"),"scope":h.get("scope"),
            "period":h.get("period"),"period_kind":"reported annual fiscal period, not filing date","filing_date_verified":False,
            "currency":h.get("financial_currency"),"checks_available":h.get("checks_available"),"checks_total":h.get("checks_total"),
            "coverage":finite(h.get("coverage")),"label":h.get("label"),"reason":h.get("reason"),"checks":checks,"flags":flags,
            "note":"Annual evidence is independent from valuation/timing; no assumption that the latest business facts remained unchanged."}

def _base_valuation(p,day,current):
    v=_d(p.get("valuation_target"))
    matched=current and v.get("ticker")==p.get("ticker") and v.get("quote_session")==day and v.get("status") in ("available","partial")
    return {"status":v.get("status") if matched else "not_applicable" if v.get("status")=="not_applicable" else "unavailable",
            "reason":v.get("reason") if matched else "Matched completed valuation context unavailable; market timing is assessed separately.",
            "quote_session":v.get("quote_session") if matched else None,"retrieved_at":v.get("retrieved_at") if matched else None,
            "trailing_pe":finite(v.get("trailing")) if matched else None,"forward_pe":finite(v.get("forward")) if matched else None,
            "trailing_eps":finite(v.get("trailing_eps")) if matched else None,"forward_eps":finite(v.get("forward_eps")) if matched else None,
            "references":{},"note":"Provider per-share multiples, not intrinsic value. No historical estimate revision inferred."}

def _extended_valuation(base,v,p,day,current):
    v=_d(v);t=_d(v.get("target"))
    if not current or v.get("research_generation")!=p.get("fetched_at") or v.get("market_as_of")!=day or t.get("ticker")!=p.get("ticker") or t.get("quote_session")!=day:
        return {**base,"detail_status":"unavailable","detail_reason":"Same-generation valuation references not verified."}
    if t.get("status") not in ("available","partial"):
        return {**base,"detail_status":"unavailable","detail_reason":"Matched provider P/E not available."}
    refs={}
    for k in ("trailing","forward"):
        a=_d(_d(v.get("comparisons")).get(k));cl=a.get("class")
        refs[k]={"class":cl if cl in ("below","near","above") else "unknown",
            **_numeric_fields(a,("value","peer_median","gap","available","expected","log_robust_z","log_mad"))}
    a=_d(v.get("self_history")); cl=a.get("class")
    refs["history"]={"class":cl if a.get("status")=="available" and cl in ("below","near","above") else "unknown"}
    if refs["history"]["class"]!="unknown":
        refs["history"].update(_numeric_fields(a,("log_robust_z","log_mad")))
    group=_d(v.get("group"))
    peers=[{**{k:r.get(k) for k in ("ticker","status","reason","quote_session","retrieved_at","financial_currency","quote_currency")},
            **_numeric_fields(r,("trailing","forward","trailing_eps","forward_eps"))}
           for r in v.get("peers",[]) if isinstance(r,Mapping)]
    # Only propagate the specifically versioned live comparison contract.
    policy=_d(v.get("comparison_policy"))
    method={}
    if (v.get("version")==LIVE_COMPARISON_VERSION
        and finite(policy.get("threshold"))==GAP_REFERENCE
        and finite(policy.get("inclusive_boundary_epsilon"))==GAP_BOUNDARY_EPSILON):
        method={"peer_comparison_method":{"version":LIVE_COMPARISON_VERSION,
            "threshold":GAP_REFERENCE,"inclusive_boundary_epsilon":GAP_BOUNDARY_EPSILON,
            "note":"Numerical boundary policy only; not a fair-value threshold."}}
    history_policy=_d(a.get("comparison_policy"))
    if (a.get("version")==LIVE_HISTORY_VERSION
        and finite(history_policy.get("threshold"))==BAND
        and finite(history_policy.get("inclusive_boundary_epsilon"))==BAND_BOUNDARY_EPSILON):
        method["history_comparison_method"]={"version":LIVE_HISTORY_VERSION,
            "threshold":BAND,"inclusive_boundary_epsilon":BAND_BOUNDARY_EPSILON,
            "note":"Numerical boundary policy only; historical provider vintage is not independently authenticated."}
    targets = _d(v.get("analyst_targets"))
    if (targets.get("version")==TARGET_VERSION and targets.get("ticker")==p.get("ticker")
            and targets.get("as_of")==day and t.get("quote_currency")=="USD"
            and (targets.get("status")=="unavailable" or
                 (targets.get("currency")=="USD" and finite(t.get("price")) is not None
                  and targets.get("close")==t.get("price")==_d(p.get("valuation_target")).get("price")))):
        method["analyst_targets"] = deepcopy(targets)
    intelligence = _d(v.get("analyst_intelligence"))
    if (intelligence.get("version") == "moonlit-analyst-intelligence-v1"
        and intelligence.get("ticker") == p.get("ticker")
        and intelligence.get("market_as_of") == day
        and intelligence.get("research_generation") == p.get("fetched_at")
        and intelligence.get("score_effect") is False
        and intelligence.get("production_score_eligible") is False):
        method["analyst_intelligence"] = deepcopy(intelligence)
    method["balance"] = valuation_balance(refs,method.get("analyst_targets",{}))
    return {**base,"detail_status":v.get("status"),"references":refs,"group":group.get("name"),
            "reference_version":v.get("reference_version"),"group_caveat":group.get("caveat"),"peer_receipts":peers,
            "historical_reference_status":a.get("status"),"historical_reference_reason":a.get("reason"),**method}

def _relative(m,p,day,current):
    q=_d(m);s=_d(q.get("data_spine"));match=(current and q.get("ticker")==p.get("ticker") and q.get("date")==day and
        s.get("research_prepared_at")==p.get("fetched_at") and q.get("status")=="observed")
    if not match:
        return {"status":"unavailable","reason":"No matching generation and completed session of industry evidence.","market":None}
    a=_d(q.get("market"));raw_method=_d(a.get("relative_method"))
    x=_d(raw_method.get("industry_excess"))
    observed=(raw_method.get("version")==LIVE_RELATIVE_VERSION and x.get("status")=="observed"
              and all(finite(a.get(field)) is not None for field in ("industry_return20","industry_excess20")))
    if not observed:
        return {"status":"unavailable","reason":"Named proxy comparison did not reconcile with current method and finite fields.","market":None}
    return {"status":"observed","reason":q.get("reason"),"date":day,"proxy":q.get("benchmark"),
            "method_context":{"version":LIVE_RELATIVE_VERSION,"industry_excess":{"status":"observed","required_closes":20,"reason":""},
            "note":"Named sector or industry price proxy comparison only; no causal alpha or return forecast."},
            "live_data_contract":"moonlit-relative-xnys-20-close-v1",
            "reference_detail":q.get("reference_detail"),
            "market":_numeric_fields(a,("industry_return20","industry_excess20")),
            "receipts":[{k:r.get(k) for k in ("ticker","observation","retrieved_at","basis")} for r in s.get("market_sources",[]) if isinstance(r,Mapping)]}

def _changes(m):
    c=_d(m.get("current"));result={}
    for k,pr0 in _d(m.get("prior")).items():
        pr=_d(pr0)
        if not c or not pr:continue
        z={"as_of":pr.get("as_of"),"status":"recomputed_same_history",
           "grade_previous":_d(pr.get("risk")).get("grade"),"grade_current":_d(c.get("risk")).get("grade"),
           "lifecycle_previous":_d(pr.get("lifecycle")).get("state"),"lifecycle_current":_d(c.get("lifecycle")).get("state")}
        for key in ("depth126","rsi14","return5","return20","spy_excess20"):
            a,b=finite(c.get(key)),finite(pr.get(key));z[key+"_delta"]=a-b if a is not None and b is not None else None
        for key in ("vol63","drawdown20","downside20"):
            a,b=finite(_d(c.get("risk")).get(key)),finite(_d(pr.get("risk")).get(key));z[key+"_delta"]=a-b if a is not None and b is not None else None
        result[k]=z
    return {"status":"observed" if result else "unavailable","comparisons":result,"note":m.get("comparison_note")}

def _signals(e):
    market=_d(_d(e.get("market")).get("current"));risk=_d(market.get("risk"));lc=_d(market.get("lifecycle"))
    rel=_d(_d(e.get("relative")).get("market"));valuation=_d(e.get("valuation"));business=_d(e.get("business"))
    changes=_d(_d(_d(e.get("changes")).get("comparisons")).get("5"))
    out=[]
    def add(lane,kind,key,text):out.append({"lane":lane,"kind":kind,"id":key,"text":text})
    d=finite(market.get("depth126"));r=finite(market.get("return20"));ex=finite(market.get("spy_excess20"));peer=finite(rel.get("industry_excess20"))
    if d is not None:
        add("dislocation","observed","depth","Price is at least 20% below its highest adjusted close over the last 126 completed sessions." if d>=.20 else "Price distance below the highest adjusted close over the last 126 completed sessions; not a measure of intrinsic value.")
    else:add("dislocation","missing","price_missing","Current verified price path unavailable.")
    if lc.get("status")=="observed":
        stage=lc.get("timing_state")
        if stage=="active_pressure":add("repair","caution","pressure","The observed price-path classification indicates continued selling pressure or a retest.")
        elif stage in ("early_repair","confirmed_observation","stabilizing"):add("repair","supporting_observation","repair_observation","The observed price path meets defined stabilization or rebound criteria; no forecast is implied.")
        elif stage=="extended_or_continuing":add("repair","observed","extended","Observed price has rebounded substantially or continues along the classified path; review P/E references independently.")
        else:add("repair","observed","other_phase","Observed price is outside the pullback criteria or shows mixed recovery evidence.")
    else:add("repair","missing","lifecycle_missing","A comparable price recovery classification is not available.")
    if r is not None and ex is not None and r*ex<0:add("relative","conflict","market_divergence","Absolute and SPY-relative 20-close return have different signs.")
    if r is not None and peer is not None and r*peer<0:add("relative","conflict","industry_divergence","Absolute and named-industry-relative return have different signs.")
    if r is not None and peer is None:add("relative","missing","peer_missing","Named-industry excess return from the same research generation is not available.")
    if risk.get("grade") in ("R3","R4"):add("risk","caution","risk_elevated","R3 or R4 denotes a higher historical price-risk band based on 20-close peak-to-trough drawdown and annualized downside RMS. It does not predict recovery or loss.")
    elif risk.get("grade") in ("R1","R2"):add("risk","observed","risk_observed","R1 or R2 denotes a lower historical price-risk band for the completed price window. It does not imply overall safety or a probability of loss.")
    else:add("risk","missing","risk_missing","Comparable historical price-risk grade unavailable.")
    if risk.get("grade") and risk.get("grade_version")==LIVE_RISK_VERSION and risk.get("historical_grade_compatible") is False:
        add("risk","caution","historical_grade_withheld","Current v2 numerical boundary correction changes the legacy v1 grade; historical risk references withheld. This is not a forecast.")
    if changes and changes.get("grade_previous") in ("R1","R2","R3","R4") and changes.get("grade_current") in ("R1","R2","R3","R4"):
        if changes["grade_current"]>changes["grade_previous"]:add("change","caution","higher_r","Observed risk grade is higher than five completed sessions earlier (same retrieved history).")
        elif changes["grade_current"]<changes["grade_previous"]:add("change","observed","lower_r","Observed risk grade is lower than five completed sessions earlier (same retrieved history).")
    refs=_d(valuation.get("references"));classes=[_d(v).get("class") for v in refs.values()]
    if "above" in classes and "below" in classes:add("valuation","conflict","valuation_mixed","Validated P/E multiples disagree across their designated reference bands.")
    elif "above" in classes:add("valuation","caution","valuation_premium","At least one validated P/E multiple is above its designated reference band.")
    elif "below" in classes:add("valuation","observed","valuation_discount","At least one verified P/E multiple is below its designated reference band; this does not establish intrinsic value.")
    if len(classes)!=3 or "unknown" in classes:add("valuation","missing","valuation_incomplete","Relative valuation references are incomplete. This does not withhold independent market observations.")
    if business.get("flags"):add("business","caution","business_flags","Reported annual financial checks contain items for review.")
    if business.get("status")!="complete":add("business","missing","business_incomplete","Annual financial evidence is incomplete, stale or not applicable; do not infer unchanged economics.")
    else:add("business","observed","business_observed","Annual financial health evidence is available for its reported fiscal period; not a current-quarter claim.")
    # All clients read the same versioned observations. Never lift a withheld grade.
    ctx = _d(risk.get("context"))
    vols = [finite(risk.get(k)) for k in ("vol20","vol63","vol126")]
    rms,tail = finite(ctx.get("ewma_rms")),finite(ctx.get("tail_loss_5pct"))
    if (risk.get("grade") in ("R1","R2","R3","R4") and ctx.get("version")=="path-statistics-v1"
            and all(v is not None and v>0 for v in vols) and rms is not None and tail is not None):
        baseline = sum(v/3 for v in vols)
        ratio = rms/vols[1]
        trend = "higher" if ratio>1.10 else "lower" if ratio<=.90 else "similar"
        elevated = risk["grade"] in ("R3","R4")
        rebound = lc.get("timing_state") in ("early_repair","confirmed_observation","extended_or_continuing")
        headline = ("Rebound with elevated risk" if rebound and elevated else
                    "Rebound with higher recent variation" if rebound and trend=="higher" else
                    "Elevated historical risk" if elevated else
                    "Recovery history incomplete" if lc.get("history_limited") else
                    "Rebound observed" if rebound else "Selling pressure" if lc.get("timing_state")=="active_pressure"
                    else "Price and risk review")
        add("risk","caution" if elevated or trend=="higher" else "observed","path_review_v1",
            f"{headline}. {risk['grade']} · Mean 20/63/126 volatility {baseline:.1%}. "
            f"Recent weighted RMS is {trend} ({rms:.1%} vs {vols[1]:.1%} over 63 returns). "
            f"Mean daily loss in the worst 5% of 126 returns: {tail:.1%}.")
    outlook = _d(risk.get("outlook"))
    if outlook.get("version")==OUTLOOK_VERSION:
        estimate,reference = finite(outlook.get("annualized_volatility")),finite(outlook.get("reference"))
        if (risk.get("grade") in ("R1","R2","R3","R4") and outlook.get("status")=="estimated"
                and estimate and estimate>0 and reference and reference>0
                and outlook.get("as_of")==e.get("market_as_of") and outlook.get("horizon")==21):
            gap = 100*(estimate-reference)
            band = _d(outlook.get("historical_range"))
            lo,hi = finite(band.get("lower")),finite(band.get("upper"))
            spread = (f"Historical error range {lo:.1%}–{hi:.1%} (10th–90th percentiles). "
                      if lo is not None and hi is not None and 0<=lo<hi else "")
            primary=outlook.get("model_kind")=="heritage-24plus6-primary-v1"
            fallback=outlook.get("model_kind")=="heritage-expanded24-fallback-v1"
            label="24+6 primary forecast: " if primary else "Expanded24 fallback (24+6 withheld): " if fallback else ""
            add("risk","caution" if gap>0 else "observed","model_review_v1",
                f"{label}Estimated annualized volatility over the next 21 sessions is {estimate:.1%} "
                f"({gap:+.1f} percentage points versus the trailing average). "
                f"{spread}Experimental model trained through {outlook['training_end']}. Direction of returns is unknown.")
            scope = _d(outlook.get("research_scope"))
            if (scope.get("kind") == "heritage-expanded24-research-v1" and scope.get("score_effect") is False
                    and type(scope.get("training_observations")) is int and scope["training_observations"] >= 252
                    and type(scope.get("training_names")) is int and 0 < scope["training_names"] <= scope["training_observations"]):
                add("risk","observed","expanded_risk_review_v1",
                    f"The locally configured 24-input fit uses {scope['training_names']} equities and {scope['training_observations']:,} matured training rows. No refit-specific historical error interval has been established. Observed risk grade is unchanged.")
            c = _d(outlook.get("challenger"))
            blend, level, log6 = (finite(c.get(k)) for k in ("annualized_volatility","level24","corrected_log6"))
            if (c.get("status") == "estimated" and c.get("version") == "heritage-level-log6-blend-v1"
                    and c.get("as_of") == outlook.get("as_of") and c.get("training_end") == outlook.get("training_end")
                    and c.get("level_model_sha256") == (_d(outlook.get("level_component")).get("model_sha256") if primary else outlook.get("model_sha256")) and c.get("score_effect") is False
                    and (not primary or c.get("challenger_sha256")==outlook.get("model_sha256"))
                    and c.get("horizon") == 21 and c.get("weight_level") == .5
                    and all(v is not None and v>0 for v in (blend,level,log6))
                    and abs((blend if primary else level)-estimate)<1e-10 and abs(blend-(level+log6)/2)<1e-10):
                add("risk","observed","challenger_review_v1",
                    f"{'Primary 24+6 decomposition' if primary else 'Experimental 24+6 comparison'}: expanded level estimate {level:.1%}, calibrated log-six estimate {log6:.1%}, equal blend {blend:.1%} ({100*(blend-level):+.1f} volatility points versus level). No return direction, error range or score effect.")
            elif c:
                add("risk","missing","challenger_review_v1","24+6 comparison withheld; same origin, model digest and fitted inputs must match.")
        else:
            add("risk","missing","model_review_v1","Local risk estimate withheld. Check the model cutoff, price history and risk grade.")
    relative=_d(e.get("relative"))
    live_tr=_d(relative.get("industry_tracking"))
    if live_tr and live_tr.get("score_effect") is False:
        if live_tr.get("status")=="estimated":
            comparison=_d(live_tr.get("comparison"))
            add("relative","observed","industry_tracking_v1",f"Experimental next-63-session industry-relative tracking volatility versus {live_tr['proxy']}: {live_tr['estimate']:.1%} annualized (original nine-input reference); expanded three-input challenger {comparison['expanded_three']:.1%}. Tracking measures return-spread instability, not expected outperformance. No score effect or prospective receipt.")
        else:
            add("relative","missing","industry_tracking_v1","On-demand industry tracking forecast withheld; qualified same-session data and strictly prior fitting required.")
    checks = business.get("checks",[])
    points = [finite(x.get("score_without_check")) for x in checks]
    if len(points)==8 and all(x is not None for x in points):
        add("business","observed","sensitivity_v1",
            f"Annual health ranges from {min(points):.1f} to {max(points):.1f} out of 100 when leaving out one check at a time.")
    balance = _d(valuation.get("balance"))
    targets = _d(valuation.get("analyst_targets"))
    if balance:
        label = balance["label"]
        complete = business.get("status")=="complete"
        health = str(business.get("label") or "Annual checks complete") if complete else "Annual evidence incomplete"
        caution = bool(business.get("flags")) or not complete or health not in ("Strong","Sound")
        if not complete:
            conclusion = "Fundamentals unresolved"
        elif caution:
            conclusion = "Business concerns take priority"
        elif label=="supportive":
            conclusion = "Business strength with valuation support"
        elif label=="stretched":
            conclusion = "Business strength with valuation pressure"
        else:
            conclusion = "Business strength without clear valuation support"
        analyst = "Firm targets have no weight because coverage or reliability checks failed."
        if "analysts" in balance["weights"]:
            without = balance["without_analysts"]
            impact = (f"Excluding targets gives a {without['label']} reading."
                      if without["label"]!="insufficient" else "Excluding targets leaves insufficient coverage.")
            analyst = (f"The weighted target from {targets['count']} firms is ${targets['mean']:.2f} "
                       f"({targets['gap']:+.1%} vs close). It carries 40% of the assessment. {impact}")
        health_text = f"Annual health is rated {health}." if complete else "Annual checks are incomplete."
        z = finite(_d(refs.get("history")).get("log_robust_z"))
        distance = (" The current P/E is unusually "+("low" if z<0 else "high")+
                    " relative to its historical dispersion." if z is not None and abs(z)>=3 else "")
        add("valuation","caution" if caution or label=="stretched" else "observed",
            "fundamental_review_v1",f"{conclusion}. {health_text} "
            f"The valuation assessment is {label} ({balance['coverage']:.0%} coverage). {analyst}{distance}")
    return out

def company_readout(p, valuation):
    """The company tab uses the same generation checks and observations as the brief."""
    day = _d(p.get("data_spine")).get("completed_market_date")
    current = current_stock_evidence(_d(p.get("data_spine")),day)
    base = _base_valuation(p,day,current)
    detail = _extended_valuation(base,valuation,p,day,current)
    notes = {x["id"]:x["text"] for x in _signals({"business":_business(p),"valuation":detail,"ticker":p.get("ticker"),"market_as_of":day,"research_generation":p.get("fetched_at")})}
    return [notes[k] for k in ("fundamental_review_v1","sensitivity_v1") if k in notes]


def build_evidence(p:dict, *, relative:dict|None=None, valuation:dict|None=None, filed:dict|None=None, business_model:dict|None=None, detail_requested:bool=False)->dict:
    s=_d(p.get("data_spine")); day=s.get("completed_market_date");current=current_stock_evidence(s,day)
    market=deepcopy(_market_projection(p))
    raw_grade=_d(_d(market.get("current")).get("risk")).get("grade")
    incumbent_grade=_d(_d(p.get("risk_reconciliation")).get("risk")).get("grade")
    if raw_grade:
        risk=market["current"]["risk"]
        if market.get("risk_version")==LIVE_RISK_VERSION:
            # Compare the independently computed incumbent to the frozen v1
            # assignment, not to the arithmetic boundary correction.
            reconciled=(valid_live_grade_fields(risk) and
                        _d(p.get("risk_reconciliation")).get("version")==RATING_VERSION and
                        incumbent_grade==risk.get("legacy_grade"))
            if not reconciled:
                risk["grade"]=None
                risk["historical_grade_compatible"]=False
                risk["grade_reconciliation"]="Grade withheld: independent incumbent and versioned raw rubric do not reconcile."
            elif raw_grade!=risk.get("legacy_grade"):
                risk["grade_reconciliation"]="Live v2 numerical boundary correction changes the reconciled legacy v1 grade. Frozen v1 historical risk references withheld."
        else:
            # Current market-v2 evidence must carry its versioned live rubric.
            risk["grade"]=None
            risk["historical_grade_compatible"]=False
            risk["grade_reconciliation"]="Grade withheld: incumbent and raw rubric do not reconcile."
    risk = _d(_d(market.get("current")).get("risk"))
    if not risk.get("grade") and risk.get("outlook"):
        risk["outlook"] = {"status":"unavailable","version":OUTLOOK_VERSION}
    business=_business(p)
    val=_base_valuation(p,day,current)
    # Label source receipts, not model scores. Do not forward arbitrary payload keys.
    receipts=[{k:r.get(k) for k in ("name","provider","basis","retrieved_at","observation","status","currency","observations","note")} for r in s.get("sources",[]) if isinstance(r,Mapping)]
    e={"version":VERSION,"factor_registry_version":REGISTRY_VERSION,"ticker":p.get("ticker"),"instrument_scope":p.get("instrument_scope"),
       "currency":p.get("quote_currency"),"market_as_of":day,"expected_session":s.get("expected_completed_date"),"market_status":s.get("market_status","unverified"),
       "research_generation":p.get("fetched_at"),"source_receipts":receipts,"market":market,"changes":_changes(market),
       "historical_risk":_risk_reference(market,p),"risk_intelligence":risk_intelligence_context(market,p),"business":business,"valuation":val,"relative":_relative(None,p,day,current),
       "scope_note":"Security-level description only. No position, order, profit or portfolio input; no trade recommendation.",
       "forecast_status":"not_established"}
    if _d(risk.get("outlook")).get("status")=="estimated":
        e["forecast_status"]="experimental_volatility_only"
    e["core_evidence_id"]=_hash(e)
    if detail_requested:
        e["relative"]=_relative(relative,p,day,current);e["valuation"]=_extended_valuation(val,valuation,p,day,current)
        if p.get("industry_tracking_basis"):
            from src.native_tracking import VERSION as NATIVE_TRACKING_VERSION, identity as tracking_identity
            q=_d(_d(relative).get("industry_tracking"))
            ident=tracking_identity(p,e["relative"].get("proxy"))
            if current and e["relative"].get("status")=="observed" and q.get("version")==NATIVE_TRACKING_VERSION and all(q.get(k)==v for k,v in ident.items()):
                e["relative"]["industry_tracking"]=deepcopy(q)
                if q.get("status")=="estimated":
                    e["forecast_status"]="experimental_volatility_only"
            else:
                e["relative"]["industry_tracking"]={**ident,"status":"withheld","reason":"No matching eligible industry comparison."}
        f=_d(filed)
        identity={"ticker":p.get("ticker"),"research_generation":p.get("fetched_at"),"as_of":day}
        bound=current and all(f.get(k)==v for k,v in identity.items())
        if bound and f.get("max_filed") is not None:
            try:
                bound=datetime.fromisoformat(f["max_filed"]).date()<datetime.fromisoformat(day).date()
            except (TypeError,ValueError):bound=False
        if f.get("status") in ("observed","partial","stale","unbridged_quarter") and not f.get("max_filed"):
            bound=False
        e["filed_context"]=dict(f) if bound else {**identity,"status":"unavailable","reason":"Same-generation, prior-filed context not available."}
        b=_d(business_model)
        match=current and b.get("ticker")==p.get("ticker") and b.get("research_generation")==p.get("fetched_at") and b.get("as_of")==day
        e["business_model"]=dict(b) if match else {"status":"unavailable","reason":"Same-generation model-specific business context not available.","ticker":p.get("ticker"),"as_of":day,"research_generation":p.get("fetched_at")}
    e["observations"]=_signals(e);e["detail_requested"]=detail_requested
    e["evidence_id"]=_hash(e)
    return e

def brief(evidence:dict,context:str="entry")->dict:
    if context not in CONTEXTS:raise ValueError("Unknown review context.")
    order=ORDERS[context]
    observations=sorted(evidence.get("observations",[]),key=lambda x:order.index(x["lane"]) if x["lane"] in order else 99)
    return {"context":context,"label":LABELS[context],"evidence_id":evidence["evidence_id"],"evidence_order":order,
            "research_verdict":interpret(evidence),
            "observations":observations,"questions":QUESTIONS[context],
            "note":"Context changes presentation only, not evidence, eligibility, model weights or an investment decision. No trade instruction."}
