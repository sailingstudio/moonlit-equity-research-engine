"""Browser acceptance for instrument-led workbench, entirely fictional offline.
Run with: PYTHONPATH=. MOONLIT_QA_CHROMIUM=/path/to/chromium python -m scripts.qa_workbench_instruments
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlparse
import json
import os

from playwright.sync_api import sync_playwright
from src.historical_patterns import demo_study

ROOT=Path(__file__).resolve().parents[1]
def main():
    demo=json.loads((ROOT/'moonlit_sdk/fixtures/showcase_workbench.json').read_text())
    demo['bundle']=json.loads((ROOT/'moonlit_sdk/fixtures/showcase.json').read_text())
    p=demo['research']
    study=demo_study(ticker=p['ticker'],as_of=p['data_spine']['completed_market_date'],horizon=63,depth=40,
                     state='retest',risk='R4',scope='all',weak_rebound=True,negative_industry=True,page=0)
    assert study['status']=='available' and study['summary']['n']>0
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT/'web/dist-moonlit')))
    Thread(target=server.serve_forever,daemon=True).start()
    origin=f'http://127.0.0.1:{server.server_address[1]}'
    out=[]
    try:
        with sync_playwright() as pw:
            exe=os.environ.get('MOONLIT_QA_CHROMIUM')
            b=pw.chromium.launch(**({'executable_path':exe} if exe else {}),args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
            for width,height in [(1440,1000),(390,844)]:
                ctx=b.new_context(viewport={'width':width,'height':height})
                page=ctx.new_page();errors=[];calls=[];unexpected=[]
                page.on('pageerror',lambda e: errors.append(str(e)))
                def route(r):
                    url=r.request.url
                    if not url.startswith(origin+'/'):unexpected.append(url);return r.abort()
                    path=urlparse(url).path
                    if path=='/api/demo-workbench/showcase':return r.fulfill(json=demo)
                    if path=='/api/preview/config':return r.fulfill(json={'provider_reads_enabled':False,'mode':'synthetic_test','research_history_enabled':False})
                    if path=='/api/historical-patterns':calls.append(url);return r.fulfill(json=study)
                    if path.startswith('/api/'):unexpected.append(url);return r.fulfill(status=404,json={'detail':'Test has no provider access'})
                    return r.continue_()
                page.route('**/*',route);page.goto(origin+'/#/demo/showcase')
                picture=page.locator('.di-picture');picture.wait_for()
                assert picture.locator('.di-instruments .di-gauge').count()==4
                assert picture.get_by_text('No verified model estimate',exact=False).is_visible()
                assert picture.get_by_text('Run a study to reveal outcomes').is_visible()
                assert not calls
                nav=page.get_by_role('navigation',name='Research sections')
                assert nav.evaluate("(e)=>!!e.closest('#moonlit-research-nav-slot')")== (width>=1180)
                picture.locator('button.di-instrument').filter(has_text='Price position').click()
                page.get_by_role('heading',name='Anatomy of a drawdown').wait_for()
                nav.get_by_role('button',name='Overview',exact=True).click()
                picture.locator('button.di-instrument').filter(has_text='Financial health').click()
                page.get_by_role('heading',name='Company & valuation').wait_for()
                nav.get_by_role('button',name='Overview',exact=True).click()
                picture.locator('button.di-instrument').filter(has_text='Historical patterns').click()
                page.get_by_text('The distribution matters more than the average.').wait_for(timeout=15000)
                assert len(calls)==1
                nav.get_by_role('button',name='Overview',exact=True).click()
                picture.locator('.di-history-preview .di-dot-grid').wait_for()
                assert picture.get_by_text(f"{study['summary']['n']} events",exact=False).count()>0
                assert len(calls)==1
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                assert not errors and not unexpected,(errors,unexpected)
                out.append({'width':width,'gauges':4,'study_requests':len(calls),'cache_preview':True,'desktop_sidebar':width>=1180,'error_count':len(errors),'external_or_unexpected_requests':len(unexpected)})
                ctx.close()
            b.close()
    finally:server.shutdown()
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
