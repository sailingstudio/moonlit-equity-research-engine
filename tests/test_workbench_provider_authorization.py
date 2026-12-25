"""First-use process-scoped provider permission, without Yahoo/network traffic."""
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from server import moonlit_main as main,agent_api
from server.local_policy import WorkbenchProviderAuthorization,provider_enabled
from server.moonlit_refresh import SequentialWatchlistResearchRefresher

BASE="http://127.0.0.1:8765"
CONFIG="/api/preview/config"
AUTH="/api/preview/provider-authorization"
SAME={"Origin":BASE,"Sec-Fetch-Site":"same-origin"}

@pytest.fixture
def local(monkeypatch,tmp_path):
    monkeypatch.delenv("MOONLIT_ENABLE_PROVIDER_READS",raising=False)
    monkeypatch.delenv("MOONLIT_ENABLE_RESEARCH_HISTORY",raising=False)
    monkeypatch.delenv("MOONLIT_ENABLE_FULL_DETAIL",raising=False)
    monkeypatch.setattr(main,"BASE_DIR",tmp_path)
    monkeypatch.setattr(main,"watchlist_research_refresher",SequentialWatchlistResearchRefresher(tmp_path))
    monkeypatch.setattr(main,"workbench_provider_authorization",WorkbenchProviderAuthorization())
    return TestClient(main.app,base_url=BASE)

def test_first_use_enables_workbench_only_without_provider_reads(local,tmp_path):
    with patch.object(main,"research_payload") as research,patch.object(main,"timing_payload") as timing,patch.object(main,"intraday_price_payload") as intraday,patch.object(main,"valuation_payload") as valuation,patch.object(main,"search_securities") as search,patch.object(main.watchlist_research_refresher,"enqueue") as enqueue:
        cfg=local.get(CONFIG,headers={"Sec-Fetch-Site":"same-origin"})
        assert cfg.status_code==200 and cfg.headers["Cache-Control"]=="no-store"
        body=cfg.json();token=body["provider_authorization_token"]
        assert body["provider_authorization_source"]=="none" and not body["provider_reads_enabled"] and len(token)>=32
        assert local.get("/api/watchlist").json()["evidence"]==[]
        assert local.get("/api/demo-workbench/showcase").status_code==200
        assert local.get("/api/moonlit/search?q=TSM").status_code==403
        assert local.get("/api/research/TSM/timing").status_code==403
        r=local.post(AUTH,headers=SAME,json={"acknowledge_provider_rights":True,"csrf_token":token})
        assert r.status_code==200 and r.headers["Cache-Control"]=="no-store"
        assert r.json()["provider_reads_enabled"] is True and r.json()["provider_authorization_source"]=="workbench"
        assert r.json()["provider_authorization_token"] is None
        assert local.get(CONFIG).json()==r.json()
        assert local.get("/api/watchlist").json()["evidence"]==[]
        assert local.post("/api/moonlit/watchlist/refresh?automatic=true").status_code==400
        assert local.post(AUTH,headers=SAME,json={"acknowledge_provider_rights":True,"csrf_token":token}).status_code==403
        assert not provider_enabled()
        with patch.object(agent_api,"timing_payload") as agent_reader:
            agent=TestClient(agent_api.app,base_url=BASE)
            assert agent.get("/api/capabilities").json()["provider_read_enabled"] is False
            assert agent.get("/api/research/TSM/timing").status_code==403
            agent_reader.assert_not_called()
        for call in (research,timing,intraday,valuation,search,enqueue):call.assert_not_called()
        assert not (tmp_path/"data"/"moonlit.db").exists()
        # A later intentional search uses the now-authorized Workbench route.
        search.return_value=[{"symbol":"TSM","name":"Test","exchange":"NYSE","quote_type":"EQUITY"}]
        assert local.get("/api/moonlit/search?q=TSM").status_code==200
        search.assert_called_once_with("TSM")

