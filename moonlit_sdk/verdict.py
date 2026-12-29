"""Portable, deterministic interpretation of a single Moonlit evidence record."""

from __future__ import annotations

import math


def number(x):
    return type(x) in (float, int) and math.isfinite(x)


def compare(value, reference, alternate=None):
    """Compare like units only. No vote across different forecast horizons."""

    def side(x):
        if math.isclose(x, reference, abs_tol=1e-10):
            return "in line with"
        return "above" if x > reference else "below"

    if number(alternate) and side(alternate) != side(value):
        return "disagree"
    return side(value)


def expectations(intelligence):
    """Keep the valuation assessment independent of conditional sensitivities."""
    t = intelligence.get("targets") or {}
    eps = intelligence.get("expectations") or {}
    gap = t.get("raw_premium")
    if t.get("status") != "conditional_reference" or not number(gap) or gap <= -1:
        gap = None
    growth = eps.get("growth")
    if eps.get("growth_status") not in (
        "aligned",
        "conditional_same_provider",
    ) or not number(growth):
        growth = None
    rev = None
    for p in eps.get("periods") or []:
        if (
            p.get("period") != "+1y"
            or not p.get("currency")
            or not p.get("methodology")
            or not number(p.get("analyst_count"))
            or p["analyst_count"] < 2
            or not number(p.get("eps"))
            or p["eps"] <= 0
        ):
            continue
        for r in p.get("revisions", []):
            old = r.get("reported_eps")
            if (
                r.get("days_ago") == 90
                and number(old)
                and old > 0
                and number(r.get("change"))
                and math.isclose(p["eps"] / old - 1, r["change"], abs_tol=1e-10)
            ):
                rev = r["change"]
    divergent = gap is not None and rev is not None and gap * rev < 0
    data = dict(
        conditional_premium=gap,
        half_premium_gap=None if gap is None else gap / 2,
        matp_half_premium=t.get("matp_half_premium") if gap is not None else None,
        expected_eps_growth=growth,
        reported_next_year_revision_90d=rev,
        divergence=divergent if gap is not None and rev is not None else None,
    )
    lines = []
    if divergent:
        lines.append(
            "The target premium and the reported EPS revision point in opposite directions."
        )
    if gap is not None:
        lines.append(
            f"Conditional target gap {gap:+.1%}. The half-premium MATP scenario gives {gap/2:+.1%} versus the same close."
        )
    else:
        lines.append("No qualified target premium.")
    if growth is not None:
        lines.append(f"Conditional year-over-year EPS growth {growth:+.1%}.")
    if rev is not None:
        lines.append(
            f"Next fiscal year EPS revision {rev:+.1%} over 90 days, reported in the current snapshot."
        )
    else:
        lines.append("No comparable 90-day next-year EPS revision.")
    return data, " ".join(lines)


