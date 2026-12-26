"""Browser checks for the additive presentation, using fictional inputs only.

Build the workbench, then run with local Playwright and optionally
MOONLIT_QA_CHROMIUM. No provider, real model weights or archived prices.
"""
from copy import deepcopy
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import json
import os
import pandas as pd
from playwright.sync_api import sync_playwright
from scripts.build_moonlit_showcase import showcase_inputs, _fictional_prices, DATE
from scripts.demo_range_risk import fictional_bars
from scripts.train_range_risk import panel, walk_forward, final_model
from src.range_risk import attach_outlook
from src.research_evidence import build_evidence, brief, CONTEXTS
from src.evidence_registry import registry
from server.evidence_passport import attach_passport


def cases():
    p,relative,valuation,filed,business=showcase_inputs()
    a,spy,_=_fictional_prices()
    sample=panel(fictional_bars());model=final_model(sample,walk_forward(sample,2023),pd.Timestamp(DATE))
    detail={}
    with TemporaryDirectory() as d:
        path=Path(d)/'fictional-model.json';path.write_text(json.dumps(model,allow_nan=False))
        attach_outlook(p['second_gate_market'],a,spy,path,presentation=detail)
    assert len(detail['features'])==24
    p['market_presentation']['risk_explanation']=detail
    e=build_evidence(p,relative=relative,valuation=valuation,filed=filed,business_model=business,detail_requested=True)
    core=build_evidence(p);briefs={k:brief(e,k) for k in CONTEXTS};factors=registry()
    bundle={'evidence':e,'brief':briefs['entry'],'briefs':briefs,'factor_registry':factors,'passport':attach_passport(e,core,briefs,factors,data_mode='synthetic_demo')}
    valid={'research':p,'valuation':valuation,'bundle':bundle}
    wrong_model=deepcopy(valid);wrong_model['research']['market_presentation']['risk_explanation']['model_sha256']='wrong'
    wrong_generation=deepcopy(valid);wrong_generation['research']['market_presentation']['research_generation']='stale'
    wrong_group=deepcopy(valid);wrong_group['research']['market_presentation']['risk_explanation']['features'][0]['contribution']+=.01
    return {'valid':valid,'wrong_model':wrong_model,'wrong_generation':wrong_generation,'wrong_group':wrong_group}


def main():
    dist=Path(__file__).resolve().parents[1]/'web/dist-moonlit'
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(dist)))
    Thread(target=server.serve_forever,daemon=True).start();origin=f'http://127.0.0.1:{server.server_address[1]}'
    results=[]
    try:
        with sync_playwright() as pw:
            exe=os.environ.get('MOONLIT_QA_CHROMIUM')
            b=pw.chromium.launch(**({'executable_path':exe} if exe else {}),args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
            for case,payload in cases().items():
                for width in (1280,390):
                    ctx=b.new_context(viewport={'width':width,'height':900});page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    def route(r):
                        if not r.request.url.startswith(origin+'/'):return r.abort()
                        if '/api/demo-workbench/showcase' in r.request.url:return r.fulfill(json=payload)
                        if '/api/' in r.request.url:return r.fulfill(status=404,json={'detail':'No network data in fixture test.'})
                        return r.continue_()
                    page.route('**/*',route);page.goto(origin+'/#/demo/showcase');page.get_by_role('button',name='Market & risk').wait_for();page.get_by_role('button',name='Market & risk').click();page.get_by_role('heading',name='What drives this estimate?').wait_for()
                    if case=='valid':
                        page.get_by_text('Inspect all 24 model inputs',exact=True).click();assert page.locator('.rw-detail tbody tr').count()==24
                    else:assert page.get_by_text('Individual input explanations not available for this generation.',exact=True).is_visible()
                    if case=='wrong_generation':assert page.get_by_text('Matching chronological replay is unavailable',exact=False).is_visible()
                    else:assert page.get_by_role('slider',name='Inspect lifecycle date').is_visible()
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth') and not errors
                    results.append({'case':case,'width':width,'pass':True});ctx.close()
            b.close()
    finally:server.shutdown()
    print(json.dumps(results,indent=2))

if __name__=='__main__':main()