@pytest.mark.parametrize("headers",[
    {}, {"Origin":"https://evil.invalid"}, {"Origin":"http://127.0.0.1:5173","Sec-Fetch-Site":"same-site"},
    {"Origin":"http://localhost:8765","Sec-Fetch-Site":"same-site"}, {"Origin":BASE,"Sec-Fetch-Site":"cross-site"},
    {"Origin":BASE,"Sec-Fetch-Site":"same-site"}, {"Origin":"null"}, {"Origin":BASE+"/path"},
])
def test_cross_origin_or_missing_origin_never_grants(local,headers):
    token=local.get(CONFIG).json()["provider_authorization_token"]
    resp=local.post(AUTH,headers=headers,json={"acknowledge_provider_rights":True,"csrf_token":token})
    assert resp.status_code==403
    assert resp.headers["Cache-Control"]=="no-store"
    assert local.get(CONFIG).json()["provider_authorization_source"]=="none"

def test_development_origin_does_not_receive_token(local):
    r=local.get(CONFIG,headers={"Origin":"http://127.0.0.1:5173","Sec-Fetch-Site":"same-site"})
    assert r.status_code==200 and r.json()["provider_authorization_token"] is None
    r=local.get(CONFIG,headers={"Origin":"https://evil.invalid","Sec-Fetch-Site":"cross-site"})
    assert r.status_code==403

def test_invalid_acknowledgement_token_and_body_fail_closed(local):
    token=local.get(CONFIG).json()["provider_authorization_token"]
    malformed=[{},{"acknowledge_provider_rights":False,"csrf_token":token},
        {"acknowledge_provider_rights":"true","csrf_token":token},
        {"acknowledge_provider_rights":1,"csrf_token":token},
        {"acknowledge_provider_rights":True,"csrf_token":"wrong"},
        {"acknowledge_provider_rights":True,"csrf_token":"é"},
        {"acknowledge_provider_rights":True,"csrf_token":token,"unexpected":True}]
    for payload in malformed:
        r=local.post(AUTH,headers=SAME,json=payload)
        assert r.status_code in (403,422) and r.headers["Cache-Control"]=="no-store"
        assert local.get(CONFIG).json()["provider_authorization_source"]=="none"
    # Invalid attempts never turn token into implicit approval.
    assert local.post(AUTH,headers=SAME,json={"acknowledge_provider_rights":True,"csrf_token":token}).status_code==200

def test_environment_opt_in_and_restart_are_independent(local,monkeypatch):
    cfg=local.get(CONFIG).json();token=cfg["provider_authorization_token"]
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    cfg=local.get(CONFIG).json()
    assert cfg["provider_authorization_source"]=="environment" and cfg["provider_authorization_token"] is None
    assert local.post(AUTH,headers=SAME,json={"acknowledge_provider_rights":True,"csrf_token":token}).status_code==403
    monkeypatch.delenv("MOONLIT_ENABLE_PROVIDER_READS")
    assert local.get(CONFIG).json()["provider_authorization_source"]=="none"
    assert local.post(AUTH,headers=SAME,json={"acknowledge_provider_rights":True,"csrf_token":token}).status_code==200
    # Fresh process state is disabled and rotates the CSRF token.
    monkeypatch.setattr(main,"workbench_provider_authorization",WorkbenchProviderAuthorization())
    restart=local.get(CONFIG).json()
    assert restart["provider_authorization_source"]=="none" and restart["provider_authorization_token"]!=token
    assert local.post(AUTH,headers=SAME,json={"acknowledge_provider_rights":True,"csrf_token":token}).status_code==403

def test_token_is_single_use_under_concurrent_attempts(monkeypatch):
    monkeypatch.delenv("MOONLIT_ENABLE_PROVIDER_READS",raising=False)
    auth=WorkbenchProviderAuthorization();token=auth.csrf_token()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda _:auth.grant(token,True),range(8)))
    assert results.count(True)==1 and auth.source()=="workbench" and auth.csrf_token() is None
