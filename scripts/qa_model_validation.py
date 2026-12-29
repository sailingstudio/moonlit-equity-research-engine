"""Exercise the local validation tab with fictional inputs and intercepted API calls.

Run after building the workbench, or set MOONLIT_QA_ORIGIN to a local Vite origin.
No external market reads, private weights, report files or historical checkout.
"""
from copy import deepcopy
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import parse_qs, urlparse
import json
import os
import pandas as pd
from playwright.sync_api import sync_playwright
from scripts.build_moonlit_showcase import showcase_inputs, _fictional_prices, DATE
from scripts.demo_range_risk import fictional_bars
from scripts.train_range_risk import panel, walk_forward, final_model, summarize
from src.range_risk import attach_outlook
from src.research_evidence import build_evidence, brief, CONTEXTS
from src.evidence_registry import registry
from src.model_validation import make_validation_report, load_validation_report, file_sha256
from server.evidence_passport import attach_passport

ROOT = Path(__file__).resolve().parents[1]


def cases():
    p,relative,valuation,filed,business = showcase_inputs()
    a,spy,_ = _fictional_prices()
    bars=fictional_bars(); sample=panel(bars); folds=walk_forward(sample,2023)
    model=final_model(sample,folds,bars.date.max())
    detail={}
    with TemporaryDirectory() as d:
        csv=Path(d)/'fictional.csv';bars.to_csv(csv,index=False)
        path=Path(d)/'fictional-model.json';path.write_text(json.dumps(model,allow_nan=False))
        attach_outlook(p['second_gate_market'],a,spy,path,presentation=detail)
        digest=file_sha256(path)
        report=make_validation_report(model=model,model_sha256=digest,dataset_sha256=file_sha256(csv),data_start=str(bars.date.min().date()),data_end=str(bars.date.max().date()),first_test_year=2023,training_signal_start=None,folds=folds,scores=summarize(folds))
        path=Path(d)/'fictional-validation.json';path.write_text(json.dumps(report,allow_nan=False))
        validated=load_validation_report(path,digest,training_end=model['trained_through'],as_of=DATE)
    assert validated['status']=='available'
    p['market_presentation']['risk_explanation']=detail
    e=build_evidence(p);factors=registry();briefs={k:brief(e,k) for k in CONTEXTS}
    # The mocked research route uses the offline replay mode, not a purported provider quote.
    core={'evidence':e,'brief':briefs['entry'],'briefs':briefs,'factor_registry':factors,'passport':attach_passport(e,e,briefs,factors,data_mode='offline_replay')}
    demo_e=build_evidence(p,relative=relative,valuation=valuation,filed=filed,business_model=business,detail_requested=True)
    demo_briefs={k:brief(demo_e,k) for k in CONTEXTS}
    demo={'research':p,'valuation':valuation,'bundle':{'evidence':demo_e,'brief':demo_briefs['entry'],'briefs':demo_briefs,'factor_registry':factors,'passport':attach_passport(demo_e,e,demo_briefs,factors,data_mode='synthetic_demo')}}
    valid={'research':p,'core':core,'report':validated,'demo':demo}
    output={'valid':valid,'missing':{**valid,'report':{'status':'unavailable','reason':'No local validation report configured.'}},'fictional':valid}
    for key,value in [('model_sha256','0'*64),('model_training_end','2020-01-03'),('data_end','2030-01-01')]:
        changed=deepcopy(valid);changed['report'][key]=value;output['wrong_'+key]=changed
    absent=deepcopy(valid)
    absent['research']['second_gate_market']['current']['risk'].pop('outlook',None)
    absent_e=build_evidence(absent['research']);absent_briefs={k:brief(absent_e,k) for k in CONTEXTS}
    absent['core']={'evidence':absent_e,'brief':absent_briefs['entry'],'briefs':absent_briefs,'factor_registry':factors,'passport':attach_passport(absent_e,absent_e,absent_briefs,factors,data_mode='offline_replay')}
    output['no_estimate']=absent
    # Deliberately inconsistent server projection: even a retained outlook cannot
    # authorize private report reads when the current snapshot is not verified.
    stale=deepcopy(valid);stale['core']['evidence']['market_status']='behind';output['stale_evidence']=stale
    # Pair the full blend with its own validation rather than a level receipt.
    from scripts.validate_forecasts import create_report
    from scripts.fit_risk_models import build, example_bars
    bars = example_bars()
    cutoff = pd.Timestamp("2024-12-31")
    files = build(bars, cutoff)
    paired = deepcopy(p)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for name, raw in files.items():
            (root / name).write_bytes(raw)
        attach_outlook(paired["second_gate_market"], a, spy, root/"level.json",
                       challenger_path=root/"blend.json", primary_blend=True)
        result = create_report(bars, cutoff, files, 2023, "b"*64, True)
        report_path = root/"report.json"
        report_path.write_text(json.dumps(result))
        ui = load_validation_report(report_path, result["model_sha256"],
                                    training_end=result["model_training_end"], as_of=DATE)
    evidence = build_evidence(paired)
    briefs = {key: brief(evidence,key) for key in CONTEXTS}
    core = dict(evidence=evidence, brief=briefs["entry"], briefs=briefs,
                factor_registry=factors, passport=attach_passport(evidence,evidence,briefs,factors,data_mode="offline_replay"))
    output["paired"] = dict(research=paired, core=core, report=ui)
    return output


