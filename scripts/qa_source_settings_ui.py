"""Deterministic mocked-browser checks of source settings failure and stale search navigation.

Run after building the web app. Only the local static build and synthetic demo
fixture are served; all API responses including apparent live-mode config,
search results and errors are intercepted and mocked. No provider is contacted.
"""
import asyncio
import functools
import http.server
import json
import os
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from playwright.async_api import async_playwright,expect

root = Path(__file__).resolve().parents[1]
dist = root / "web/dist-moonlit"
audit = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path("/tmp/moonlit-source-settings-ui")
audit.mkdir(parents=True,exist_ok=True)
STARTER=[{"ticker":ticker,"name":name} for ticker,name in [
    ("TSM","Taiwan Semiconductor Manufacturing"),("ASML","ASML Holding"),("AAPL","Apple"),
    ("PFE","Pfizer"),("BN","Brookfield Corporation"),("CRH","CRH plc")]]
fixture = json.loads((root/"moonlit_sdk/fixtures/showcase.json").read_text())

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_): pass

async def run():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(dist)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    origin=f"http://127.0.0.1:{server.server_port}"
    output={}
    try:
        async with async_playwright() as pw:
            browser=await pw.chromium.launch(**({"executable_path":os.environ["MOONLIT_QA_CHROMIUM"]} if os.environ.get("MOONLIT_QA_CHROMIUM") else {}),headless=True,args=["--no-sandbox","--disable-background-networking","--disable-dev-shm-usage"])
            for width,height in [(1280,900),(390,844),(320,740)]:
                ctx=await browser.new_context(viewport={"width":width,"height":height})
                p=await ctx.new_page()
                errors=[];blocked=[];calls=[];config_ok=False;provider_on=False;history_on=False;items=STARTER;auth_source="none";authorization_attempts=0
                release=asyncio.Event();old_seen=asyncio.Event();old_done=asyncio.Event()
                p.on("pageerror",lambda e: errors.append(str(e)))
                async def route(r):
                    nonlocal provider_on,auth_source,authorization_attempts
                    def cfg():return {"provider_reads_enabled":provider_on,"mode":"mock_only","research_history_enabled":history_on,"provider_authorization_source":auth_source if provider_on else "none","provider_authorization_token":None if provider_on else "mock-local-token"}
                    raw=r.request.url;u=urlparse(raw)
                    if not raw.startswith(origin+"/"):
                        blocked.append(raw);await r.abort();return
                    if not u.path.startswith("/api/"):
                        await r.continue_();return
                    calls.append((r.request.method,u.path,u.query))
                    if u.path=="/api/preview/config":
                        if not config_ok:
                            await r.fulfill(status=503,json={"detail":"Configuration unavailable"});return
                        await r.fulfill(json=cfg());return
                    if u.path=="/api/preview/provider-authorization":
                        authorization_attempts+=1
                        assert r.request.method=="POST"
                        assert r.request.post_data_json=={"acknowledge_provider_rights":True,"csrf_token":"mock-local-token"}
                        if authorization_attempts==1:
                            await r.fulfill(status=403,json={"detail":"Mock expired token"});return
                        provider_on=True;auth_source="workbench"
                        await r.fulfill(json=cfg());return
                    if u.path=="/api/watchlist":
                        await r.fulfill(json={"items":items,"evidence":[],"research_history_enabled":history_on});return
                    if u.path=="/api/moonlit/watchlist/refresh":
                        status={"queued_count":0,"pending":[],"jobs":[],"persistent_history":history_on}
                        await r.fulfill(json={"queued":[],"status":status} if r.request.method=="POST" else status);return
                    if u.path=="/api/demo/showcase":
                        await r.fulfill(json=fixture);return
                    if u.path=="/api/moonlit/search":
                        q=parse_qs(u.query).get("q",[""])[0].lower()
                        if q in ("alpha","gamma","delta"):
                            old_seen.set()
                            await asyncio.wait_for(release.wait(),10)
                        symbols={"alpha":"AAA","beta":"BBB","gamma":"CCC","delta":"DDD","tsm":"TSM"}
                        await r.fulfill(json={"query":q,"results":[{"symbol":symbols[q],"name":q,"exchange":"XNYS","quote_type":"EQUITY"}] if q in symbols else []})
                        if q in ("alpha","gamma","delta"):old_done.set()
                        return
                    if u.path.endswith("/progress"):
                        await r.fulfill(json={"stage":"sources","changed_at":None});return
                    if u.path.endswith("/intraday"):
                        await r.fulfill(json={"ticker":"TEST","interval":"5m","as_of":None,"price":None,"change":None,"points":[]});return
                    if u.path.startswith("/api/research/"):
                        await r.fulfill(status=502,json={"detail":"Mock provider unavailable; no real market reads"});return
                    await r.fulfill(status=404,json={"detail":"Unexpected mock route"})
                await ctx.route("**/*",route)
                await p.goto(origin+"/#/research",wait_until="networkidle")
                await p.get_by_text("Source configuration unavailable.",exact=True).wait_for()
                assert await p.get_by_role("textbox",name="Company or ticker").count()==1
                assert await p.get_by_role("button",name="Research",exact=True).is_disabled()
                assert await p.get_by_role("button",name="Check settings again").is_visible()
                await p.screenshot(path=str(audit/f"configuration-unavailable-{width}.png"))
                await p.goto(origin+"/#/research/MSFT",wait_until="networkidle")
                await p.get_by_role("heading",name="MSFT · source configuration unavailable").wait_for()
                assert not any(path.startswith("/api/research/") for _,path,_ in calls)
                await p.goto(origin+"/#/watchlist",wait_until="networkidle")
                assert await p.get_by_role("button",name="Refresh evidence").is_disabled()
                assert await p.get_by_text("Source configuration unavailable. New market-data refreshes are blocked",exact=False).count()==1
                assert all(method=="GET" for method,_,_ in calls)

                # A fresh watchlist is a local list of symbols, not a provider request,
                # in disabled and enabled modes. All six must initially be unassessed.
                config_ok=True
                for provider_on in (False,True):
                    auth_source="environment" if provider_on else "none"
                    before=len(calls)
                    await p.goto(origin+"/#/research",wait_until="networkidle")
                    await p.reload(wait_until="networkidle")
                    cards=p.locator(".moonlit-suggestion-card")
                    await expect(cards).to_have_count(6)
                    for item in STARTER:
                        assert await cards.filter(has_text=item["ticker"]).count()>=1
                    await p.goto(origin+"/#/watchlist",wait_until="networkidle")
                    rows=p.locator(".wb-watch-table tbody tr")
                    await expect(rows).to_have_count(6)
                    for item in STARTER:
                        row=rows.filter(has=p.get_by_role("link",name=item["ticker"],exact=True))
                        assert await row.count()==1
                        assert await row.locator("td:first-child small").inner_text()==item["name"]
                        assert await row.get_by_text("Not assessed",exact=True).count()==1
                        assert await row.get_by_text("Unavailable",exact=True).count()==1
                    button=p.get_by_role("button",name="Refresh evidence")
                    if provider_on: await expect(button).to_be_enabled()
                    else: await expect(button).to_be_disabled()
                    assert await p.get_by_text("Research history is disabled.",exact=False).count()==1
                    assert await p.get_by_text("Watchlist symbols are saved locally regardless.",exact=False).count()==1
                    assert await p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                    new_calls=calls[before:]
                    assert all(method=="GET" and not path.startswith(("/api/research/","/api/moonlit/search")) for method,path,_ in new_calls),new_calls
                    assert not any(path=="/api/moonlit/watchlist/refresh" and method!="GET" for method,path,_ in new_calls),new_calls
                    await p.screenshot(path=str(audit/f"starter-{'enabled' if provider_on else 'offline'}-{width}.png"),full_page=True)

                # Only a click makes a refresh request. Mock POST does not run provider code.
                before=len(calls)
                async with p.expect_response(lambda r:r.request.method=="POST" and urlparse(r.url).path=="/api/moonlit/watchlist/refresh"):
                    await p.get_by_role("button",name="Refresh evidence").click()
                assert [c for c in calls[before:] if c[0]=="POST"]==[("POST","/api/moonlit/watchlist/refresh","")]

                # If explicitly enabled, compact history receives distinct copy, and
                # an intentionally empty local list stays empty rather than re-seeding.
                history_on=True;items=[]
                await p.goto(origin+"/#/watchlist",wait_until="networkidle")
                await p.reload(wait_until="networkidle")
                await expect(p.get_by_text("Your watchlist is empty.",exact=False)).to_have_count(1)
                assert await p.get_by_role("button",name="Refresh evidence").is_disabled()
                await expect(p.get_by_text("Research history is enabled",exact=False)).to_have_count(1)
                items=STARTER;history_on=False;provider_on=True;config_ok=False

                # First launch: normal search, one consent CTA, one query.
                config_ok=True;provider_on=False;auth_source="none"
                before=len(calls)
                await p.goto(origin+"/#/research",wait_until="networkidle")
                await p.reload(wait_until="networkidle")
                field=p.get_by_role("textbox",name="Company or ticker")
                await field.fill("TSM")
                await expect(p.get_by_role("button",name="Authorize and research TSM")).to_have_count(0)
                await field.press("Enter")
                enable=p.get_by_role("button",name="Authorize and research TSM")
                ack=p.get_by_role("checkbox",name="I have the applicable rights to use this data for my intended purpose.")
                await expect(enable).to_be_disabled()
                assert not any(path.startswith(("/api/research/","/api/moonlit/search")) for _,path,_ in calls[before:])
                await p.screenshot(path=str(audit/f"first-use-confirmation-{width}.png"))
                await ack.check();await enable.click()
                await p.get_by_text("Mock expired token",exact=False).wait_for()
                await expect(enable).to_be_disabled()
                assert not any(path.startswith(("/api/research/","/api/moonlit/search")) for _,path,_ in calls[before:])
                await ack.check();await enable.click()
                await p.wait_for_url("**/#/research/TSM",timeout=10000)
                await p.get_by_text("Mock provider unavailable; no real market reads",exact=True).wait_for()
                requested=[(m,path,q) for m,path,q in calls[before:] if path.startswith(("/api/research/","/api/moonlit/search")) and not path.endswith("/progress")]
                assert requested.count(("GET","/api/moonlit/search","q=TSM"))==1,requested
                assert any(path=="/api/research/TSM" for _,path,_ in requested)
                assert [path for m,path,_ in calls[before:] if m=="POST"]==["/api/preview/provider-authorization"]*2
                # A new URL and idle typing still do not start provider reads.
                before=len(calls)
                await p.goto(origin+"/#/research/AAPL",wait_until="networkidle")
                await p.get_by_role("heading",name="Research AAPL",exact=True).wait_for()
                await p.goto(origin+"/#/research",wait_until="networkidle")
                field=p.get_by_role("textbox",name="Company or ticker")
                await field.fill("not submitted")
                await p.wait_for_timeout(250)
                assert not any(path.startswith(("/api/research/","/api/moonlit/search")) for _,path,_ in calls[before:]),calls[before:]
                assert await p.get_by_role("checkbox",name="I have the applicable rights to use this data for my intended purpose.").count()==0
                provider_on=False;auth_source="none"
                before=len(calls)
                await p.goto(origin+"/#/research/ASML",wait_until="networkidle")
                await p.reload(wait_until="networkidle")
                direct=p.get_by_role("button",name="Authorize and research ASML")
                await expect(direct).to_be_disabled()
                assert not any(path.startswith(("/api/research/","/api/moonlit/search")) for _,path,_ in calls[before:])
                await p.get_by_role("checkbox",name="I have the applicable rights to use this data for my intended purpose.").check()
                await direct.click()
                await p.get_by_text("Mock provider unavailable; no real market reads",exact=True).wait_for()
                assert any(path=="/api/research/ASML" for _,path,_ in calls[before:])
                assert not any(path=="/api/moonlit/search" for _,path,_ in calls[before:])
                config_ok=False;provider_on=True;auth_source="environment"

                # Enable only the mock UI path, not an actual provider or server.
                await p.goto(origin+"/#/research",wait_until="networkidle")
                await p.reload(wait_until="networkidle")
                await p.get_by_role("button",name="Check settings again").wait_for()
                config_ok=True
                await p.get_by_role("button",name="Check settings again").click()
                await expect(p.get_by_role("button",name="Research",exact=True)).to_be_enabled()
                field=p.get_by_role("textbox",name="Company or ticker")
                await field.fill("alpha");await field.press("Enter")
                await asyncio.wait_for(old_seen.wait(),10)
                await field.fill("beta");await field.press("Enter")
                await p.wait_for_url("**/#/research/BBB",timeout=10000)
                release.set();await asyncio.wait_for(old_done.wait(),10)
                await p.wait_for_timeout(200)
                assert p.url.endswith("/#/research/BBB"),p.url
                assert not any("/api/research/AAA" in path for _,path,_ in calls),calls
                await p.get_by_text("Mock provider unavailable; no real market reads",exact=True).wait_for()
                await p.screenshot(path=str(audit/f"latest-search-result-{width}.png"))

                # Editing without submitting still invalidates the older submit.
                release=asyncio.Event();old_seen=asyncio.Event();old_done=asyncio.Event()
                await p.goto(origin+"/#/research",wait_until="networkidle")
                field=p.get_by_role("textbox",name="Company or ticker")
                await field.fill("gamma");await field.press("Enter")
                await asyncio.wait_for(old_seen.wait(),10)
                await field.fill("edited query without submission")
                release.set();await asyncio.wait_for(old_done.wait(),10)
                await p.wait_for_timeout(200)
                assert p.url.endswith("/#/research"),p.url
                assert not any("/api/research/CCC" in path for _,path,_ in calls),calls

                # Leaving the component also invalidates a delayed response.
                release=asyncio.Event();old_seen=asyncio.Event();old_done=asyncio.Event()
                await field.fill("delta");await field.press("Enter")
                await asyncio.wait_for(old_seen.wait(),10)
                await p.get_by_role("navigation").get_by_role("link",name="Watchlist").click()
                await p.wait_for_url("**/#/watchlist",timeout=10000)
                release.set();await asyncio.wait_for(old_done.wait(),10)
                await p.wait_for_timeout(200)
                assert p.url.endswith("/#/watchlist"),p.url
                assert not any("/api/research/DDD" in path for _,path,_ in calls),calls
                assert not errors,errors
                assert not blocked,blocked
                assert await p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                output[str(width)]={"unavailable_config_blocks_real_path":True,"retry_status_available":True,"latest_search_result_wins":True,"superseded_ticker_never_researched":True,"edit_invalidates_submit":True,"unmount_invalidates_submit":True,"explicit_ack_and_session_enable":True,"failed_token_retry":True,"initial_search_visible":True,"authorization_and_query_single_cta":True,"enabled_direct_link_no_read":True,"direct_first_use_one_cta":True,"typing_never_searches":True,"starter_six_exact":True,"no_automatic_provider_or_refresh_in_either_mode":True,"explicit_refresh_only":True,"empty_list_preserved":True,"history_copy_distinguished":True,"all_api_responses_mocked":True,"no_external_requests":True,"no_page_errors":True,"calls":calls}
                await ctx.close()
            await browser.close()
    finally:server.shutdown()
    (audit/"source-settings-ui.json").write_text(json.dumps(output,indent=2))
    print(json.dumps(output,indent=2))

if __name__=="__main__":
    asyncio.run(run())
