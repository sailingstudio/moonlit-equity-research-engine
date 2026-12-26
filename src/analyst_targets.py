"""Reconstruct selected-firm targets from dated USD events. No network access."""

from collections import Counter
import math
import re
from statistics import median

import pandas as pd

from src.market_hours import _calendar

VERSION = "selected-targets-v1"
# Preference weights, not historical ratings. Match exact normalized names only.
POLICY = {
    "JPMorgan": (1.25, ("JP Morgan Chase", "JPMorgan Chase & Co.")),
    "Goldman Sachs": (1.25, ("Goldman Sachs Group",)),
    "Bernstein": (
        1.25,
        ("Sanford C. Bernstein", "Bernstein Research", "AllianceBernstein"),
    ),
    "Wells Fargo": (0.75, ("Wells Fargo Securities",)),
    "Jefferies": (0.75, ("Jefferies Group",)),
}
# Optional local, dated overrides keyed by (canonical firm, exact analyst name).
# Each profile requires a source, effective date and expiry. See methodology.
PROFILES = {}


def normalized(name):
    return re.sub(r"[^a-z0-9]", "", str(name).casefold())


def positive(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
        return n if math.isfinite(n) and n > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def personal(row, firm, profiles):
    """Only apply explicitly documented adjustments known by publication."""
    key = (firm, row.get("analyst"))
    profile = profiles.get(key) if isinstance(key[1], str) else None
    day = row["date"]
    verified = bool(
        profile
        and profile.get("source")
        and profile.get("from", "Z") <= day <= profile.get("through", "")
    )
    career = 1.0
    if verified:
        career = {"documented": 1.10, "limited": 0.95}.get(profile.get("record"), 1.0)
        if profile.get("relevant_training") is True:
            career *= 1.02
    conviction = (
        {"high": 1.05, "low": 0.95}.get(row.get("conviction"), 1.0)
        if row.get("conviction_source")
        else 1.0
    )
    return dict(
        analyst=key[1] if verified else None,
        profile_source=profile["source"] if verified else None,
        personal=career,
        conviction=conviction,
        conviction_source=row.get("conviction_source"),
    )


def capped(raw):
    """Redistribute excess pro rata without letting a second firm breach the cap."""
    free = dict(raw)
    out = {}
    while free:
        scale = (1 - sum(out.values())) / sum(free.values())
        big = [k for k, v in free.items() if v * scale > 0.45]
        if not big:
            return {**out, **{k: v * scale for k, v in free.items()}}
        for k in big:
            out[k] = 0.45
            del free[k]
    return out


def consensus(events, as_of, split_dates=(), *, policy=None, profiles=None):
    """Events are scoped to one listing. A later withdrawal invalidates prior calls."""
    policy = POLICY if policy is None else policy
    profiles = PROFILES if profiles is None else profiles
    aliases = {
        normalized(x): k for k, (_, names) in policy.items() for x in (k, *names)
    }
    cutoff = pd.Timestamp(as_of)
    start = (cutoff - pd.DateOffset(months=6)).date().isoformat()
    split = max((d for d in split_dates if d <= as_of), default="")
    latest, rejected = {}, Counter()
    for row in events:
        firm = aliases.get(normalized(row.get("firm")))
        date = row.get("date")
        if (
            not firm
            or not isinstance(date, str)
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)
        ):
            rejected["outside_policy_or_undated"] += 1
            continue
        if (
            not start <= date <= as_of
            or (date == as_of and row.get("after_close"))
            or date <= split
            or pd.isna(pd.to_datetime(date, errors="coerce"))
        ):
            rejected["outside_window_or_split"] += 1
            continue
        if firm not in latest or date > latest[firm][0]:
            latest[firm] = (date, [row])
        elif date == latest[firm][0] and row not in latest[firm][1]:
            latest[firm][1].append(row)
    items = []
    for firm, (date, rows) in sorted(latest.items()):
        row = rows[0]
        price = positive(row.get("target"))
        if (
            len(rows) != 1
            or price is None
            or row.get("currency") != "USD"
            or row.get("withdrawn")
        ):
            rejected["ambiguous_or_unusable_latest"] += 1
            continue
        age = (cutoff - pd.Timestamp(date)).days
        factors = personal(row, firm, profiles)
        base = policy[firm][0]
        raw = base * 2 ** (-age / 90) * factors["personal"] * factors["conviction"]
        items.append(
            dict(
                firm=firm,
                date=date,
                age=age,
                target=price,
                prior=base,
                raw=raw,
                **factors,
            )
        )
    result = dict(
        as_of=as_of,
        status="insufficient",
        count=len(items),
        firms=items,
        excluded=dict(rejected),
        mean=None,
        reason="Need three firms and one update within 90 days.",
    )
    if len(items) < 3 or min(i["age"] for i in items) > 90:
        return result
    weights = capped({i["firm"]: i["raw"] for i in items})
    for i in items:
        i["weight"] = weights[i["firm"]]
    mean = math.fsum(i["target"] * i["weight"] for i in items)
    effective = 1 / sum(w * w for w in weights.values())
    spread = sum(i["weight"] * abs(i["target"] - mean) for i in items) / mean
    # Re-normalize the remaining final shares to isolate each firm's influence.
    omitted = [(mean - i["weight"] * i["target"]) / (1 - i["weight"]) for i in items]
    result.update(
        mean=mean,
        median=median(i["target"] for i in items),
        effective_n=effective,
        dispersion=spread,
        without_min=min(omitted),
        without_max=max(omitted),
    )
    if effective < 2.5 or spread > 0.20:
        result.update(
            status="fragile",
            reason="Concentrated or dispersed targets. Excluded from valuation.",
        )
    else:
        result.update(status="available", reason="")
    return result


