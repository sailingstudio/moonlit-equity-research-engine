"""Mocked route isolation: no live data or account access."""
from unittest.mock import patch
from fastapi.testclient import TestClient
from server import agent_api as h


def test_liveness_and_no_background_or_write_routes(monkeypatch):
    monkeypatch.delenv("MOONLIT_ENABLE_PROVIDER_READS",raising=False)
    with patch.object(h, "timing_payload") as reader, TestClient(h.app,base_url="http://127.0.0.1") as client:
        assert client.get("/api/health").json() == {
            "status": "ok", "mode": "local_read_only", "provider_reads_enabled":False
        }
        for endpoint in ("/api/research/TSM", "/api/research/TSM/valuation",
                         "/api/alsa/search?q=TSM", "/api/alsa/watchlist"):
            assert client.get(endpoint).status_code == 404
        assert client.post("/api/research/TSM/timing", json={"quantity": 1}).status_code == 405
        reader.assert_not_called()


def test_single_core_read_and_generation(monkeypatch):
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    with patch.object(h, "timing_payload", return_value={"evidence": "sentinel"}) as reader, TestClient(h.app,base_url="http://127.0.0.1") as client:
        r = client.get("/api/research/TSM/timing?context=downside&detail=core&generation=generation-1")
        assert r.status_code == 200 and r.json() == {"evidence": "sentinel"}
        reader.assert_called_once_with("TSM", "downside", "core", "generation-1")


def test_bad_input_never_reads_provider(monkeypatch):
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    with patch.object(h, "timing_payload") as reader, TestClient(h.app,base_url="http://127.0.0.1") as client:
        assert client.get("/api/research/TSM/timing?detail=other").status_code == 422
        assert client.get("/api/research/TSM/timing?context=other").status_code == 422
        assert client.get("/api/research/!BAD/timing").status_code == 400
        assert client.get("/api/research/TSM/timing?generation=" + "x" * 81).status_code == 400
        reader.assert_not_called()


def test_generation_error_and_failure_no_retry(monkeypatch):
    monkeypatch.setenv("MOONLIT_ENABLE_PROVIDER_READS","1")
    with patch.object(h, "timing_payload", side_effect=h.GenerationMismatch("generation changed")) as reader, TestClient(h.app,base_url="http://127.0.0.1") as client:
        assert client.get("/api/research/TSM/timing").status_code == 409
        reader.assert_called_once()
    with patch.object(h, "timing_payload", side_effect=h.EvidenceLimitExceeded("bound")) as reader, TestClient(h.app,base_url="http://127.0.0.1") as client:
        assert client.get("/api/research/TSM/timing").status_code == 503
        reader.assert_called_once()
    with patch.object(h, "timing_payload", side_effect=RuntimeError("provider failure sentinel")) as reader, TestClient(h.app,base_url="http://127.0.0.1") as client:
        r = client.get("/api/research/TSM/timing")
        assert r.status_code == 502
        assert "provider failure sentinel" not in r.text
        reader.assert_called_once()


def test_clean_import_and_health_without_network(tmp_path):
    """Exercise import/startup separately; cover Python socket and common HTTP paths."""
    import os
    from pathlib import Path
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "HOME": str(home), "XDG_CACHE_HOME": str(home / ".cache"),
           "PYTHONPATH": str(root)}
    script = r"""
from unittest.mock import patch
from contextlib import ExitStack
from pathlib import Path
from fastapi.testclient import TestClient

def forbidden(*args, **kwargs):
    raise AssertionError("Unexpected provider/network access before a timing request")

with ExitStack() as stack:
    for name in ("socket.socket.connect", "socket.socket.connect_ex",
                 "socket.getaddrinfo", "socket.create_connection", "urllib.request.OpenerDirector.open"):
        stack.enter_context(patch(name, side_effect=forbidden))
    # These imports themselves occur with the socket guard active.
    import requests
    import curl_cffi.requests
    stack.enter_context(patch.object(requests.sessions.Session, "request", side_effect=forbidden))
    stack.enter_context(patch.object(curl_cffi.requests.Session, "request", side_effect=forbidden))
    from server import agent_api as h
    with TestClient(h.app,base_url="http://127.0.0.1") as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/research/TSM").status_code == 404
    assert not list(Path.cwd().glob("*.sqlite*"))
    assert not list(Path.cwd().glob("watchlist*"))
"""
    result = subprocess.run([sys.executable, "-c", script], env=env, cwd=tmp_path,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr[-4000:]
