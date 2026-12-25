"""Bounded, opt-in public filing context for optional current business-model research.

No holdings, broker access, write-side storage, or private source payloads.
CompanyFacts is shared with the existing SEC service. BlackRock's custom AUM
metrics need the primary filed HTML; only a validated SEC path is fetched.
"""
from __future__ import annotations

import re

from server.moonlit_sec_service import companyfacts, _get, fetch_sec_bytes
from src.data_provider import normalize_ticker
from src.data_spine import ttl_lru_cache, utc_now
from src.entry_context import current_stock_evidence
from src.business_model import BLK_CIK, GFS_CIK, model_group, latest_primary_filing, business_model_context
from src.gfs_interim import latest_gfs_interim, gfs_exhibit_url
from src.issuer_release import LEN, latest_results_release, release_exhibit_url

@ttl_lru_cache(maxsize=4,ttl_seconds=21600,valid=bool)
def submissions(cik: int)->dict | None:
    if cik not in {BLK_CIK,GFS_CIK,LEN}:
        return None
    return _get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")


@ttl_lru_cache(maxsize=8,ttl_seconds=21600,valid=bool)
def primary_filing_html(url: str)->tuple[bytes,str] | None:
    # URL is derived only from SEC submissions metadata, not arbitrary caller
    # text. Recheck local boundary so this helper cannot become a URL reader.
    if not re.fullmatch(r"https://www\.sec\.gov/Archives/edgar/data/(?:2012383|1709048|920760)/\d{18}/[a-zA-Z0-9][a-zA-Z0-9_.-]*\.html?",url):
        return None
    raw=fetch_sec_bytes(url,accept='text/html',max_bytes=20_000_000,timeout=10)
    return (raw,utc_now()) if raw is not None else None


def business_model_for_snapshot(ticker: str,p: dict)->dict:
    """Fetch only the designated model's filing evidence after core validation.

    Source/date/generation are also rechecked at the enclosing endpoint so a
    session completed during an external read cannot become a stale live result.
    """
    t=normalize_ticker(ticker); spine=p.get("data_spine") or {}; day=spine.get("completed_market_date")
    current=current_stock_evidence(spine,day)
    if t!=p.get("ticker") or not current or p.get("instrument_scope")!="full_equity" or p.get("quote_currency")!="USD":
        return {**business_model_context(p),"status":"unavailable","metrics":[],"coverage":{"available":0,"required":0},"reason":"Current matching security snapshot required."}
    group=model_group(t,p.get("industry"))
    if t not in {"BLK","LEN","LEN-B","GFS"}:
        # New model classifications still describe missing KPIs but never
        # trigger an unvalidated filing extractor merely from an industry label.
        return business_model_context(p)
    # Keep errors independent from all other evidence categories.
    try:facts=companyfacts(t)
    except Exception:facts=None
    filing=None; doc=None; docs=None; release_docs=None; retrieved_at=None; release_retrieved_at=None
    if t=="BLK" and group=="asset_management":
        try:
            filing=latest_primary_filing(submissions(BLK_CIK) or {},cik=BLK_CIK,cutoff=day)
            if filing:
                loaded=primary_filing_html(filing["source"])
                if loaded:doc,retrieved_at=loaded
        except Exception:
            filing=doc=None
    elif t=="GFS":
        try:
            interim=latest_gfs_interim(submissions(GFS_CIK) or {},cutoff=day)
            if interim:
                cover=primary_filing_html(interim["source"])
                if cover:
                    exhibit_url=gfs_exhibit_url(cover[0],interim)
                    exhibit=cover if exhibit_url==interim["source"] else primary_filing_html(exhibit_url) if exhibit_url else None
                    if exhibit:
                        docs={"primary":cover[0],"exhibit":exhibit[0],"filing":interim,"exhibit_url":exhibit_url}
                        retrieved_at={"cover":cover[1],"exhibit":exhibit[1]}
        except Exception:
            docs=None
    if t in {"LEN","LEN-B","BLK"}:
        try:
            cik=BLK_CIK if t=="BLK" else LEN
            release=latest_results_release(submissions(cik) or {},cik=cik,cutoff=day)
            if release:
                cover=primary_filing_html(release["source"])
                if cover:
                    exhibit_url=release_exhibit_url(cover[0],release)
                    exhibit=primary_filing_html(exhibit_url) if exhibit_url else None
                    if exhibit:
                        release_docs={"primary":cover[0],"exhibit":exhibit[0],"filing":release,"exhibit_url":exhibit_url}
                        release_retrieved_at={"cover":cover[1],"exhibit":exhibit[1]}
        except Exception:
            release_docs=None
    result=business_model_context(p,facts,filing=filing,document=doc,interim_documents=docs,release_documents=release_docs)
    if release_docs:result["release_retrieved_at"]=release_retrieved_at
    if filing or docs:
        result["issuer_filing_retrieved_at"]=retrieved_at
    return result