def target_series(
    events,
    ticker,
    day,
    price,
    splits,
    retrieved_at,
    *,
    source,
    policy=None,
    profiles=None,
):
    """Reconstructed monthly history from the available event feed, never a PIT archive."""
    cal = _calendar("XNYS")
    current = consensus(events, day, splits, policy=policy, profiles=profiles)
    history = []
    for months in range(5, 0, -1):
        # Use the preceding five calendar months even at a partial month cut.
        end = (pd.Timestamp(day).to_period("M") - months).end_time.normalize()
        date = str(cal.date_to_session(end, direction="previous").date())
        item = consensus(events, date, splits, policy=policy, profiles=profiles)
        history.append({k: item[k] for k in ("as_of", "count", "mean", "status")})
    current.update(
        version=VERSION,
        ticker=ticker,
        source=source,
        retrieved_at=retrieved_at,
        currency="USD",
        close=price,
        monthly=history,
        weight=0.0,
        signal="withheld",
    )
    if current["status"] == "available" and positive(price):
        gap = current["mean"] / price - 1
        lo, hi = current["without_min"] / price - 1, current["without_max"] / price - 1
        signal = (
            "above"
            if gap >= 0.10 - 1e-12
            else "below"
            if gap <= -0.10 + 1e-12
            else "near"
        )
        current.update(gap=gap, signal=signal, weight=0.40)
        if (signal == "above" and lo <= 0) or (signal == "below" and hi >= 0):
            current.update(
                weight=0.0,
                signal="withheld",
                status="fragile",
                reason="Removing one firm can reverse the direction.",
            )
    return current


def yahoo_events(frame, day):
    """yfinance GradeDate is a naive UTC epoch conversion. Ignore post-close events."""
    calendar = _calendar("XNYS")
    close = calendar.session_close(day)
    start = close - pd.DateOffset(months=12)
    events = []
    for stamp, row in frame.iterrows():
        when = pd.to_datetime(stamp, utc=True, errors="coerce")
        if pd.isna(when) or when > close or when < start:
            continue
        published = str(when.tz_convert("America/New_York").date())
        after_close = calendar.is_session(published) and when > calendar.session_close(
            published
        )
        action = str(row.get("Action", "")).strip().lower()
        target = row.get("currentPriceTarget")
        if isinstance(target, dict):
            target = target.get("raw")
        events.append(
            dict(
                firm=row.get("Firm"),
                date=published,
                after_close=after_close,
                target=positive(target),
                currency=str(row.get("priceTargetCurrency", "USD")).upper(),
                analyst=row.get("analystName")
                if isinstance(row.get("analystName"), str)
                else None,
                withdrawn=action in {"drop", "withdraw", "suspend", "discontinue"},
            )
        )
    return events


def valuation_balance(refs, targets):
    """Directional cross-check. Missing lanes contribute no vote and retain zero coverage."""
    scores = {"below": 1.0, "near": 0.0, "above": -1.0}
    contributions = {}
    weights = {}
    for key, weight in (("trailing", 0.15), ("forward", 0.15), ("history", 0.30)):
        signal = refs.get(key, {}).get("class")
        if signal in scores:
            contributions[key] = scores[signal] * weight
            weights[key] = weight
    if (
        targets.get("status") == "available"
        and targets.get("signal") in scores
        and targets.get("weight") == 0.40
    ):
        contributions["analysts"] = -scores[targets["signal"]] * 0.40
        weights["analysts"] = 0.40
    # Preserve missing weight when removing the analyst input.
    without = valuation_balance(refs, {}) if "analysts" in weights else None
    total = round(sum(contributions.values()), 6)
    coverage = round(sum(weights.values()), 6)
    label = (
        "insufficient"
        if coverage < 0.55
        else "supportive"
        if total >= 0.25
        else "stretched"
        if total <= -0.25
        else "mixed"
    )
    return dict(
        version="valuation-balance-v1",
        label=label,
        coverage=coverage,
        balance=total,
        contributions=contributions,
        weights=weights,
        without_analysts=(
            {k: without[k] for k in ("label", "balance", "coverage")}
            if without
            else None
        ),
    )
