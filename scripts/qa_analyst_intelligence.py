"""Offline desktop/mobile user journey for actual fictional Workbench.

Additional scenarios are in-memory mutations of the generated demonstration
payload. They verify abstention and audit presentation, not new Passport data.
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
def main():
    demo=json.loads((ROOT/'moonlit_sdk/fixtures/showcase_workbench.json').read_text())
    demo['bundle']=json.loads((ROOT/'moonlit_sdk/fixtures/showcase.json').read_text())
    http=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT/'web/dist-moonlit')))
    Thread(target=http.serve_forever,daemon=True).start()
    origin=f'http://127.0.0.1:{http.server_address[1]}'
    out=Path(os.environ.get('MOONLIT_QA_ANALYST_OUT','/tmp/moonlit-analyst-qa'))
    out.mkdir(parents=True,exist_ok=True)
    results=[]
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=os.environ.get('MOONLIT_QA_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
            for width in (1440,390):
                for scenario in ('reference','fragile','insufficient','policy_enabled','provider_unavailable'):
                    trial=deepcopy(demo)
                    ai=trial['valuation']['analyst_intelligence']
                    t=ai['targets'];e=ai['expectations']
                    if scenario=='fragile':
                        # Even if stale candidate values accompany fragile status,
                        # they must never be shown as eligible MATP references.
                        t.update(status='fragile',reason='Concentration, dispersion or leave-one-firm-out gate failed.',dispersion=.24)
                    elif scenario=='insufficient':
                        t.update(status='insufficient',reason='Three firms and one update within 90 days required.',count=2,
                                 raw_consensus=None,matp_half_premium=None,matp_threequarter_premium=None,range_min=None,range_max=None,
                                 effective_n=None,dispersion=None,without_min=None,without_max=None,firms=t['firms'][:2])
                        for f in t['firms']:f.pop('weight',None)
                    elif scenario=='policy_enabled':
                        t['registry_enabled']=True
                        t['excluded']=[{'firm':'Fictional Preference Exclusion','date':'2026-12-17','weight':0.0,'reason':'configured_research_preference','observations':[{'target':79,'analyst':'Fictional Analyst'}]}]
                        t['withheld']=[{'firm':'Fictional Currency Mismatch','date':'2026-12-18','weight':0.0,'reason':'target_currency_mismatch_or_missing','observations':[{'target':45,'currency':'EUR'}]}]
                        t['outside_window_counts']={'future_or_post_close':2,'outside_six_month_window':3}
                    elif scenario=='provider_unavailable':
                        e.update(status='unavailable',reason='Annual earnings estimates unavailable.',periods=[],growth=None,growth_status='unavailable',
                                 market_multiple=None,multiple_status='unavailable',
                                 diagnostics={'kind':'rate_limited','message':'Provider rate limit reached.','missing_eps_metadata':[],
                                              'market_multiple_reason':'Next-fiscal-year P/E withheld: no trusted quote share basis.'})
                    ctx=b.new_context(viewport={'width':width,'height':1000})
                    page=ctx.new_page();errors=[];external=[]
                    page.on('pageerror',lambda err:errors.append(str(err)))
                    def route(r):
                        url=r.request.url
                        if not url.startswith(origin+'/'):external.append(url);return r.abort()
                        if '/api/demo-workbench/showcase' in url:return r.fulfill(json=trial)
                        if '/api/preview/config' in url:return r.fulfill(json={'provider_reads_enabled':False,'mode':'synthetic_test','research_history_enabled':False})
                        if '/api/' in url:return r.fulfill(status=404,json={'detail':'No network data in fixture test.'})
                        return r.continue_()
                    page.route('**/*',route)
                    page.goto(origin+'/#/demo/showcase')
                    page.get_by_role('button',name='Company & valuation').click(timeout=15000)
                    panel=page.get_by_role('region',name='Analyst Intelligence')
                    panel.wait_for(timeout=15000)
                    target_hero=panel.locator('.ai-hero').nth(0)
                    if scenario in ('fragile','insufficient'):
                        assert target_hero.inner_text().startswith('Withheld')
                        assert panel.get_by_text('75% gap sensitivity',exact=True).count()==0
                        if scenario=='fragile':
                            assert panel.get_by_text('Research reference withheld: the concentration, dispersion or single-firm sensitivity checks did not pass.').is_visible()
                            assert panel.get_by_text('$107.08',exact=True).is_visible()
                        else:
                            assert panel.get_by_text('Insufficient timely firm coverage.',exact=False).is_visible()
                    else:
                        assert target_hero.inner_text().startswith('$100.09')
                        assert panel.get_by_text('75% gap sensitivity',exact=True).is_visible()
                        assert panel.get_by_text('$103.59',exact=True).is_visible()
                        assert panel.get_by_text('Conditional on provider listing units; not fair value.').is_visible()
                    if scenario=='provider_unavailable':
                        assert panel.get_by_text('Provider rate limit reached.',exact=True).is_visible()
                        assert panel.locator('.ai-hero').nth(1).inner_text().startswith('—')
                        assert panel.locator('.ai-hero').nth(2).inner_text().startswith('—')
                    else:
                        assert panel.locator('.ai-hero').nth(1).inner_text().startswith('+15.0%')
                        assert panel.locator('.ai-hero').nth(2).inner_text().startswith('-4.2%')
                        assert panel.get_by_text('Current-vintage response · not a historical snapshot.').is_visible()
                        assert panel.get_by_text('Per-share unit must be verified before joining estimates to market price.').is_visible()
                    if scenario=='reference':panel.screenshot(path=str(out/f'analyst-intelligence-{width}.png'))
                    panel.get_by_text('Review target observations & methodology',exact=True).click()
                    assert panel.get_by_text('Demo Research 1',exact=True).is_visible()
                    if scenario=='insufficient':
                        assert panel.get_by_text('Not calculated',exact=True).count()==2
                    if scenario=='policy_enabled':
                        assert panel.get_by_text('Fictional Preference Exclusion',exact=True).is_visible()
                        assert panel.get_by_text('Configured research preference',exact=True).is_visible()
                        assert panel.get_by_text('Fictional Currency Mismatch',exact=True).is_visible()
                        assert panel.get_by_text('45.00',exact=False).is_visible()
                        assert panel.get_by_text('EUR',exact=True).is_visible()
                        assert panel.get_by_text('Future or after completed session',exact=True).is_visible()
                        assert panel.get_by_text('Enabled',exact=True).is_visible()
                        assert panel.get_by_text('0.0%',exact=True).count()>=2
                    elif scenario=='reference':
                        assert panel.get_by_text('Disabled',exact=True).is_visible()
                        assert panel.get_by_text('Demo Research 5',exact=True).is_visible()
                        assert panel.get_by_text('Latest target withdrawn',exact=True).is_visible()
                    panel.get_by_text('Review earnings evidence & observation dates',exact=True).click()
                    if scenario=='reference':
                        assert panel.get_by_text('Fictional EPS observations omit a verified share basis.',exact=False).is_visible()
                        assert panel.get_by_text('Missing estimate metadata:',exact=False).is_visible()
                        assert panel.get_by_text('Next-fiscal-year P/E withheld:',exact=False).is_visible()
                    if scenario=='reference' and width==1440:panel.screenshot(path=str(out/f'analyst-intelligence-details-{width}.png'))
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                    assert not errors and not external,(errors,external)
                    results.append({'width':width,'scenario':scenario,'pass':True,'external_requests':len(external)})
                    ctx.close()
            b.close()
    finally: http.shutdown()
    (out/'results.json').write_text(json.dumps(results,indent=2))
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()
