from __future__ import annotations

import json
import sqlite3
import os
import stat
from contextlib import contextmanager
from threading import RLock
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from src.model_identity import (
    COMPONENT_MANIFEST_HASH,
    CONTROL_VERSION,
    INSTRUMENT_SCOPE_EQUITY,
    INSTRUMENT_SCOPE_UNCLASSIFIED,
    PRICE_BASIS,
    MODEL_VERSION,
    RESEARCH_PERIOD,
)


RETENTION = 30
HEALTH_NUMERIC_COLUMNS = ("financial_health_score","financial_health_coverage","financial_health_lower","financial_health_upper")
MARKET_NUMERIC_COLUMNS = ("depth126","rsi14","return20","spy_excess20")
RESEARCH_COLUMNS = (
    "Ticker","Company","Latest Price","Evidence Date","analysis_status","analysis_error","coverage_scope","computed_at",
    "market_as_of","financial_health_version","financial_health_status","financial_health_period",*HEALTH_NUMERIC_COLUMNS,
    "spine_version","market_data_status","completed_market_date","expected_market_date","exchange_timezone",
    "model_version","control_version","component_manifest_hash","price_basis","instrument_scope",
    "timing_state","risk_grade","quadrant","research_summary",*MARKET_NUMERIC_COLUMNS,
)


def unavailable_research_row(
    ticker: str,
    message: str,
    *,
    error: str | None = None,
    company: str = "Unavailable",
) -> dict[str, Any]:
    row: dict[str, Any] = {column: None for column in RESEARCH_COLUMNS}
    row.update(
        {
            "Ticker": str(ticker).strip().upper(),
            "Company": company,
            "Latest Price": "—",
            "Evidence Date": "—",
            "analysis_status": "unavailable",
            "analysis_error": error,
            "coverage_scope": "unavailable",
            "instrument_scope": INSTRUMENT_SCOPE_UNCLASSIFIED,
            "computed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "model_version": MODEL_VERSION,
            "control_version": CONTROL_VERSION,
            "component_manifest_hash": COMPONENT_MANIFEST_HASH,
            "price_basis": PRICE_BASIS,
        }
    )
    return row


def normalize_research_frame(frame: pd.DataFrame | Iterable[dict[str, Any]]) -> pd.DataFrame:
    normalized = frame.copy() if isinstance(frame, pd.DataFrame) else pd.DataFrame(list(frame))
    if normalized.empty:
        return pd.DataFrame(columns=RESEARCH_COLUMNS)
    normalized = normalized.reindex(columns=RESEARCH_COLUMNS)
    normalized["Ticker"] = normalized["Ticker"].astype("string").str.strip().str.upper()
    for column in MARKET_NUMERIC_COLUMNS + HEALTH_NUMERIC_COLUMNS:
        normalized[column] = pd.to_numeric(normalized[column], errors="coerce")
    normalized["analysis_status"] = normalized["analysis_status"].fillna("unavailable")
    normalized["coverage_scope"] = normalized["coverage_scope"].fillna("unavailable")
    normalized["model_version"] = normalized["model_version"].replace("", pd.NA).fillna("unknown_legacy")
    normalized["control_version"] = normalized["control_version"].replace("", pd.NA).fillna("unknown_legacy")
    normalized["component_manifest_hash"] = normalized["component_manifest_hash"].replace("", pd.NA).fillna("unknown_legacy")
    normalized["price_basis"] = normalized["price_basis"].replace("", pd.NA).fillna("unknown_legacy")
    inferred_scope = normalized["coverage_scope"].where(
        normalized["coverage_scope"].isin((INSTRUMENT_SCOPE_EQUITY, "price_only_etf", "price_only_unclassified")),
        INSTRUMENT_SCOPE_UNCLASSIFIED,
    )
    normalized["instrument_scope"] = normalized["instrument_scope"].fillna(inferred_scope)
    return normalized.drop_duplicates(subset="Ticker", keep="last").reset_index(drop=True)


def private_data_directory(base_dir:Path)->Path:
    directory=base_dir/"data"
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Local state directory must be a real directory.")
    if os.name=="posix":directory.chmod(0o700)
    return directory

