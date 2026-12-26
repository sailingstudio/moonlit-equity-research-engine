"""Exercise the scenario calculator through the actual fictional Workbench route.
No external data access. Run after building the workbench, or set
MOONLIT_QA_ORIGIN to a local Vite origin for temporary development QA.
"""
from copy import deepcopy
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import os
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]

def cases():
    p=json.loads((ROOT/'moonlit_sdk/fixtures/showcase_workbench.json').read_text())
    p['bundle']=json.loads((ROOT/'moonlit_sdk/fixtures/showcase.json').read_text())
    stale=deepcopy(p);stale['research']['valuation_target']['quote_session']='2026-12-23'
    wrong_eps=deepcopy(p);wrong_eps['research']['valuation_target']['forward_eps']*=2
    wrong_day=deepcopy(p);wrong_day['research']['data_spine']['market_status']='behind'
    currency=deepcopy(p);currency['research']['valuation_target']['quote_currency']='HKD'
    missing=deepcopy(p);missing['research']['valuation_target']['forward_eps']=None
    conflict=deepcopy(p);conflict['research']['valuation_target']['ticker']='DEMO-X'
    return {'valid':p,'stale':stale,'wrong_eps':wrong_eps,'behind':wrong_day,'currency':currency,'missing':missing,'wrong_ticker':conflict}


def main():
    server=None
    origin=os.environ.get('MOONLIT_QA_ORIGIN')
    route_path='/moonlit.html#/demo/showcase' if origin else '/#/demo/showcase'
    if not origin:
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT/'web/dist-moonlit')))
        Thread(target=server.serve_forever,daemon=True).start();origin=f'http://127.0.0.1:{server.server_address[1]}'
    results=[];out=Path(os.environ.get('MOONLIT_QA_VALUATION_OUT','/tmp/moonlit-valuation-qa'));out.mkdir(parents=True,exist_ok=True)
    try:
        with sync_playwright() as pw:
            exe=os.environ.get('MOONLIT_QA_CHROMIUM');b=pw.chromium.launch(**({'executable_path':exe} if exe else {}),args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
            for name,payload in cases().items():
                for width in ((1280,390,320) if name=='valid' else (390,)):
                    ctx=b.new_context(viewport={'width':width,'height':900});page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    def route(r):
                        if not r.request.url.startswith(origin+'/'):return r.abort()
                        if '/api/demo-workbench/showcase' in r.request.url:return r.fulfill(json=payload)
                        if '/api/' in r.request.url:return r.fulfill(status=404,json={'detail':'No network data in fixture test.'})
                        return r.continue_()
                    page.route('**/*',route);page.goto(origin+route_path);page.get_by_role('button',name='Company & valuation').click(timeout=15000)
                    panel=page.get_by_role('article',name='Valuation sensitivity matrix');panel.wait_for(timeout=10000)
                    if name=='valid':
                        buttons=panel.locator('.vs-matrix button');assert buttons.count()==25
                        assert buttons.nth(12).get_attribute('aria-pressed')=='true'
                        assert panel.locator('.vs-reference').get_by_text('USD 93.11',exact=True).is_visible()
                        panel.get_by_role('spinbutton',name='Centre EPS',exact=False).fill('3.2')
                        panel.get_by_role('spinbutton',name='Centre P/E',exact=False).fill('16')
                        panel.get_by_role('spinbutton',name='EPS change per row',exact=False).fill('15')
                        panel.get_by_role('spinbutton',name='P/E change per column',exact=False).fill('2')
                        assert buttons.nth(12).inner_text()=='51.20'
                        buttons.nth(12).click();assert panel.locator('.vs-selected').get_by_text('USD 51.20',exact=True).is_visible()
                        assert buttons.nth(12).get_attribute('aria-pressed')=='true'
                        buttons.nth(24).click();assert buttons.nth(24).get_attribute('aria-pressed')=='true';assert buttons.nth(12).get_attribute('aria-pressed')=='false'
                        assert panel.locator('.vs-selected').get_by_text('USD 83.20',exact=True).is_visible()
                        panel.get_by_role('spinbutton',name='Centre EPS',exact=False).fill('0');assert buttons.count()==0;assert panel.get_by_role('status').is_visible()
                        panel.get_by_role('button',name='Reset assumptions').click();assert buttons.count()==25 and buttons.nth(12).get_attribute('aria-pressed')=='true'
                        panel.screenshot(path=str(out/f'valuation-sensitivity-{width}.png'))
                    else:assert panel.get_by_role('status').is_visible() and panel.locator('.vs-matrix button').count()==0
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth') and not errors, (name,width,errors)
                    results.append({'case':name,'width':width,'pass':True});ctx.close()
            b.close()
    finally:
        if server:server.shutdown()
    (out/'results.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2))

if __name__=='__main__':main()
