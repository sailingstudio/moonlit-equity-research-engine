from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from server import moonlit_main

class TestStaticReleaseSafety(TestCase):
    def test_only_serve_expected_root_including_symlinks(self):
        with TemporaryDirectory() as d:
            root=Path(d);dist=root/"dist";dist.mkdir()
            (dist/"index.html").write_text("SPA INDEX")
            (dist/"asset.js").write_text("VALID ASSET")
            (root/"outside-sentinel.txt").write_text("BENIGN OUTSIDE")
            (dist/"link.txt").symlink_to(root/"outside-sentinel.txt")
            with patch.object(moonlit_main,"WEB_DIST",dist):
                c=TestClient(moonlit_main.app,base_url="http://127.0.0.1")
                self.assertEqual(c.get("/asset.js").text,"VALID ASSET")
                self.assertEqual(c.get("/research/DEMO").text,"SPA INDEX")
                self.assertEqual(c.get("/api/not-a-route").status_code,404)
                for url in ("/%2e%2e/outside-sentinel.txt","/..%2Foutside-sentinel.txt","/%2e%2e%2foutside-sentinel.txt","/%252e%252e%252foutside-sentinel.txt","/link.txt"):
                    r=c.get(url)
                    self.assertEqual(r.status_code,404,url)
                    self.assertNotIn("BENIGN OUTSIDE",r.text)
    def test_health_never_discloses_watchlist_or_jobs(self):
        with patch.object(moonlit_main.watchlist_research_refresher,"status",return_value={"pending":["PRIVATE_TEST"]}):
            r=TestClient(moonlit_main.app,base_url="http://127.0.0.1").get("/api/health")
            self.assertEqual(r.json(),{"status":"ok","service":"Moonlit"})
    def test_concurrent_single_process_watchlist_edits_preserve_every_symbol(self):
        from src.data_provider import add_to_watchlist, load_watchlist, remove_from_watchlist
        with TemporaryDirectory() as d:
            root=Path(d); tickers=[f"TEST{i}" for i in range(20)]
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(lambda t:add_to_watchlist(root,t),tickers))
            self.assertTrue(set(tickers) <= set(load_watchlist(root).ticker))
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(lambda t:remove_from_watchlist(root,t),tickers[::2]))
            current=set(load_watchlist(root).ticker)
            self.assertTrue(set(tickers[1::2]) <= current)
            self.assertTrue(set(tickers[::2]).isdisjoint(current))
            self.assertEqual(list((root/"data").glob(".watchlist-*.tmp")),[])
    def test_single_letter_security_search_returns_exact_only(self):
        from server import security_search
        fake=type("SearchResult",(),{"quotes":[{"symbol":"FORD","exchange":"NMS","quoteType":"EQUITY"},{"symbol":"F","exchange":"NYQ","quoteType":"EQUITY","longname":"Ford"}]})()
        with patch.object(security_search.yf,"Search",return_value=fake) as search:
            self.assertEqual([x["symbol"] for x in security_search.search_securities("f")],["F"])
            self.assertFalse(search.call_args.kwargs["enable_fuzzy_query"])
        with patch.object(security_search.yf,"Search",return_value=fake) as search:
            self.assertEqual(security_search.search_securities("!"),[])
            search.assert_not_called()
    def test_container_excludes_research_and_private_runtime_data(self):
        root=Path(__file__).resolve().parents[1]
        lines=(root/"Dockerfile").read_text().splitlines()
        for p in ("research/moonly-engine/results.json","research/moonlit-case-lab/results.json"):
            self.assertNotIn(f"COPY {p} ./{p}",lines)
        self.assertFalse(any(l.startswith("COPY research") for l in lines))
        self.assertFalse(any(l.startswith("COPY data") for l in lines))
        ignore=(root/".dockerignore").read_text()
        for pat in ("research","research-data","data",".env","**/*.sqlite3","**/*.db"):
            self.assertIn(pat,ignore)
