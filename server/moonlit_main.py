from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from importlib.resources import files
import re
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse,JSONResponse
from pydantic import BaseModel,Field,StrictBool,StrictStr,ConfigDict

from server.moonlit_refresh import SequentialWatchlistResearchRefresher
from server.local_policy import local_request_failure,app_provider_route,real_security_symbol,research_history_enabled,WorkbenchProviderAuthorization,strict_workbench_origin
from moonlit_sdk import load_demo,__version__
from moonlit_sdk.client import CASES
from server.research_evidence_service import timing_payload, GenerationMismatch, EvidenceLimitExceeded
from server.valuation_service import valuation_payload
from server.research_service import intraday_price_payload, research_evidence_row, research_payload, revalidate_market_date
from server.security_search import search_securities
from server.serialization import frame_records
from src.data_provider import add_to_watchlist, load_watchlist, remove_from_watchlist
from src.data_spine import research_progress
from src.market_hours import latest_daily_volume_context
import pandas as pd
from src.evidence_store import load_latest_research_evidence, load_research_evidence_history, normalize_research_frame, save_research_evidence
from src.evidence_store import RETENTION
from src.historical_patterns import local_study, demo_study, STATE_NAMES
from src.strategy_lab import local_experiment, demo_experiment
from src.model_validation import load_validation_report
from src.range_risk import load_model


BASE_DIR = Path(__file__).resolve().parents[1]
WEB_DIST = BASE_DIR / "web" / "dist-moonlit"
watchlist_research_refresher = SequentialWatchlistResearchRefresher(BASE_DIR)
workbench_provider_authorization = WorkbenchProviderAuthorization()


class ProviderAuthorizationInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    acknowledge_provider_rights: StrictBool
    csrf_token: StrictStr = Field(min_length=1,max_length=128)


class WatchlistInput(BaseModel):
    ticker: str = Field(min_length=1,max_length=20)
    name: str = Field(default="",max_length=150)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await watchlist_research_refresher.start()
    yield
    await watchlist_research_refresher.stop()


app = FastAPI(
    title="Moonlit Equity Research Engine API",
    description="An equity research project by Sailing Studio. Local, read-only market and financial evidence; no investment or execution service.",
    version=__version__,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)


@app.middleware("http")
async def local_preview_guard(request: Request,call_next):
    failure=local_request_failure(request)
    if failure is not None:response=failure
    elif app_provider_route(request.url.path,request.method) and workbench_provider_authorization.source()=="none":
        response=JSONResponse({"detail":"Offline Workbench. A local operator must explicitly acknowledge lawful Yahoo Finance access before enabling provider reads."},status_code=403)
    else:response=await call_next(request)
    if request.url.path.startswith("/api/"):response.headers["Cache-Control"]="no-store"
    return response


def _workbench_config(request:Request)->dict[str,Any]:
    source=workbench_provider_authorization.source()
    return {"tracking_native":bool(os.environ.get("MOONLIT_NATIVE_TRACKING_MODEL")),"provider_reads_enabled":source!="none","mode":"local_preview","research_history_enabled":research_history_enabled(),
            "provider_authorization_source":source,
            "provider_authorization_token":workbench_provider_authorization.csrf_token() if strict_workbench_origin(request,required=False) else None}


@app.get("/api/preview/config")
async def preview_config(request:Request) -> dict[str,Any]:
    return _workbench_config(request)


@app.post("/api/preview/provider-authorization")
async def authorize_workbench_provider(payload:ProviderAuthorizationInput,request:Request)->dict[str,Any]:
    """Enable this local Workbench process only; no data request or persistence."""
    if not strict_workbench_origin(request,required=True):
        raise HTTPException(status_code=403,detail="Explicit same-origin Workbench authorization required.")
    if not workbench_provider_authorization.grant(payload.csrf_token,payload.acknowledge_provider_rights):
        raise HTTPException(status_code=403,detail="Authorization not accepted. Reload Workbench configuration and explicitly acknowledge provider rights.")
    return _workbench_config(request)


@app.get("/api/demo/{case}")
async def preview_demo(case: str) -> dict[str,Any]:
    if case not in CASES:raise HTTPException(status_code=404,detail="Unknown fictional demo.")
    return load_demo(case)


