"""Offline exact numeric-threshold contract tests; fictional inputs only."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess,sys
from decimal import Decimal

import pytest
from moonlit_sdk import Claim,ClaimError,audit_claim,verify_claim_card,metric_specs,load_demo,VerificationError
from moonlit_sdk.passport import canonical,sha256,CORE_OMIT,build_passport

DAY='2026-12-24';GEN='2026-12-25T01:00:00+00:00'


def claim(**kwargs):
    p={'ticker':'DEMO-A','as_of':DAY,'metric_id':'depth126','operator':'ge','threshold':'0.20','unit':'fraction','basis':'adj_close_peak126'}
    return {**p,**kwargs}


def reissue(core_obj, edit=None, *, mode='synthetic_demo', full_edit=None, preserve_legacy=False):
    """Construct an internally self-consistent unsigned receipt, not true data."""
    core=deepcopy(core_obj['evidence']);core.pop('core_evidence_id',None);core.pop('evidence_id',None)
    if mode=='synthetic_demo' and not preserve_legacy and any(r.get('name')=='Fictional bars' for r in core['source_receipts']):
        # Mutated records no longer qualify for immutable archived legacy receipt
        # compatibility. Supply role-specific synthetic inputs to test other guards.
        core['source_receipts']=[
            {'name':name,'basis':basis,'provider':'Synthetic showcase generator','status':'synthetic',
             'observation':DAY,'retrieved_at':GEN,'currency':'USD','observations':count}
            for name,basis,count in (
                ('Fictional daily bars','Generated USD native and adjusted closes',300),
                ('Fictional SPY reference','Generated SPY-equivalent adjusted closes',300),
                ('Fictional company profile','Generated same-date per-share profile inputs',1))]
    if edit:edit(core)
    core['core_evidence_id']=sha256(canonical({k:v for k,v in core.items() if k not in CORE_OMIT}))
    core['evidence_id']=sha256(canonical({k:v for k,v in core.items() if k!='evidence_id'}))
    e=deepcopy(core)
    if full_edit:
        e['detail_requested']=True
        ident={'ticker':e['ticker'],'as_of':e['market_as_of'],'research_generation':e['research_generation']}
        e['filed_context']={**ident,'status':'unavailable'};e['business_model']={**ident,'status':'unavailable'}
        full_edit(e)
    e['evidence_id']=sha256(canonical({k:v for k,v in e.items() if k!='evidence_id'}))
    briefs={k:{**v,'evidence_id':e['evidence_id'],'observations':e['observations']} for k,v in core_obj['briefs'].items()}
    registry=core_obj['factor_registry'];p=build_passport(e,core,briefs,registry,engine={},data_mode=mode)
    return {'evidence':e,'brief':briefs['entry'],'briefs':briefs,'factor_registry':registry,'passport':p}


def fake_offline_receipts(e):
    def r(name,basis,observation=DAY):return {'name':name,'basis':basis,'status':'available','observation':observation,'retrieved_at':GEN,'provider':'fictional local test source'}
    e['source_receipts']=[r('Daily prices','provider · native Close / independent adjusted Close'),r('SPY reference','adjusted_close'),r('Company profile','Provider snapshot; effective time not verified',None)]


def test_exact_threshold_not_rounded_and_reconstructs():
    p=load_demo('entry');a=audit_claim(p,claim())
    assert a['status']=='supported' and a['receipt_identity']['data_mode']=='synthetic_demo'
    assert Decimal(a['observation']['value'])==Decimal(str(p['evidence']['market']['current']['depth126']))
    assert audit_claim(p,claim(threshold='0.22'))['status']=='refuted'
    threshold=a['observation']['value']
    assert audit_claim(p,claim(operator='eq',threshold=threshold))['status']=='supported'
    assert audit_claim(p,claim(operator='gt',threshold=threshold))['status']=='refuted'
    assert audit_claim(p,claim(operator='ne',threshold=threshold))['status']=='refuted'
    assert verify_claim_card(a,p)['status']=='claim_card_reconstructed'
    a['observation']['value']='0.99';a['card_id']=sha256(canonical({k:v for k,v in a.items() if k!='card_id'}))
    with pytest.raises(VerificationError):verify_claim_card(a,p)


def test_context_invariance_and_compact_size():
    p=load_demo('entry');a=audit_claim(p,claim())
    for context in p['briefs']:
        q={**p,'brief':p['briefs'][context]};assert a==audit_claim(q,claim())
    assert len(json.dumps(a))<4000 and 'briefs' not in a and 'passport' not in a


@pytest.mark.parametrize('changes,reason',[
    ({'metric_id':'forecast_return63'},'unsupported_metric'),({'operator':'approximately'},'unsupported_operator'),
    ({'unit':'percent'},'unit_mismatch'),({'basis':'raw_close'},'basis_mismatch'),
    ({'ticker':'DEMO-B'},'security_mismatch'),({'as_of':'2026-12-23'},'session_unverified_or_mismatch'),
    ({'as_of':'2026-12-25'},'session_unverified_or_mismatch'),({'reference':'SPY'},'reference_mismatch')])
def test_unknown_not_refuted(changes,reason):
    a=audit_claim(load_demo('entry'),claim(**changes))
    assert a['status']=='unknown' and a['reason_code']==reason and a['observation'] is None


@pytest.mark.parametrize('changes',[
    {'threshold':.2},{'threshold':'20%'},{'threshold':'NaN'},{'as_of':'20261224'},
    {'metric_id':'unsafe buy now'},{'holding_quantity':1},{'ticker':'../../x'}])
def test_malformed_assertion_rejected(changes):
    with pytest.raises(ClaimError):audit_claim(load_demo('entry'),claim(**changes))


def test_tampered_bundle_no_observation_or_identity_and_not_verifiable():
    p=load_demo('entry');p['evidence']['market']['current']['depth126']=.99
    a=audit_claim(p,claim());assert a['status']=='unknown' and a['reason_code']=='passport_unverified'
    assert a['receipt_identity'] is None and a['observation'] is None
    with pytest.raises(VerificationError):verify_claim_card(a,p)


def test_missing_stale_or_incompatible_basis_not_inferred():
    p=load_demo('missing');a=audit_claim(p,claim(ticker='DEMO-D'))
    assert a['status']=='unknown' and a['reason_code']=='session_unverified_or_mismatch'
    p=load_demo('entry');q=reissue(p,lambda e:e['market'].update(basis='unadjusted historical close'))
    assert audit_claim(q,claim())['reason_code']=='market_basis_unverified'
    q=reissue(p,lambda e:e['market']['current'].update(depth126=None))
    assert audit_claim(q,claim())['reason_code']=='value_unavailable'
    q=reissue(p,lambda e:e['market']['current'].update(depth126=-0.1))
    assert audit_claim(q,claim())['reason_code']=='value_outside_domain'


def test_all_v1_metrics_except_optional_industry_on_demo():
    p=load_demo('entry')
    for s in metric_specs()['metrics']:
        ref=s['reference'] if s['reference']!='named_proxy' else 'SOXX'
        a=audit_claim(p,claim(metric_id=s['metric_id'],unit=s['unit'],basis=s['basis'],reference=ref,threshold='0'))
        if s['metric_id']=='industry_excess20':assert a['status']=='unknown' and a['reason_code']=='industry_evidence_unavailable'
        else:assert a['status'] in ('supported','refuted'),(s,a)


def test_independent_lanes_and_explicit_benchmark_receipt():
    p=load_demo('entry');q=reissue(p,fake_offline_receipts,mode='offline_replay')
    c=claim(metric_id='spy_excess20',basis='adj_close_excess20closes',unit='fraction_difference',reference='SPY',threshold='0')
    assert audit_claim(q,c)['status']=='supported'
    def missing_spy(e):fake_offline_receipts(e);e['source_receipts'].pop(1)
    q=reissue(p,missing_spy,mode='offline_replay')
    assert audit_claim(q,c)['reason_code']=='reference_receipt_missing'
    assert audit_claim(q,claim())['status']=='supported'
    assert audit_claim(q,claim(metric_id='forward_pe',basis='provider_forward_pe_same_quote',unit='multiple',threshold='30',operator='le'))['status']=='supported'
    def no_price(e):fake_offline_receipts(e);e['source_receipts'][0]['status']='limited'
    q=reissue(p,no_price,mode='offline_replay')
    assert audit_claim(q,claim())['reason_code']=='source_receipt_missing'
    def future_receipt(e):fake_offline_receipts(e);e['source_receipts'][0]['retrieved_at']='2026-12-26T01:00:00+00:00'
    q=reissue(p,future_receipt,mode='offline_replay');assert audit_claim(q,claim())['reason_code']=='source_receipt_missing'
    def raw_receipt(e):fake_offline_receipts(e);e['source_receipts'][0]['basis']='provider · raw Close only'
    q=reissue(p,raw_receipt,mode='offline_replay');assert audit_claim(q,claim())['reason_code']=='source_receipt_missing'
    q=reissue(p,lambda e:e['market']['current']['risk'].update(volatility_basis='log-return variance'))
    assert audit_claim(q,claim(metric_id='vol63',unit='annualized_fraction',basis='simple_return_sd_ann252_63'))['reason_code']=='risk_basis_unverified'


def test_same_quote_valuation_scope_and_positive_eps():
    p=load_demo('entry');c=claim(metric_id='forward_pe',basis='provider_forward_pe_same_quote',unit='multiple',threshold='20',operator='le')
    assert audit_claim(p,c)['status']=='supported'
    q=reissue(p,lambda e:e['valuation'].update(quote_session='2026-12-23'))
    assert audit_claim(q,c)['reason_code']=='valuation_unverified'
    q=reissue(p,lambda e:e['valuation'].update(forward_eps=None))
    assert audit_claim(q,c)['reason_code']=='valuation_basis_unverified'
    q=reissue(p,lambda e:e['valuation'].update(retrieved_at='2026-12-25T02:00:00+00:00'))
    assert audit_claim(q,c)['reason_code']=='valuation_retrieval_unverified'


def test_full_relative_exact_reference_and_arithmetic():
    p=load_demo('entry');c=claim(metric_id='industry_excess20',basis='adj_close_excess20closes',unit='fraction_difference',reference='SOXX',threshold='0')
    def full(e):
        e['relative']={'status':'observed','date':DAY,'proxy':'SOXX','method_context':{'version':'moonlit-relative-evidence-v3-industry-only','industry_excess':{'status':'observed','required_closes':20}},'live_data_contract':'moonlit-relative-xnys-20-close-v1','market':{'industry_return20':.02,'industry_excess20':e['market']['current']['return20']-.02},'receipts':[{'ticker':'SOXX','observation':DAY,'basis':'adjusted_close','retrieved_at':GEN}]}
    q=reissue(p,fake_offline_receipts,mode='offline_replay',full_edit=full)
    assert audit_claim(q,c)['status']=='supported'
    assert audit_claim(q,{**c,'reference':'ITB'})['reason_code']=='industry_reference_mismatch'
    def wrong(e):full(e);e['relative']['market']['industry_excess20']=.2
    q=reissue(p,fake_offline_receipts,mode='offline_replay',full_edit=wrong)
    assert audit_claim(q,c)['reason_code']=='industry_arithmetic_mismatch'
    def earlier(e):full(e);e['relative']['receipts'][0]['observation']='2026-12-23'
    q=reissue(p,fake_offline_receipts,mode='offline_replay',full_edit=earlier)
    assert audit_claim(q,c)['reason_code']=='reference_receipt_missing'


def test_node_browser_reserialization_exact_claim_if_available():
    import shutil
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable')
    p=load_demo('entry')
    raw=subprocess.check_output([node,'-e','let s="";process.stdin.on("data",x=>s+=x);process.stdin.on("end",()=>console.log(JSON.stringify(JSON.parse(s))))'],input=json.dumps(p).encode())
    assert audit_claim(json.loads(raw),claim())==audit_claim(p,claim())


def test_cli_old_demo_and_verify_new_card(tmp_path):
    bundle=tmp_path/'passport.json';card=tmp_path/'card.json'
    def run(*a):return subprocess.run([sys.executable,'-m','moonlit_sdk',*map(str,a)],capture_output=True,text=True)
    assert run('demo','entry','--json',bundle).returncode==0
    assert run('verify',bundle).returncode==0
    p=run('claim-specs');assert p.returncode==0 and json.loads(p.stdout)['version']=='moonlit-numeric-claim-v1'
    p=run('audit-claim',bundle,'--ticker','DEMO-A','--as-of',DAY,'--metric','depth126','--op','ge','--threshold','0.20','--unit','fraction','--basis','adj_close_peak126','--json',card)
    assert p.returncode==0 and json.loads(p.stdout)['status']=='supported' and json.loads(p.stdout)==json.loads(card.read_text())
    assert run('verify-claim',bundle,card).returncode==0
    p=run('audit-claim',bundle,'--ticker','DEMO-A','--as-of',DAY,'--metric','depth126','--op','ge','--threshold','0.20','--unit','percent','--basis','adj_close_peak126')
    assert p.returncode==0 and json.loads(p.stdout)['status']=='unknown'
    card.write_text('{}');assert run('verify-claim',bundle,card).returncode!=0


def test_live_shaped_receipt_partial_later_source_row_is_not_the_completed_metric():
    p=load_demo('entry')
    # Synthetic test ONLY: emulate live-schema receipts with a later partial
    # row while metric date stays the previous actual completed session.
    def partial(e):
        fake_offline_receipts(e);e['research_generation']='2026-12-28T15:00:00+00:00'
        e['source_receipts'][0].update(observation='2026-12-28',retrieved_at='2026-12-28T14:50:00+00:00')
        e['source_receipts'][1].update(observation='2026-12-28',retrieved_at='2026-12-28T14:49:00+00:00')
    q=reissue(p,partial,mode='live_provider')
    a=audit_claim(q,claim());assert a['status']=='supported'
    assert a['receipt_identity']['data_mode']=='live_provider'
    assert a['observation']['as_of']==DAY and a['source_receipts'][0]['observation']=='2026-12-28'
    assert a['observation']['method_version']==q['evidence']['market']['version']
    b=audit_claim(q,claim(metric_id='spy_excess20',basis='adj_close_excess20closes',unit='fraction_difference',reference='SPY',threshold='0'))
    assert b['status']=='supported' and b['source_receipts'][1]['observation']=='2026-12-28'
    def future_spy(e):partial(e);e['source_receipts'][1]['retrieved_at']='2026-12-28T15:01:00+00:00'
    q=reissue(p,future_spy,mode='live_provider')
    assert audit_claim(q,claim())['status']=='supported'
    assert audit_claim(q,claim(metric_id='spy_excess20',basis='adj_close_excess20closes',unit='fraction_difference',reference='SPY',threshold='0'))['reason_code']=='reference_receipt_missing'


def test_forged_but_rehashed_numeric_value_is_not_data_truth():
    p=load_demo('entry')
    typed=claim(threshold='0.24')
    assert audit_claim(p,typed)['status']=='refuted'
    # Deliberately false value against synthetic starting truth, fully rehashed.
    # The receipt is self-consistent; the adapter cannot independently fetch or
    # recalculate its underlying prices, so the recorded-value verdict changes.
    q=reissue(p,lambda e:e['market']['current'].update(depth126=.25))
    a=audit_claim(q,typed)
    assert a['status']=='supported' and a['observation']['value']=='0.25'
    assert verify_claim_card(a,q)['status']=='claim_card_reconstructed'
    assert 'No independent provider authenticity' in a['integrity_scope']
    assert 'Receipt-scoped' not in a['reason'] # explicit synthetic-only warning instead
    assert 'Synthetic demo only' in a['reason']


def test_corrected_live_numeric_method_version_and_legacy_receipt_compatibility():
    p=load_demo('entry');c=claim(metric_id='vol63',unit='annualized_fraction',basis='simple_return_sd_ann252_63',threshold='0')
    v2=json.loads((Path(__file__).parent/'fixtures'/'archived-v2-entry.json').read_text())
    v3=json.loads((Path(__file__).parent/'fixtures'/'archived-v3-entry.json').read_text())
    a=audit_claim(v2,c)
    assert a['status']=='supported' and a['observation']['method_version']=='second-gate-observed-risk-v1'
    b=audit_claim(v3,c)
    assert b['status']=='supported' and b['observation']['method_version']=='second-gate-observed-risk-v2-inclusive-boundary'
    live=audit_claim(p,c)
    assert live['status']=='supported' and live['observation']['method_version']==b['observation']['method_version']
    assert live['observation']['value']==b['observation']['value']==a['observation']['value']
    d=claim(metric_id='drawdown20',unit='fraction',basis='peak_to_trough20closes',threshold='0')
    assert audit_claim(p,d)['status']=='supported'
    q=reissue(p,lambda e:e['market'].update(risk_version='second-gate-observed-risk-v1'))
    assert audit_claim(q,c)['reason_code']=='risk_basis_unverified'


def test_cli_refuses_to_overwrite_own_passport(tmp_path):
    import os
    bundle=tmp_path/'passport.json'
    bundle.write_text(json.dumps(load_demo('entry')))
    original=bundle.read_bytes()
    def run(out):
        return subprocess.run([sys.executable,'-m','moonlit_sdk','audit-claim',str(bundle),
            '--ticker','DEMO-A','--as-of',DAY,'--metric','depth126','--op','ge',
            '--threshold','0.20','--unit','fraction','--basis','adj_close_peak126','--json',str(out)],
            capture_output=True,text=True)
    assert run(bundle).returncode!=0 and bundle.read_bytes()==original
    alias=tmp_path/'hardlink.json'
    os.link(bundle,alias)
    assert run(alias).returncode!=0 and bundle.read_bytes()==original


def test_malformed_version_metadata_fails_closed():
    p=load_demo('entry')
    for altered in (['second-gate-evidence-v3'],{},123):
        with pytest.raises(VerificationError,match='Unsupported evidence schema'):
            reissue(p,lambda e:e.update(version=altered))
        q=deepcopy(p);q['evidence']['version']=altered
        a=audit_claim(q,claim())
        assert a['status']=='unknown' and a['observation'] is None
        q=reissue(p,lambda e:e['market'].update(version=altered))
        a=audit_claim(q,claim())
        assert a['status']=='unknown' and a['observation'] is None


def test_explicit_scope_contradictions_fail_closed():
    p=load_demo('entry')
    q=reissue(p,lambda e:e['market'].update(history_sessions=1))
    assert audit_claim(q,claim())['reason_code']=='history_scope_mismatch'
    def wrong_currency(e):
        fake_offline_receipts(e)
        e['source_receipts'][0]['currency']='HKD'
    q=reissue(p,wrong_currency,mode='offline_replay')
    assert audit_claim(q,claim())['reason_code']=='source_receipt_missing'
    def wrong_count(e):
        fake_offline_receipts(e)
        e['source_receipts'][0]['observations']=1
    q=reissue(p,wrong_count,mode='offline_replay')
    assert audit_claim(q,claim())['reason_code']=='source_receipt_missing'


def test_archived_parent_receipt_backward_compatible():
    p=Path(__file__).resolve().parent/'fixtures'/'archived-v2-entry.json'
    old=json.loads(p.read_text())
    assert old['evidence']['version']=='second-gate-evidence-v2'
    a=audit_claim(old,claim())
    assert a['status']=='supported' and verify_claim_card(a,old)['status']=='claim_card_reconstructed'
    assert a['receipt_identity']['evidence_version']=='second-gate-evidence-v2'

def test_legacy_aggregate_exception_is_exact_record_only():
    p=load_demo('entry')
    assert audit_claim(p,claim())['status']=='supported'
    q=reissue(p,lambda e:e['market']['current'].update(depth126=.99),preserve_legacy=True)
    assert audit_claim(q,claim())['reason_code']=='source_receipt_missing'
    assert audit_claim(q,claim(metric_id='forward_pe',basis='provider_forward_pe_same_quote',unit='multiple'))['reason_code']=='source_receipt_missing'
    archived=json.loads((Path(__file__).parent/'fixtures'/'archived-v4-entry.json').read_text())
    a=audit_claim(archived,claim())
    assert a['status']=='supported' and verify_claim_card(a,archived)['status']=='claim_card_reconstructed'

def test_pre_role_showcase_pinned_receipt_still_reports_missing_source():
    """The immutable pre-fix showcase had unknown cards in 0.4.3.

    Exact ID compatibility must not activate new fictional price role matching
    merely because an old source happens to use the same label and basis.
    """
    from datetime import date
    from moonlit_sdk.claims import _source_receipt
    e={"ticker":"DEMO-E","research_generation":GEN,"source_receipts":[
        {"name":"Fictional daily bars","provider":"Synthetic showcase generator",
         "basis":"Generated USD native and adjusted closes","observation":DAY,
         "retrieved_at":GEN,"status":"synthetic","currency":"USD","observations":Decimal(1250)}]}
    kwargs=dict(mode="synthetic_demo",check_basis="provider · native Close / independent adjusted Close",min_count=200)
    assert _source_receipt(e,"Daily prices",date.fromisoformat(DAY),evidence_id="9942529767cb1e282c61ba4941f670941c93cde8a97bc593ba6f7e61542e87d9",**kwargs) is None
    assert _source_receipt(e,"Daily prices",date.fromisoformat(DAY),evidence_id="d2f4ba1393662999c3ec90dd98c45440af6ba2c901e3e729fdcfae2d73e21b41",**kwargs) is not None