def main():
    server=None;origin=os.environ.get('MOONLIT_QA_ORIGIN');prefix='/moonlit.html' if origin else '/'
    if not origin:
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT/'web/dist-moonlit')))
        Thread(target=server.serve_forever,daemon=True).start();origin=f'http://127.0.0.1:{server.server_address[1]}'
    results=[];out=Path(os.environ.get('MOONLIT_QA_VALIDATION_OUT','/tmp/moonlit-validation-qa'));out.mkdir(parents=True,exist_ok=True)
    try:
        with sync_playwright() as pw:
            exe=os.environ.get('MOONLIT_QA_CHROMIUM');b=pw.chromium.launch(**({'executable_path':exe} if exe else {}),args=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking'])
            for name,payload in cases().items():
                for width in ((1280,390,320) if name in ('valid','paired') else (390,)):
                    context=b.new_context(viewport={'width':width,'height':900});page=context.new_page();errors=[];queries=[]
                    page.on('pageerror',lambda e:errors.append(str(e)));p=payload['research'];symbol=p['ticker'];outlook=payload['core']['evidence']['market']['current']['risk'].get('outlook')
                    def route(r):
                        u=urlparse(r.request.url)
                        if not r.request.url.startswith(origin+'/'):return r.abort()
                        if u.path=='/api/model-validation':
                            queries.append(parse_qs(u.query));return r.fulfill(json=payload['report'])
                        if u.path=='/api/demo-workbench/showcase':return r.fulfill(json=payload['demo'])
                        if u.path=='/api/preview/config':return r.fulfill(json={'provider_reads_enabled':True,'mode':'synthetic_test','provider_authorization_source':'environment','provider_authorization_token':None,'research_history_enabled':False})
                        if u.path=='/api/watchlist':return r.fulfill(json={'items':[],'evidence':[],'research_history_enabled':False})
                        if u.path.endswith('/timing'):return r.fulfill(json=payload['core'])
                        if u.path.endswith('/intraday'):return r.fulfill(json={'ticker':symbol,'interval':'5m','points':[],'price':None,'as_of':None})
                        if u.path==f'/api/research/{symbol}':return r.fulfill(json=p)
                        if u.path.endswith('/progress'):return r.fulfill(json={'stage':'prepared'})
                        if '/api/' in u.path:return r.fulfill(status=404,json={'detail':'No network data in fixture test.'})
                        return r.continue_()
                    page.route('**/*',route)
                    page.goto(origin+prefix+('#/demo/showcase' if name=='fictional' else f'#/research/{symbol}'))
                    if name!='fictional':page.get_by_role('button',name='Research '+symbol,exact=True).click(timeout=15000)
                    page.get_by_role('heading',name='Research overview').wait_for(timeout=15000)
                    assert not queries,'Unexpected validation request on overview'
                    if name=="paired":
                        assert page.locator(".di-tension").inner_text().strip()==payload["core"]["brief"]["research_verdict"]["summary"]
                        page.get_by_role("button",name="Market & risk").click()
                        block=page.get_by_role("region",name="Matched daily price measures")
                        block.wait_for()
                        assert block.locator(".pc-row").count()==3
                        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                        block.screenshot(path=str(out/f"path-{width}.png"))
                    page.get_by_role('button',name='Evidence & validation').click()
                    panel_ui=page.locator('.mv-section');panel_ui.wait_for(timeout=10000)
                    if name=="paired":
                        panel_ui.get_by_role("heading",name="How did the blend compare?").wait_for()
                        panel_ui.get_by_text("Coverage and exclusions", exact=True).click()
                        assert "supplied stock-dates excluded" in panel_ui.inner_text()
                        assert panel_ui.locator("tbody").first.locator("tr").count()==6
                        panel_ui.get_by_text("How stable were the differences?", exact=True).first.click()
                        assert panel_ui.get_by_text("Blend minus level",exact=True).first.is_visible()
                        panel_ui.screenshot(path=str(out/f"paired-{width}.png"))
                    elif name=='valid':
                        assert panel_ui.locator('.mv-bar-row').count()==7
                        assert panel_ui.get_by_role('button',name='Separate stocks').get_attribute('aria-pressed')=='true'
                        assert 'Held-out stocks never used in model fitting' in panel_ui.inner_text()
                        assert panel_ui.locator('.mv-facts strong').first.inner_text()=='481'
                        panel_ui.get_by_role('button',name='Training universe').click();assert panel_ui.locator('.mv-facts strong').first.inner_text()=='962'
                        panel_ui.get_by_role('button',name='Separate stocks').click();assert panel_ui.locator('.mv-facts strong').first.inner_text()=='481'
                        assert panel_ui.locator('tbody tr').count()==7
                        panel_ui.get_by_text('Model and input provenance',exact=True).click();assert panel_ui.get_by_text(outlook['model_sha256'],exact=True).is_visible()
                        panel_ui.screenshot(path=str(out/f'validation-{width}.png'))
                    else:
                        panel_ui.get_by_role('heading',name='Historical model validation not available').wait_for(timeout=10000)
                        assert panel_ui.locator('.mv-bar-row').count()==0
                    if name in ('fictional','no_estimate','stale_evidence'):assert not queries,f'Private report requested for {name}'
                    else:
                        assert queries==[{'model_sha256':[outlook['model_sha256']],'training_end':[outlook['training_end']],'as_of':[outlook['as_of']]}],queries
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth') and not errors,(name,width,errors)
                    results.append({'case':name,'width':width,'pass':True,'validation_requests':len(queries)})
                    context.close()
            b.close()
    finally:
        if server:server.shutdown()
    (out/'results.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2))

if __name__=='__main__':main()