@app.get("/api/demo-workbench/showcase")
async def demo_workbench() -> dict[str, Any]:
    """Bundled synthetic inputs only; no provider, cache or watchlist operations."""
    payload = json.loads(files("moonlit_sdk").joinpath("fixtures","showcase_workbench.json").read_text(encoding="utf-8"))
    return {**payload, "bundle": load_demo("showcase")}


@app.get("/api/historical-patterns")
async def historical_patterns(ticker:str,as_of:str, horizon:int=63,
    depth:int=Query(40,ge=10,le=80),state:str="retest",risk:Literal["any","R1","R2","R3","R4"]="R4",
    scope:Literal["all","same_industry","own"]="all",weak_rebound:bool=True,negative_industry:bool=True,
    page:int=Query(0,ge=0,le=10000),fictional:bool=False)->dict[str,Any]:
    """Explicit local research only; never triggers provider requests or accesses account data."""
    from datetime import date
    try:valid_date=date.fromisoformat(as_of).isoformat()==as_of
    except (ValueError,TypeError):valid_date=False
    if not valid_date or horizon not in (21,63,126) or state not in ("any",*list(STATE_NAMES.values())[1:]) or (fictional and ticker!="DEMO-E") or (not fictional and not real_security_symbol(ticker)):
        raise HTTPException(status_code=400,detail="Invalid historical event study parameters.")
    params=dict(ticker=ticker,as_of=as_of,horizon=horizon,depth=depth,state=state,risk=risk,scope=scope,weak_rebound=weak_rebound,negative_industry=negative_industry,page=page)
    if fictional:return await asyncio.to_thread(demo_study,**params)
    return await asyncio.to_thread(local_study,os.getenv("MOONLIT_EVENT_DATASET"),**params)


@app.get("/api/strategy-lab")
async def strategy_lab(ticker:str,as_of:str,horizon:int=63,depth:int=Query(40,ge=10,le=80),state:str="retest",
    risk:Literal["any","R1","R2","R3","R4"]="R4",scope:Literal["all","same_industry","own"]="all",
    weak_rebound:bool=True,negative_industry:bool=True,cost_bps:int=Query(25,ge=0,le=100),page:int=Query(0,ge=0,le=10000),fictional:bool=False)->dict[str,Any]:
    """Independent local matched-event experiments. No provider or execution access."""
    from datetime import date
    try:valid_date=date.fromisoformat(as_of).isoformat()==as_of
    except (ValueError,TypeError):valid_date=False
    if not valid_date or horizon not in (21,63,126) or state not in ("any",*list(STATE_NAMES.values())[1:]) or (fictional and ticker!="DEMO-E") or (not fictional and not real_security_symbol(ticker)):
        raise HTTPException(status_code=400,detail="Invalid entry experiment parameters.")
    params=dict(ticker=ticker,as_of=as_of,horizon=horizon,depth=depth,state=state,risk=risk,scope=scope,weak_rebound=weak_rebound,negative_industry=negative_industry,page=page,cost_bps=cost_bps)
    if fictional:return await asyncio.to_thread(demo_experiment,**params)
    return await asyncio.to_thread(local_experiment,os.getenv("MOONLIT_EVENT_DATASET"),**params)


