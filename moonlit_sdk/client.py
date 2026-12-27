"""One read-only endpoint and bundled synthetic demonstrations (stdlib only)."""
from __future__ import annotations
import json
import re
from importlib.resources import files
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler
from .passport import verify_bundle, CONTEXTS, VerificationError

CASES = ('entry', 'downside', 'upside', 'missing', 'showcase')
MAX_BUNDLE_BYTES=16*1024*1024

class _NoRedirect(HTTPRedirectHandler):
    # A caller-selected research server must not redirect the symbol or source
    # generation to another endpoint without the caller's choice.
    def redirect_request(self, *args, **kwargs):
        return None


def read_security(ticker: str, *, base_url: str = 'http://127.0.0.1:8765', context: str = 'entry', detail: str = 'core', generation: str | None = None, timeout: float = 180) -> dict:
    """Read your explicitly selected Moonlit server. No portfolio or trade input."""
    if not isinstance(ticker,str) or not isinstance(base_url,str) or not 1<=timeout<=180:
        raise ValueError('Provide an explicit server URL, ticker and bounded timeout.')
    ticker = ticker.strip().upper()
    base = urlsplit(base_url)
    if not re.fullmatch(r'[A-Z0-9^=.-]{1,20}',ticker) or ticker in ('.','..') or (generation is not None and (not isinstance(generation,str) or not 1<=len(generation)<=80)) or context not in CONTEXTS or detail not in ('core','full'):
        raise ValueError('Provide a ticker, one review context and core/full detail.')
    if base.scheme not in ('http','https') or not base.hostname or base.username or base.password or base.query or base.fragment:
        raise ValueError('Provide an HTTP(S) server URL without embedded credentials or query.')
    if base.scheme=='http' and base.hostname not in ('127.0.0.1','localhost','::1'):
        raise ValueError('Non-loopback server requires HTTPS; local preview is loopback-only.')
    query = {'context': context, 'detail': detail}
    if generation is not None:
        query['generation'] = generation
    url = f'{base_url.rstrip("/")}/api/research/{quote(ticker, safe="")}/timing?{urlencode(query)}'
    with build_opener(ProxyHandler({}),_NoRedirect()).open(url, timeout=timeout) as response:
        raw = response.read(MAX_BUNDLE_BYTES + 1)
    if len(raw) > MAX_BUNDLE_BYTES:
        raise VerificationError('Response exceeds the 16 MiB evidence bound.')
    bundle = json.loads(raw)
    verify_bundle(bundle)
    if bundle['evidence']['ticker'] != ticker or bundle['brief']['context'] != context or bundle['evidence']['detail_requested'] != (detail=='full'):
        raise VerificationError('Server response does not match requested context/ticker/detail.')
    if generation is not None and bundle['evidence']['research_generation'] != generation:
        raise VerificationError('Requested generation does not match.')
    return bundle


def load_demo(case: str = 'entry') -> dict:
    if case not in CASES:
        raise ValueError('Unknown fictional demonstration.')
    bundle = json.loads(files('moonlit_sdk').joinpath('fixtures', case + '.json').read_text(encoding='utf-8'))
    verdict = verify_bundle(bundle)
    if verdict['data_mode'] != 'synthetic_demo':
        raise VerificationError('Demo is not explicitly synthetic.')
    return bundle