def interpret_v1(e):
    m = e.get("market") or {}
    current = m.get("current") or {}
    risk = current.get("risk") or {}
    o = risk.get("outlook") or {}
    tracking = (e.get("relative") or {}).get("industry_tracking") or {}
    val = e.get("valuation") or {}
    intel = val.get("analyst_intelligence")
    lines = []
    result = dict(
        version="moonlit-research-verdict-v1",
        score_effect=False,
        status="withheld",
        headline="Current market evidence unavailable",
        lines=lines,
        total_21=None,
        tracking_63=None,
        expectations=None,
    )
    if (
        e.get("market_status") != "current"
        or not e.get("market_as_of")
        or e["market_as_of"] != e.get("expected_session")
        or not current
        or m.get("status") not in ("observed", "partial")
    ):
        return result
    grade = risk.get("grade")
    result.update(
        status="observed",
        headline=f"Observed risk {grade}" if grade else "Observed risk grade withheld",
    )
    v, ref = o.get("annualized_volatility"), o.get("reference")
    if (
        grade
        and o.get("status") == "estimated"
        and o.get("as_of") == e["market_as_of"]
        and o.get("horizon") == 21
        and number(v)
        and number(ref)
        and min(v, ref) > 0
    ):
        label = {
            "heritage-24plus6-primary-v1": "24+6",
            "heritage-expanded24-fallback-v1": "24-input fallback",
        }.get(o.get("model_kind"), "24-input")
        comp = o.get("level_component") or {}
        level = comp.get("annualized_volatility")
        branch = (o.get("challenger") or {}).get("corrected_log6")
        split = (
            number(level)
            and number(branch)
            and compare(level, ref, branch) == "disagree"
        )
        result["total_21"] = dict(
            model=label,
            annualized=v,
            trailing_mean=ref,
            comparison=compare(v, ref),
            components_disagree=split,
        )
        lines.append(
            f"21-session total volatility ({label}) is {v:.1%} annualized, {compare(v,ref)} the trailing mean of {ref:.1%}."
            + (" The two components disagree relative to that mean." if split else "")
        )
    elif o:
        lines.append(
            "21-session estimate withheld. The observed grade is assessed separately."
        )
    if tracking.get("status") == "estimated":
        c = tracking["comparison"]
        v, ref, alt = tracking["estimate"], c["trailing63"], c["expanded_three"]
        state = compare(v, ref, alt)
        result["tracking_63"] = dict(
            proxy=tracking["proxy"],
            annualized=v,
            trailing=ref,
            alternative=alt,
            comparison=state,
        )
        lines.append(
            f"63-session tracking volatility versus {tracking['proxy']} is {v:.1%} annualized, {compare(v,ref)} the trailing {ref:.1%}."
            + (
                f" The three-input estimate ({alt:.1%}) disagrees on that comparison."
                if state == "disagree"
                else ""
            )
        )
    elif tracking:
        lines.append(
            "Industry tracking withheld. Matched history or a valid prior fit is missing."
        )
    balance = val.get("balance") or {}
    without = (balance.get("without_analysts") or {}).get("label")
    if without and "analysts" in (balance.get("weights") or {}):
        if balance["label"] == without:
            lines.append(
                f"Valuation remains {without} when analyst targets are excluded."
            )
        else:
            lines.append(
                f"Valuation is {balance['label']} with analyst targets and {without} without them."
            )
    if intel:
        result["expectations"], note = expectations(intel)
        if result["expectations"]["divergence"]:
            result["headline"] += " · Targets and revisions diverge"
        lines.append(note)
    if result["total_21"] or result["tracking_63"]:
        if (result["total_21"] and result["total_21"]["components_disagree"]) or (
            result["tracking_63"] and result["tracking_63"]["comparison"] == "disagree"
        ):
            result["headline"] += " · Risk models disagree"
        elif result["total_21"]:
            result["headline"] += (
                " · Total volatility "
                + result["total_21"]["comparison"]
                + " recent history"
            )
        elif result["tracking_63"]:
            result["headline"] += (
                " · Tracking risk "
                + result["tracking_63"]["comparison"]
                + " recent history"
            )
    if result["tracking_63"] or result["total_21"]:
        lines.append(
            "Volatility describes the size of fluctuations. Return direction remains unknown."
        )
    return result

_STAGES = {
    "active_pressure": "Selling pressure persists",
    "stabilizing": "Price is stabilizing",
    "early_repair": "Early price repair",
    "confirmed_observation": "Price and relative returns have improved",
    "extended_or_continuing": "The rebound has extended",
    "initial_or_mixed": "The pullback is mixed",
    "outside_pullback": "Outside a recorded pullback",
}


def _path_reading(current, day):
    path = current.get("path_evidence") or {}
    if (not isinstance(path, dict) or path.get("version") != "observed-path-v1" or path.get("as_of") != day
            or path.get("score_effect") is not False):
        return None
    windows = path.get("windows")
    s = path.get("stabilization") or {}
    if (not isinstance(windows, list) or len(windows) > 3 or not isinstance(s, dict)
            or not {"active", "entry", "run_sessions", "lower_bound", "prior_entries_63"} <= s.keys()):
        return None
    seen = set()
    for w in windows:
        if not isinstance(w, dict):
            return None
        n, hi, oc = w.get("sessions"), w.get("high_low"), w.get("open_close")
        if (type(n) is not int or n not in (5, 21, 63) or n in seen or not number(hi)
                or not number(oc) or not 0 <= oc <= hi):
            return None
        seen.add(n)
    count, run = s.get("prior_entries_63"), s.get("run_sessions")
    active, entry = s.get("active"), s.get("entry")
    if (count is not None and (type(count) is not int or not 0 <= count <= 32)
            or run is not None and (type(run) is not int or run < 0)
            or active is not None and type(active) is not bool
            or entry is not None and type(entry) is not bool
            or type(s.get("lower_bound")) is not bool
            or (active is None) != (run is None)
            or (run is not None and bool(run) != active)
            or (s["lower_bound"] and not active)
            or (entry is True and (run != 1 or s["lower_bound"]))):
        return None
    return path


