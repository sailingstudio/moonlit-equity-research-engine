"""Bounded, local validation sidecar for the optional volatility model.

The sidecar describes annual walk-forward fits on the supplied data; it is not
validation of the final fitted weights on unseen future dates. The exact model
and input-file hashes bind the report to local bytes, not to an independent audit.
No report is bundled or fetched by the application.
"""
from __future__ import annotations

from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re

from src.range_risk import HORIZON, VERSION as MODEL_VERSION

VERSION = "range-risk-validation-v1"
MAX_BYTES = 64 * 1024
METHODS = ("vol63", "reference", "calibrated", "har", "market", "range", "complete")
MAX_ROWS = 100_000_000


def file_sha256(path):
    """Hash exact bytes incrementally rather than loading a large CSV twice."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def _day(value):
    return isinstance(value, str) and date.fromisoformat(value).isoformat() == value


def _integer(value, low=1, high=MAX_ROWS):
    return type(value) is int and low <= value <= high


def _number(value, low=0, high=1_000_000):
    return type(value) in (float, int) and math.isfinite(value) and low <= value <= high


def _keys(value, required, optional=()):
    return isinstance(value, dict) and set(required) <= value.keys() <= set(required) | set(optional)


def _require(ok):
    if not ok:
        raise ValueError("Invalid validation report")


def validate_report(report):
    """Strict aggregate schema; rejects unexpected fields (including raw rows)."""
    if isinstance(report, dict) and report.get("version") == VERSION_V2:
        return _validate_paired(report)
    _require(_keys(report, (
        "version", "model_version", "model_sha256", "dataset_sha256", "dataset_digest_kind", "horizon",
        "model_training_end", "model_observations", "data_start", "data_end",
        "first_test_year", "training_signal_start", "cohorts",
    )))
    _require(report["version"] == VERSION and report["model_version"] == MODEL_VERSION)
    _require(type(report["horizon"]) is int and report["horizon"] == HORIZON)
    _require(_sha(report["model_sha256"]) and _sha(report["dataset_sha256"]))
    _require(report["dataset_digest_kind"] in ("csv_file", "source_manifest"))
    _require(_integer(report["model_observations"], 252) and _integer(report["first_test_year"], 1900, 2200))
    start, end, train_end = (report[k] for k in ("data_start", "data_end", "model_training_end"))
    floor = report["training_signal_start"]
    _require(all(_day(v) for v in (start, end, train_end)) and start <= train_end < end)
    _require(floor is None or (_day(floor) and floor <= train_end))
    cohorts = report["cohorts"]
    _require(isinstance(cohorts, list) and 1 <= len(cohorts) <= 2)
    seen = set()
    for cohort in cohorts:
        _require(_keys(cohort, ("sample", "rows", "dates", "stocks", "first_signal", "last_signal", "last_outcome", "scores")))
        sample = cohort["sample"]
        _require(sample in ("train", "check") and sample not in seen)
        seen.add(sample)
        rows, dates, stocks = (cohort[k] for k in ("rows", "dates", "stocks"))
        _require(_integer(rows) and _integer(stocks, 1, rows) and _integer(dates, 1, rows) and rows <= stocks * dates)
        first, last, outcome = (cohort[k] for k in ("first_signal", "last_signal", "last_outcome"))
        _require(all(_day(v) for v in (first, last, outcome)) and start <= first <= last < outcome <= end)
        _require(date.fromisoformat(first).year >= report["first_test_year"] and (floor is None or first >= floor))
        scores = cohort["scores"]
        _require(isinstance(scores, list) and len(scores) == len(METHODS))
        by_method = {}
        for score in scores:
            _require(_keys(score, ("method", "rmse", "mae"), ("gain", "interval_63", "interval_126", "band_dates", "coverage", "mean_width")))
            method = score["method"]
            _require(method in METHODS and method not in by_method)
            by_method[method] = score
            _require(_number(score["rmse"]) and _number(score["mae"]) and score["mae"] <= score["rmse"] + 1e-10)
            band_fields = {"band_dates", "coverage", "mean_width"} & score.keys()
            if band_fields:
                _require(method == "complete" and len(band_fields) == 3 and _integer(score["band_dates"], 1, dates)
                         and _number(score["coverage"], 0, 1) and _number(score["mean_width"]))
            gain_fields = {"gain", "interval_63", "interval_126"} & score.keys()
            if gain_fields:
                _require(method != "complete" and dates >= 378 and "gain" in score and _number(score["gain"], -1e10, 1))
                for name in gain_fields - {"gain"}:
                    pair = score[name]
                    _require(isinstance(pair, list) and len(pair) == 2 and all(_number(v, -1e10, 1) for v in pair) and pair[0] <= pair[1])
        for method, score in by_method.items():
            if "gain" in score:
                _require(score["rmse"] > 0 and math.isclose(score["gain"], 1 - by_method["complete"]["rmse"] / score["rmse"], rel_tol=1e-10, abs_tol=1e-10))
    return report


def make_validation_report(*, model, model_sha256, dataset_sha256, data_start, data_end,
                           first_test_year, training_signal_start, folds, scores, dataset_digest_kind="csv_file"):
    """Project existing walk-forward results into an aggregate-only sidecar.

    Call with the exact returned folds and summary for the same training run.
    Caller hashes the exact CSV and final model bytes, not rounded parameters.
    """
    _require(not folds.empty and not folds.duplicated(["date", "ticker"]).any())
    _require(folds.groupby("ticker")["sample"].nunique().le(1).all())
    _require((folds["trained_through"].dt.year < folds["date"].dt.year).all())
    _require((folds["end"] > folds["date"]).all())
    if "band_through" in folds:
        available = folds["band_through"].notna()
        _require((folds.loc[available, "band_through"].dt.year < folds.loc[available, "date"].dt.year).all())
    cohorts = []
    for sample, group in folds.groupby("sample", sort=True):
        cohort_scores = []
        for score in scores:
            if score["sample"] != sample:
                continue
            _require(score["rows"] == len(group) and score["dates"] == group.date.nunique())
            cohort_scores.append({k: v for k, v in score.items() if k not in ("sample", "rows", "dates")})
        cohorts.append({
            "sample": sample, "rows": len(group), "dates": int(group.date.nunique()),
            "stocks": int(group.ticker.nunique()), "first_signal": str(group.date.min().date()),
            "last_signal": str(group.date.max().date()), "last_outcome": str(group.end.max().date()),
            "scores": cohort_scores,
        })
    return validate_report({
        "version": VERSION, "model_version": MODEL_VERSION, "model_sha256": model_sha256,
        "dataset_sha256": dataset_sha256, "dataset_digest_kind": dataset_digest_kind, "horizon": HORIZON,
        "model_training_end": model["trained_through"], "model_observations": model["observations"],
        "data_start": data_start, "data_end": data_end, "first_test_year": first_test_year,
        "training_signal_start": training_signal_start, "cohorts": cohorts,
    })


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate validation report key")
        result[key] = value
    return result


def load_validation_report(report_path, model_sha256, *, training_end=None, as_of=None):
    """Load a local sidecar only for a matching verified outlook; fail closed.

    No file names, raw rows or errors containing local paths are returned.
    Digest verifies correspondence of the supplied report to the supplied model,
    not its authorship or independent scientific validity. No disk reads occur
    if there is no verified outlook, model cutoff, or as-of session.
    """
    def unavailable(reason):
        return {"status": "unavailable", "reason": reason}

    if not report_path:
        return unavailable("No local validation report configured.")
    if not _sha(model_sha256) or not training_end or not as_of:
        return unavailable("No verified model estimate for this research session.")
    try:
        _require(_day(training_end) and _day(as_of) and training_end < as_of)
        path = Path(report_path)
        _require(path.is_file() and path.stat().st_size <= MAX_BYTES)
        with path.open("rb") as file:
            raw = file.read(MAX_BYTES + 1)
        _require(len(raw) <= MAX_BYTES)
        report = validate_report(json.loads(raw, object_pairs_hook=_unique_pairs))
        if report["model_sha256"] != model_sha256 or report["model_training_end"] != training_end:
            return unavailable("The local validation report does not match the model used by this research session.")
        if report["data_end"] > as_of:
            return unavailable("The local validation report includes observations after this research session.")
        return {"status": "available", **report, "report_sha256": hashlib.sha256(raw).hexdigest()}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ArithmeticError, RecursionError):
        return unavailable("The local validation report is invalid or unavailable.")

VERSION_V2 = "range-risk-validation-v2"
METHODS_V2 = ("reference", "endpoint24", "combined15", "level24", "log6", "blend")


def _validate_paired(r):
    """Keep the expanded paired report bounded and completely separate from v1."""
    _require(_keys(r, ("version", "model_version", "horizon", "fictional", "model_sha256",
                       "level_sha256", "model_training_end", "dataset_sha256", "data_end",
                       "first_test_year", "coverage", "cohorts")))
    _require(r["model_version"] == MODEL_VERSION and type(r["fictional"]) is bool
             and type(r["horizon"]) is int and r["horizon"] == 21)
    _require(all(_sha(r[k]) for k in ("model_sha256", "level_sha256", "dataset_sha256")))
    _require(r["model_sha256"] != r["level_sha256"])
    _require(_day(r["model_training_end"]) and _day(r["data_end"])
             and r["model_training_end"] <= r["data_end"] and _integer(r["first_test_year"], 1900, 2200))
    _require(isinstance(r["cohorts"], list) and 1 <= len(r["cohorts"]) <= 2)
    seen = set()
    coverage = r["coverage"]
    _require(_keys(coverage, (), ("train", "check")))
    for counts in coverage.values():
        _require(_keys(counts, ("supplied", "excluded")) and _integer(counts["supplied"])
                 and _integer(counts["excluded"], 0, counts["supplied"]))
    pairs = ("blend_minus_level", "level_minus_endpoints", "level_minus_small")
    for c in r["cohorts"]:
        _require(_keys(c, ("sample", "rows", "dates", "stocks", "first_signal", "last_signal",
                           "last_outcome", "scores", *pairs)))
        _require(c["sample"] in ("train", "check") and c["sample"] not in seen)
        seen.add(c["sample"])
        _require(_integer(c["rows"]) and _integer(c["dates"], 1, c["rows"])
                 and _integer(c["stocks"], 1, c["rows"]) and c["rows"] <= c["dates"] * c["stocks"])
        counts = coverage.get(c["sample"])
        _require(counts and counts["supplied"] - counts["excluded"] == c["rows"])
        _require(all(_day(c[k]) for k in ("first_signal", "last_signal", "last_outcome")))
        _require(c["first_signal"] <= c["last_signal"] < c["last_outcome"] <= r["data_end"]
                 and int(c["first_signal"][:4]) >= r["first_test_year"])
        _require(isinstance(c["scores"], list) and len(c["scores"]) == len(METHODS_V2))
        for name, s in zip(METHODS_V2, c["scores"]):
            _require(_keys(s, ("method", "rmse", "mae", "bias", "qlike")) and s["method"] == name)
            _require(_number(s["bias"], -1e6) and _number(s["rmse"]) and _number(s["mae"])
                     and _number(s["qlike"], 0, 1e16) and abs(s["bias"]) <= s["mae"] + 1e-10
                     and s["mae"] <= s["rmse"] + 1e-10)
        for pair in pairs:
            _require(_keys(c[pair], ("63", "126")))
            for block in c[pair].values():
                if c["dates"] < 378:
                    _require(block is None)
                    continue
                _require(_keys(block, ("rmse", "qlike")))
                for bounds in block.values():
                    _require(isinstance(bounds, list) and len(bounds) == 2
                             and all(_number(x, -1e16, 1e16) for x in bounds)
                             and bounds[0] <= bounds[1])
    _require(seen == {s for s, counts in coverage.items() if counts["supplied"] > counts["excluded"]})
    return r
