"""Research-only analyst intelligence. No dependency on portfolio or verdict.

Dated target observations and current-vintage annual EPS have different clocks.
Missing currency/share metadata never implies a validated cross-source join.
"""
from __future__ import annotations

from datetime import date, datetime
from hashlib import sha256
from collections import Counter
from pathlib import Path
import json
import os
from math import isfinite
from statistics import median
from typing import Mapping

import pandas as pd

from src.analyst_targets import capped, normalized, positive, POLICY as PUBLIC_SELECTED_FIRM_POLICY
from src.market_hours import _calendar

VERSION = "moonlit-analyst-intelligence-v1"
REGISTRY_VERSION = "local-research-exclusions-v1"
DEFAULT_EXCLUSIONS = {"version": REGISTRY_VERSION, "enabled": False, "institutions": (), "analysts": ()}
_MAX_REGISTRY_BYTES = 64 * 1024


def validate_registry(registry):
    """Private, explicitly configured research preferences; no bundled names."""
    if not isinstance(registry, Mapping) or set(registry) != {"version", "enabled", "institutions", "analysts"}:
        raise ValueError("Invalid research registry schema.")
    version = registry["version"]
    if not isinstance(version, str) or not version.strip() or len(version) > 80 or type(registry["enabled"]) is not bool:
        raise ValueError("Versioned, explicit research exclusion registry required.")
    for key in ("institutions", "analysts"):
        entries = registry[key]
        if (not isinstance(entries, (tuple, list)) or len(entries) > 500
            or any(not isinstance(x, str) or not normalized(x) or len(x) > 200 for x in entries)):
            raise ValueError("Invalid research registry names.")
    return registry


def local_research_registry():
    """Only operator environment configuration; never accept a path over HTTP."""
    if os.environ.get("MOONLIT_ENABLE_RESEARCH_EXCLUSIONS") != "1":
        return DEFAULT_EXCLUSIONS
    name = os.environ.get("MOONLIT_RESEARCH_EXCLUSIONS_FILE")
    if not name:
        raise ValueError("Research preference enabled without a local configuration.")
    try:
        # Bounded read; do not expose private paths, contents or exceptions.
        with Path(name).open("rb") as stream:
            raw = stream.read(_MAX_REGISTRY_BYTES + 1)
        if len(raw) > _MAX_REGISTRY_BYTES:
            raise ValueError("Research registry exceeds size limit.")
        registry = validate_registry(json.loads(raw))
        if registry["enabled"] is not True:
            raise ValueError("Local research registry must explicitly enable preferences.")
        return registry
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        raise ValueError("Local research exclusion configuration unavailable or invalid.") from None


# Reuse only the existing public identity alias map, never its reputation
# weights. No separate named institutions or aliases are bundled in this lane.
ALIASES = {normalized(x): normalized(c)
           for c, (_, names) in PUBLIC_SELECTED_FIRM_POLICY.items()
           for x in (c, *names)}


def research_event_currency_status(frame, day, events):
    """Enrich the already parsed public event rows with explicit currency provenance.

    Apply only the original adapter's timestamp boundary; keep legacy events and
    selected-firm calculations untouched. Fail closed if alignment is not exact.
    """
    close = _calendar("XNYS").session_close(day)
    start = close - pd.DateOffset(months=12)
    status = []
    for stamp, row in frame.iterrows():
        when = pd.to_datetime(stamp, utc=True, errors="coerce")
        if pd.isna(when) or when > close or when < start:
            continue
        currency = row.get("priceTargetCurrency")
        status.append(isinstance(currency, str) and bool(currency.strip()))
    if len(status) != len(events):
        raise ValueError("Research currency metadata does not align with dated events.")
    return [{**event, "explicit_currency": explicit}
            for event, explicit in zip(events, status)]


def _key(name):
    k = normalized(name) if isinstance(name, str) else ""
    return ALIASES.get(k, k)


