"""Opt-in local completed stock-bar snapshots; never a source of current quotes.

The local payload and hashes establish consistency, not provider authenticity.
Only one full verified provider window is reused for its identical listing,
basis, span and completed-session key. Explicit refresh invalidates first;
an unsuccessful refresh must not make an older cached window current again.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
from uuid import uuid4
from threading import Lock
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from src.market_hours import latest_daily_volume_context, exact_xnys_sessions, _calendar
from src.entry_context import native_ohlcv_valid

VERSION = "moonlit-completed-bar-cache-v1"
ENV_PATH = "MOONLIT_COMPLETED_BAR_CACHE_PATH"
PROVIDER = "Yahoo Finance Ticker.history"
BASIS = "native_ohlcv+provider_adj_close+corporate_actions"
YEARS = {"1y": 1, "2y": 2, "5y": 5, "10y": 10}
REQUIRED = ("Open", "High", "Low", "Close", "Adj Close", "Volume", "Dividends", "Stock Splits")
OPTIONAL = ("Capital Gains",)
MAX_BODY_BYTES = 2 * 1024 * 1024
APPLICATION_ID = 0x4D4C4342  # dedicated local Moonlit completed bars DB
NY = ZoneInfo("America/New_York")


def _json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(obj) -> str:
    return hashlib.sha256(_json(obj).encode("utf-8")).hexdigest()


def _instant(value: str) -> datetime:
    d = datetime.fromisoformat(value)
    if d.tzinfo is None or d.utcoffset() is None:
        raise ValueError("Timezone-aware source receipt required")
    return d


def expected_xnys(now: str) -> str | None:
    instant = _instant(now)
    ctx = latest_daily_volume_context(pd.DatetimeIndex([instant.date()]), instant)
    return ctx["expected_completed_date"] if ctx["calendar"] == "XNYS" else None


@dataclass(frozen=True)
class SnapshotKey:
    ticker: str
    period: str
    session: str
    def __post_init__(self):
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,15}", self.ticker):
            raise ValueError("Unsupported listing key")
        if self.period not in YEARS:
            raise ValueError("Unsupported history span for local cache")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.session):
            raise ValueError("Exact session date required")
        day = pd.Timestamp(self.session)
        if not _calendar("XNYS").is_session(day):
            raise ValueError("Not a scheduled completed-session key")
    @property
    def identity(self) -> dict:
        return {"version": VERSION, "ticker": self.ticker, "period": self.period,
                "session": self.session, "provider": PROVIDER, "basis": BASIS,
                "calendar": "XNYS", "currency": "USD", "listing_type": "EQUITY",
                "interval": "1d"}
    @property
    def token(self) -> str:
        return _digest(self.identity)


def key_at(ticker: str, period: str, now: str) -> SnapshotKey | None:
    day = expected_xnys(now)
    if day is None:
        return None
    try:
        return SnapshotKey(ticker, period, day)
    except ValueError:
        return None


def current_listing(key: SnapshotKey, profile: dict) -> bool:
    # Do not silently use a renamed/retyped/non-USD or unknown listing.
    return (profile.get("symbol") == key.ticker and profile.get("currency") == "USD"
            and profile.get("quoteType") == "EQUITY"
            and profile.get("exchangeTimezoneName") in ("America/New_York", "US/Eastern"))


def listing_identity(key: SnapshotKey, profile: dict) -> dict:
    if not current_listing(key,profile):
        raise ValueError("Current profile does not match eligible listing")
    # Keep optional provider listing/identity tokens when available; do not
    # infer issuer identity from the ticker alone. A changed token withholds
    # reuse, requiring a new explicitly observed full window.
    out={k:profile[k] for k in ("symbol","currency","quoteType","exchangeTimezoneName")}
    for k in ("exchange","uuid"):
        v=profile.get(k)
        if isinstance(v,str) and v:
            if len(v)>128:
                raise ValueError("Invalid provider listing token")
            out[k]=v
    return out


def _validate_window(key: SnapshotKey, frame: pd.DataFrame, retrieved_at: str) -> None:
    if expected_xnys(retrieved_at) != key.session:
        raise ValueError("Receipt clock does not match completed-session key")
    if frame.attrs.get("adjusted_close_source") != "provider":
        raise ValueError("Provider-adjusted basis required")
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.tz is not None:
        raise ValueError("Normalized exchange-date labels required")
    if not frame.index.equals(frame.index.normalize()):
        raise ValueError("Non-daily date label")
    if len(frame) < 200 or len(frame) > 4000:
        raise ValueError("Local cache row bounds")
    exact_xnys_sessions(frame.index, key.session, len(frame))
    # Verify the full requested relative provider window, not merely its last
    # 252 rows. The retrieval date (exchange local) is the relative-span anchor.
    retrieval_day = pd.Timestamp(_instant(retrieved_at).astimezone(NY).date())
    boundary = retrieval_day - pd.DateOffset(years=YEARS[key.period])
    cal = _calendar("XNYS")
    if boundary < cal.first_session:
        raise ValueError("Calendar does not cover requested span")
    first_expected = cal.date_to_session(boundary, direction="next")
    if frame.index[0] > first_expected:
        raise ValueError("Provider history shorter than requested span")
    if not frame.columns.is_unique or not set(REQUIRED).issubset(frame.columns) or set(frame.columns)-set(REQUIRED+OPTIONAL):
        raise ValueError("Native, adjusted, and action columns are required")
    selected=frame.loc[:, list(REQUIRED+tuple(c for c in OPTIONAL if c in frame))]
    if any(pd.api.types.is_bool_dtype(dtype) for dtype in selected.dtypes):
        raise ValueError("Boolean price/action fields are invalid")
    values = selected.to_numpy(dtype=float)
    if not np.isfinite(values).all() or not (values[:, :6] > 0).all() or not (values[:, 6:] >= 0).all():
        raise ValueError("Incomplete price, volume or corporate-action window")
    if not native_ohlcv_valid(selected).all():
        raise ValueError("Invalid native OHLC geometry in completed window")


def _encode(key: SnapshotKey, frame: pd.DataFrame, retrieved_at: str, profile: dict) -> tuple[str, str, str]:
    _validate_window(key, frame, retrieved_at)
    body = {"key":key.identity,"listing":listing_identity(key,profile),"columns":list(frame.columns),
            "dates":[d.date().isoformat() for d in frame.index],
            "rows":[[float(v) for v in row] for row in frame.to_numpy(dtype=float)]}
    revision = _digest(body)
    envelope = {"body":body,"retrieved_at":retrieved_at,"revision":revision}
    payload = _json(envelope)
    if len(payload.encode("utf-8")) > MAX_BODY_BYTES:
        raise ValueError("Local cache payload limit")
    return payload, revision, hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    key: SnapshotKey
    generation: str
    frame: pd.DataFrame
    retrieved_at: str
    revision: str
    previous_revision: str | None
    listing: dict


@dataclass(frozen=True)
class WriteLease:
    key: SnapshotKey
    generation: str


class CompletedBarStore:
    """Bounded SQLite state on a private local path, with fenced refresh writes.

    A pending/failed state never resolves to the previous payload. Leases
    prevent already-running or cross-process older writers replacing a newly
    initiated refresh. SQLite serializes publication, not provider requests.
    """
    def __init__(self, path: str | Path, *, max_entries: int = 64):
        if max_entries < 1:
            raise ValueError("Positive cache bound required")
        p = Path(path).expanduser()
        if not p.is_absolute() or p.suffix != ".sqlite3":
            raise ValueError("Absolute private .sqlite3 cache path required")
        if p.is_symlink():
            raise PermissionError("Cache file cannot be a symbolic link")
        p = p.resolve()
        root = Path(__file__).resolve().parents[1]
        if p.is_relative_to(root):
            if not p.is_relative_to(root / "data"):
                raise ValueError("Cache must not enter tracked source tree")
        elif any((ancestor/".git").is_file() or (ancestor/".git"/"HEAD").is_file() for ancestor in p.parents):
            raise ValueError("Cache must not enter another repository")
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        st = p.parent.stat()
        if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077:
            raise PermissionError("Cache directory must be owner-only")
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        st = p.stat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077:
            raise PermissionError("Cache file must be owner-only regular file")
        self.path, self.max_entries = p, max_entries
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            appid=db.execute("PRAGMA application_id").fetchone()[0]
            if appid==0:
                if db.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0]:
                    raise ValueError("Refusing to use a non-Moonlit SQLite database")
                db.execute(f"PRAGMA application_id={APPLICATION_ID}")
                db.execute("PRAGMA user_version=1")
            elif appid!=APPLICATION_ID or db.execute("PRAGMA user_version").fetchone()[0]!=1:
                raise ValueError("Cache database version/identity mismatch")
            db.execute("""CREATE TABLE IF NOT EXISTS completed_v1 (
                key TEXT PRIMARY KEY, generation TEXT NOT NULL, state TEXT NOT NULL,
                revision TEXT, prior_revision TEXT, receipt_hash TEXT, payload TEXT,
                touched INTEGER NOT NULL
            )""")

    @contextmanager
    def _connect(self):
        conn=sqlite3.connect(self.path, timeout=5)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def read(self, key: SnapshotKey, *, now: str) -> Snapshot | None:
        if expected_xnys(now) != key.session:
            return None
        with self._connect() as db:
            row = db.execute("SELECT generation,state,revision,prior_revision,receipt_hash,payload FROM completed_v1 WHERE key=?",
                             (key.token,)).fetchone()
        if not row or row[1] != "verified":
            return None
        generation, _, revision, previous, checksum, payload = row
        try:
            if not isinstance(payload, str) or len(payload.encode("utf-8")) > MAX_BODY_BYTES:
                return None
            if hashlib.sha256(payload.encode("utf-8")).hexdigest() != checksum:
                return None
            envelope = json.loads(payload)
            body = envelope["body"]
            if body["key"] != key.identity or envelope["revision"] != revision or _digest(body) != revision:
                return None
            listing=body["listing"]
            if listing_identity(key,listing)!=listing:
                return None
            retrieved = envelope["retrieved_at"]
            if _instant(retrieved) > _instant(now):
                return None
            if not isinstance(body["dates"], list) or not all(isinstance(d,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",d) for d in body["dates"]):
                return None
            if not isinstance(body["rows"], list) or not all(isinstance(r,list) and all(type(v) in (float,int) and math.isfinite(v) for v in r) for r in body["rows"]):
                return None
            frame = pd.DataFrame(body["rows"],index=pd.DatetimeIndex(body["dates"]),columns=body["columns"])
            frame.attrs["adjusted_close_source"]="provider"
            _validate_window(key, frame, retrieved)
            return Snapshot(key,generation,frame,retrieved,revision,previous,listing)
        except (ValueError,TypeError,KeyError,IndexError,OverflowError,ArithmeticError,ImportError):
            return None

    def begin(self, key: SnapshotKey) -> WriteLease:
        generation=uuid4().hex
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT revision,prior_revision FROM completed_v1 WHERE key=?",(key.token,)).fetchone()
            prior=(row[0] or row[1]) if row else None
            touched=db.execute("SELECT COALESCE(MAX(touched),0)+1 FROM completed_v1").fetchone()[0]
            db.execute("""INSERT OR REPLACE INTO completed_v1
                (key,generation,state,prior_revision,touched) VALUES(?,?,'pending',?,?)""",
                (key.token,generation,prior,touched))
            db.execute("DELETE FROM completed_v1 WHERE key IN (SELECT key FROM completed_v1 ORDER BY touched DESC,key LIMIT -1 OFFSET ?)",
                       (self.max_entries,))
        return WriteLease(key,generation)

    def publish(self, lease: WriteLease, frame: pd.DataFrame, *, retrieved_at: str, profile: dict) -> tuple[str, str | None] | None:
        payload, revision, checksum=_encode(lease.key,frame,retrieved_at,profile)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old=db.execute("SELECT prior_revision FROM completed_v1 WHERE key=? AND generation=? AND state='pending'",
                           (lease.key.token,lease.generation)).fetchone()
            if old is None:
                return None
            db.execute("""UPDATE completed_v1 SET state='verified',revision=?,receipt_hash=?,payload=?
                          WHERE key=? AND generation=? AND state='pending'""",
                       (revision,checksum,payload,lease.key.token,lease.generation))
        return revision,old[0]

    def fail(self, lease: WriteLease) -> None:
        with self._connect() as db:
            db.execute("UPDATE completed_v1 SET state='failed',payload=NULL,receipt_hash=NULL WHERE key=? AND generation=? AND state='pending'",
                       (lease.key.token,lease.generation))

    def still_current(self, snapshot: Snapshot) -> bool:
        with self._connect() as db:
            row=db.execute("SELECT state,revision FROM completed_v1 WHERE key=? AND generation=?",
                           (snapshot.key.token,snapshot.generation)).fetchone()
        return row==("verified",snapshot.revision)

    def invalidate(self, snapshot: Snapshot) -> None:
        # Metadata mismatch must not let the same receipt become current later.
        with self._connect() as db:
            db.execute("""UPDATE completed_v1 SET state='failed',prior_revision=revision,
                          revision=NULL,payload=NULL,receipt_hash=NULL
                          WHERE key=? AND generation=? AND state='verified'""",
                       (snapshot.key.token,snapshot.generation))


_quarantine_lock=Lock()
_quarantined_paths=set()


def quarantine_configured_store() -> None:
    # Do not let a failed local-store invalidation be followed by a stale disk
    # read later in this process. Recovery is an explicit operator task.
    path=os.environ.get(ENV_PATH)
    if path:
        with _quarantine_lock:
            _quarantined_paths.add(path)


def configured_store() -> CompletedBarStore | None:
    path=os.environ.get(ENV_PATH)
    if not path:
        return None
    with _quarantine_lock:
        if path in _quarantined_paths:
            return None
    return CompletedBarStore(path)


def cache_enabled() -> bool:
    return bool(os.environ.get(ENV_PATH))


def cache_path_token() -> str:
    """Internal memory-key identity; no paths exposed to source receipts."""
    return hashlib.sha256(os.environ.get(ENV_PATH,"").encode("utf-8")).hexdigest()

