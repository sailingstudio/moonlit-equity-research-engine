"""Portable integrity receipts. An unsigned digest is NOT a source signature."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from .engine_sources import ENGINE_FILES, LEGACY_ENGINE_FILES, PUBLIC_ENGINE_FILES, PUBLIC_IDENTITY_VERSION, PUBLIC_ENGINE_FILES_V1, PUBLIC_IDENTITY_VERSION_V1
from typing import Any, Mapping

PASSPORT_VERSION = 'moonlit-evidence-passport-v1'
CONTEXTS = ('entry', 'downside', 'upside')
MAX_IDENTITY_BYTES=4*1024*1024
PAYLOAD_KEYS = ('evidence', 'core', 'briefs', 'factor_registry', 'manifest')
CORE_OMIT = ('core_evidence_id', 'evidence_id', 'observations', 'detail_requested')
OPTIONAL_CORE_LANES = {'relative', 'valuation'}
# Prior receipts retain their original full-detail contract.
FULL_ONLY_BY_EVIDENCE = {
    'second-gate-evidence-v2': {'filed_context','business_model','recovery_analogs'},
    'second-gate-evidence-v3': {'filed_context','business_model','recovery_analogs'},
    'second-gate-evidence-v4': {'filed_context','business_model'},
}
SELECTED_ONLY = {'core_evidence_id','observations','detail_requested'}
VALUATION_DETAIL_KEYS={'analyst_intelligence','analyst_targets','balance','detail_status','detail_reason','group','reference_version','group_caveat','peer_receipts','historical_reference_status','historical_reference_reason','peer_comparison_method','history_comparison_method'}

class VerificationError(ValueError):
    """Evidence is unverified, unsupported or internally inconsistent."""


def canonical(value: Any) -> str:
    # This is explicitly Python's JSON serialization, not RFC 8785. Preserve
    # the exact strings because browsers can serialize numeric tokens differently.
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _mapping(x: Any, label: str) -> Mapping:
    if not isinstance(x, Mapping):
        raise VerificationError(f'{label} must be an object')
    return x


def _eq(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_eq(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_eq(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    return type(a) is type(b) and a == b


def _require(condition: bool, message: str):
    if not condition:
        raise VerificationError(message)


def build_passport(evidence: dict, core_evidence: dict, briefs: dict, factor_registry: dict, *, engine: dict, data_mode: str) -> dict:
    """Construct the exact preimages including the immutable core of a full read."""
    _require(data_mode in ('live_provider', 'synthetic_demo', 'offline_replay'), 'Unsupported data mode')
    core = {k: v for k, v in core_evidence.items() if k not in CORE_OMIT}
    selected = {k: v for k, v in evidence.items() if k != 'evidence_id'}
    data = {'evidence': selected, 'core': core, 'briefs': briefs, 'factor_registry': factor_registry}
    raw = {k: canonical(v) for k, v in data.items()}
    digests = {k: sha256(v) for k, v in raw.items()}
    manifest = {'version': PASSPORT_VERSION, 'data_mode': data_mode,
                'ticker': evidence.get('ticker'), 'market_as_of': evidence.get('market_as_of'),
                'research_generation': evidence.get('research_generation'),
                'canonicalization': 'Python json.dumps(sort_keys=True,separators=(comma,colon),ensure_ascii=False,allow_nan=False); UTF-8 SHA-256',
                'integrity_scope': 'Unsigned internal consistency only. No provider authenticity, currentness, data license, or predictive validity is certified.',
                'replay_scope': 'Raw provider bars and filings are not redistributed. The source receipts and frozen code identify methods; numerical replay requires lawful input data.',
                'engine': engine, 'digests': digests}
    raw['manifest'] = canonical(manifest)
    result = {'version': PASSPORT_VERSION, 'manifest': manifest, 'manifest_sha256': sha256(raw['manifest']), 'canonical': raw}
    # Fail closed if construction is inconsistent, not a self-reported stamp.
    verify_bundle({'evidence': evidence, 'briefs': briefs, 'brief': briefs['entry'], 'factor_registry': factor_registry, 'passport': result})
    return result


def verify_bundle(bundle: Mapping) -> dict:
    """Verify exact hash preimages, full/core consistency, and presentation linkage.

    This checks internal consistency, not a signature: someone with all data can
    recompute every digest. A successful check does not establish true quotes or alpha.
    Raises VerificationError on incomplete, malformed or tampered bundles.
    """
    try:
        obj = _mapping(bundle, 'bundle')
        p = _mapping(obj.get('passport'), 'passport')
        _require(p.get('version') == PASSPORT_VERSION, 'Unsupported Evidence Passport version')
        raw = _mapping(p.get('canonical'), 'canonical')
        _require(set(raw) == set(PAYLOAD_KEYS) and all(isinstance(raw[k], str) for k in PAYLOAD_KEYS), 'Missing exact preimages')
        decoded = {k: json.loads(raw[k], parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Nonfinite JSON'))) for k in PAYLOAD_KEYS}
        _require(all(canonical(decoded[k]) == raw[k] for k in PAYLOAD_KEYS), 'Noncanonical preimage')
        manifest = _mapping(decoded['manifest'], 'manifest')
        _require(_eq(dict(manifest), p.get('manifest')), 'Manifest differs from exact preimage')
        _require(manifest.get('version') == PASSPORT_VERSION, 'Manifest version mismatch')
        _require(sha256(raw['manifest']) == p.get('manifest_sha256'), 'Manifest digest mismatch')
        _require(manifest.get('data_mode') in ('live_provider', 'synthetic_demo', 'offline_replay'), 'Invalid data mode')
        checks = {k: sha256(raw[k]) for k in PAYLOAD_KEYS if k != 'manifest'}
        _require(checks == manifest.get('digests'), 'Content digest mismatch')
        e = _mapping(obj.get('evidence'), 'evidence')
        core = _mapping(decoded['core'], 'core')
        selected = _mapping(decoded['evidence'], 'selected evidence')
        _require(_eq({k: v for k, v in e.items() if k != 'evidence_id'}, dict(selected)), 'Visible evidence differs from exact preimage')
        _require(e.get('evidence_id') == checks['evidence'], 'Selected evidence ID mismatch')
        _require(e.get('core_evidence_id') == checks['core'], 'Core evidence ID mismatch')
        _require(type(selected.get('detail_requested')) is bool, 'Invalid detail mode')
        version=selected.get('version')
        _require(isinstance(version,str) and version in FULL_ONLY_BY_EVIDENCE,'Unsupported evidence schema')
        expected_keys=set(core)|SELECTED_ONLY|(FULL_ONLY_BY_EVIDENCE[version] if selected['detail_requested'] else set())
        _require(set(selected)==expected_keys, 'Unexpected or missing selected evidence fields')
        for k, v in core.items():
            if k not in OPTIONAL_CORE_LANES or not selected['detail_requested']:
                _require(k in selected and _eq(v, selected[k]), f'Core field changed: {k}')
        if selected['detail_requested']:
            core_val=_mapping(core.get('valuation'),'core valuation')
            value=_mapping(selected.get('valuation'),'selected valuation')
            _require(set(core_val)<=set(value) and set(value)-set(core_val)<=VALUATION_DETAIL_KEYS, 'Unexpected/missing valuation fields')
            for k,v in core_val.items():
                if k!='references': _require(_eq(v,value[k]), f'Base valuation fact changed: {k}')
            if 'analyst_intelligence' in value:
                intelligence=_mapping(value['analyst_intelligence'],'analyst intelligence')
                for k,field in (('ticker','ticker'),('market_as_of','market_as_of'),('research_generation','research_generation')):
                    _require(intelligence.get(k)==core.get(field), f'Analyst intelligence identity mismatch: {k}')
                _require(intelligence.get('score_effect') is False and intelligence.get('production_score_eligible') is False,
                         'Analyst intelligence must be research-only')
            rel=_mapping(selected.get('relative'),'relative evidence')
            if rel.get('status') in ('observed','partial'):
                _require(rel.get('date')==core.get('market_as_of'),'Relative evidence mismatch')
            for lane in ('business_model','filed_context'):
                optional=_mapping(selected.get(lane),lane)
                for k,field in (('ticker','ticker'),('as_of','market_as_of'),('research_generation','research_generation')):
                    _require(optional.get(k)==core.get(field), f'{lane} identity mismatch: {k}')
        for k in ('ticker', 'market_as_of', 'research_generation'):
            _require(k in core and k in selected and k in manifest and _eq(core[k], manifest[k]) and _eq(selected[k], manifest[k]), f'Manifest identity mismatch: {k}')
        _require(_eq(obj.get('factor_registry'), decoded['factor_registry']), 'Factor registry mismatch')
        registry = _mapping(decoded['factor_registry'], 'factor registry')
        _require(registry.get('version') == e.get('factor_registry_version'), 'Registry version mismatch')
        all_briefs = _mapping(decoded['briefs'], 'briefs')
        _require(set(all_briefs) == set(CONTEXTS) and _eq(obj.get('briefs'), dict(all_briefs)), 'Briefs mismatch')
        all_observations = e.get('observations')
        _require(isinstance(all_observations, list), 'Missing evidence observations')
        # Order can differ, content cannot. Compare sorted canonical text from
        # exact preimages so browser roundtripping does not change semantics.
        expected = sorted(canonical(x) for x in selected.get('observations', []))
        for context, b in all_briefs.items():
            b = _mapping(b, 'brief')
            _require(b.get('context') == context and b.get('evidence_id') == e.get('evidence_id'), 'Brief identity mismatch')
            _require(sorted(canonical(x) for x in b.get('observations', [])) == expected, 'Brief changed observations')
        active = _mapping(obj.get('brief'), 'active brief')
        _require(active.get('context') in CONTEXTS and _eq(dict(active), all_briefs[active['context']]), 'Active brief mismatch')
        return {'status': 'integrity_verified', 'version': PASSPORT_VERSION, 'ticker': e.get('ticker'),
                'data_mode': manifest['data_mode'], 'market_as_of': e.get('market_as_of'),
                'evidence_id': checks['evidence'], 'core_evidence_id': checks['core'],
                'manifest_sha256': p['manifest_sha256'], 'note': manifest['integrity_scope']}
    except VerificationError:
        raise
    except (ValueError, KeyError, TypeError, OverflowError, AttributeError, RecursionError) as exc:
        raise VerificationError(f'Malformed Evidence Passport: {exc}') from exc


def verify_source(bundle: Mapping, source_root: str | Path) -> dict:
    """Explicit local comparison of recorded source digests to an engine checkout.

    Never trust artifact-supplied paths: only our versioned source allowlist is
    eligible, and symlinks may not escape the explicitly chosen directory.
    Dependency versions and provider inputs are separate from this check.
    """
    verify_bundle(bundle)
    root=Path(source_root).resolve()
    if not root.is_dir():raise VerificationError('Source root is not a directory')
    manifest=bundle['passport']['manifest'];engine=_mapping(manifest.get('engine'),'engine')
    hashes=_mapping(engine.get('source_sha256'),'source hashes')
    recorded=set(hashes)
    current=set(ENGINE_FILES);legacy=set(LEGACY_ENGINE_FILES)
    # Choose one fixed allowlist; mixed old/new path sets are not an engine.
    # An incomplete declaration still fails the subsequent missing-file check.
    if engine.get('source_identity_version') == PUBLIC_IDENTITY_VERSION:
        if not recorded <= set(PUBLIC_ENGINE_FILES) or engine.get('historical_cohort_distribution') != 'not_included':
            raise VerificationError('Unsupported source identity name')
        source_files=PUBLIC_ENGINE_FILES
    elif engine.get('source_identity_version') == PUBLIC_IDENTITY_VERSION_V1:
        if not recorded <= set(PUBLIC_ENGINE_FILES_V1) or engine.get('historical_cohort_distribution') != 'not_included':
            raise VerificationError('Unsupported source identity name')
        source_files=PUBLIC_ENGINE_FILES_V1
    elif engine.get('source_identity_version') is not None:
        raise VerificationError('Unsupported source identity name')
    elif recorded==legacy:
        source_files=LEGACY_ENGINE_FILES
    elif recorded<=current:
        source_files=ENGINE_FILES
    elif recorded<legacy:
        source_files=LEGACY_ENGINE_FILES
    else:
        raise VerificationError('Unsupported source identity name')
    missing=[];different=[];matched=[]
    for name in source_files:
        expected=hashes.get(name)
        if not isinstance(expected,str) or len(expected)!=64 or any(c not in '0123456789abcdef' for c in expected):
            missing.append(name);continue
        file=(root/name).resolve()
        if not file.is_relative_to(root) or not file.is_file() or file.stat().st_size>MAX_IDENTITY_BYTES:
            missing.append(name);continue
        if hashlib.sha256(file.read_bytes()).hexdigest()==expected:matched.append(name)
        else:different.append(name)
    return {'status':'selected_source_matches' if not missing and not different else 'selected_source_differs',
            'matched_count':len(matched),'missing':missing,'different':different,
            'source_identity_version': engine.get('source_identity_version', 'legacy_private'),
            'historical_cohort_distribution': engine.get('historical_cohort_distribution', 'private_identity_not_changed'),
            'note':'Selected source bytes only; dependency versions, data provider authenticity, and numerical validity are separate.'}
