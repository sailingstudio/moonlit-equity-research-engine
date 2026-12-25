"""Historical risk evidence without a fitted live forecast.

This is a portable, independently inspectable projection of the frozen Phase
II research. No live model fit, no provider call, no personal inputs. It does
not change R levels, the existing legacy evidence or trading rules. Numbers
here are descriptive historical samples, not an individualized probability.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from collections.abc import Mapping
from copy import deepcopy
import hashlib
import json
from typing import Any

from src.entry_context import current_stock_evidence
from src.market_evidence import (finite, VERSION as MARKET_VERSION, RISK_VERSION, LIVE_RISK_VERSION,
    observed_risk_grade, valid_live_grade_fields, historical_risk_compatible)
from src.risk_reconciliation import VERSION as RATING_VERSION

VERSION = "risk-intelligence-v1"
REFERENCE_VERSION = "phase2-risk-intelligence-2026-12-25-v1"
# Independent receipt for the deterministic aggregate projection. No ticker-
# level records, data-vendor prices or personal information are shipped.
REFERENCE_SHA256 = "ed6d28532b3021eb9627ae67e88573b023a088eecfa20eee97686d22a266c5bd"
AS_OF = "2026-12-24"
LATEST_PHASE = "2023-26"
HORIZONS = (21, 63, 126)
MODEL_NAMES = {
    "vol63": "Historical 63-session volatility (single-indicator calibration)",
    "vol126": "Historical 126-session volatility (single-indicator calibration)",
    "simple_combo": "Six simple price-risk indicators",
    "full": "Six simple indicators + R grade + five legacy safety measures",
    "risk_grade": "Current R1–R4 rubric alone",
    "legacy_safety": "Legacy composite safety",
    "event": "Legacy Event Shock Risk",
    "constant": "Historical training-only unconditional baseline",
}
TARGET_NAMES = {
    "fvol": "Future realized annualized volatility",
    "fdd10": "Future peak-to-trough drawdown ≥10%",
    "fdd20": "Future peak-to-trough drawdown ≥20%",
    "fdd": "Future maximum peak-to-trough drawdown",
    "fdown": "Future annualized downside RMS",
    "fES": "Worst 5% daily log-return expected shortfall",
}


def _m(value: Any) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def _day(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        d = date.fromisoformat(value)
        return d if d.isoformat() == value else None
    except ValueError:
        return None


@lru_cache(maxsize=1)
def _receipt() -> dict:
    raise FileNotFoundError("Actual historical reference is excluded from the public-source edition.")


def historical_reference(*, as_of: str, grade: str | None = None, horizon: int | None = None,
                         phase: str | None = None) -> dict:
    """Independent research reference, optionally scoped to a subset.

    This API is intentionally gated on the historical outcome cutoff: it
    cannot be used to annotate an earlier date with later realized outcomes.
    A request on cutoff date is a *retrospective* view produced on Dec 25,
    never a reconstruction of what an investor knew on Dec 24.
    """
    base = {"status": "unavailable", "version": REFERENCE_VERSION, "data_cutoff": AS_OF,
            "research_release_date": "2026-12-25", "forecast_status": "not_established"}
    d = _day(as_of)
    if d is None or d < date.fromisoformat(AS_OF):
        return {**base, "reason": "Frozen reference contains outcomes beyond this date; historical lookup withheld."}
    if grade is not None and grade not in {"R1", "R2", "R3", "R4"}:
        raise ValueError("Grade must be R1–R4 or omitted.")
    if horizon is not None and horizon not in HORIZONS:
        raise ValueError("Horizon must be 21, 63 or 126 intervals.")
    if phase is not None and phase not in {"2017-19", "2020-22", LATEST_PHASE}:
        raise ValueError("Unknown retrospective phase.")
    try:
        ref = _receipt()
    except (OSError, ValueError, KeyError, TypeError):
        return {**base, "reason": "Actual historical reference is not included in this public-source edition; no aggregate inferred."}

    def select(rows: list[dict]) -> list[dict]:
        return [r for r in rows if (horizon is None or r["horizon"] == horizon)
                and (phase is None or r["phase"] == phase)
                and (grade is None or "grade" not in r or f"R{r['grade']}" == grade)]

    return deepcopy({**base, "status": "historical_context_only", "reference_sha256": REFERENCE_SHA256,
                     "source_hashes": ref["source_hashes"], "qa_passed": ref["qa_passed"], "cohorts": ref["cohorts"],
                     "grade_profiles": select(ref["grade_profiles"]), "model_metrics": select(ref["model_metrics"]),
                     "paired_full_vs_simple": select(ref["paired_full_vs_simple"]),
                     "calibration_bins": select(ref["calibration_bins"]), "regime_grades": select(ref["regime_grades"])})


def _profile(row: Mapping) -> dict:
    # Practical coverage flag for presentation, not a significance threshold.
    n, dates = row["n"], row["dates"]
    limited = n < 100 or dates < 12
    return {
        "cohort": row["cohort"], "grade": f"R{row['grade']}", "phase": row["phase"],
        "n": n, "dates": dates, "coverage_note": "thin historical cell" if limited else "observed historical cell",
        "frequency_dd10": row["dd10"], "frequency_dd20": row["dd20"],
        "dd10_interval90": [row["lo90"], row["hi90"]], "mean_future_volatility": row["vol"],
        "mean_future_drawdown": row["mean_dd"],
    }


def risk_intelligence_context(market: Mapping, p: Mapping) -> dict:
    """Attach historical risk observations before computing evidence-record hashes.

    Current observations and retrospective references are separate evidence categories. The
    same security and generation produce identical evidence for all contexts.
    """
    p = _m(p); market = _m(market)
    cur = _m(market.get("current")); raw = _m(cur.get("risk"))
    old = _m(p.get("risk_reconciliation")); grade = raw.get("grade")
    incumbent = _m(old.get("risk")).get("grade")
    day = market.get("as_of")
    base = {"version": VERSION, "status": "unavailable", "as_of": day,
            "forecast_status": "not_established", "model_deployed": False,
            "current": None, "historical_grade": [], "comparison": [], "calibration": []}
    # Even a verified current volatility observation cannot justify an
    # unverified or nonmatching risk grade or historical context.
    if (market.get("version") != MARKET_VERSION or market.get("risk_version") != LIVE_RISK_VERSION or
        market.get("status") not in {"observed", "partial"} or cur.get("as_of") != day or
        not current_stock_evidence(_m(p.get("data_spine")), day) or
        p.get("instrument_scope") != "full_equity" or p.get("quote_currency") != "USD"):
        return {**base, "reason": "Current verified risk observations not available for this instrument/date."}
    base["current"] = {key: finite(raw.get(key)) for key in ("vol20", "vol63", "vol126", "beta126", "drawdown20", "downside20")}
    dd, down = base["current"]["drawdown20"], base["current"]["downside20"]
    calc = observed_risk_grade(dd,down)
    live_ok=valid_live_grade_fields(raw) and incumbent==calc
    base["current"]["grade"] = grade if old.get("version")==RATING_VERSION and live_ok else None
    base["current"]["volatility_basis"] = "Annualized sample standard deviation of trailing simple daily returns; not a forecast."
    if base["current"]["grade"] is None:
        return {**base, "reason": "Observed grade and incumbent rubric do not reconcile; historical grade reference withheld."}
    base["current"]["legacy_grade"]=calc
    base["current"]["historical_grade_compatible"]=historical_risk_compatible(market)
    if p.get("data_mode") == "synthetic_demo":
        return {**base, "status":"not_applicable", "reason":"Fictional example: real historical risk cohorts are not attached."}
    if not base["current"]["historical_grade_compatible"]:
        return {**base, "reason":"Current v2 grade differs from the frozen v1 assignment or compatibility cannot be verified; historical grade reference withheld."}
    # This release cannot annotate a saved generation retrieved before the
    # documented research publication date, even if its market cutoff matches.
    try:
        retrieved=datetime.fromisoformat(p["fetched_at"].replace("Z","+00:00"))
        published_day=retrieved.astimezone(timezone.utc).date() if retrieved.tzinfo is not None else None
    except (ValueError,TypeError,KeyError,AttributeError):
        published_day=None
    if published_day is None or published_day < date(2026,12,25):
        return {**base, "reason":"Research generation predates this reference release or retrieval time is unverified."}
    ref = historical_reference(as_of=day, grade=grade)
    if ref["status"] != "historical_context_only":
        return {**base, "reason": ref["reason"]}

    # Show the selected grade across horizons and eras; do not make a
    # security-specific calibration by choosing the best-looking sector.
    grade_history = []
    for h in HORIZONS:
        rows = [r for r in ref["grade_profiles"] if r["horizon"] == h]
        grade_history.append({"horizon": h,
            "rows": [_profile(r) for r in rows if r["phase"] == LATEST_PHASE],
            "earlier_rows": [_profile(r) for r in rows if r["phase"] != LATEST_PHASE],
            "regime_rows": [{**r, "grade": f"R{r['grade']}", "coverage_note": "thin historical cell" if r["n"] < 100 or r["dates"] < 12 else "observed historical cell"}
                for r in ref["regime_grades"] if r["horizon"] == h and r["phase"] == LATEST_PHASE]})

    # Same complete-case rows, equal-by-date errors. The rep60 cohort cannot
    # reconstruct the old safety factors and therefore has no full model.
    comparisons = []
    for h in HORIZONS:
        for cohort in ("main", "replication"):
            metric = [r for r in ref["model_metrics"] if r["phase"] == LATEST_PHASE and r["cohort"] == cohort and r["horizon"] == h]
            for k in ("fvol", "fdd10", "fdd20"):
                label = TARGET_NAMES[k] # other targets remain available via historical_reference
                rows = [r for r in metric if r["target"] == k+str(h)]
                if not rows:
                    continue
                binary = k in ("fdd10", "fdd20")
                vals = [{"model": r["model"], "error": r["brier"] if binary else r["rmse"],
                         "rank_ic": r["ic"], "date_balanced_auc": r["auc"]} for r in rows]
                comparisons.append({"horizon": h, "cohort": cohort, "target": k, "label": label,
                    "phase": LATEST_PHASE, "n": rows[0]["n"], "dates": rows[0]["dates"],
                    "metric": "Brier score" if binary else "RMSE (fraction)", "lower_is_better": True, "values": vals,
                    "full_model_available": any(r["model"] == "full" for r in rows)})

    # Calibration is a retrospective audit of models fitted on earlier folds;
    # no per-security probabilities or bin assignments are generated here.
    calibration = [r for r in ref["calibration_bins"] if r["phase"] == LATEST_PHASE and r["horizon"] == 63 and r["target"] == "fdd1063"]
    paired = [r for r in ref["paired_full_vs_simple"] if r["phase"] == LATEST_PHASE]
    earlier = [r for r in ref["paired_full_vs_simple"] if r["phase"] != LATEST_PHASE]
    def summary(rows):
        return {"comparisons": len(rows), "nominal_improvements": sum(r["improvement"]>0 for r in rows),
            "positive_lower90": sum(r["lo90"]>0 for r in rows), "bh_below_005": sum(r["bh_exploratory"]<.05 for r in rows)}

    return {**base, "status": "historical_context_only", "reference_version": REFERENCE_VERSION,
        "reference_sha256": REFERENCE_SHA256, "source_hashes": ref["source_hashes"], "reference_cutoff": AS_OF,
        "risk_reference_version": RISK_VERSION, "compatibility_note":"Current grade equals the frozen v1 assignment. The historical study and calibration have not been recalculated for live v2." ,
        "research_release_date": ref["research_release_date"], "phase": LATEST_PHASE, "cohorts": ref["cohorts"],
        "historical_grade": grade_history, "comparison": comparisons, "comparison_model_names": MODEL_NAMES, "calibration": calibration,
        "complexity_test": {"scope": "main cohort only; post-hoc descriptive full versus six-indicator paired comparisons; not a new preregistered test",
            "latest": summary(paired), "earlier": summary(earlier), "latest_rows": paired,
            "interpretation":"Complex model superiority over simple price-risk baselines has not been established."},
        "definition": "Date-equally-weighted historical peak-to-subsequent-trough drawdown frequencies. Entry is next adjusted regular open, followed by h+1 adjusted closes (h close-return intervals). Not loss from entry and not future event probability.",
        "method": "Grade reference paths fully within each phase; chronological model folds grouped by entry year and mature by cutoff. Model error uses identical complete-case rows within each cohort/horizon/target. Expanding annual train, matured outcomes ending strictly before first evaluation signal minus 21 trading days, train-only scaling, fixed ridge/logistic settings.",
        "uncertainty": "90% circular block-bootstrap intervals (2,000 draws, length max(3, ceil(h/21))) over historical date means for ≥10% drawdown only. Other descriptive frequencies and subgroup rows have no supplied uncertainty interval. Counts are stock-month observations and signal dates, not independent trials.",
        "limits": ["Same already-examined 2017–2026 market history; separate stock names are not new market time.",
            "Fixed present-day survivor-biased cohorts; missing delisted/failure firms and provider-vintage history. No future observations are used to define the current R grade.",
            "Model calibration and historical error are diagnostics, not a deployed forecast or personal loss probability. No prediction, position sizing or trade signal.",
            "Full/legacy models are not reproducible in the replication cohort; thin subgroup bins are not reliable condition-specific estimates.",
            "Research reference released after cutoff date; never represent it as information available at cutoff session."]}
