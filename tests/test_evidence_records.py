import json, subprocess, sys
from copy import deepcopy
import pytest
from moonlit_sdk import verify_bundle, load_demo, VerificationError
from moonlit_sdk.client import summarize
from moonlit_sdk.passport import canonical
from scripts.build_moonlit_demo import build_demo

@pytest.mark.parametrize('case',['entry','downside','upside','missing'])
def test_demo_offline_integrity(case):
    p=load_demo(case);v=verify_bundle(p)
    assert v['data_mode']=='synthetic_demo'
    assert v['ticker'].startswith('DEMO-') and 'FICTIONAL DEMO' in summarize(p)
    assert p['evidence']['forecast_status']=='not_established'
    assert p['evidence']['historical_risk']['status']=='unavailable'
    assert p['evidence']['risk_intelligence']['status']=='unavailable'
    fresh=build_demo(case)
    # Recipe replay can differ in manifest dependency versions across environments;
    # all selected and core values must still match with pinned engine dependencies.
    def compare(a,b):
        if isinstance(a,float):
            assert a==pytest.approx(b,rel=1e-10,abs=1e-12)
        elif isinstance(a,dict):
            assert a.keys()==b.keys()
            for k in a:
                if k not in ('evidence_id','core_evidence_id'):compare(a[k],b[k])
        elif isinstance(a,list):
            assert len(a)==len(b)
            for x,y in zip(a,b):compare(x,y)
        else: assert a==b
    compare(fresh['evidence'],p['evidence'])
    compare(fresh['briefs'],p['briefs'])

@pytest.mark.parametrize('mutate',[
    lambda p:p['evidence'].update(ticker='BAD'),
    lambda p:p['evidence'].update(forecast_status='established'),
    lambda p:p['passport']['canonical'].update(core='{}'),
    lambda p:p['passport']['manifest'].update(data_mode='live_provider'),
    lambda p:p['passport'].update(manifest_sha256='0'*64),
    lambda p:p['briefs']['entry'].update(context='upside'),
    lambda p:p['brief'].update(label='BUY'),
    lambda p:p['factor_registry'].update(timing_score=.9),
    lambda p:p.pop('passport'),
])
def test_tampering_is_rejected(mutate):
    p=deepcopy(load_demo('entry'));mutate(p)
    with pytest.raises(VerificationError):verify_bundle(p)

def test_all_contexts_are_verified_without_a_new_passport():
    p=load_demo('entry');v=verify_bundle(p)
    for context in p['briefs']:
        q={**p,'brief':p['briefs'][context]}
        assert verify_bundle(q)==v


def test_browser_numeric_roundtrip_if_node_available():
    import shutil
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable')
    p=load_demo('entry')
    raw=subprocess.check_output([node,'-e','let s="";process.stdin.on("data",x=>s+=x);process.stdin.on("end",()=>console.log(JSON.stringify(JSON.parse(s))))'],input=json.dumps(p).encode())
    assert verify_bundle(json.loads(raw))['evidence_id']==p['evidence']['evidence_id']


def test_cli_writes_and_verifies(tmp_path):
    out=tmp_path/'fixture.json'
    p=subprocess.run([sys.executable,'-m','moonlit_sdk','demo','missing','--json',str(out)],capture_output=True,text=True)
    assert p.returncode==0 and 'FICTIONAL DEMO' in p.stdout and 'Unavailable' in p.stdout
    v=subprocess.run([sys.executable,'-m','moonlit_sdk','verify',str(out)],capture_output=True,text=True)
    assert v.returncode==0 and json.loads(v.stdout)['status']=='integrity_verified'
    out.write_text('{}')
    assert subprocess.run([sys.executable,'-m','moonlit_sdk','verify',str(out)],capture_output=True).returncode!=0


def test_read_only_sdk_over_loopback():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from urllib.parse import urlparse,parse_qs
    from moonlit_sdk import read_security
    bundle=load_demo('entry')
    requests=[]
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            loc=urlparse(self.path);q=parse_qs(loc.query);requests.append((loc.path,q))
            self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers()
            selected={**bundle,'brief':bundle['briefs'][q['context'][0]]}
            self.wfile.write(json.dumps(selected).encode())
        def log_message(self,*a):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    t=Thread(target=server.serve_forever,daemon=True);t.start()
    try:
        base=f'http://127.0.0.1:{server.server_port}'
        result=read_security('demo-a',context='upside',base_url=base,generation=bundle['evidence']['research_generation'])
        assert verify_bundle(result)['status']=='integrity_verified'
        assert requests[0][0]=='/api/research/DEMO-A/timing'
        assert requests[0][1]['generation']==[bundle['evidence']['research_generation']]
        with pytest.raises(VerificationError): read_security('DEMO-B',base_url=base)
        with pytest.raises(VerificationError): read_security('DEMO-A',base_url=base,generation='wrong')
        with pytest.raises(ValueError): read_security('DEMO-A',context='buy',base_url=base)
    finally:
        server.shutdown();server.server_close();t.join()


