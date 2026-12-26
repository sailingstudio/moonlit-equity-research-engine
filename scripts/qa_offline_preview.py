"""Optional actual local HTTP/browser QA; no provider requests. Build web first.
Use a locally installed Chromium via MOONLIT_QA_CHROMIUM if needed.
"""
import json,os,sys,subprocess,time,tempfile,shutil
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
web_port=int(os.environ.get('MOONLIT_QA_WEB_PORT','8877'));api_port=int(os.environ.get('MOONLIT_QA_API_PORT','8878'));web_origin=f'http://127.0.0.1:{web_port}';api_origin=f'http://127.0.0.1:{api_port}'
root=Path(__file__).resolve().parents[1];audit=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path('/tmp/moonlit-offline-qa');audit.mkdir(parents=True,exist_ok=True);sys.path.insert(0,str(root))
from moonlit_sdk import verify_bundle,tool_manifest
from scripts.check_release_tree import _retired
output={};env=dict(os.environ)
for n in ('MOONLIT_ENABLE_PROVIDER_READS','MOONLIT_ENABLE_FULL_DETAIL','MOONLIT_SEC_USER_AGENT','MOONLIT_COMPLETED_BAR_CACHE_PATH','MOONLIT_ENABLE_RESEARCH_HISTORY'):env.pop(n,None)
with tempfile.TemporaryDirectory() as home:
 env.update(HOME=home,XDG_CACHE_HOME=home)
 # Local watchlist initialization writes a CSV. Never test against the user's
 # existing data directory: launch against a fresh code/static-build copy.
 isolated=Path(home)/'checkout';isolated.mkdir()
 for dirname in ('server','src','moonlit_sdk'):
  shutil.copytree(root/dirname,isolated/dirname,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 shutil.copytree(root/'web/dist-moonlit',isolated/'web/dist-moonlit')
 # Compare to the same frozen fixture bytes served by this disposable checkout.
 def load_demo(case):
  expected=json.loads((isolated/'moonlit_sdk/fixtures'/f'{case}.json').read_text())
  assert verify_bundle(expected)['data_mode']=='synthetic_demo'
  return expected
 with (audit/'browser-server.log').open('w') as log:
  web=subprocess.Popen([sys.executable,'-m','uvicorn','server.moonlit_main:app','--host','127.0.0.1','--port',str(web_port),'--no-proxy-headers','--no-access-log'],cwd=isolated,env=env,stdout=log,stderr=log)
  api=subprocess.Popen([sys.executable,'-m','uvicorn','server.agent_api:app','--host','127.0.0.1','--port',str(api_port),'--no-proxy-headers','--no-access-log'],cwd=isolated,env=env,stdout=log,stderr=log)
  try:
   for port in (web_port,api_port):
    for i in range(100):
     try:
      with urlopen(f'http://127.0.0.1:{port}/api/health',timeout=.5) as r:assert r.status==200
      break
     except Exception:time.sleep(.1)
    else:raise RuntimeError('Local health failed '+str(port))
   with urlopen(api_origin+'/api/capabilities') as x:assert json.load(x)==tool_manifest()
   with urlopen(api_origin+'/api/demo/entry') as x:assert json.load(x)==load_demo('entry')
   with urlopen(api_origin+'/openapi.json') as x:assert len(json.load(x)['paths'])==4
   output['actual_http']='health, manifest, synthetic demo exact parity, four OpenAPI paths passed'
   with sync_playwright() as pw:
    browser=pw.chromium.launch(**({'executable_path':os.environ['MOONLIT_QA_CHROMIUM']} if os.environ.get('MOONLIT_QA_CHROMIUM') else {}),headless=True,args=['--no-sandbox','--disable-background-networking','--disable-dev-shm-usage'])
    for width,height in [(1280,900),(390,844),(320,740)]:
     ctx=browser.new_context(viewport={'width':width,'height':height},accept_downloads=True);p=ctx.new_page();errors=[];requests=[];blocked=[]
     p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda r:requests.append((r.method,r.url)))
     def route(r):
      if r.request.url.startswith(web_origin+'/') or r.request.url.startswith('data:'):r.continue_()
      else:blocked.append(r.request.url);r.abort()
     ctx.route('**/*',route);p.goto(web_origin+'/#/research',wait_until='networkidle')
     p.get_by_text('FICTIONAL · DEMO-E').wait_for(timeout=15000);assert p.get_by_text('Offline preview · no market data requests.',exact=False).is_visible()
     assert p.get_by_role('navigation').get_by_role('link').count()==3
     assert p.title()=='Moonlit Equity Research Engine'
     body=p.locator('body').inner_text();assert 'Sailing Studio' in body and 'Sailing Studio Lab' not in body and not _retired(body)
     assert p.get_by_text('22.2%').is_visible();p.screenshot(path=str(audit/f'newcomer-{width}.png'),full_page=True)
     p.get_by_text('Why data are available or missing',exact=True).click()
     assert p.locator('.demo-coverage').get_by_text('comparisons available.',exact=False).count()==1
     assert p.locator('.demo-coverage').get_by_text('comparable references may be incomplete.',exact=False).count()==0
     p.get_by_text('Why data are available or missing',exact=True).click()
     with p.expect_download() as download:p.get_by_role('button',name='Download Evidence Passport').click()
     d=json.loads(Path(download.value.path()).read_text());assert verify_bundle(d)['data_mode']=='synthetic_demo';assert d==load_demo('showcase')
     # Local setup link goes somewhere useful without leaving the app.
     p.get_by_role('link',name='Open setup and verification instructions.').click()
     p.get_by_role('heading',name='Try the fictional examples first.').wait_for()
     p.get_by_role('link',name='Open the complete fictional workbench').click()
     p.get_by_role('heading',name='Research overview').wait_for(timeout=15000)
     assert p.get_by_text('Fictional demo · generated data',exact=True).is_visible()
     assert p.locator('.demo-workbench-note').count()==0
     assert p.get_by_text('R2',exact=False).count()>0
     assert p.get_by_text('Additional data loaded',exact=True).is_visible()
     assert '106.15' in p.locator('.sg-synthesis').inner_text()
     assert p.get_by_text('Frozen example session matched',exact=True).is_visible()
     assert p.get_by_text('Fictional market reference',exact=False).count()>0
     assert p.get_by_text('fictional estimated forward P/E',exact=False).count()>0
     assert p.get_by_text('no verified model estimate',exact=False).count()>0
     assert p.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
     # Verify all tabs fit rather than only allowing horizontal hidden-overflow.
     assert p.locator('.moonlit-research-tabs').evaluate('(n)=>n.scrollWidth<=n.clientWidth+1')
     assert p.locator('.moonlit-nav').evaluate('(n)=>n.scrollWidth<=n.clientWidth+1')
     p.get_by_text('Sources and dates',exact=True).click()
     with p.expect_download() as downloaded:p.get_by_role('button',name='Download fictional workbench snapshot (JSON)').click()
     snapshot=json.loads(Path(downloaded.value.path()).read_text())
     assert snapshot['bundle']==load_demo('showcase')
     assert snapshot['research']['price_history'] and snapshot['research']['financial_health']['facts']
     assert p.get_by_text('Not a full raw-input replay archive.',exact=False).count()>0
     p.locator('.spine-receipt-grid article').first.scroll_into_view_if_needed()
     p.screenshot(path=str(audit/f'showcase-sources-{width}.png'),full_page=False)
     assert p.locator('.spine-receipt-grid article div span').first.evaluate('(n)=>getComputedStyle(n).color==="rgb(54, 86, 121)" && getComputedStyle(n).opacity==="1" && getComputedStyle(n).whiteSpace==="nowrap"')
     p.get_by_text('Sources and dates',exact=True).click()
     assert p.get_by_text('8 of 8 annual checks',exact=False).count()>0
     p.evaluate('window.scrollTo(0,0)');p.wait_for_timeout(120)
     p.screenshot(path=str(audit/f'showcase-market-{width}.png'),full_page=False)
     with p.expect_download() as downloaded:p.get_by_role('button',name='Download Evidence Passport JSON').click()
     assert json.loads(Path(downloaded.value.path()).read_text())==load_demo('showcase')
     p.get_by_role('button',name='Downside review',exact=False).click()
     with p.expect_download() as downloaded:p.get_by_role('button',name='Download Evidence Passport JSON').click()
     chosen=json.loads(Path(downloaded.value.path()).read_text());assert verify_bundle(chosen)['evidence_id']==load_demo('showcase')['evidence']['evidence_id'] and chosen['brief']['context']=='downside'
     p.get_by_role('button',name='Market & risk').click();p.get_by_role('heading',name='Price & volume').wait_for()
     slider=p.get_by_role('slider',name='Inspect lifecycle date');slider.wait_for();assert slider.get_attribute('max')=='251';slider.fill('220');assert p.locator('.rw-slider strong').inner_text()!='2026-12-24';slider.fill('251');assert p.locator('.rw-slider strong').inner_text()=='2026-12-24';assert p.get_by_role('heading',name='Model not configured').is_visible()
     p.get_by_role('button',name='Evidence & validation').click();p.get_by_role('heading',name='Evidence & validation').wait_for();assert p.get_by_role('button',name='Download Evidence Passport JSON').is_visible();p.get_by_role('button',name='Market & risk').click()
     p.evaluate('window.scrollTo(0,0)');p.wait_for_timeout(120);p.screenshot(path=str(audit/f'showcase-price-{width}.png'),full_page=False)
     p.get_by_role('button',name='Historical patterns').click();p.get_by_role('heading',name='When history rhymes.').wait_for()
     p.locator('.hp-stat').filter(has_text='Historical events').get_by_text('35',exact=True).wait_for(timeout=20000)
     p.evaluate('window.scrollTo(0,0)');p.wait_for_timeout(120);p.screenshot(path=str(audit/f'showcase-patterns-{width}.png'),full_page=False);p.locator('.hp-section').first.screenshot(path=str(audit/f'showcase-patterns-distribution-{width}.png'))
     assert p.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
     p.get_by_role('button',name='Same industry').click();p.get_by_role('button',name='Run event study').click();p.locator('.hp-stat').filter(has_text='Historical events').get_by_text('20',exact=True).wait_for(timeout=10000)
     with p.expect_download() as downloaded:p.get_by_role('button',name='Export study JSON').click()
     study=json.loads(Path(downloaded.value.path()).read_text());assert study['dataset']['mode']=='synthetic_demo' and study['summary']['n']==20 and all(x['ticker']!='DEMO-E' for x in study['events'])
     p.get_by_role('button',name='Entry timing lab').click();p.get_by_role('heading',name='20 matched events').wait_for(timeout=20000)
     p.locator('.sl-policies').screenshot(path=str(audit/f'showcase-lab-policies-{width}.png'));p.locator('.sl-chart').screenshot(path=str(audit/f'showcase-lab-path-{width}.png'))
     assert p.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), p.evaluate('Array.from(document.querySelectorAll("body *")).filter(e=>e.getBoundingClientRect().right>innerWidth+1&&getComputedStyle(e).display!=="none").slice(0,12).map(e=>[e.tagName,e.className,e.getBoundingClientRect().right])')
     p.get_by_label('Transaction cost per side').select_option('50');p.get_by_role('heading',name='20 matched events').wait_for(timeout=10000)
     with p.expect_download() as downloaded:p.get_by_role('button',name='Export experiment JSON').click()
     experiment=json.loads(Path(downloaded.value.path()).read_text());assert experiment['dataset']['mode']=='synthetic_demo' and experiment['summary']['n']==20 and experiment['parameters']['cost_bps']==50
     assert experiment['summary']['policies']['immediate']['benchmark_excess']['market']['n']==20
     p.get_by_role('button',name='Historical events',exact=True).click()
     p.get_by_role('button',name='Company & valuation').click();p.get_by_role('heading',name='Company & valuation').wait_for()
     assert p.get_by_text('Financial health',exact=False).count()>0
     p.evaluate('window.scrollTo(0,0)');p.wait_for_timeout(120);p.screenshot(path=str(audit/f'showcase-company-{width}.png'),full_page=False)
     assert p.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
     p.locator('.market-evidence:visible').get_by_text('Review firm weights and sensitivity',exact=True).click()
     panel=p.locator('.market-evidence:visible').filter(has=p.locator('.sg-analysts')).first
     assert '106.15' in panel.inner_text() and panel.locator('tbody tr').count()==4
     assert panel.locator('.sg-monthly > div').count()==6
     assert p.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
     panel.screenshot(path=str(audit/f'targets-{width}.png'))
     p.get_by_role('link',name='Back to examples').click();p.get_by_text('FICTIONAL · DEMO-E').wait_for()
     p.get_by_role('button',name='Pullback & rebound').click();p.get_by_text('FICTIONAL · DEMO-A').wait_for()
     assert p.get_by_text('Risk band not reported: the independent checks disagree.',exact=False).count()>0
     assert p.get_by_text('Observed 20-close drawdown:',exact=False).count()>0
     p.screenshot(path=str(audit/f'grade-withheld-{width}.png'),full_page=False)
     p.get_by_role('button',name='Missing evidence').click();p.get_by_text('FICTIONAL · DEMO-D').wait_for();assert p.get_by_text('Moonlit does not estimate missing values.',exact=False).is_visible()
     assert p.locator('.moonlit-demo-grid').get_by_text('Unavailable').count()==3
     p.get_by_text('Why data are available or missing',exact=True).click()
     assert p.locator('.demo-coverage').get_by_text('Unavailable:',exact=False).count()==3
     p.screenshot(path=str(audit/f'missing-{width}.png'),full_page=True)
     assert p.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
     p.goto(web_origin+'/#/research/MSFT',wait_until='networkidle');p.get_by_role('heading',name='MSFT · live research disabled').wait_for()
     p.goto(web_origin+'/#/watchlist',wait_until='networkidle');assert p.get_by_role('button',name='Refresh evidence').is_disabled()
     rows=p.locator('.wb-watch-table tbody tr')
     assert rows.count()==6
     for symbol in ('TSM','ASML','AAPL','PFE','BN','CRH'):
      row=rows.filter(has=p.get_by_role('link',name=symbol,exact=True))
      assert row.count()==1 and row.get_by_text('Not assessed',exact=True).count()==1
     assert p.get_by_text('Research history is disabled.',exact=False).count()==1
     assert p.get_by_text('Watchlist symbols are saved locally regardless.',exact=False).count()==1
     p.screenshot(path=str(audit/f'watchlist-starter-{width}.png'),full_page=True)
     assert not errors,errors
     assert not blocked,blocked
     assert not any(m!='GET' or '/api/research/' in u or '/api/moonlit/search' in u for m,u in requests),requests
     output[str(width)]={'api_requests':[(m,u.removeprefix(web_origin)) for m,u in requests if '/api/' in u],'no_provider_or_http_mutations':True,'no_visual_overflow_or_script_errors':True,'download_exact_fixture':True,'missing_abstention':True,'offline_deep_link_and_refresh_disabled':True,'frozen_mode_label':True,'grade_abstention_explanation':True,'fictional_snapshot_exact':True,'navigation_tabs_fit':True,'setup_link':True,'starter_watchlist_unassessed':True}
     ctx.close()
    # Real same-origin authorization endpoint; all provider paths are intercepted.
    ctx=browser.new_context(viewport={'width':390,'height':844});p=ctx.new_page();calls=[];errors=[];blocked=[];mock_search=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:calls.append((r.method,r.url)))
    def consent_route(r):
     if r.request.url.startswith(web_origin+'/api/moonlit/search?'):
      mock_search.append(r.request.url)
      r.fulfill(json={'query':'TSM','results':[]})
     elif not r.request.url.startswith(web_origin+'/') or '/api/research/' in r.request.url or (r.request.method!='GET' and not r.request.url.endswith('/api/preview/provider-authorization')):
      blocked.append(r.request.url);r.abort()
     else:r.continue_()
    ctx.route('**/*',consent_route);p.goto(web_origin+'/#/research',wait_until='networkidle')
    field=p.get_by_role('textbox',name='Company or ticker');field.fill('TSM');field.press('Enter')
    button=p.get_by_role('button',name='Authorize and research TSM')
    assert button.is_disabled()
    assert not mock_search
    p.get_by_role('checkbox',name='I have the applicable rights to use this data for my intended purpose.').check()
    assert button.is_enabled()
    button.click()
    p.get_by_text('No US-listed security found.',exact=False).wait_for()
    p.get_by_text('Authorized for this running Workbench.',exact=False).wait_for()
    assert len(mock_search)==1 and not blocked and not errors,(mock_search,blocked,errors)
    assert [(m,u.removeprefix(web_origin)) for m,u in calls if m!='GET']==[('POST','/api/preview/provider-authorization')]
    before=len(calls)
    p.goto(web_origin+'/#/research/TSM',wait_until='networkidle')
    p.get_by_role('heading',name='Research TSM',exact=True).wait_for()
    assert not any('/api/research/' in u or '/api/moonlit/search' in u for _,u in calls[before:]),calls
    p.screenshot(path=str(audit/'workbench-authorized-no-read.png'))
    output['actual_session_authorization']={'success':True,'direct_url_not_researched':True,'only_authorization_post':True,'no_provider_calls':True,'mock_search_after_consent_only':True}
    ctx.close()
    browser.close()
  finally:
   for proc in (web,api):proc.terminate();proc.wait(timeout=10)
(audit/'browser-offline-qa.json').write_text(json.dumps(output,indent=2));print(json.dumps(output,indent=2))
