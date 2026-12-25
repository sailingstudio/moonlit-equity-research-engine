from unittest.mock import patch
from fastapi.testclient import TestClient
from server import moonlit_main, agent_api
from src.data_provider import load_watchlist,add_to_watchlist,save_watchlist,DEFAULT_WATCHLIST
from moonlit_sdk import load_demo,verify_bundle,tool_manifest


def test_first_install_starter_and_existing_preserved(tmp_path):
    import pandas as pd
    expected=[{"ticker":"TSM","name":"Taiwan Semiconductor Manufacturing"},{"ticker":"ASML","name":"ASML Holding"},
              {"ticker":"AAPL","name":"Apple"},{"ticker":"PFE","name":"Pfizer"},
              {"ticker":"BN","name":"Brookfield Corporation"},{"ticker":"CRH","name":"CRH plc"}]
    assert load_watchlist(tmp_path).to_dict("records")==expected
    add_to_watchlist(tmp_path,"TEST","Test")
    assert list(load_watchlist(tmp_path).ticker)==[r["ticker"] for r in expected]+["TEST"]
    save_watchlist(tmp_path,pd.DataFrame(columns=["ticker","name"]))
    file=tmp_path/"data"/"watchlist.csv";before=file.read_bytes()
    assert load_watchlist(tmp_path).empty and file.read_bytes()==before
    save_watchlist(tmp_path,pd.DataFrame([{"ticker":"TEST","name":"Custom"}]))
    before=file.read_bytes()
    assert load_watchlist(tmp_path).to_dict("records")==[{"ticker":"TEST","name":"Custom"}]
    assert file.read_bytes()==before


def test_app_offline_default_and_no_provider_call(monkeypatch,tmp_path):
    monkeypatch.delenv('MOONLIT_ENABLE_PROVIDER_READS',raising=False);
    monkeypatch.setattr(moonlit_main,'BASE_DIR',tmp_path)
    with patch.object(moonlit_main,'timing_payload') as timing,patch.object(moonlit_main,'research_payload') as raw,patch.object(moonlit_main,'search_securities') as search,patch.object(moonlit_main,'valuation_payload') as val:
        c=TestClient(moonlit_main.app,base_url='http://127.0.0.1')
        assert c.get('/api/preview/config').json()['provider_reads_enabled'] is False
        watch=c.get('/api/watchlist').json();assert watch['items']==DEFAULT_WATCHLIST and watch['evidence']==[]
        assert not (tmp_path/'data'/'moonlit.db').exists()
        assert c.get('/api/research/MSFT/progress').status_code==200
        assert c.get('/api/research/MSFT/history').status_code==200
        for case in ['entry','downside','upside','missing']:
            assert c.get('/api/demo/'+case).json()==load_demo(case)
        for path in ['/api/research/MSFT','/api/research/MSFT/timing','/api/research/MSFT/intraday','/api/research/MSFT/valuation','/api/research/history','/api/research/progress','/api/moonlit/search?q=MSFT']:
            assert c.get(path).status_code==403,path
        assert c.post('/api/moonlit/watchlist/refresh?automatic=true').status_code==403
        assert c.post('/api/alsa/kismet/discover',json={}).status_code in (404,405)
        for m in [timing,raw,search,val]:m.assert_not_called()


def test_host_and_origin_controls(monkeypatch):
    monkeypatch.delenv('MOONLIT_ENABLE_PROVIDER_READS',raising=False)
    for app in [moonlit_main.app,agent_api.app]:
        c=TestClient(app,base_url='http://127.0.0.1:8765')
        assert c.get('/api/health').status_code==200
        assert c.get('/api/health',headers={'Host':'evil.invalid'}).status_code==403
        assert c.get('/api/health',headers={'Origin':'https://evil.invalid'}).status_code==403
        assert c.get('/api/health',headers={'Sec-Fetch-Site':'cross-site'}).status_code==403
        assert c.get('/api/health',headers={'Origin':'http://127.0.0.1:5173'}).status_code==200


def test_isolated_http_contract_and_opt_in(monkeypatch):
    monkeypatch.delenv('MOONLIT_ENABLE_PROVIDER_READS',raising=False)
    c=TestClient(agent_api.app,base_url='http://127.0.0.1:8765')
    assert c.get('/api/capabilities').json()==tool_manifest()
    schema=c.get('/openapi.json').json();assert schema['openapi'].startswith('3.1')
    assert set(schema['paths'])=={'/api/health','/api/capabilities','/api/demo/{case}','/api/research/{ticker}/timing'}
    assert c.get('/api/demo/entry').json()==load_demo()
    assert c.get('/api/watchlist').status_code==404
    with patch.object(agent_api,'timing_payload') as r:
        assert c.get('/api/research/MSFT/timing').status_code==403;r.assert_not_called()
        monkeypatch.setenv('MOONLIT_ENABLE_PROVIDER_READS','1')
        monkeypatch.delenv('MOONLIT_ENABLE_FULL_DETAIL',raising=False)
        assert c.get('/api/research/MSFT/timing?detail=full').status_code==403;r.assert_not_called()
        assert c.get('/api/capabilities').json()['provider_read_enabled'] is True
        assert c.get('/api/research/DEMO-A/timing').status_code==400;r.assert_not_called()
        r.return_value={'sentinel':True};assert c.get('/api/research/MSFT/timing').json()=={'sentinel':True};r.assert_called_once()
