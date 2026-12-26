import json,sys,subprocess
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import pytest
from moonlit_sdk import invoke_tool, tool_manifest, load_demo, audit_claim, Claim, verify_bundle, verify_source
from moonlit_sdk import agent_tools

CLAIM={'ticker':'DEMO-A','as_of':'2026-12-24','metric_id':'depth126','operator':'ge','threshold':'0.20','unit':'fraction','basis':'adj_close_peak126'}


def test_manifest_offline_and_explicit_provider_boundary():
    m=tool_manifest(); assert [x['name'] for x in m['tools']]==['moonlit_demo','moonlit_metric_specs','moonlit_audit_claim']
    live=tool_manifest(allow_provider_read=True); assert live['tools'][-1]['name']=='moonlit_read_security'
    assert 'base_url' not in live['tools'][-1]['input_schema']['properties']
    assert live['tools'][-1]['input_schema']['properties']['detail']['enum']==['core']
    assert tool_manifest(allow_provider_read=True,allow_full_detail=True)['tools'][-1]['input_schema']['properties']['detail']['enum']==['core','full']
    assert all(x['input_schema']['additionalProperties'] is False for x in live['tools'])
    with patch.object(agent_tools,'read_security') as r:
        out=invoke_tool('moonlit_read_security',{'ticker':'MSFT'})
        assert out['code']=='provider_read_disabled';r.assert_not_called()
        for args in ({'ticker':'MSFT','base_url':'https://untrusted.invalid'}, {'ticker':'..'}, {'ticker':'DEMO-A'}, {'ticker':'MSFT','generation':[]}, {'ticker':'MSFT','expected_session':'2026-12-99'}):
            assert invoke_tool('moonlit_read_security',args,allow_provider_read=True)['status']=='error'
        assert invoke_tool('moonlit_read_security',{'ticker':'MSFT','detail':'full'},allow_provider_read=True)['code']=='full_detail_disabled'
        r.assert_not_called()

@pytest.mark.parametrize('case',['entry','downside','upside','missing'])
def test_demo_passport_parity_and_fixture_identity(case):
    with patch.object(agent_tools,'read_security') as r:
        out=invoke_tool('moonlit_demo',{'case':case});r.assert_not_called()
    assert out['passport_bundle']==load_demo(case)
    assert out['identity']==verify_bundle(out['passport_bundle'])
    assert verify_source(out['passport_bundle'],Path(__file__).resolve().parents[1])['status']=='selected_source_matches'
    assert out['status']==('unknown' if case=='missing' else 'ok')
    assert out['forecast_status']=='not_established'


def test_claim_parity_unknown_not_false_and_no_file_path():
    p=load_demo('entry');args={'passport_bundle':p,'claim':CLAIM}
    result=invoke_tool('moonlit_audit_claim',args)
    assert result['card']==audit_claim(p,Claim.from_mapping(CLAIM)) and result['claim_status']=='supported'
    out=invoke_tool('moonlit_audit_claim',{'passport_bundle':p,'claim':{**CLAIM,'threshold':'0.99'}});assert out['claim_status']=='refuted' and out['status']=='ok'
    stale=invoke_tool('moonlit_audit_claim',{'passport_bundle':p,'claim':{**CLAIM,'as_of':'2026-12-23'}});assert stale['claim_status']=='unknown' and stale['status']=='unknown'
    changed=deepcopy(p);changed['evidence']['market']['current']['depth126']=.99
    tamper=invoke_tool('moonlit_audit_claim',{'passport_bundle':changed,'claim':CLAIM}); assert tamper['claim_status']=='unknown'
    assert invoke_tool('moonlit_audit_claim',{'passport_bundle':'/etc/passwd','claim':CLAIM})['status']=='error'
    assert invoke_tool('moonlit_demo',{'case':'entry','path':'/etc/passwd'})['status']=='error'


def test_provider_error_no_retry_and_synthetic_mode_refused():
    for status,code in [(409,'generation_conflict'),(429,'provider_limited'),(403,'provider_or_access_disabled'),(502,'service_unavailable')]:
        with patch.object(agent_tools,'read_security',side_effect=HTTPError('http://127.0.0.1',status,'Test',None,None)) as r:
            out=invoke_tool('moonlit_read_security',{'ticker':'MSFT'},allow_provider_read=True)
            assert out['status']=='error' and out['code']==code;r.assert_called_once()
    with patch.object(agent_tools,'read_security',return_value=load_demo('entry')) as r:
        out=invoke_tool('moonlit_read_security',{'ticker':'MSFT'},allow_provider_read=True,base_url='http://127.0.0.1:8888')
        assert out['code']=='wrong_data_mode' and 'passport_bundle' not in out;r.assert_called_once()


def test_cli_json_only_and_bounded():
    def run(x,tool='moonlit_demo'):
        p=subprocess.run([sys.executable,'-m','moonlit_sdk','invoke',tool],input=x,capture_output=True,timeout=30)
        return p.returncode,json.loads(p.stdout)
    code,out=run(b'{"case":"entry"}');assert not code and out==invoke_tool('moonlit_demo',{'case':'entry'})
    code,out=run(b'{"case":"missing"}');assert not code and out['status']=='unknown'
    for wrong in (b'{"case":"entry","case":"missing"}',b'{"case":NaN}',b'['):
        code,out=run(wrong);assert code==1 and out['code']=='invalid_json_or_bound'
    code,out=run(b'{"ticker":"MSFT"}','moonlit_read_security');assert code==1 and out['code']=='provider_read_disabled'


def test_optional_stdio_mcp_parity():
    pytest.importorskip('mcp')
    import anyio
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    async def test():
        with anyio.fail_after(30):
            async with stdio_client(StdioServerParameters(command=sys.executable,args=['-m','moonlit_sdk.mcp_stdio'])) as (r,w):
                async with ClientSession(r,w) as c:
                    init=await c.initialize(); assert init.serverInfo.name=='Moonlit'
                    t=await c.list_tools();assert {x.name for x in t.tools}=={x['name'] for x in tool_manifest()['tools']}
                    for case in ('entry','missing','showcase'):
                        result=await c.call_tool('moonlit_demo',{'case':case})
                        assert not result.isError and result.structuredContent==invoke_tool('moonlit_demo',{'case':case})
                    result=await c.call_tool('moonlit_audit_claim',{'passport_bundle':load_demo('entry'),'claim':CLAIM})
                    assert result.structuredContent==invoke_tool('moonlit_audit_claim',{'passport_bundle':load_demo('entry'),'claim':CLAIM})
                    assert len(result.content[0].text)<10000
                    blocked=await c.call_tool('moonlit_read_security',{'ticker':'MSFT'})
                    assert blocked.isError
    anyio.run(test)
