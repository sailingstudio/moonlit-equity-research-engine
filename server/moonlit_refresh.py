from __future__ import annotations

from src.evidence_store import RETENTION
from src.completed_bar_cache import cache_enabled

import asyncio
from collections import OrderedDict
from threading import RLock
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from server.local_policy import real_security_symbol,research_history_enabled
from server.research_service import research_evidence_row, research_payload, revalidate_market_date
from src.evidence_store import normalize_research_frame, save_research_evidence, load_latest_research_evidence


class SequentialWatchlistResearchRefresher:
    """Refresh Watchlist research quietly, one ticker at a time."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.pending: set[str] = set()
        self.manual_followups: set[str] = set()
        self.jobs: dict[str, dict[str, Any]] = {}
        self.worker: asyncio.Task[Any] | None = None
        self._latest: OrderedDict[str,dict] = OrderedDict()
        self._latest_lock=RLock()

    def latest_evidence(self,tickers:list[str]):
        if research_history_enabled():
            return load_latest_research_evidence(self.base_dir,tickers)
        with self._latest_lock:
            return normalize_research_frame([dict(self._latest[t]) for t in tickers if t in self._latest])

    def record_evidence(self,frame,*,period="5y")->bool:
        if research_history_enabled():
            return save_research_evidence(self.base_dir,frame,period=period,retain_per_identity=RETENTION)
        # Keep only a current-process latest compact record, never history.
        # Watchlist uses the default 5y calculation identity.
        if period!="5y":return False
        changed=False
        with self._latest_lock:
            for row in frame.to_dict("records"):
                t=row["Ticker"];previous=self._latest.get(t)
                if previous:
                    prior_day=str(previous.get("market_as_of")) if isinstance(previous.get("market_as_of"),str) else ""
                    day=str(row.get("market_as_of")) if isinstance(row.get("market_as_of"),str) else ""
                    if day<prior_day or (day==prior_day and (
                        str(row.get("computed_at") or "")<=str(previous.get("computed_at") or "") or
                        (previous.get("analysis_status")=="complete" and row.get("analysis_status")!="complete"))):
                        continue
                self._latest[t]=dict(row);self._latest.move_to_end(t);changed=True
                while len(self._latest)>200:self._latest.popitem(last=False)
        return changed

    async def start(self) -> None:
        if self.worker is None or self.worker.done():
            self.worker = asyncio.create_task(self._work(), name="moonlit-watchlist-research-refresh")

    async def stop(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            try:
                await self.worker
            except asyncio.CancelledError:
                pass
            self.worker = None

    async def enqueue(self, tickers: list[str], *, automatic: bool=False) -> list[str]:
        accepted: list[str] = []
        for raw in tickers:
            ticker = str(raw).strip().upper()
            if not real_security_symbol(ticker):
                continue
            if ticker in self.pending:
                job=self.jobs.get(ticker,{})
                if cache_enabled() and not automatic and job.get("automatic"):
                    if job.get("status")=="queued":
                        job["automatic"]=False
                        accepted.append(ticker)
                    elif ticker not in self.manual_followups:
                        self.manual_followups.add(ticker)
                        accepted.append(ticker)
                continue
            self.pending.add(ticker)
            accepted.append(ticker)
            self.jobs[ticker] = {
                "ticker": ticker,
                "status": "queued",
                "automatic": automatic,
                "stage": "Waiting for provider slot",
                "requested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            await self.queue.put(ticker)
        return accepted

    async def _work(self) -> None:
        while True:
            ticker = await self.queue.get()
            started = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.jobs[ticker] = {
                **self.jobs.get(ticker, {}),
                "ticker": ticker,
                "status": "running",
                "stage": "Requesting fresh target evidence",
                "started_at": started,
            }
            try:
                before = await asyncio.to_thread(self.latest_evidence,[ticker])
                prior_date = None
                if not before.empty:
                    for key in ("completed_market_date","market_as_of"):
                        value=before.iloc[0].get(key)
                        if isinstance(value,str) and len(value)==10:
                            prior_date=value;break
                options={"completed_cache_refresh":False} if cache_enabled() and self.jobs[ticker].get("automatic") else {}
                payload = revalidate_market_date(await asyncio.to_thread(research_payload, ticker, _refresh=True, **options))
                self.jobs[ticker]["stage"] = "Checking evidence"
                compact = await asyncio.to_thread(normalize_research_frame, [research_evidence_row(payload)])
                written = await asyncio.to_thread(
                    self.record_evidence,
                    compact,
                    period="5y",
                )
                spine=payload.get("data_spine") or {}
                observed=spine.get("completed_market_date") or payload.get("as_of")
                # Saved-list evidence is not a research cohort enrollment.
                self.jobs[ticker] = {
                    **self.jobs[ticker],
                    "status": "complete",
                    "stage": ("Saved" if research_history_enabled() else "Updated for this process only") if written else "Prior evidence retained",
                    "persistent_history": research_history_enabled(),
                    "market_as_of": observed,
                    "result": "prior_retained" if not written else "source_behind" if spine.get("market_status")=="behind" else "same_session" if observed==prior_date else "updated",
                    "market_status": spine.get("market_status","unverified"),
                    "retrieved_at": next((r.get("retrieved_at") for r in spine.get("sources",[]) if r.get("name")=="Daily prices"),None),
                    "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
            except Exception as exc:
                self.jobs[ticker] = {
                    **self.jobs.get(ticker, {}),
                    "ticker": ticker,
                    "status": "failed",
                    "stage": "Provider or storage failed",
                    "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "error": "Research refresh failed; prior evidence retained.",
                }
            finally:
                if ticker in self.manual_followups:
                    self.manual_followups.discard(ticker)
                    self.jobs[ticker]={"ticker":ticker,"status":"queued","automatic":False,
                                       "stage":"Waiting for explicit provider refresh",
                                       "requested_at":datetime.now(timezone.utc).isoformat(timespec="seconds")}
                    self.queue.put_nowait(ticker)
                else:
                    self.pending.discard(ticker)
                self.queue.task_done()
                while len(self.jobs)>200:
                    oldest=next((k for k in self.jobs if k not in self.pending),None)
                    if oldest is None:break
                    self.jobs.pop(oldest,None)
                await asyncio.sleep(0.25)

    def status(self) -> dict[str, Any]:
        return {
            "queued_count": self.queue.qsize(),
            "pending": sorted(self.pending),
            "jobs": sorted(self.jobs.values(), key=lambda row: str(row.get("requested_at", "")), reverse=True),
        }