def interpret(e):
    """One interpretation for the browser, portable briefs and watchlist."""
    result = interpret_v1(e)
    result.update(version="moonlit-research-verdict-v2", path=None, stage=None,
                  evidence_as_of=e.get("market_as_of"), cautions=[], summary=result["headline"])
    if result["status"] != "observed":
        return result
    current = e["market"]["current"]
    grade = (current.get("risk") or {}).get("grade")
    life = current.get("lifecycle") or {}
    stage = life.get("timing_state") if life.get("status") == "observed" else None
    title = _STAGES.get(stage)
    path = _path_reading(current, e["market_as_of"])
    result.update(stage=stage, path=path)
    lines, cautions = result["lines"], result["cautions"]
    if title:
        result["headline"] = title + " · " + result["headline"]
    if stage in ("stabilizing", "early_repair", "confirmed_observation") and grade in ("R3", "R4"):
        cautions.append("The recent improvement coexists with elevated observed risk.")
    if path:
        s = path["stabilization"]
        count = s["prior_entries_63"]
        if stage == "stabilizing" and s["active"]:
            duration = "At least " if s["lower_bound"] else ""
            n = s["run_sessions"]
            lines.insert(0, f"{duration}{n} completed session{'s' if n != 1 else ''} in this stabilization spell.")
            if s["entry"] and count:
                cautions.append("Stabilization has recurred. Repeated entries receive no extra weight.")
        if stage in ("stabilizing", "early_repair", "confirmed_observation"):
            lines.append(f"Stabilization entries in the prior 63 sessions, excluding today: {count}."
                         if count is not None else "Prior stabilization count unavailable because history is incomplete.")
        w = next((w for w in path["windows"] if w["sessions"] == 21), None)
        if w:
            lines.append(f"Over 21 sessions the annualized high–low measure was {w['high_low']:.1%}, "
                         f"versus {w['open_close']:.1%} using just opens and closes on the same scale.")
    total = result["total_21"]
    if total and total["components_disagree"]:
        cautions.append("The two forecasts share price inputs and fall on different sides of the historical comparison.")
    if total and total["model"] == "24-input fallback":
        cautions.append("The calibrated branch is unavailable. Only the level estimate is shown.")
    track = result["tracking_63"]
    if total and track and {total["comparison"], track["comparison"]} == {"above", "below"}:
        cautions.append("Total and industry-relative risk point in different directions against their own histories.")
    val = e.get("valuation") or {}
    classes = {r.get("class") for r in (val.get("references") or {}).values() if isinstance(r, dict)}
    if "below" in classes and "above" in classes:
        cautions.append("Valuation references disagree.")
    elif "below" in classes and (grade in ("R3", "R4") or stage == "active_pressure"):
        cautions.append("A lower valuation reference coexists with elevated market risk.")
    balance = val.get("balance") or {}
    without = (balance.get("without_analysts") or {}).get("label")
    if without and "analysts" in (balance.get("weights") or {}) and balance.get("label") != without:
        cautions.append("The valuation assessment changes when analyst targets are removed.")
    business = e.get("business") or {}
    if business.get("status") == "complete" and business.get("label") and business.get("period"):
        lines.append(f"Annual financial health for {business['period']}: {business['label']}. "
                     "Price movements do not change the eight accounting checks.")
    result["summary"] = result["headline"] + (". " + " ".join(cautions) if cautions else "")
    lines[:0] = cautions
    return result