@app.get("/api/model-validation")
async def model_validation(model_sha256:str,training_end:str,as_of:str)->dict[str,Any]:
    """Read only the operator-configured report bound to the current local model bytes."""
    from datetime import date
    if not re.fullmatch(r"[a-f0-9]{64}",model_sha256):raise HTTPException(status_code=400,detail="Invalid model digest.")
    try:
        if any(date.fromisoformat(x).isoformat()!=x for x in (training_end,as_of)):raise ValueError()
    except (ValueError,TypeError):raise HTTPException(status_code=400,detail="Invalid model dates.")
    def read():
        path=os.getenv("MOONLIT_RISK_MODEL");report=os.getenv("MOONLIT_RISK_VALIDATION")
        if not path or not report:return {"status":"unavailable","reason":"No matching local validation report configured."}
        try:model,digest=load_model(path)
        except (OSError,ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RecursionError):return {"status":"unavailable","reason":"Configured model could not be verified."}
        unavailable = {"status":"unavailable","reason":"Configured model differs from this research generation."}
        if model.get("trained_through") != training_end:
            return unavailable
        result = load_validation_report(report, model_sha256, training_end=training_end, as_of=as_of)
        if result["status"] != "available":
            return result
        if result["version"] == "range-risk-validation-v1":
            return result if digest == model_sha256 else unavailable
        # The requested blend receipt and its exact component must both be installed.
        from src.model_validation import file_sha256
        challenger = Path(os.getenv("MOONLIT_RISK_CHALLENGER") or "")
        try:
            if (result["level_sha256"] != digest or not challenger.is_file()
                    or challenger.stat().st_size > 32768 or file_sha256(challenger) != model_sha256
                    or json.loads(challenger.read_bytes())["level_model_sha256"] != digest):
                return unavailable
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            return unavailable
        return result
    return await asyncio.to_thread(read)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "service": "Moonlit"}  # public liveness only; no watchlist/job details


@app.get("/api/moonlit/search")
async def security_search(q: str = "") -> dict[str, Any]:
    normalized = " ".join(q.strip().split())
    if not normalized or (len(normalized)==1 and not (normalized.isascii() and normalized.isalpha())):
        return {"query": normalized, "results": []}
    if len(normalized) > 80:
        raise HTTPException(status_code=400, detail="Search text is too long.")
    try:
        results = await asyncio.wait_for(asyncio.to_thread(search_securities, normalized), timeout=8)
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Search took too long. Try a ticker.") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Security search is temporarily unavailable. Try a ticker.") from exc
    return {"query": normalized, "results": results}


@app.get("/api/research/{ticker}/progress")
async def research_stage(ticker:str) -> dict[str,Any]:
    if not real_security_symbol(ticker):
        raise HTTPException(status_code=400,detail="Invalid symbol.")
    return research_progress(ticker)


@app.get("/api/research/{ticker}")
async def research(ticker: str, period: str = "5y", refresh: bool = False) -> dict[str, Any]:
    if period not in {"1d","5d","1mo","3mo","6mo","1y","2y","5y","10y","ytd","max"} or not real_security_symbol(ticker):
        raise HTTPException(status_code=400, detail="Invalid symbol or history period.")
    def build_and_store() -> dict[str, Any]:
        payload = revalidate_market_date(research_payload(ticker, period, _refresh=refresh))
        current = research_evidence_row(payload)
        compact = normalize_research_frame([current])
        watchlist_research_refresher.record_evidence(compact,period=period)
        # Only the full server-side comparison consumes the intermediate returns.
        return {k:v for k,v in payload.items() if k != "industry_tracking_basis"}

    last_error: Exception | None = None
    for attempt in range(2):
        try:
            return await asyncio.to_thread(build_and_store)
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                await asyncio.sleep(0.75)
    raise HTTPException(status_code=502, detail="Research data could not be loaded. Try again later.") from last_error


@app.get("/api/research/{ticker}/timing")
async def timing(ticker: str, context: Literal["entry","downside","upside"] = "entry",
                 detail: Literal["core","full"] = "core", generation: str | None = None) -> dict[str,Any]:
    """Security-level evidence; context affects only presentation. No saved user decision."""
    if not real_security_symbol(ticker) or (generation is not None and len(generation)>80):
        raise HTTPException(status_code=400,detail="Invalid symbol or research generation.")
    try:
        return await asyncio.to_thread(timing_payload,ticker,context,detail,generation)
    except GenerationMismatch as exc:
        raise HTTPException(status_code=409,detail=str(exc)) from exc
    except EvidenceLimitExceeded as exc:
        raise HTTPException(status_code=503,detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502,detail="Security timing evidence could not be loaded. No estimate is substituted.") from exc


@app.get("/api/research/{ticker}/valuation")
async def valuation(ticker:str)->dict[str,Any]:
    if not real_security_symbol(ticker):
        raise HTTPException(status_code=400,detail="Invalid symbol.")
    try:
        return await asyncio.to_thread(valuation_payload,ticker)
    except Exception as exc:
        raise HTTPException(status_code=502,detail="Valuation reference temporarily unavailable.") from exc


