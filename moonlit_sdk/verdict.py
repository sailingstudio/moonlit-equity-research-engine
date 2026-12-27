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


def interpret(e):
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
