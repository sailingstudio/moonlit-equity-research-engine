"""Interactive product does not mutate historical research journals."""
import asyncio
from unittest.mock import patch
from fastapi.testclient import TestClient
from server import moonlit_main
from server.moonlit_refresh import SequentialWatchlistResearchRefresher
from src.model_identity import model_identity
from src.evidence_store import load_latest_research_evidence

def fixture():
    identity=model_identity(period="5y",instrument_scope="full_equity")
    row={"Ticker":"TEST","market_as_of":"2026-12-24","computed_at":"2026-12-25T01:00:00+00:00","analysis_status":"complete",**identity}
    payload={"ticker":"TEST","as_of":"2026-12-24","data_spine":{"market_status":"current","completed_market_date":"2026-12-24","sources":[]},"model_identity":identity,"price_history":[{"date":"2026-12-24"}]}
    return payload,row

def archives(path):
    return [path/"data"/"moonlit_forward.sqlite3", path/"data"/"moonlit_risk_forward.sqlite3"]

def test_interactive_research_does_not_create_journals(tmp_path,monkeypatch):
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    monkeypatch.setenv("MOONLIT_ENABLE_RESEARCH_HISTORY","1")
    monkeypatch.setattr(moonlit_main,"watchlist_research_refresher",SequentialWatchlistResearchRefresher(tmp_path))
    p,row=fixture()
    with patch.object(moonlit_main,"BASE_DIR",tmp_path),patch.object(moonlit_main,"research_payload",return_value=p),patch.object(moonlit_main,"revalidate_market_date",side_effect=lambda x:x),patch.object(moonlit_main,"research_evidence_row",return_value=row):
        res=TestClient(moonlit_main.app,base_url="http://127.0.0.1").get("/api/research/TEST")
    assert res.status_code==200
    assert "forward_capture" not in res.json() and "risk_forward_capture" not in res.json()
    assert not any(x.exists() for x in archives(tmp_path))
    assert not load_latest_research_evidence(tmp_path,["TEST"]).empty

def test_watchlist_refresh_preserves_archives(tmp_path):
    (tmp_path/"data").mkdir()
    for path in archives(tmp_path):path.write_bytes(b"private archive sentinel")
    before={p:p.read_bytes() for p in archives(tmp_path)}
    data,row=fixture()
    async def run():
        sh=SequentialWatchlistResearchRefresher(tmp_path);await sh.start()
        try:
            with patch("server.moonlit_refresh.research_payload",return_value=data),patch("server.moonlit_refresh.revalidate_market_date",side_effect=lambda x:x),patch("server.moonlit_refresh.research_evidence_row",return_value=row):
                await sh.enqueue(["TEST"])
                await asyncio.wait_for(sh.queue.join(),3)
                assert sh.status()["jobs"][0]["status"]=="complete"
        finally:await sh.stop()
    asyncio.run(run())
    assert all(p.read_bytes()==content for p,content in before.items())

def test_removed_routes(monkeypatch):
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    c=TestClient(moonlit_main.app,base_url="http://127.0.0.1")
    for path in ["/api/alsa/search?q=MSFT","/api/alsa/watchlist/refresh","/api/research/TEST/moonly","/api/research/TEST/case-lab","/api/research/TEST/risk-forward","/api/research/TEST/trajectory"]:
        assert c.get(path).status_code==404,path
    assert c.post("/api/alsa/kismet/discover",json={}).status_code in (404,405)

def test_watchlist_stale_market_withholds_independent_metrics(tmp_path,monkeypatch):
    from src.data_provider import add_to_watchlist
    from src.evidence_store import normalize_research_frame,save_research_evidence
    monkeypatch.setattr(moonlit_main,"BASE_DIR",tmp_path)
    monkeypatch.setattr(moonlit_main,"watchlist_research_refresher",SequentialWatchlistResearchRefresher(tmp_path))
    monkeypatch.setenv("MOONLIT_ENABLE_RESEARCH_HISTORY","1")
    monkeypatch.delenv("MOONLIT_ENABLE_PROVIDER_READS",raising=False)
    add_to_watchlist(tmp_path,"TEST","Test")
    _,row=fixture()
    row.update(market_data_status="current",completed_market_date="2026-12-24",exchange_timezone="America/New_York",
               depth126=.23,rsi14=35.,return20=.1,spy_excess20=.05,risk_grade="R2",timing_state="early_repair",quadrant="A")
    assert save_research_evidence(tmp_path,normalize_research_frame([row]))
    database=tmp_path/"data"/"moonlit.db"
    before=database.read_bytes()
    with patch.object(moonlit_main,"latest_daily_volume_context",return_value={"expected_completed_date":"2026-12-28"}):
        c=TestClient(moonlit_main.app,base_url="http://127.0.0.1")
        result=c.get("/api/watchlist")
        assert result.status_code==200
        evidence=result.json()["evidence"][0]
        assert evidence["market_data_status"]=="behind"
        for k in ("timing_state","risk_grade","depth126","rsi14","return20","spy_excess20","quadrant"):
            assert evidence[k] is None
        assert database.read_bytes()==before
    saved=load_latest_research_evidence(tmp_path,["TEST"]).iloc[0]
    assert saved["risk_grade"]=="R2" and saved["depth126"]==.23

