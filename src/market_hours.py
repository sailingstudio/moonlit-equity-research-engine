from __future__ import annotations

from datetime import datetime, time
from functools import lru_cache
from zoneinfo import ZoneInfo

import pandas as pd

EASTERN = ZoneInfo("America/New_York")
MARKET_COMPLETE_BUFFER = time(16, 10)
# Only explicitly mapped exchange timezones. Other venues remain unverified.
_CALENDARS = {"America/New_York": "XNYS", "US/Eastern": "XNYS",
              "Asia/Hong_Kong": "XHKG", "Asia/Tokyo": "XTKS",
              "Europe/London": "XLON", "Europe/Amsterdam": "XAMS"}

@lru_cache(maxsize=8)
def _calendar(name: str):
    import exchange_calendars
    return exchange_calendars.get_calendar(name)


def latest_daily_volume_context(index: pd.Index, now: datetime | None = None,
                                *, exchange_timezone: str | None = "America/New_York") -> dict[str, object]:
    """Determine an exchange-local completed session, including holidays/early close.

    Ten-minute provider publication buffer after the scheduled close. A session
    date is not proof that a provider has published the final bar. Unknown
    venues/unsupported calendar dates remain explicitly unverified.
    """
    if len(index) == 0:
        return {"is_intraday_volume": False, "uses_previous_complete_day": False,
                "scoring_row_position": 0, "latest_row_position": 0,
                "calendar": "unverified", "expected_completed_date": None,
                "note": "No price date is available for the volume check."}
    latest_pos = len(index)-1
    calendar_name = _CALENDARS.get(str(exchange_timezone))
    try:
        zone=ZoneInfo(exchange_timezone) if exchange_timezone else EASTERN
    except Exception:
        zone=EASTERN
    current = now or datetime.now(zone)
    if current.tzinfo is None:
        raise ValueError("Current time must have timezone")
    local = current.astimezone(zone)
    last = pd.Timestamp(index[-1])
    latest_date=last.tz_convert(zone).date() if last.tzinfo else last.date()
    expected = None
    verified = False
    is_intraday = latest_date >= local.date()
    try:
        if calendar_name is None:
            raise ValueError("Exchange calendar not mapped")
        calendar = _calendar(calendar_name)
        day = pd.Timestamp(local.date())
        session = calendar.date_to_session(day, direction="previous")
        close = calendar.session_close(session) + pd.Timedelta(minutes=10)
        if pd.Timestamp(current) < close:
            session = calendar.previous_session(session)
        expected = session.date()
        verified = True
        is_intraday = latest_date > expected
    except (ImportError, ValueError, KeyError, IndexError, TypeError, OverflowError):
        # Conservative: a today/future row cannot be verified on an unknown venue.
        # Prior bars remain available as historical evidence, not "current".
        pass
    pos=latest_pos
    if is_intraday and pos > 0:
        limit=expected or local.date()
        while pos > 0:
            ts=pd.Timestamp(index[pos])
            d=ts.tz_convert(zone).date() if ts.tzinfo else ts.date()
            if (d <= limit if expected else d < limit):break
            pos-=1
    if is_intraday:
        note="Latest daily row is not verified complete; volume uses the latest earlier session." if pos!=latest_pos else "No earlier verified daily row is available."
    elif verified:
        note="Volume uses an earlier or completed scheduled session; provider publication is separately dated."
    else:
        note="Exchange calendar unavailable; latest past-date bar is historical, not verified current."
    return {"is_intraday_volume":is_intraday,"uses_previous_complete_day":pos!=latest_pos,
            "scoring_row_position":pos,"latest_row_position":latest_pos,
            "latest_date":latest_date.isoformat(),"market_time":local.isoformat(timespec="minutes"),
            "calendar":calendar_name if verified else "unverified",
            "expected_completed_date":expected.isoformat() if expected else None,"note":note}


def recent_session_gaps(index:pd.Index, calendar_name:str|None, limit:int=126) -> int|None:
    """Missing scheduled sessions inside the observed recent date range.
    Not a listing-age test; halts and provider gaps are intentionally distinct
    from an ordinary weekend/holiday, but the cause is not inferred.
    """
    if not calendar_name or calendar_name=="unverified" or len(index)<2:return None
    try:
        dates=pd.DatetimeIndex(index).tz_localize(None).normalize().sort_values()
        cal=_calendar(calendar_name)
        start=max(dates[0],cal.first_session)
        end=min(dates[-1],cal.last_session)
        sessions=cal.sessions_in_range(start,end)[-limit:]
        return int(len(sessions.difference(dates)))
    except (ValueError,TypeError,KeyError,IndexError,ImportError,OverflowError):
        return None


def exact_xnys_sessions(index: pd.Index, day: str, count: int) -> pd.DatetimeIndex:
    """Validate a retained completed XNYS suffix against the real exchange grid.

    Caller must remove known future rows before use. Reject duplicates,
    off-calendar dates and unsorted prefixes instead of compressing history.
    This checks date coverage; price/basis/source validation remains separate.
    """
    if count < 1:
        raise ValueError("A positive completed-session count is required.")
    dates = pd.DatetimeIndex(index).tz_localize(None).normalize()
    if dates.hasnans or dates.has_duplicates or not dates.is_monotonic_increasing:
        raise ValueError("Invalid completed XNYS date sequence.")
    if not len(dates) or dates[-1] != pd.Timestamp(day):
        raise ValueError("Requested completed XNYS session is absent.")
    cal = _calendar("XNYS")
    end = pd.Timestamp(day)
    if dates[0] < cal.first_session or end > cal.last_session or not cal.is_session(end):
        raise ValueError("Completed date outside covered XNYS sessions.")
    all_sessions = cal.sessions_in_range(cal.first_session, end)
    required = all_sessions[-count:]
    if len(required) != count or len(dates) < count or not dates[-count:].equals(required):
        raise ValueError("Missing or off-calendar completed XNYS sessions.")
    observed_grid = cal.sessions_in_range(cal.date_to_session(dates[0], direction="next"), end)
    if len(dates.difference(observed_grid)):
        raise ValueError("Off-calendar completed date in XNYS prefix.")
    return required
