"""Local read-only HTTP adapter; no watchlist, portfolio or history API.

Run explicitly: python -m server.agent_api. Default offline demo/manifest only.
This adapter is not a public multi-tenant HTTP service.
"""
from __future__ import annotations
import asyncio
import os
import re
from typing import Any, Literal
from fastapi import FastAPI,HTTPException,Request
from server.local_policy import local_request_failure,provider_enabled,blocked_provider,real_security_symbol
from server.research_evidence_service import timing_payload,GenerationMismatch,EvidenceLimitExceeded
from moonlit_sdk import load_demo,tool_manifest,__version__
from moonlit_sdk.client import CASES

app=FastAPI(title='Moonlit Equity Research Engine — read-only evidence API',version=__version__,docs_url=None,redoc_url=None,
    description='Moonlit by Sailing Studio. Local single-user market and financial evidence interface. Offline by default. No orders, account information or public hosting permission.')

@app.middleware('http')
async def local_guard(request:Request,call_next):
    failed=local_request_failure(request)
    response=failed if failed is not None else await call_next(request)
    if request.url.path.startswith("/api/"):response.headers["Cache-Control"]="no-store"
    return response

@app.get('/api/health',operation_id='moonlitHealth')
def health():return {'status':'ok','mode':'local_read_only','provider_reads_enabled':provider_enabled()}

@app.get('/api/capabilities',operation_id='moonlitCapabilities')
def capabilities():return tool_manifest(allow_provider_read=provider_enabled(),allow_full_detail=os.environ.get("MOONLIT_ENABLE_FULL_DETAIL")=="1")

@app.get('/api/demo/{case}',operation_id='moonlitDemo')
def demo(case:Literal['entry','downside','upside','missing','showcase']):return load_demo(case)

@app.get('/api/research/{ticker}/timing',operation_id='moonlitReadSecurity',responses={403:{'description':'Provider disabled by operator'},409:{'description':'Research generation mismatch'},502:{'description':'Source unavailable'},503:{'description':'Evidence size bound exceeded'}})
async def timing(ticker: str,context:Literal['entry','downside','upside']='entry',detail:Literal['core','full']='core',generation:str|None=None) -> dict[str,Any]:
    if not provider_enabled():return blocked_provider()
    if detail=="full" and os.environ.get("MOONLIT_ENABLE_FULL_DETAIL")!="1":raise HTTPException(status_code=403,detail="Expanded provider detail requires independent operator opt-in.")
    if not real_security_symbol(ticker) or (generation is not None and not 1<=len(generation)<=80):
        raise HTTPException(status_code=400,detail='Invalid real ticker or generation.')
    try:return await asyncio.to_thread(timing_payload,ticker,context,detail,generation)
    except GenerationMismatch:raise HTTPException(status_code=409,detail='Research generation changed; do not retry automatically.')
    except EvidenceLimitExceeded:raise HTTPException(status_code=503,detail='Evidence size bound exceeded; core is separate.')
    except Exception:raise HTTPException(status_code=502,detail='Source unavailable. No estimate substituted.')

if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8765,access_log=False,proxy_headers=False)