def test_full_http_passport_normalizes_model_reference_tuples(monkeypatch):
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    from fastapi.testclient import TestClient
    from server.moonlit_main import app
    from server import research_evidence_service as service
    from scripts.build_moonlit_demo import demo_payload
    p=demo_payload('entry')
    p['ticker']='TEST'; p['valuation_target']['ticker']='TEST'
    monkeypatch.setattr(service,'research_payload',lambda _:deepcopy(p))
    monkeypatch.setattr(service,'revalidate_market_date',lambda p:p)
    monkeypatch.setattr(service,'relative_for_snapshot',lambda *a:None)
    monkeypatch.setattr(service,'valuation_for_snapshot',lambda *a:None)
    monkeypatch.setattr(service,'_filed',lambda *a:None)
    monkeypatch.setattr(service,'business_model_for_snapshot',lambda *_:{'ticker':p['ticker'],'as_of':p['data_spine']['completed_market_date'],'research_generation':p['fetched_at'],'status':'partial','reference':{'peers':('DEMO-B','DEMO-C')}})
    client=TestClient(app,base_url="http://127.0.0.1")
    core=client.get('/api/research/TEST/timing').json()
    r=client.get('/api/research/TEST/timing?detail=full&context=upside')
    assert r.status_code==200
    result=r.json()
    assert verify_bundle(result)['core_evidence_id']==verify_bundle(core)['core_evidence_id']
    assert result['evidence']['business_model']['reference']['peers']==['DEMO-B','DEMO-C']


def test_full_receipt_rejects_rehashed_changed_base_valuation():
    from scripts.build_moonlit_demo import demo_payload
    from src.research_evidence import build_evidence,brief,CONTEXTS,_hash
    from src.evidence_registry import registry
    from server.evidence_passport import attach_passport
    p=demo_payload('entry');core=build_evidence(p);full=build_evidence(p,detail_requested=True)
    full['valuation']['forward_pe']=999.0
    full['evidence_id']=_hash({k:v for k,v in full.items() if k!='evidence_id'})
    with pytest.raises(VerificationError,match='Base valuation fact changed'):
        attach_passport(full,core,{c:brief(full,c) for c in CONTEXTS},registry())


def test_filed_receipt_rejects_future_or_wrong_company():
    from scripts.build_moonlit_demo import demo_payload
    from src.research_evidence import build_evidence
    p=demo_payload('entry');d=p['data_spine']['completed_market_date']
    f={'ticker':p['ticker'],'research_generation':p['fetched_at'],'as_of':d,'status':'observed','max_filed':'2026-12-23','metrics':{'fcf_margin':.1}}
    assert build_evidence(p,detail_requested=True,filed=f)['filed_context']['status']=='observed'
    for wrong in ({'ticker':'BAD'},{'max_filed':d},{'research_generation':'wrong'},{'max_filed':None}):
        e=build_evidence(p,detail_requested=True,filed={**f,**wrong})
        assert e['filed_context']['status']=='unavailable' and 'metrics' not in e['filed_context']


def test_sdk_refuses_redirect_to_another_location():
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    from threading import Thread
    from urllib.error import HTTPError
    from moonlit_sdk import read_security
    requests=[]
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path);self.send_response(302);self.send_header('Location','/other-endpoint');self.end_headers()
        def log_message(self,*a):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);t=Thread(target=server.serve_forever,daemon=True);t.start()
    try:
        with pytest.raises(HTTPError):read_security('DEMO-A',base_url=f'http://127.0.0.1:{server.server_port}')
        assert len(requests)==1
    finally:server.shutdown();server.server_close();t.join()


def test_source_receipt_matches_checkout_and_detects_missing(tmp_path):
    from moonlit_sdk import verify_source
    from scripts.build_moonlit_demo import build_demo
    from pathlib import Path
    # Generated from the current source, not a possibly older committed fixture.
    p=build_demo('entry')
    assert verify_source(p,Path(__file__).resolve().parents[1])['status']=='selected_source_matches'
    assert verify_source(p,tmp_path)['status']=='selected_source_differs'


def test_api_refuses_oversized_bundle_without_substitution(monkeypatch):
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    from fastapi.testclient import TestClient
    from server.moonlit_main import app
    from server import research_evidence_service as service
    p=__import__('scripts.build_moonlit_demo',fromlist=['demo_payload']).demo_payload('entry')
    p['ticker']='TEST'; p['valuation_target']['ticker']='TEST'
    monkeypatch.setattr(service,'research_payload',lambda _:deepcopy(p))
    monkeypatch.setattr(service,'revalidate_market_date',lambda p:p)
    monkeypatch.setattr(service,'MAX_BUNDLE_BYTES',1)
    r=TestClient(app,base_url="http://127.0.0.1").get('/api/research/TEST/timing')
    assert r.status_code==503 and 'safety bound' in r.json()['detail']
