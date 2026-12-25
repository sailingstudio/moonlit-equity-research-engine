"""Read-only market and financial evidence endpoint; not a position service.

Core evidence uses the same validated market and annual financial snapshot as the research response.
Optional independent context uses that exact source generation and is allowed
to fail separately. No account/position, watchlist access or write operations.
"""
from concurrent.futures import ThreadPoolExecutor
import json
from typing import Any
from server.research_service import research_payload, revalidate_market_date
from server.relative_service import relative_for_snapshot
from server.valuation_service import valuation_for_snapshot
from server.moonlit_sec_service import companyfacts
from server.serialization import json_value
from server.evidence_passport import attach_passport
from server.business_model_service import business_model_for_snapshot
from src.research_evidence import build_evidence,brief,CONTEXTS
from src.filed_quarterly import filed_period
from src.evidence_registry import registry
from src.data_provider import normalize_ticker
from src.data_spine import utc_now
from src.entry_context import current_stock_evidence

class GenerationMismatch(ValueError): pass
class EvidenceLimitExceeded(ValueError): pass
MAX_BUNDLE_BYTES=2*1024*1024

def _filed(p):
    spine=p.get("data_spine") or {};day=spine.get("completed_market_date")
    h=p.get("financial_health") or {};scope=h.get("scope");currency=h.get("financial_currency")
    identity={"ticker":p.get("ticker"),"research_generation":p.get("fetched_at"),"as_of":day}
    if not current_stock_evidence(spine,day):
        return {"status":"unavailable","reason":"Current completed date is unverified; no point-in-time filing bridge.",**identity}
    if scope!="operating_company" or currency!="USD":
        return {**filed_period(None,currency=currency,scope=scope,cutoff=day),**identity}
    facts=companyfacts(p["ticker"])
    a=filed_period(facts,currency=currency,scope=scope,cutoff=day)
    if facts and isinstance(facts.get("cik"),int):a["source"]="https://data.sec.gov/api/xbrl/companyfacts/CIK"+str(facts["cik"]).zfill(10)+".json"
    a["retrieved_at"]=facts.get("_moonlit_retrieved_at") if facts else None
    return {**a,**identity}

def timing_payload(ticker:str,context:str="entry",detail:str="core",generation:str|None=None)->dict[str,Any]:
    t=normalize_ticker(ticker)
    p=revalidate_market_date(research_payload(t))
    if generation is not None and generation!=p.get("fetched_at"):
        raise GenerationMismatch("Research generation changed. Refresh the security research response.")
    full=detail=="full"
    m=v=f=b=None
    # Optional reads are in separate outer workers, not the bounded source
    # pool; nested provider tasks never wait while owning a source-pool slot.
    if full:
        with ThreadPoolExecutor(max_workers=4,thread_name_prefix="research-detail") as ex:
            tasks=[ex.submit(relative_for_snapshot,t,p),ex.submit(valuation_for_snapshot,t,p),ex.submit(_filed,p),ex.submit(business_model_for_snapshot,t,p)]
            results=[]
            for task in tasks:
                try:results.append(task.result())
                except Exception:results.append(None)
            m,v,f,b=results
        # A session can complete while references are fetched. Recheck before
        # joining optional observations. Do not present previous session as today.
        p=revalidate_market_date(p)
        s=p.get("data_spine") or {}
        if not current_stock_evidence(s,s.get("completed_market_date")):
            m=v=b=None;f={"status":"unavailable","reason":"Market freshness changed while optional evidence was loading."}
    # Normalize Python tuples/NumPy scalars exactly as the eventual HTTP JSON
    # representation before checking portable receipts (tuple -> JSON array).
    evidence=json_value(build_evidence(p,relative=m,valuation=v,filed=f,business_model=b,detail_requested=full))
    core = json_value(build_evidence(p)) if full else evidence
    briefs = {k: brief(evidence,k) for k in CONTEXTS}
    factors = registry()
    passport = attach_passport(evidence,core,briefs,factors)
    result=json_value({"evidence":evidence,"brief":briefs[context],"briefs":briefs,"factor_registry":factors,"passport":passport})
    if len(json.dumps(result,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode())>MAX_BUNDLE_BYTES:
        raise EvidenceLimitExceeded("Evidence response exceeds the safety bound; request core detail separately.")
    return result