def summarize(bundle: dict) -> str:
    verdict = verify_bundle(bundle)
    e, b = bundle['evidence'], bundle['brief']
    market = e.get('market') or {}; c = market.get('current') or {}; lifecycle = c.get('lifecycle') or {}; risk = c.get('risk') or {}
    def pct(x): return f'{x:.1%}' if isinstance(x,(int,float)) and not isinstance(x,bool) else 'Unavailable'
    def pe(x): return f'{x:.1f}×' if isinstance(x,(int,float)) and not isinstance(x,bool) else 'Unavailable'
    fictional = verdict["data_mode"]=="synthetic_demo"
    mode = {'synthetic_demo':'FICTIONAL DEMO · not a traded security', 'live_provider':'Provider snapshot · check completed date', 'offline_replay':'Offline replay · caller-supplied data'}[verdict['data_mode']]
    v = e.get('valuation') or {}; f = e.get('business') or {}; r = e.get('relative') or {}
    recovery_labels = {"outside_pullback":"Outside pullback", "initial_or_mixed":"Initial or mixed",
        "accelerating":"Accelerating decline", "panic":"Deep, rapid decline", "decay":"Selling pressure easing",
        "stable":"Stabilizing", "early_repair":"Early rebound", "confirmed_observation":"Rebound with outperformance versus simulated SPY reference" if fictional else "Rebound with SPY outperformance",
        "extended":"Extended rebound", "retest":"Renewed decline after rebound", "continuing":"Continuing rebound"}
    recovery_state = recovery_labels.get(lifecycle.get("state"), "Unavailable")
    review = {"entry":"Entry review", "downside":"Downside review", "upside":"Upside review"}[b["context"]]
    depth=pct(c.get("depth126"));vol=pct(risk.get("vol63"))
    price_position=f"{depth} below the 126-close peak" if depth!="Unavailable" else "Unavailable (no verified completed price path)"
    grade=risk.get("grade")
    if grade:
        band=f"{grade} (not a loss probability)"
    elif risk.get("grade_reconciliation"):
        band="Unavailable — independent risk-grade calculations did not agree"
    else:
        band="Unavailable (no verified comparable risk band)"
    trailing=pe(v.get("trailing_pe"));forward=pe(v.get("forward_pe"))
    trailing_label="Simulated trailing P/E" if fictional else "Provider trailing P/E"
    forward_label="simulated forward P/E" if fictional else "provider-estimated forward P/E"
    lines = [f'Moonlit Equity Research Engine — {e["ticker"]}', 'Sailing Studio', mode,
      f'{review} | completed {e.get("market_as_of") or "unavailable"} ({e.get("market_status")})',
      f'Price position: {price_position}', f'Price recovery: {recovery_state}',
      f'Historical annualized volatility (63 daily returns): {vol}',
      f'Observed 20-close risk band: {band}',
      f'Valuation: {trailing_label}: {trailing}; {forward_label}: {forward}',
      f'Financial health: {f.get("label") or str(f.get("status","Unavailable")).replace("_"," ").capitalize()} | fiscal period {f.get("period") or "unverified"}'+(f' | {f.get("checks_available")}/{f.get("checks_total")} annual checks' if f.get("checks_available") is not None else ''),
      f'Industry comparison: {r.get("status","unavailable").replace("_"," ").capitalize()}'+(f' ({r["proxy"]}, fictional reference)' if fictional and r.get("proxy") else f' ({r["proxy"]})' if r.get("proxy") else '')]
    if fictional:
        lines.append("All displayed market and P/E inputs are simulated; the SPY reference is simulated, not actual ETF price data.")
    if market.get("reason") and not c:
        lines.append("Market evidence unavailable: "+market["reason"])
    if review_notes := b.get('research_verdict'):
        lines.extend(['', review_notes['headline'], *review_notes['lines']])
    lines.extend(['', 'Evidence observations:'])
    lines.extend(f'- [{x["kind"]}] {x["text"]}' for x in b['observations'])
    risk_audit=e.get('risk_intelligence') or {}
    if risk_audit.get('status')=='historical_context_only':
        lines.extend(['','Historical risk cohort evidence is retained in the complete Evidence Passport; inspect separately, not as a future loss probability. Complex model superiority is not established.'])
    if e.get('detail_requested'):
        m=e.get('business_model') or {}
        lines.extend(['',f'Model-specific business context: {m.get("model_label","Unclassified")} · {m.get("status","unavailable")}'])
        coverage=m.get('coverage') or {}
        if m.get("status")=="not_applicable":lines.append("- Specialized business-model metrics are not applicable; general annual and dated filing observations remain separate.")
        elif coverage.get("required"):lines.append(f'- Exact dated model-specific fields: {coverage.get("available","unavailable")}/{coverage.get("required","unavailable")}; approximations: {coverage.get("diagnostic",0)}.')
        priority={'homebuilding':['home_sales_margin','new_orders_growth','homebuilding_debt_to_capital','release_quarter_eps'], 'asset_management':['aum','net_flows_quarter','organic_base_fee_growth'], 'ifrs_foundry':['annual_statutory_eps','current_quarter_statutory_eps']}
        metrics=[x for x in m.get('metrics',[]) if x.get('status')=='observed']
        order=priority.get(m.get('model'),[])
        metrics=sorted(metrics,key=lambda x:order.index(x.get('id')) if x.get('id') in order else len(order))
        for field in metrics[:4]:
            val=field.get('value');unit=field.get('unit');formatted=pct(val) if unit=='ratio' else f'{val:,.2f} {unit}' if isinstance(val,(float,int)) else 'Unavailable'
            lines.append(f'- {field.get("label")}: {formatted}; period {field.get("period_end")}, filed {field.get("filing_date")}{"; issuer earnings release furnished to the SEC" if field.get("source_kind")=="furnished_earnings_release" else ""}.')
        for field in [x for x in m.get('metrics',[]) if x.get('status')=='diagnostic' and x.get('diagnostic_only')]:
            lines.append(f'- Approximation only: {field.get("label")} ≈ {field.get("value")} {field.get("unit")}; not a reconciled denominator.')
    lines.extend(['', 'Research questions:', *[f'- {q}' for q in b['questions']], '', f'Evidence Passport integrity: {verdict["status"]} (unsigned, not a source signature)', f'Evidence ID: {e["evidence_id"]}', 'Experimental volatility estimate only. No return prediction or trade instruction.' if e.get('forecast_status')=='experimental_volatility_only' else 'Not a forecast or investment decision.'])
    return '\n'.join(lines)
