"""Optional public SEC Company Facts; no account tokens or private data."""
from __future__ import annotations
import os,json,time,re
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from threading import Lock
from urllib.request import Request, HTTPRedirectHandler, build_opener, ProxyHandler
from urllib.error import HTTPError
from server.research_service import ttl_lru_cache
from src.data_spine import utc_now

_gate=Lock();_last=0.0;_blocked_until=0.0

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None


def _sec_eligible(url:str,accept:str)->bool:
    if accept=='application/json':
        return url=='https://www.sec.gov/files/company_tickers.json' or bool(re.fullmatch(r'https://data\.sec\.gov/(?:api/xbrl/companyfacts|submissions)/CIK\d{10}\.json',url))
    return accept=='text/html' and bool(re.fullmatch(r'https://www\.sec\.gov/Archives/edgar/data/(?:2012383|1709048|920760)/\d{18}/[a-zA-Z0-9][a-zA-Z0-9_.-]*\.html?',url))


def _retry_seconds(value:str|None)->float:
    try:
        if value is not None and value.isdigit():return max(60,float(value))
        if value:return max(60,(parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds())
    except (ValueError,TypeError,OverflowError):pass
    return 300.


def fetch_sec_bytes(url:str,*,accept:str,max_bytes:int,timeout:int)->bytes|None:
    """One shared, identified, process-local SEC reader for JSON and HTML.

    No retry, redirect or background collection. A throttle or block opens a
    common cooldown. Operator contact must be configured; it is never returned
    in evidence. Other processes still share the operator's SEC limits.
    """
    global _last,_blocked_until
    ua=os.getenv('MOONLIT_SEC_USER_AGENT','').strip()
    if not ua or not re.search(r'[^\s@]+@[^\s@]+\.[^\s@]+',ua) or '\n' in ua or '\r' in ua or len(ua)>250 or not _sec_eligible(url,accept):return None
    if not 1<=max_bytes<=25_000_000 or not 1<=timeout<=15:return None
    with _gate:
        if time.monotonic()<_blocked_until:return None
        time.sleep(max(0,.30-(time.monotonic()-_last)))
        _last=time.monotonic()
        try:
            with build_opener(ProxyHandler({}),_NoRedirect()).open(Request(url,headers={'User-Agent':ua,'Accept':accept}),timeout=timeout) as r:
                if r.status!=200 or r.geturl()!=url:return None
                raw=r.read(max_bytes+1)
                return raw if len(raw)<=max_bytes else None
        except HTTPError as exc:
            if exc.code in (403,429,503):_blocked_until=time.monotonic()+_retry_seconds(exc.headers.get('Retry-After') if exc.headers else None)
            return None
        except Exception:return None


def _get(url:str)->dict|None:
    raw=fetch_sec_bytes(url,accept='application/json',max_bytes=25_000_000,timeout=8)
    if raw is None:return None
    try:
        data=json.loads(raw);return data if isinstance(data,dict) else None
    except (ValueError,TypeError):return None

@ttl_lru_cache(maxsize=1,ttl_seconds=86400,valid=bool)
def ticker_mapping()->dict:
    d=_get("https://www.sec.gov/files/company_tickers.json") or {}
    out={}
    for x in d.values():
        if not isinstance(x,dict):continue
        try:
            t=str(x["ticker"]).upper();c=int(x["cik_str"])
            if t in out and out[t]!=c:out[t]=None
            elif t not in out:out[t]=c
        except (ValueError,KeyError,TypeError):continue
    return out

@ttl_lru_cache(maxsize=24,ttl_seconds=21600,valid=bool)
def companyfacts(ticker:str)->dict|None:
    cik=ticker_mapping().get(ticker.upper())
    if not isinstance(cik,int):return None
    d=_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
    if not d:return None
    try:return {**d,"_moonlit_retrieved_at":utc_now()} if int(d["cik"])==cik else None
    except (KeyError,ValueError,TypeError):return None

