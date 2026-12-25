"""Optional Playwright QA using locally generated fictional receipts only.

Build web first; use locally installed Playwright/Chromium. No provider data,
network access beyond the local test server, or historical research checkout.
"""
from __future__ import annotations
import json,os,sys
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from threading import Thread
from playwright.sync_api import sync_playwright
from scripts.build_moonlit_demo import demo_payload,build_demo
from src.research_evidence import build_evidence,brief,CONTEXTS
from src.evidence_registry import registry
from server.evidence_passport import attach_passport
from moonlit_sdk import verify_bundle
from scripts.check_release_tree import _retired
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(sys.argv[1]) if len(sys.argv)>1 else Path('/tmp/moonlit-ui-smoke');OUT.mkdir(parents=True,exist_ok=True)
data={}
for name in ('entry','downside','upside','missing'):
    p=demo_payload(name); core=build_demo(name); ev=build_evidence(p,detail_requested=True); briefs={k:brief(ev,k) for k in CONTEXTS}; factors=registry()
    full={'evidence':ev,'brief':briefs['entry'],'briefs':briefs,'factor_registry':factors,'passport':attach_passport(ev,core['evidence'],briefs,factors,data_mode='synthetic_demo')}
    p['financial_health'].update(checks=[],flags=[],pillars=[],facts={},source_dates={},coverage=.25,score=None,lower=None,upper=None,method='Fictional test data',limitations='Not investment facts')
    p['data_spine'].update(version='fictional',prepared_at=p['fetched_at'],latest_row_partial=False,policy='Fictional test data')
    data[name]={'p':p,'core':core,'full':full}
server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT/'web/dist-moonlit')))
Thread(target=server.serve_forever,daemon=True).start();port=server.server_address[1];results=[]
try:
 with sync_playwright() as pw:
    executable=os.getenv('MOONLIT_QA_CHROMIUM');b=pw.chromium.launch(**({'executable_path':executable} if executable else {}),args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
    for name,w,h in [('entry',1280,950),('entry',768,950),('entry',390,844),('downside',390,844),('missing',320,840)]:
        c=b.new_context(viewport={'width':w,'height':h},permissions=['clipboard-read','clipboard-write'],accept_downloads=True);pg=c.new_page();err=[];pg.on('pageerror',lambda e:err.append(str(e)));case=data[name];p=case['p'];timing_calls=[];provider_calls=[]
        def route(r):
            u=r.request.url
            if '/api/research/' in u and not u.endswith('/progress'):provider_calls.append(u)
            if '/timing?' in u:timing_calls.append(u);body=case['full'] if 'detail=full' in u else case['core']
            elif '/api/preview/config' in u:body={'provider_reads_enabled':True,'mode':'synthetic_test','provider_authorization_source':'environment','provider_authorization_token':None,'research_history_enabled':False}
            elif 'watchlist' in u:body={'items':[],'evidence':[],'queued':[],'status':{'queued_count':0,'pending':[],'jobs':[]}}
            elif '/intraday' in u:body={'ticker':p['ticker'],'interval':'5m','points':[],'price':None,'as_of':None}
            else:body=p
            r.fulfill(json=body)
        pg.clock.install();pg.route('**/api/**',route);pg.goto(f'http://127.0.0.1:{port}/#/research/'+p['ticker'],wait_until='domcontentloaded')
        pg.get_by_role('button',name='Research '+p['ticker'],exact=True).wait_for(timeout=15000)
        assert not provider_calls,provider_calls
        pg.get_by_role('button',name='Research '+p['ticker'],exact=True).click()
        pg.get_by_role('heading',name='Market evidence').wait_for(timeout=15000)
        body=pg.locator("body").inner_text();assert "Sailing Studio" in body and "Sailing Studio Lab" not in body and "Historical price risk" in body and not _retired(body)
        pg.get_by_role('button',name='Copy Research summary for AI').wait_for(timeout=15000);pg.wait_for_timeout(150);prior=list(provider_calls);pg.evaluate("window.dispatchEvent(new Event('offline'));window.dispatchEvent(new Event('online'));document.dispatchEvent(new Event('visibilitychange'));window.dispatchEvent(new Event('focus'))");pg.wait_for_timeout(250);pg.clock.fast_forward(301_000);pg.wait_for_timeout(150);assert provider_calls==prior,provider_calls;pg.get_by_role('button',name='Copy Research summary for AI').click()
        clip=pg.evaluate('navigator.clipboard.readText()');assert all(x in clip for x in ('Evidence ID','FICTIONAL DEMO','Research generation timestamp:','Evidence Passport checksum:','display-rounded discussion summary'))
        before=len(timing_calls);pg.get_by_role('button',name='Upside',exact=False).click();pg.get_by_role('button',name='Copy Research summary for AI').click();assert case['core']['evidence']['evidence_id'] in pg.evaluate('navigator.clipboard.readText()') and len(timing_calls)==before
        pg.get_by_role('button',name='Entry',exact=False).click();pg.evaluate('window.scrollTo(0,0)');pg.screenshot(path=str(OUT/f'{name}-{w}-overview.png'),full_page=False)
        with pg.expect_download() as downloaded:pg.get_by_role('button',name='Download Evidence Passport JSON').click()
        assert verify_bundle(json.loads(Path(downloaded.value.path()).read_text()))['evidence_id']==case['core']['evidence']['evidence_id']
        pg.get_by_role('button',name='Load industry, valuation & filing information').click();pg.get_by_text('Additional data loaded',exact=True).wait_for(timeout=15000)
        pg.locator('.sg-evidence-drawer summary').first.click();pg.screenshot(path=str(OUT/f'{name}-{w}-details.png'),full_page=True)
        assert not pg.evaluate('document.documentElement.scrollWidth > window.innerWidth')
        pg.wait_for_timeout(150);prior_after_detail=list(provider_calls)
        pg.get_by_role('button',name='Price & volume').click();pg.get_by_role('heading',name='Price & volume').wait_for(timeout=10000);assert pg.get_by_text('MACD',exact=True).count()==0
        pg.get_by_role('button',name='Market evidence').click();pg.get_by_role('heading',name='Market evidence').wait_for(timeout=10000);pg.wait_for_timeout(150);assert provider_calls==prior_after_detail,provider_calls
        pg.get_by_role('button',name='Company & valuation').click();pg.get_by_role('heading',name='Company & valuation').wait_for(timeout=10000)
        pg.goto(f'http://127.0.0.1:{port}/#/method');pg.get_by_role('heading',name='Challenge one exact claim.').wait_for(timeout=10000);assert not _retired(pg.locator("body").inner_text());assert not err,err
        results.append({'case':name,'width':w,'page_errors':err,'overflow':False,'clipboard':True,'download_exact':True,'context_same_core_no_fetch':True,'direct_url_requires_click':True,'focus_reconnect_no_read':True,'five_minute_idle_no_read':True,'tab_remount_no_read':True,'method_page':True,'retired_MACD_absent':True});c.close()
    b.close()
finally:server.shutdown()
(OUT/'results.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2))