def test_default_history_disabled_keeps_only_ephemeral_latest_and_no_database(tmp_path,monkeypatch):
    from src.data_provider import add_to_watchlist
    monkeypatch.delenv("MOONLIT_ENABLE_RESEARCH_HISTORY",raising=False)
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    monkeypatch.setattr(moonlit_main,"BASE_DIR",tmp_path)
    manager=SequentialWatchlistResearchRefresher(tmp_path)
    monkeypatch.setattr(moonlit_main,"watchlist_research_refresher",manager)
    p,row=fixture()
    add_to_watchlist(tmp_path,"TEST")
    c=TestClient(moonlit_main.app,base_url="http://127.0.0.1")
    with patch.object(moonlit_main,"research_payload",return_value=p),patch.object(moonlit_main,"revalidate_market_date",side_effect=lambda x:x),patch.object(moonlit_main,"research_evidence_row",return_value=row):
        res=c.get("/api/research/TEST")
    assert res.status_code==200 and res.json()==p and res.headers["Cache-Control"]=="no-store"
    assert c.get("/api/watchlist").json()["evidence"][0]["Ticker"]=="TEST"
    assert c.get("/api/research/TEST/history").json()=={"ticker":"TEST","records":[],"research_history_enabled":False}
    assert not (tmp_path/"data"/"moonlit.db").exists()
    assert c.get("/api/preview/config").json()["research_history_enabled"] is False
    assert SequentialWatchlistResearchRefresher(tmp_path).latest_evidence(["TEST"]).empty

def test_opt_out_does_not_open_or_delete_existing_history(tmp_path,monkeypatch):
    from src.evidence_store import normalize_research_frame,save_research_evidence
    _,row=fixture();assert save_research_evidence(tmp_path,normalize_research_frame([row]))
    database=tmp_path/"data"/"moonlit.db";before=database.read_bytes()
    monkeypatch.delenv("MOONLIT_ENABLE_RESEARCH_HISTORY",raising=False)
    monkeypatch.setattr(moonlit_main,"BASE_DIR",tmp_path)
    monkeypatch.setattr(moonlit_main,"watchlist_research_refresher",SequentialWatchlistResearchRefresher(tmp_path))
    with patch("server.moonlit_refresh.load_latest_research_evidence") as load,patch.object(moonlit_main,"load_research_evidence_history") as hist:
        c=TestClient(moonlit_main.app,base_url="http://127.0.0.1")
        assert c.get("/api/watchlist").json()["evidence"]==[]
        assert c.get("/api/research/TEST/history").json()["records"]==[]
        load.assert_not_called();hist.assert_not_called()
    assert database.read_bytes()==before

def test_owner_only_new_and_used_state_on_posix(tmp_path):
    import os
    from src.evidence_store import normalize_research_frame,save_research_evidence
    from src.data_provider import add_to_watchlist
    if os.name!="posix":return
    _,row=fixture();add_to_watchlist(tmp_path,"TEST")
    assert save_research_evidence(tmp_path,normalize_research_frame([row]))
    directory=tmp_path/"data";database=directory/"moonlit.db";watch=directory/"watchlist.csv"
    assert directory.stat().st_mode&0o777==0o700
    assert database.stat().st_mode&0o777==watch.stat().st_mode&0o777==0o600
    directory.chmod(0o755);database.chmod(0o644);watch.chmod(0o644)
    add_to_watchlist(tmp_path,"TEST");load_latest_research_evidence(tmp_path,["TEST"])
    assert directory.stat().st_mode&0o777==0o700
    assert database.stat().st_mode&0o777==watch.stat().st_mode&0o777==0o600
