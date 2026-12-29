"""Narrow exact numeric assertion audit against an existing Moonlit passport.

This stdlib-only adapter compares *recorded values*, never a price prediction,
subjective claim, financial recommendation, or independent source signature.
No network calls, portfolio input, or inference from absent values.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import re
from typing import Mapping, Any

from .passport import verify_bundle, VerificationError, canonical, sha256

VERSION = 'moonlit-numeric-claim-v1'
EVIDENCE_VERSION = 'second-gate-evidence-v2'
PRIOR_EVIDENCE_VERSION = 'second-gate-evidence-v3'
LIVE_EVIDENCE_VERSION = 'second-gate-evidence-v4'
LEGACY_REGISTRY_VERSION = 'second-gate-factor-registry-v1'
REGISTRY_VERSION = 'second-gate-factor-registry-v2'
EVIDENCE_REGISTRY_VERSIONS={EVIDENCE_VERSION:LEGACY_REGISTRY_VERSION,PRIOR_EVIDENCE_VERSION:LEGACY_REGISTRY_VERSION,LIVE_EVIDENCE_VERSION:REGISTRY_VERSION}
MARKET_VERSION = 'second-gate-market-v1'
LIVE_MARKET_VERSION = 'second-gate-market-v2-completed-prefix'
RISK_VERSION = 'second-gate-observed-risk-v1'
LIVE_RISK_VERSION = 'second-gate-observed-risk-v2-inclusive-boundary'
MARKET_RISK_VERSIONS={MARKET_VERSION:RISK_VERSION,LIVE_MARKET_VERSION:LIVE_RISK_VERSION}
EVIDENCE_MARKET_VERSIONS={EVIDENCE_VERSION:MARKET_VERSION,PRIOR_EVIDENCE_VERSION:LIVE_MARKET_VERSION,LIVE_EVIDENCE_VERSION:LIVE_MARKET_VERSION}
LEGACY_GRADE_BASIS='20 completed closes / 19 returns; max drawdown band and annualized downside RMS band.'
LIVE_GRADE_BASIS='20 completed closes / 19 returns; max drawdown band and annualized downside RMS band; v2 inclusive numerical boundary tolerance 1e-12. Frozen v1 references require identical v1 grade assignment.'
MARKET_BASIS = 'provider-adjusted completed closes on XNYS; native OHLCV for liquidity'
OPERATORS = ('ge','gt','le','lt','eq','ne')
CLAIM_KEYS = {'ticker','as_of','metric_id','operator','threshold','unit','basis'}
TOKENS = re.compile(r'[a-z0-9._-]{1,80}')
SYMBOL = re.compile(r'[A-Z0-9^=.-]{1,20}')
DECIMAL = re.compile(r'-?(0|[1-9][0-9]*)(\.[0-9]+)?')

class ClaimError(ValueError):
    """Malformed assertion, not an investment conclusion."""

@dataclass(frozen=True)
class Claim:
    ticker: str
    as_of: str
    metric_id: str
    operator: str
    threshold: str
    unit: str
    basis: str
    reference: str | None = None

    def __post_init__(self):
        if not isinstance(self.ticker, str) or not SYMBOL.fullmatch(self.ticker) or self.ticker in ('.','..'):
            raise ClaimError('Ticker must be an uppercase symbol (1–20 characters).')
        if _iso(self.as_of) is None:
            raise ClaimError('as_of must be an exact YYYY-MM-DD completed-session request.')
        if not all(isinstance(s,str) and TOKENS.fullmatch(s) for s in (self.metric_id,self.operator,self.unit,self.basis)):
            raise ClaimError('Provide bounded metric, operator, unit and basis tokens, not prose.')
        if not isinstance(self.threshold,str) or len(self.threshold)>64 or not DECIMAL.fullmatch(self.threshold):
            raise ClaimError('threshold must be a plain finite decimal string, without percent sign or exponent.')
        if self.reference is not None and (not isinstance(self.reference,str) or not SYMBOL.fullmatch(self.reference) or self.reference in ('.','..')):
            raise ClaimError('reference must be an explicit uppercase reference identifier.')

    @classmethod
    def from_mapping(cls, value: Mapping) -> Claim:
        if not isinstance(value, Mapping) or not CLAIM_KEYS <= set(value) or not set(value)<=CLAIM_KEYS|{'reference'}:
            raise ClaimError('Assertion requires exactly ticker, as_of, metric_id, operator, threshold, unit, basis and optional reference.')
        return cls(**dict(value))

@dataclass(frozen=True)
class _Spec:
    unit: str
    basis: str
    description: str
    path: tuple[str,...]
    lane: str = 'market'
    reference: str | None = None  # 'named_proxy' requires dynamic receipt match
    domain: str = 'any_finite'

# Contract IDs intentionally match measured output keys, but unit tokens are
# normalized explicitly, e.g. percentage-point difference vs fraction.
_SPECS={
    'depth126': _Spec('fraction','adj_close_peak126','1 − last adjusted close / maximum of last 126 completed closes.',('market','current','depth126'),domain='zero_to_one'),
    'return5': _Spec('fraction','adj_close_return5','Simple adjusted-close return over five completed-session intervals.',('market','current','return5'),domain='return'),
    'return20': _Spec('fraction','adj_close_return20closes','Simple adjusted-close return from first to last of 20 completed closes (19 intervals).',('market','current','return20'),domain='return'),
    'spy_excess20': _Spec('fraction_difference','adj_close_excess20closes','Stock simple return minus same 20-close SPY return; not a residual, beta control or alpha.',('market','current','spy_excess20'),reference='SPY'),
    'industry_excess20': _Spec('fraction_difference','adj_close_excess20closes','Stock simple return minus same 20-close named industry-proxy return; the proxy must be declared and matched.',('relative','market','industry_excess20'),lane='industry',reference='named_proxy'),
    'rsi14': _Spec('points','wilder_rsi14','Seeded Wilder RSI14 on the bounded verified adjusted-close history (0–100 points).',('market','current','rsi14'),domain='rsi'),
    **{f'vol{k}':_Spec('annualized_fraction',f'simple_return_sd_ann252_{k}',f'Annualized sample standard deviation of {k} trailing simple close-return intervals (sqrt(252)).',('market','current','risk',f'vol{k}'),lane='risk',domain='nonnegative') for k in (20,63,126)},
    'beta126': _Spec('ratio','beta126_spy_simple_return','Sample covariance of 126 matched stock and SPY simple-return intervals / SPY sample variance.',('market','current','risk','beta126'),lane='risk',reference='SPY'),
    'downside20': _Spec('annualized_fraction','downside_rms_ann252_20closes','Annualized RMS of negative part of 19 simple returns from 20 completed closes (sqrt(252)).',('market','current','risk','downside20'),lane='risk',domain='nonnegative'),
    'drawdown20': _Spec('fraction','peak_to_trough20closes','Positive worst peak-to-subsequent-trough drawdown within 20 completed closes; not loss from entry.',('market','current','risk','drawdown20'),lane='risk',domain='zero_to_one'),
    'trailing_pe': _Spec('multiple','provider_trailing_pe_same_quote','Validated provider trailing per-listing-share P/E for matched completed quote; earnings basis and independent ADR conversion not verified.',('valuation','trailing_pe'),lane='valuation',domain='positive'),
    'forward_pe': _Spec('multiple','provider_forward_pe_same_quote','Validated provider forward per-listing-share P/E for matched completed quote; consensus basis/period not independently verified. Not a forecast by Moonlit.',('valuation','forward_pe'),lane='valuation',domain='positive'),
}


def metric_specs() -> dict:
    """Versioned exact assertion vocabulary, suitable for another AI or CLI."""
    return {'version':VERSION,'operators':list(OPERATORS),'threshold':'Plain decimal string; e.g. 0.20 for 20%, or 0.05 for a five-percentage-point return difference. Stored decimal token compared exactly; no rounding/tolerance.',
        'metrics':[{'metric_id':name,'unit':s.unit,'basis':s.basis,'description':s.description,
                    'reference':s.reference,'detail_required':'full' if s.lane=='industry' else 'core_or_full'} for name,s in sorted(_SPECS.items())]}


def _iso(value: Any) -> date|None:
    if not isinstance(value,str):return None
    try:
        d=date.fromisoformat(value)
        return d if d.isoformat()==value else None
    except ValueError:return None


def _instant(value: Any) -> datetime|None:
    if not isinstance(value,str) or len(value)>80:return None
    try:
        d=datetime.fromisoformat(value.replace('Z','+00:00'))
        return d.astimezone(timezone.utc) if d.tzinfo is not None else None
    except (ValueError,TypeError,OverflowError):return None


def _m(value: Any) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def _decimal(value: Any) -> Decimal|None:
    # Canonical receipt was parsed with parse_float/parse_int=Decimal. Strict
    # type test refuses JSON strings, booleans and non-finite numeric tokens.
    return value if isinstance(value,Decimal) and value.is_finite() else None


def _path(obj: Mapping, path: tuple[str,...]) -> Any:
    value=obj
    for k in path:
        if not isinstance(value,Mapping):return None
        value=value.get(k)
    return value


def _domain(x: Decimal, name: str) -> bool:
    if name=='zero_to_one':return Decimal(0)<=x<Decimal(1)
    if name=='return':return x>Decimal(-1)
    if name=='rsi':return Decimal(0)<=x<=Decimal(100)
    if name=='nonnegative':return x>=0
    if name=='positive':return x>0
    return True


# The original immutable teaching records declared a single aggregate
# synthetic receipt. Preserve their existing claim-card reconstruction only
# for exactly these verified evidence IDs. It is not a general receipt alias.
_LEGACY_SYNTHETIC_IDS=frozenset({
    # Same aggregate teaching receipts, extended with matched paths in 5.5.
    '781033e399a9f4115874b6f8fc95f3ea43732b45df0dca815f702e7c05e683eb',
    '56a62c748aadf264295ef31465af9cda8390a57f381db7590bc4a0d2c008134b',
    'f16050cc0fda8719389f7c08591fea0a7af78b7dcecf510ff1ce7f5ad6c60ef1',
    '0068b4c6cfdc31f959e96d5d71fbbf7ace84d9782f34864c1fb43aeab9e1839e',
    '18e4d3ced70b8b675dda97832ab0781bb5b0967b8061acb19e76f27ada423eb8',
    '4666db496ae607a68059849263a2baaa3d4c7b8cd8261010adac7214577a6b16',

    '54084e98657df789da2e4848612b7b5ded1060353e543f259dbb1171dfea2dca',
    'a1eaf4a545d61b63a3eded10e36083723417284a90e97ce66c870543e18ed3d5',
    '1ec410e80e4a478be588d05717b07c7f83a9266309762a21f0c0c627feca0059',
    'e2a0b1ae8ba639d9b1fb469de17a03f5c9804b02fedeacb7c437e718e25dc833',
    '2be9eb6b60cefc04780b8d4eb9f06e08fe43283f7fd87bbc314c6801f34d6f1c',
    'b27a84d72e268ee830cc4eaa8892c5cfb4f967814a4b9f4cea08ab625fafc617',
    '2980452c513f985221d2d484a7f351d06027e7625ae2c31ea5d9625faf4005c0',
})
# The original complete 0.4.3 showcase did not satisfy the claim-source
# contract. Keep its previously issued unknown cards reconstructable. New
# role-specific sources deliberately produce a different evidence ID.
_PRE_ROLE_SHOWCASE_ID='9942529767cb1e282c61ba4941f670941c93cde8a97bc593ba6f7e61542e87d9'
_SYNTHETIC_PROVIDERS={'Synthetic showcase generator','synthetic demo generator'}
_SYNTHETIC_ROLES={
    'Daily prices':('Fictional daily bars','Generated USD native and adjusted closes'),
    'SPY reference':('Fictional SPY reference','Generated SPY-equivalent adjusted closes'),
    'Company profile':('Fictional company profile','Generated same-date per-share profile inputs'),
    'Named industry reference':('Fictional industry reference','Generated DEMO-IND adjusted closes'),
}

def _source_receipt(e: Mapping, name: str, day: date, *, mode: str, evidence_id: str,
                    check_basis: str|None=None, exact_observation: bool=False, profile: bool=False, min_count: int|None=None) -> dict|None:
    records=e.get('source_receipts')
    if not isinstance(records,list):return None
    matches=[]
    for i,r in enumerate(records):
        if not isinstance(r,Mapping):continue
        legacy=(mode=='synthetic_demo' and evidence_id in _LEGACY_SYNTHETIC_IDS and
                r.get('name')=='Fictional bars' and r.get('status')=='synthetic' and
                r.get('provider')=='synthetic demo generator' and r.get('basis')=='illustrative numbers; not market data')
        role=_SYNTHETIC_ROLES.get(name)
        synthetic=(mode=='synthetic_demo' and evidence_id!=_PRE_ROLE_SHOWCASE_ID and isinstance(e.get('ticker'),str) and e['ticker'].startswith('DEMO-') and role is not None and
                   r.get('name')==role[0] and r.get('status')=='synthetic' and
                   r.get('provider')=='Synthetic showcase generator' and r.get('basis')==role[1])
        if not (legacy or synthetic) and (r.get('name')!=name or r.get('status')!='available' or r.get('provider') in _SYNTHETIC_PROVIDERS):
            continue
        retrieved=_instant(r.get('retrieved_at'));obs=_iso(r.get('observation'))
        generation=_instant(e.get('research_generation'))
        if retrieved is None or generation is None or retrieved.date()<day or retrieved>generation:continue
        if obs is not None and obs>retrieved.date():continue
        if r.get('currency') is not None and r.get('currency')!='USD':continue
        count=r.get('observations')
        if min_count is not None and count is not None and (not isinstance(count,Decimal) or not count.is_finite() or count<min_count or count!=count.to_integral_value()):continue
        if not profile and (obs is None or obs<day or (exact_observation and obs!=day)):continue
        if synthetic:
            # Generated inputs have explicit role, USD, exact completed date
            # and count. A profile describes one same-date per-share input.
            required_count=min_count if min_count is not None else 1
            if (r.get('currency')!='USD' or obs!=day or
                not isinstance(count,Decimal) or not count.is_finite() or
                count!=count.to_integral_value() or count<required_count or
                (profile and count!=1)):continue
        if not (legacy or synthetic) and check_basis:
            b=r.get('basis')
            if not isinstance(b,str) or b!=check_basis:
                continue
        matches.append({'pointer':f'/evidence/source_receipts/{i}', 'role':name,
                        'status':r.get('status'),'observation':obs.isoformat() if obs else None,
                        'retrieved_at':r.get('retrieved_at'),'observation_scope':('Generated fictional same-session profile inputs; not provider data.' if profile else 'Generated fictional completed-session inputs; not provider data.') if synthetic else ('Latest raw source receipt; may include an unfinished later row, not the completed metric cutoff.' if not profile else 'Current profile snapshot; not a filing date.')})
    return matches[0] if len(matches)==1 else None


class _Unavailable(Exception):
    def __init__(self,code: str,reason: str):self.code=code;self.reason=reason


def _need(condition: bool,code: str,reason: str):
    if not condition:raise _Unavailable(code,reason)


def _observation(e: Mapping, c: Claim, spec: _Spec, mode: str, evidence_id: str) -> tuple[Decimal,list[dict]]:
    day=_iso(c.as_of)
    assert day is not None # Claim has validated ISO date.
    _need(isinstance(e.get('version'),str) and e.get('version') in EVIDENCE_MARKET_VERSIONS and e.get('factor_registry_version')==EVIDENCE_REGISTRY_VERSIONS[e.get('version')],
          'unsupported_evidence_version','Evidence version or factor definition registry is not supported by this claim contract.')
    _need(e.get('ticker')==c.ticker,'security_mismatch','Requested security does not match the passport.')
    _need(e.get('market_as_of')==e.get('expected_session')==c.as_of and e.get('market_status')=='current',
          'session_unverified_or_mismatch','Receipt is not marked current for the exact required completed session; no nearby date substituted.')
    generation=_instant(e.get('research_generation'))
    _need(generation is not None and generation.date()>=day,'generation_unverified','Receipt generation is unverified for the requested observation date.')
    _need(e.get('instrument_scope')=='full_equity' and e.get('currency')=='USD','instrument_not_supported','V1 supports verified USD-listed individual-equity evidence only.')
    receipts=[]
    if spec.lane=='valuation':
        v=_m(e.get('valuation'))
        _need(v.get('status') in ('available','partial') and v.get('quote_session')==c.as_of,
              'valuation_unverified','Same-session provider P/E not verified; no estimate substituted.')
        ret=_instant(v.get('retrieved_at'))
        _need(ret is not None and day<=ret.date() and ret<=generation,'valuation_retrieval_unverified','Matched valuation retrieval time missing or inconsistent with the receipt generation.')
        s=_source_receipt(e,'Company profile',day,mode=mode,evidence_id=evidence_id,profile=True)
        _need(s is not None,'source_receipt_missing','Provider profile receipt absent or incompatible.')
        _need(s['retrieved_at']==v.get('retrieved_at'),'valuation_receipt_mismatch','Claimed valuation retrieval differs from the profile receipt.')
        receipts=[s,{'pointer':'/evidence/valuation/quote_session','role':'Completed provider quote session','observation':c.as_of,'retrieved_at':v['retrieved_at']}]
        # Positive per-share EPS is required by the existing snapshot validator.
        # The card cannot independently reconcile the quote or shares without raw inputs.
        eps=_decimal(v.get('trailing_eps' if c.metric_id=='trailing_pe' else 'forward_eps'))
        _need(eps is not None and eps>0,'valuation_basis_unverified','Positive corresponding provider per-share EPS is not recorded.')
    else:
        m=_m(e.get('market'));current=_m(m.get('current'))
        _need(m.get('version')==EVIDENCE_MARKET_VERSIONS[e.get('version')] and m.get('basis')==MARKET_BASIS and m.get('status') in ('observed','partial') and
              m.get('as_of')==m.get('expected_session')==current.get('as_of')==c.as_of,
              'market_basis_unverified','Completed adjusted-price evidence or its method version/basis is unavailable.')
        sessions=m.get('history_sessions');minimum=252 if spec.lane=='industry' and e.get('version')!=LIVE_EVIDENCE_VERSION else 200
        _need(sessions is None or (isinstance(sessions,Decimal) and sessions.is_finite() and sessions>=minimum and sessions==sessions.to_integral_value()),'history_scope_mismatch','Recorded history length conflicts with the metric minimum completed sessions.')
        start=_iso(m.get('history_start'))
        if m.get('history_start') is not None:
            _need(start is not None and start<=day and (sessions is None or sessions<=Decimal((day-start).days+1)),'history_scope_mismatch','Recorded history start, cutoff and row count are inconsistent.')
        s=_source_receipt(e,'Daily prices',day,mode=mode,evidence_id=evidence_id,check_basis='provider · native Close / independent adjusted Close',min_count=minimum)
        _need(s is not None,'source_receipt_missing','Matching adjusted-price receipt is absent or not marked available.')
        receipts=[s]
        if spec.lane=='risk':
            r=_m(current.get('risk'))
            _need(m.get('risk_version')==MARKET_RISK_VERSIONS[m.get('version')] and r.get('status') in ('observed','partial'),
                  'risk_basis_unverified','Current simple-return risk method/version is unavailable.')
            expected_basis=(('volatility_basis','Annualized sample standard deviation of 20, 63 or 126 simple return intervals.') if c.metric_id.startswith('vol') else
                            ('beta_basis','126 matched stock and SPY simple-return intervals.') if c.metric_id=='beta126' else
                            ('grade_basis',LIVE_GRADE_BASIS if m.get('risk_version')==LIVE_RISK_VERSION else LEGACY_GRADE_BASIS))
            _need(r.get(expected_basis[0])==expected_basis[1],'risk_basis_unverified','Current risk basis declaration differs from the versioned metric contract.')
        if spec.reference=='SPY':
            s=_source_receipt(e,'SPY reference',day,mode=mode,evidence_id=evidence_id,check_basis='adjusted_close',min_count=127 if c.metric_id=='beta126' else 20)
            _need(s is not None,'reference_receipt_missing','Matching adjusted SPY reference receipt is absent.')
            receipts.append(s)
        if spec.lane=='industry':
            rel=_m(e.get('relative'))
            _need(e.get('detail_requested') is True and rel.get('status') in ('observed','partial') and rel.get('date')==c.as_of,
                  'industry_evidence_unavailable','Matched optional industry evidence not available; request full evidence rather than filling the proxy.')
            if e.get('version')==LIVE_EVIDENCE_VERSION:
                method=_m(rel.get('method_context'));short=_m(method.get('industry_excess'))
                _need(method.get('version')=='moonlit-relative-evidence-v3-industry-only' and rel.get('live_data_contract')=='moonlit-relative-xnys-20-close-v1' and short.get('status')=='observed' and _decimal(short.get('required_closes'))==Decimal(20),'industry_basis_unverified','Current exact 20-close industry comparison contract is missing or incompatible.')
            _need(rel.get('proxy')==c.reference,'industry_reference_mismatch','Requested industry proxy differs from the observed named proxy; no proxy substitution.')
            rr=rel.get('receipts');matched=[]
            for i,r in enumerate(rr if isinstance(rr,list) else []):
                if not isinstance(r,Mapping):continue
                ret=_instant(r.get('retrieved_at'))
                synthetic_proxy=(mode=='synthetic_demo' and c.reference=='DEMO-IND' and r.get('basis')=='fictional adjusted close' and r.get('currency') in (None,'USD'))
                ordinary_proxy=(mode!='synthetic_demo' or c.reference!='DEMO-IND') and r.get('basis')=='adjusted_close' and r.get('currency') in (None,'USD')
                if r.get('ticker')==c.reference and r.get('observation')==c.as_of and (synthetic_proxy or ordinary_proxy) and ret is not None and ret.date()>=day and (not synthetic_proxy or ret<=generation):
                    matched.append({'pointer':f'/evidence/relative/receipts/{i}','role':'Named industry adjusted close','ticker':c.reference,'observation':c.as_of,'retrieved_at':r['retrieved_at']})
            _need(len(matched)==1,'reference_receipt_missing','Exact named-proxy session receipt missing or ambiguous.')
            if mode=='synthetic_demo' and c.reference=='DEMO-IND':
                proxy=_source_receipt(e,'Named industry reference',day,mode=mode,evidence_id=evidence_id,check_basis='adjusted_close',min_count=20)
                _need(proxy is not None and proxy['status']=='synthetic' and proxy['retrieved_at']==matched[0]['retrieved_at'],'reference_receipt_missing','Matching generated industry reference receipt missing or incompatible.')
                receipts.append(proxy)
            receipts.extend(matched)
            # Cross-check separately retrieved path against core arithmetic;
            # tolerance is ONLY for floating-point consistency, never threshold adjudication.
            ir=_decimal(_m(rel.get('market')).get('industry_return20'))
            sr=_decimal(current.get('return20'));ex=_decimal(_path(e,spec.path))
            _need(all(x is not None for x in (ir,sr,ex)) and ir>Decimal(-1) and sr>Decimal(-1) and abs(sr-ir-ex)<=Decimal('1e-12')*max(Decimal(1),abs(sr),abs(ir),abs(ex)),
                  'industry_arithmetic_mismatch','Named proxy return and stock-minus-proxy excess are not internally reconciled.')
    value=_decimal(_path(e,spec.path))
    _need(value is not None,'value_unavailable','Required metric is absent or nonnumeric in the receipt; no imputation.')
    _need(_domain(value,spec.domain),'value_outside_domain','Recorded numeric value is outside the documented metric domain.')
    return value,receipts


def _card(claim: Claim, *, identity: dict|None, status: str, code: str, reason: str,
          observation: dict|None=None, sources: list[dict]|None=None) -> dict:
    body={'version':VERSION,'claim':asdict(claim),'status':status,'reason_code':code,'reason':reason,
          'receipt_identity':identity,'observation':observation,'source_receipts':sources or [],
          'integrity_scope':'Comparison of a recorded numeric value against a typed threshold, after unsigned passport integrity checks. No independent provider authenticity, currentness now, actual formula replay, archived point-in-time truth, financial recommendation or predictive validity certified.',
          'verification':'card_id is SHA-256 of canonical card body, unsigned. Reconstruct with the original passport and audit_claim/verify_claim_card; this compact card is not a standalone data archive or proof.'}
    return {**body,'card_id':sha256(canonical(body))}


def audit_claim(bundle: Mapping, assertion: Claim|Mapping) -> dict:
    """Return supported/refuted/unknown, scoped to a verified receipt only.

    Invalid assertion syntax raises ClaimError. Well-formed unsupported metric,
    basis, unit or operator returns unknown; invalid passport also returns
    unknown with no observation or trusted receipt identity. Nothing is fetched.
    """
    c=assertion if isinstance(assertion,Claim) else Claim.from_mapping(assertion)
    try:
        verified=verify_bundle(bundle)
        # The *exact* numeric token on the canonical evidence preimage, rather
        # than a browser reserialization or a display-rounded value.
        e=json.loads(bundle['passport']['canonical']['evidence'],parse_float=Decimal,parse_int=Decimal)
    except (VerificationError,ValueError,TypeError,KeyError,AttributeError,RecursionError,InvalidOperation):
        return _card(c,identity=None,status='unknown',code='passport_unverified',reason='Passport could not be verified; no facts or IDs trusted.')
    identity={k:verified[k] for k in ('data_mode','core_evidence_id','evidence_id','manifest_sha256')}
    symbol=verified.get('ticker'); session=_iso(verified.get('market_as_of'))
    identity['ticker']=symbol if isinstance(symbol,str) and SYMBOL.fullmatch(symbol) else None
    identity['market_as_of']=session.isoformat() if session else None
    # Do not copy arbitrary manifest note or timestamps into compact cards.
    identity['research_generation']=e.get('research_generation') if _instant(e.get('research_generation')) else None
    identity['integrity_status']='unsigned_integrity_verified'
    identity['evidence_version']=e.get('version') if isinstance(e.get('version'),str) and e.get('version') in EVIDENCE_MARKET_VERSIONS else None
    identity['factor_registry_version']=e.get('factor_registry_version') if e.get('factor_registry_version')==EVIDENCE_REGISTRY_VERSIONS.get(e.get('version')) else None
    m=_m(e.get('market'))
    identity['market_version']=m.get('version') if isinstance(m.get('version'),str) and m.get('version') in MARKET_RISK_VERSIONS else None
    identity['risk_version']=m.get('risk_version') if m.get('risk_version') in (RISK_VERSION,LIVE_RISK_VERSION) else None
    mode=identity['data_mode']
    spec=_SPECS.get(c.metric_id)
    checks=[(spec is not None,'unsupported_metric','Metric is not part of this narrow numeric contract.'),
            (c.operator in OPERATORS,'unsupported_operator','Operator is not a supported exact numeric comparison.'),
            (spec is not None and c.unit==spec.unit,'unit_mismatch','Requested units do not match the metric contract; no implicit percent, percentage-point or multiple conversion.'),
            (spec is not None and c.basis==spec.basis,'basis_mismatch','Requested calculation basis does not match the metric definition.')]
    for ok,code,reason in checks:
        if not ok:return _card(c,identity=identity,status='unknown',code=code,reason=reason)
    assert spec is not None
    if (spec.reference=='named_proxy' and c.reference is None) or (spec.reference!='named_proxy' and c.reference!=spec.reference):
        return _card(c,identity=identity,status='unknown',code='reference_mismatch',reason='Explicit reference is absent, unnecessary or not the one defined by the metric.')
    try:value,sources=_observation(e,c,spec,mode,identity["evidence_id"])
    except _Unavailable as exc:return _card(c,identity=identity,status='unknown',code=exc.code,reason=exc.reason)
    except (TypeError,ValueError,ArithmeticError):return _card(c,identity=identity,status='unknown',code='malformed_evidence',reason='Recorded field structure or numeric domain is incompatible with this claim.')
    threshold=Decimal(c.threshold)
    result={'ge':value>=threshold,'gt':value>threshold,'le':value<=threshold,'lt':value<threshold,'eq':value==threshold,'ne':value!=threshold}[c.operator]
    method_version=(identity['risk_version'] if spec.lane=='risk' else identity['market_version'] if spec.lane=='market' else identity['evidence_version'])
    method_scope='recorded metric method version' if spec.lane in ('risk','market') else 'evidence projection version only; underlying provider/relative calculation implementation not independently authenticated'
    return _card(c,identity=identity,status='supported' if result else 'refuted',code='recorded_value_comparison',
        reason=('Recorded numeric value satisfies the exact typed assertion.' if result else 'Recorded numeric value does not satisfy the exact typed assertion.')+(' Synthetic demo only; no real security evidence.' if mode=='synthetic_demo' else ' Receipt-scoped only.'),
        observation={'value':str(value),'unit':spec.unit,'basis':spec.basis,'description':spec.description,'as_of':c.as_of,'method_version':method_version,'method_version_scope':method_scope,
                     'pointer':'/evidence/'+'/'.join(spec.path),'reference':c.reference,'comparison':'Exact Decimal comparison of canonical numeric token; no display rounding.',
                     'precision_note':'Live categorical R-grade boundaries use a separately declared numerical tolerance; this assertion compares the recorded numeric token only and does not infer a grade.' if spec.lane=='risk' and identity['risk_version']==LIVE_RISK_VERSION else None},sources=sources)


def verify_claim_card(card: Mapping, bundle: Mapping) -> dict:
    """Recreate a compact card from the original verified passport; no source truth claim."""
    verify_bundle(bundle)  # Cannot verify an integrity-failure card as linked evidence.
    if not isinstance(card,Mapping) or not isinstance(card.get('claim'),Mapping):raise ClaimError('Malformed claim card.')
    expected=audit_claim(bundle,card['claim'])
    try:match=canonical(dict(card))==canonical(expected)
    except (TypeError,ValueError,RecursionError):match=False
    if not match:raise VerificationError('Card differs from deterministic reconstruction against the supplied passport.')
    return {'status':'claim_card_reconstructed','card_id':expected['card_id'],'claim_status':expected['status'],
            'note':'Unsigned receipt and comparison consistency only. Not independent source or forecast validation.'}