def _private_file(path:Path, *,create:bool=False)->None:
    if path.is_symlink():raise ValueError("Local state file must not be a symlink.")
    flags=os.O_RDWR|getattr(os,"O_NOFOLLOW",0)
    if create:flags|=os.O_CREAT
    fd=os.open(path,flags,0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError("Local state must be a regular file.")
        if os.name=="posix":os.fchmod(fd,0o600)
    finally:os.close(fd)


def _database_path(base_dir: Path) -> Path:
    return base_dir / "data" / "moonlit.db"


_SCHEMA_LOCK=RLock()


@contextmanager
def _connect(base_dir: Path):
    database = _database_path(base_dir)
    private_data_directory(base_dir)
    _private_file(database,create=True)
    for suffix in ("-wal","-shm","-journal"):
        sidecar=Path(str(database)+suffix)
        if sidecar.exists() or sidecar.is_symlink():
            try:_private_file(sidecar)
            except FileNotFoundError:pass  # SQLite may have closed a concurrent sidecar
    connection = sqlite3.connect(database, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout=5000")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _ensure_column(connection: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {str(row[1]) for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def ensure_evidence_store(base_dir: Path) -> None:
    # WAL mode is changed only during serialized schema initialization. Doing
    # it on every new connection can race the first concurrent writers.
    with _SCHEMA_LOCK, _connect(base_dir) as connection:
        if str(connection.execute("PRAGMA journal_mode").fetchone()[0]).lower()!="wal":
            connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS research_evidence_snapshots (
                id INTEGER PRIMARY KEY,
                ticker TEXT NOT NULL,
                computed_at TEXT NOT NULL,
                market_as_of TEXT,
                period TEXT NOT NULL,
                analysis_status TEXT NOT NULL,
                model_version TEXT,
                control_version TEXT,
                component_manifest_hash TEXT,
                price_basis TEXT,
                instrument_scope TEXT,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(ticker, computed_at, period)
            )
            """
        )
        _ensure_column(connection, "research_evidence_snapshots", "control_version", "TEXT")
        _ensure_column(connection, "research_evidence_snapshots", "component_manifest_hash", "TEXT")
        _ensure_column(connection, "research_evidence_snapshots", "price_basis", "TEXT")
        _ensure_column(connection, "research_evidence_snapshots", "instrument_scope", "TEXT")
        _ensure_column(connection, "research_evidence_snapshots", "market_as_of", "TEXT")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_research_evidence_ticker_time ON research_evidence_snapshots(ticker, computed_at DESC)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_research_evidence_identity "
            "ON research_evidence_snapshots(model_version, control_version, component_manifest_hash, period, price_basis, ticker, computed_at DESC)"
        )


def save_research_evidence(
    base_dir: Path,
    frame: pd.DataFrame,
    *,
    period: str = RESEARCH_PERIOD,
    retain_per_identity: int = 1,
) -> bool:
    normalized = normalize_research_frame(frame)
    if normalized.empty:
        return False
    ensure_evidence_store(base_dir)
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    updated = False
    with _connect(base_dir) as connection:
        connection.execute("BEGIN IMMEDIATE")
        for record in normalized.to_dict(orient="records"):
            cleaned = {
                key: (None if pd.isna(value) else value)
                for key, value in record.items()
            }
            computed_at = str(cleaned.get("computed_at") or created_at)
            market_as_of = str(cleaned.get("market_as_of") or "").strip() or computed_at[:10]
            identity = (
                cleaned["Ticker"],
                str(period),
                cleaned.get("model_version") or MODEL_VERSION,
                cleaned.get("control_version") or CONTROL_VERSION,
                cleaned.get("component_manifest_hash") or COMPONENT_MANIFEST_HASH,
                cleaned.get("price_basis") or PRICE_BASIS,
            )
            # Evidence History is a market-day audit trail, not a log of every
            # page view. Replace any existing snapshot for this market date,
            # including legacy rows written before market_as_of had a column.
            existing = connection.execute(
                """
                SELECT id, market_as_of, payload_json, computed_at, analysis_status
                FROM research_evidence_snapshots
                WHERE ticker = ?
                  AND period = ?
                  AND model_version = ?
                  AND control_version = ?
                  AND component_manifest_hash = ?
                  AND price_basis = ?
                """,
                identity,
            ).fetchall()
            duplicate_ids: list[int] = []
            preserve = False
            for snapshot in existing:
                snapshot_day = str(snapshot["market_as_of"] or "").strip()
                if not snapshot_day:
                    try:
                        prior_payload = json.loads(str(snapshot["payload_json"]))
                    except (TypeError, ValueError, json.JSONDecodeError):
                        prior_payload = {}
                    snapshot_day = str(prior_payload.get("market_as_of") or prior_payload.get("computed_at") or "")[:10]
                if snapshot_day > market_as_of:
                    preserve = True  # provider regressed; preserve newer observation
                if snapshot_day == market_as_of:
                    if str(snapshot["computed_at"]) >= computed_at or (snapshot["analysis_status"]=="complete" and cleaned.get("analysis_status")!="complete"):
                        preserve = True
                    duplicate_ids.append(int(snapshot["id"]))
            if preserve:
                continue
            updated = True
            if duplicate_ids:
                placeholders = ",".join("?" for _ in duplicate_ids)
                connection.execute(
                    f"DELETE FROM research_evidence_snapshots WHERE id IN ({placeholders})",
                    duplicate_ids,
                )
            connection.execute(
                """
                INSERT OR REPLACE INTO research_evidence_snapshots (
                    ticker, computed_at, market_as_of, period, analysis_status,
                    model_version, control_version, component_manifest_hash,
                    price_basis, instrument_scope, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cleaned["Ticker"],
                    computed_at,
                    market_as_of,
                    period,
                        str(cleaned.get("analysis_status") or "unavailable"),
                    cleaned.get("model_version") or MODEL_VERSION,
                    cleaned.get("control_version") or CONTROL_VERSION,
                    cleaned.get("component_manifest_hash") or COMPONENT_MANIFEST_HASH,
                    cleaned.get("price_basis") or PRICE_BASIS,
                    cleaned.get("instrument_scope") or INSTRUMENT_SCOPE_UNCLASSIFIED,
                    json.dumps(cleaned, ensure_ascii=False, default=str),
                    created_at,
                ),
            )
            # Retention is caller-controlled. Watchlist views read only the latest
            # compact row, while Moonlit Evidence History can retain a small audit
            # trail for the same model/config identity.
            if retain_per_identity > 0:
                connection.execute(
                    """
                    DELETE FROM research_evidence_snapshots
                    WHERE id IN (
                        SELECT id
                        FROM research_evidence_snapshots
                        WHERE ticker = ?
                          AND period = ?
                                  AND model_version = ?
                          AND control_version = ?
                          AND component_manifest_hash = ?
                          AND price_basis = ?
                        ORDER BY computed_at DESC, id DESC
                        LIMIT -1 OFFSET ?
                    )
                    """,
                    (
                        cleaned["Ticker"],
                        str(period),
                                cleaned.get("model_version") or MODEL_VERSION,
                        cleaned.get("control_version") or CONTROL_VERSION,
                        cleaned.get("component_manifest_hash") or COMPONENT_MANIFEST_HASH,
                        cleaned.get("price_basis") or PRICE_BASIS,
                        int(retain_per_identity),
                    ),
                )

    return updated


def load_latest_research_evidence(
    base_dir: Path,
    tickers: Iterable[str] | None = None,
    *,
    period: str = RESEARCH_PERIOD,
    model_version: str = MODEL_VERSION,
    control_version: str = CONTROL_VERSION,
    component_manifest_hash: str = COMPONENT_MANIFEST_HASH,
    price_basis: str = PRICE_BASIS,
) -> pd.DataFrame:
    ensure_evidence_store(base_dir)
    requested = [str(ticker).strip().upper() for ticker in (tickers or []) if str(ticker).strip()]
    conditions = [
        "period = ?",
        "model_version = ?",
        "control_version = ?",
        "component_manifest_hash = ?",
        "price_basis = ?",
    ]
    params: list[Any] = [
        str(period),
        str(model_version),
        str(control_version),
        str(component_manifest_hash),
        str(price_basis),
    ]
    if tickers is not None and not requested:
        return pd.DataFrame(columns=RESEARCH_COLUMNS)
    if requested:
        placeholders = ",".join("?" for _ in requested)
        conditions.append(f"ticker IN ({placeholders})")
        params.extend(requested)
    query = f"""
        SELECT ticker, payload_json
        FROM research_evidence_snapshots
        WHERE {' AND '.join(conditions)}
        ORDER BY ticker, computed_at DESC
    """
    with _connect(base_dir) as connection:
        rows = connection.execute(query, params).fetchall()
    payloads: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        ticker = str(row["ticker"])
        if ticker in seen:
            continue
        try:
            payloads.append(json.loads(str(row["payload_json"])))
            seen.add(ticker)
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return normalize_research_frame(payloads)


def load_research_evidence_history(
    base_dir: Path,
    ticker: str,
    *,
    limit: int = 30,
    period: str = RESEARCH_PERIOD,
    model_version: str = MODEL_VERSION,
    control_version: str = CONTROL_VERSION,
    component_manifest_hash: str = COMPONENT_MANIFEST_HASH,
    price_basis: str = PRICE_BASIS,
) -> list[dict[str, Any]]:
    """Return a newest-first compact audit trail for one model identity."""
    ensure_evidence_store(base_dir)
    symbol = str(ticker).strip().upper()
    if not symbol:
        return []
    bounded_limit = max(1, min(int(limit), 100))
    with _connect(base_dir) as connection:
        rows = connection.execute(
            """
            SELECT market_as_of, payload_json
            FROM research_evidence_snapshots
            WHERE ticker = ?
              AND period = ?
              AND model_version = ?
              AND control_version = ?
              AND component_manifest_hash = ?
              AND price_basis = ?
            ORDER BY computed_at DESC, id DESC
            LIMIT ?
            """,
            (
                symbol,
                str(period),
                str(model_version),
                str(control_version),
                str(component_manifest_hash),
                str(price_basis),
                min(max(bounded_limit * 8, bounded_limit), 800),
            ),
        ).fetchall()
    history: list[dict[str, Any]] = []
    seen_market_days: set[str] = set()
    for row in rows:
        try:
            payload = json.loads(str(row["payload_json"]))
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict):
            market_day = str(row["market_as_of"] or payload.get("market_as_of") or payload.get("computed_at") or "")[:10]
            if market_day and market_day in seen_market_days:
                continue
            if market_day:
                seen_market_days.add(market_day)
            normalized = normalize_research_frame([payload])
            if not normalized.empty:
                payload = {
                    key: (None if pd.isna(value) else value)
                    for key, value in normalized.iloc[0].to_dict().items()
                }
            history.append(payload)
            if len(history) >= bounded_limit:
                break
    return history


def stale_research_evidence_tickers(
    base_dir: Path,
    tickers: Iterable[str],
    *,
    now: datetime | None = None,
    max_age: timedelta = timedelta(hours=24),
) -> list[str]:
    """Return research symbols due for a sequential Moonlit refresh."""
    normalized = list(
        dict.fromkeys(
            str(ticker).strip().upper()
            for ticker in tickers
            if str(ticker).strip()
        )
    )
    if not normalized:
        return []
    latest = load_latest_research_evidence(base_dir, normalized)
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    else:
        current = current.astimezone(timezone.utc)
    indexed = latest.set_index("Ticker", drop=False) if not latest.empty else pd.DataFrame()
    pending: list[str] = []
    for ticker in normalized:
        if indexed.empty or ticker not in indexed.index:
            pending.append(ticker)
            continue
        row = indexed.loc[ticker]
        if isinstance(row, pd.DataFrame):
            row = row.iloc[-1]
        computed = pd.to_datetime(row.get("computed_at"), errors="coerce", utc=True)
        if pd.isna(computed) or current - computed.to_pydatetime() > max_age:
            pending.append(ticker)
    return pending