def _number(value):
    if isinstance(value, Mapping):
        value = value.get("raw")
    if isinstance(value, bool):
        return None
    try:
        v = float(value)
        return v if isfinite(v) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _day(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def target_intelligence(events, *, session, spot, splits=(), registry=None):
    """Recency-only baseline, same six-month / 90-day / robustness gates.

    No institution reputation weighting. Latest eligible record per canonical
    institution; exclusion applied before normalization. If the latest record
    is excluded, withdrawn, ambiguous or non-USD, do not resurrect an old one.
    """
    registry = validate_registry(DEFAULT_EXCLUSIONS if registry is None else registry)
    day = _day(session)
    if day is None or positive(spot) is None:
        raise ValueError("Dated positive completed-session price required.")
    spot = positive(spot)
    start = (pd.Timestamp(session) - pd.DateOffset(months=6)).date()
    split = max((d for s in splits if (d := _day(s)) is not None and d <= day), default=date.min)
    institutions = {_key(x) for x in registry.get("institutions", ())} if registry["enabled"] else set()
    analysts = {normalized(x) for x in registry.get("analysts", ())} if registry["enabled"] else set()
    registry_digest=sha256(json.dumps({"version":registry["version"],"enabled":registry["enabled"],
        "institutions":sorted(institutions),"analysts":sorted(analysts)},sort_keys=True,separators=(",",":")).encode()).hexdigest()
    latest = {}
    outside = Counter()
    for row in events:
        k, d = _key(row.get("firm")), _day(row.get("date"))
        reason = ("undated_or_missing_institution" if not k or d is None else
                  "outside_six_month_window" if d < start else
                  "future_or_post_close" if d > day or (d == day and row.get("after_close")) else
                  "at_or_before_split" if d <= split else None)
        if reason:
            outside[reason] += 1
            continue
        if k not in latest or d > latest[k][0]:
            latest[k] = (d, [row])
        elif d == latest[k][0] and row not in latest[k][1]:
            latest[k][1].append(row)
    firms, excluded, withheld = [], [], []
    for k, (d, records) in sorted(latest.items()):
        row = records[0]
        if k in institutions or any(normalized(a.get("analyst")) in analysts
                                     for a in records if isinstance(a.get("analyst"), str)):
            excluded.append({"firm": row.get("firm"), "date": d.isoformat(),
                             "weight": 0.0, "reason": "configured_research_preference",
                             "observations": [{"target": positive(a.get("target")), "analyst": a.get("analyst")}
                                              for a in records]})
            continue
        value = positive(row.get("target"))
        reason = ("ambiguous_latest_observations" if len(records) != 1 else
                  "withdrawn_latest_observation" if row.get("withdrawn") else
                  "target_currency_mismatch_or_missing" if row.get("currency") != "USD" else
                  "invalid_or_missing_latest_target" if value is None else None)
        if reason:
            withheld.append({"firm":row.get("firm"),"date":d.isoformat(),
                             "weight":0.0,"reason":reason,
                             "observations":[{"target":positive(a.get("target")),"currency":a.get("currency")}
                                             for a in records]})
            continue
        firms.append({"firm": row["firm"], "date": d.isoformat(), "target": value,
                      "age": (day-d).days, "explicit_currency": row.get("explicit_currency") is True,
                      "analyst_identity_available": isinstance(row.get("analyst"), str)})
    result = {"status": "insufficient", "reason": "Three firms and one update within 90 days required.",
              "count": len(firms), "firms": firms, "excluded": excluded, "withheld": withheld,
              "outside_window_counts": dict(outside),
              "registry_version": registry["version"], "registry_enabled": registry["enabled"],
              "registry_sha256": registry_digest,
              "registry_basis": "Optional configurable research preference; not a finding of misconduct or inferior forecasting.",
              "method": "recency90-capped", "currency": "USD",
              "unit_status": "provider_listing_assumption", "raw_consensus": None,
              "matp_half_premium": None, "matp_threequarter_premium": None,
              "score_effect": False, "directional_consensus": None,
              "directional_consensus_reason": "Dated target premiums are not rating-direction votes."}
    if not firms or len(firms) < 3 or min(x["age"] for x in firms) > 90:
        return result
    weights = capped({f["firm"]: 2 ** (-f["age"] / 90) for f in firms})
    for f in firms:
        f["weight"] = weights[f["firm"]]
    mean = sum(f["weight"] * f["target"] for f in firms)
    ess = 1 / sum(w*w for w in weights.values())
    spread = sum(f["weight"] * abs(f["target"] - mean) for f in firms) / mean
    omitted = [(mean - f["weight"] * f["target"]) / (1 - f["weight"]) for f in firms]
    gap = mean / spot - 1
    result.update(raw_consensus=mean, median=median(f["target"] for f in firms),
                  range_min=min(f["target"] for f in firms), range_max=max(f["target"] for f in firms),
                  dispersion=spread, effective_n=ess, without_min=min(omitted), without_max=max(omitted),
                  analyst_identity_count=sum(f["analyst_identity_available"] for f in firms),
                  explicit_currency_count=sum(f["explicit_currency"] for f in firms))
    if ess < 2.5 or spread > .20 or (gap >= .10 - 1e-12 and min(omitted) <= spot) or (gap <= -.10 + 1e-12 and max(omitted) >= spot):
        result.update(status="fragile", reason="Concentration, dispersion or leave-one-firm-out gate failed.")
        return result
    # The source provides neither a verified per-share target unit nor a
    # corporate-action-adjusted forecast series. Split-date guard is upstream.
    # This is conditional arithmetic on the same listing, not a value claim.
    result.update(status="conditional_reference", reason="Listing-unit assumption; not a verified target currency/share basis.",
                  raw_premium=gap, matp_half_premium=spot+.5*(mean-spot),
                  matp_threequarter_premium=spot+.75*(mean-spot),
                  interpretation="Sensitivity to historical calibration, not fair value, return probability or new ranking information.")
    return result


def annual_expectations(raw, *, retrieved_at, spot=None, quote_currency=None, quote_share_basis=None):
    """Use explicit provider fiscal end, estimate currency and accounting basis.

    Missing share unit prevents strict EPS/price joins. Within-source annual
    growth and dated lookback fields may be displayed as conditional context.
    """
    result = {"status": "unavailable", "reason": "Annual earnings estimates unavailable.",
              "retrieved_at": retrieved_at, "source": "Yahoo Finance via yfinance",
              "vintage": "current_response_not_historical_snapshot",
              "periods": [], "growth": None, "growth_status": "unavailable",
              "market_multiple": None, "multiple_status": "unavailable"}
    if not isinstance(raw, Mapping):
        return result
    basis = raw.get("defaultMethodology")
    basis = basis if basis in ("gaap", "nongaap") else None
    try:
        now = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
        if now.tzinfo is None:
            return result
    except (ValueError, AttributeError):
        return result
    candidates = {}
    rows = raw.get("trend")
    if not isinstance(rows, list):
        return result
    for row in rows:
        if not isinstance(row, Mapping) or row.get("period") not in ("0y", "+1y"):
            continue
        key = row["period"]
        if key in candidates:  # ambiguous duplicated fiscal-relative rows
            return result
        end = _day(row.get("endDate"))
        estimate = row.get("earningsEstimate") or {}
        trend = row.get("epsTrend") or {}
        if end is None or end < now.date() or not isinstance(estimate, Mapping) or not isinstance(trend, Mapping):
            continue
        value = _number(estimate.get("avg"))
        count = _number(estimate.get("numberOfAnalysts"))
        if value is None or count is None or count < 1 or count != int(count):
            continue
        currency = estimate.get("earningsCurrency")
        currency = currency if isinstance(currency, str) and len(currency)==3 and currency.isalpha() else None
        share = row.get("shareBasis")
        share = share if isinstance(share, str) and share else None
        revisions = []
        # Historical lookback fields are vendor-reported in the current response.
        current = _number(trend.get("current"))
        if currency and trend.get("epsTrendCurrency") == currency and current is not None and abs(current-value) <= 1e-6 * max(abs(value), 1):
            for days in (7, 30, 60, 90):
                prior = _number(trend.get(f"{days}daysAgo"))
                if prior is not None and prior > 0 and value > 0:
                    revisions.append({"days_ago": days, "reported_eps": prior, "change": value/prior-1})
        candidates[key] = {"period": key, "fiscal_end": end.isoformat(), "eps": value,
                           "analyst_count": int(count), "currency": currency,
                           "methodology": basis, "share_basis": share, "revisions": revisions}
    periods = [candidates[k] for k in ("0y", "+1y") if k in candidates]
    result["periods"] = periods
    if not periods:
        return result
    result.update(status="observed_estimates", reason="")
    if len(periods) == 2:
        a, b = periods
        if (300 <= (_day(b["fiscal_end"]) - _day(a["fiscal_end"])).days <= 430
            and min(a["analyst_count"], b["analyst_count"]) >= 2
            and a["eps"] > 0 and b["eps"] > 0 and a["currency"] and a["currency"] == b["currency"]
            and basis and (not (a["share_basis"] or b["share_basis"]) or a["share_basis"] == b["share_basis"])):
            result.update(growth=b["eps"]/a["eps"]-1,
                          growth_status="aligned" if a["share_basis"] else "conditional_same_provider")
    f = candidates.get("+1y")
    if (f and f["eps"]>0 and f["analyst_count"]>=2 and basis and positive(spot)
        and quote_currency and quote_currency==f["currency"]
        and quote_share_basis and quote_share_basis==f["share_basis"]):
        result.update(market_multiple=spot/f["eps"], multiple_status="aligned_next_fiscal_year")
    return result


def assemble(*, ticker, session, generation, targets, expectations):
    return {"version": VERSION, "ticker": ticker, "market_as_of": session,
            "research_generation": generation, "targets": targets,
            "expectations": expectations, "score_effect": False,
            "production_score_eligible": False}