@app.get("/api/research/{ticker}/history")
async def research_history(ticker: str, limit: int = 30) -> dict[str, Any]:
    enabled=research_history_enabled()
    records=await asyncio.to_thread(load_research_evidence_history, BASE_DIR, ticker, limit=limit) if enabled else []
    return {"ticker": str(ticker).strip().upper(), "records": records,"research_history_enabled":enabled}


@app.get("/api/research/{ticker}/intraday")
async def research_intraday(ticker: str) -> dict[str, Any]:
    if not real_security_symbol(ticker):
        raise HTTPException(status_code=400,detail="Invalid real security symbol.")
    try:
        return await asyncio.wait_for(asyncio.to_thread(intraday_price_payload, ticker), timeout=12)
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Five-minute price trend took too long to load.") from exc


@app.get("/api/watchlist")
async def watchlist() -> dict[str, Any]:
    frame = await asyncio.to_thread(load_watchlist, BASE_DIR)
    tickers = frame["ticker"].astype(str).tolist() if not frame.empty else []
    evidence = await asyncio.to_thread(watchlist_research_refresher.latest_evidence,tickers)
    records = frame_records(evidence)
    for row in records:
        if row.get("completed_market_date") and row.get("exchange_timezone"):
            c=latest_daily_volume_context(pd.DatetimeIndex([row["completed_market_date"]]),exchange_timezone=row["exchange_timezone"])
            expected=c.get("expected_completed_date")
            row["expected_market_date"]=expected
            row["market_data_status"]="unverified" if not expected else "current" if row["completed_market_date"]==expected else "behind" if row["completed_market_date"]<expected else "unverified"
        if row.get("market_data_status")!="current":
            for key in ("research_summary","timing_state","risk_grade","depth126","rsi14","return20","spy_excess20","quadrant"):
                row[key]=None
    return {"items": frame_records(frame), "evidence": records,"research_history_enabled":research_history_enabled()}


@app.post("/api/watchlist")
async def watchlist_add(payload: WatchlistInput) -> dict[str, Any]:
    ticker=payload.ticker.strip().upper()
    if not real_security_symbol(ticker):
        raise HTTPException(status_code=400,detail="Provide a real security symbol.")
    frame = await asyncio.to_thread(add_to_watchlist, BASE_DIR, ticker, payload.name)
    return {"items": frame_records(frame)}


@app.delete("/api/watchlist/{ticker}")
async def watchlist_remove(ticker: str) -> dict[str, Any]:
    frame = await asyncio.to_thread(remove_from_watchlist, BASE_DIR, ticker)
    return {"items": frame_records(frame)}


@app.post("/api/moonlit/watchlist/refresh")
async def moonlit_watchlist_refresh(automatic: bool=False) -> dict[str, Any]:
    if automatic and workbench_provider_authorization.source()=="workbench":
        raise HTTPException(status_code=400,detail="Workbench authorization requires an explicit Watchlist refresh.")
    frame = await asyncio.to_thread(load_watchlist, BASE_DIR)
    tickers = frame["ticker"].astype(str).tolist() if not frame.empty else []
    accepted = await watchlist_research_refresher.enqueue(tickers,automatic=automatic)
    return {"queued": accepted, "status": watchlist_research_refresher.status()}


@app.get("/api/moonlit/watchlist/refresh")
async def moonlit_watchlist_refresh_status() -> dict[str, Any]:
    return watchlist_research_refresher.status()


@app.get("/{path:path}", include_in_schema=False)
async def frontend(path: str, request: Request):
    if path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found")
    # Starlette has already decoded the path. Resolve both normal relative
    # segments and symlinks; never let the SPA file route escape WEB_DIST.
    try:
        root = WEB_DIST.resolve()
        candidate = (root / path).resolve()
        if not candidate.is_relative_to(root):
            raise HTTPException(status_code=404, detail="Asset not found")
        if path and candidate.is_file():
            return FileResponse(candidate)
        index = (root / "index.html").resolve()
        if index.is_relative_to(root) and index.is_file():
            return FileResponse(index)
    except (OSError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=404, detail="Asset not found") from exc
    raise HTTPException(status_code=503, detail="The Moonlit interface is not available.")
