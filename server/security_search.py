from __future__ import annotations

from typing import Any

import yfinance as yf
from src.yahoo_transport import yahoo_call


US_EXCHANGES = {"ASE", "BTS", "NCM", "NGM", "NMS", "NYQ", "PCX"}
SUPPORTED_QUOTE_TYPES = {"EQUITY", "ETF"}


def search_securities(query: str, limit: int = 6) -> list[dict[str, str]]:
    """Resolve a company name or ticker to a short list of US-listed securities."""
    normalized = " ".join(str(query).strip().split())
    single_symbol=len(normalized)==1 and normalized.isascii() and normalized.isalpha()
    if len(normalized)<2 and not single_symbol:
        return []

    search = yahoo_call(yf.Search,
        normalized,
        max_results=max(limit * 2, 8),
        news_count=0,
        lists_count=0,
        include_cb=False,
        include_nav_links=False,
        include_research=False,
        include_cultural_assets=False,
        enable_fuzzy_query=not single_symbol,
        recommended=0,
        timeout=6,
        raise_errors=True,
    )

    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for quote in search.quotes:
        row = quote if isinstance(quote, dict) else {}
        symbol = str(row.get("symbol") or "").strip().upper()
        exchange = str(row.get("exchange") or "").strip().upper()
        quote_type = str(row.get("quoteType") or row.get("typeDisp") or "").strip().upper()
        if not symbol or symbol in seen or exchange not in US_EXCHANGES or quote_type not in SUPPORTED_QUOTE_TYPES or (single_symbol and symbol!=normalized.upper()):
            continue
        seen.add(symbol)
        results.append(
            {
                "symbol": symbol,
                "name": str(row.get("longname") or row.get("shortname") or symbol).strip(),
                "exchange": exchange,
                "quote_type": quote_type,
            }
        )
        if len(results) >= limit:
            break
    return results
