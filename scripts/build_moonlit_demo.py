"""Deterministic four fictional cases, through the actual market engine.

No network, no vendor rates, no holdings. Fixture provider semantics emulate the
validated input contract; the exported passport explicitly identifies synthetic mode.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from src.market_hours import _calendar
from src.market_evidence import compute_market
from src.research_evidence import build_evidence, brief, CONTEXTS
from src.entry_context import compute_entry_context
from src.risk_reconciliation import risk_grade_reconciliation
from src.evidence_registry import registry
from server.evidence_passport import attach_passport

ROOT=Path(__file__).resolve().parents[1]
DATE='2026-12-24'
GENERATED='2026-12-25T01:00:00+00:00'


def demo_payload(case):
    idx=_calendar('XNYS').sessions_in_range('2024-01-02',DATE)
    t=np.arange(len(idx)); n=len(t)
    baseline=100*np.exp(.00020*t+.008*np.sin(t/6))
    benchmark=100*np.exp(.00024*t+.009*np.sin(t/13))
    price=baseline.copy()
    if case=='entry':
        price[-45:-13]=np.linspace(baseline[-46],baseline[-46]*.70,32)
        price[-13:]=np.linspace(price[-14],baseline[-46]*.79,13)
    elif case=='downside':
        price[-60:-25]=np.linspace(baseline[-61],baseline[-61]*.66,35)
        price[-25:-10]=np.linspace(price[-26],baseline[-61]*.77,15)
        price[-10:]=np.linspace(price[-11],baseline[-61]*.61,10)
    elif case=='upside':
        price[-45:-25]=np.linspace(baseline[-46],baseline[-46]*.86,20)
        price[-25:]=np.linspace(price[-26],baseline[-46]*1.01,25)
    symbol = {'entry':'DEMO-A','downside':'DEMO-B','upside':'DEMO-C','missing':'DEMO-D'}[case]
    a=pd.DataFrame({k:price for k in ('Open','High','Low','Close','Adj Close')},index=idx)
    a['Volume']=1_000_000 + (np.arange(n)%7)*20_000
    a.attrs['adjusted_close_source']='provider'  # deliberately simulates verified-source contract
    m=pd.DataFrame({'Close':benchmark},index=idx);m.attrs['price_kind']='adjusted_close'
    current='behind' if case=='missing' else 'current'
    s={'completed_market_date':'2026-12-23' if case=='missing' else DATE,'expected_completed_date':DATE,'market_status':current,'calendar':'XNYS',
       'history_integrity':{'status':'verified','completed_rows_checked':252},'sources':[{'name':'Fictional bars','provider':'synthetic demo generator','basis':'illustrative numbers; not market data','observation':DATE,'retrieved_at':GENERATED,'status':'synthetic'}]}
    core=compute_market(a,{'SPY':m},s,instrument_scope='full_equity',currency='USD')
    old=compute_entry_context(a,s,ticker=symbol,instrument_scope='full_equity',currency='USD')
    ratings=risk_grade_reconciliation(s,old)
    # The fictional instruments never inherit real retrospective R cohorts.
    ratings['version']='synthetic-demo-no-real-history'
    target={'ticker':symbol,'quote_session':DATE,'status':'available','retrieved_at':GENERATED,
            'trailing': 24.0 if case=='entry' else 11.0 if case=='downside' else 31.,
            'forward': 19.0 if case=='entry' else 8.0 if case=='downside' else 25.,
            'trailing_eps': float(price[-1])/(24.0 if case=='entry' else 11.0 if case=='downside' else 31.),
            'forward_eps':float(price[-1])/(19.0 if case=='entry' else 8.0 if case=='downside' else 25.)}
    if case=='missing':target={'status':'unavailable','reason':'Intentional missing fictional data.'}
    health={'status':'limited','scope':'operating_company','financial_currency':'USD','checks_available':2,'checks_total':8,'period':'2025-12-31','label':'Fictional partial evidence','reason':'Illustrative only; actual company financials not supplied.'}
    if case=='missing': health={'status':'unavailable','reason':'Intentional missing fictional data.'}
    return {'ticker':symbol,'quote_currency':'USD','instrument_scope':'full_equity','fetched_at':GENERATED,
            'data_spine':s,'second_gate_market':core,'risk_reconciliation':ratings,'financial_health':health,'valuation_target':target,
            'name':'Fictional research example','as_of':s['completed_market_date'],'price':float(price[-1]),'change':None,
            'price_history':[{'date':str(d.date()),'close':float(px),'adjusted_close':float(px),'volume':int(vo),'completed':True} for d,px,vo in zip(idx,price,a['Volume'])]}


def build_demo(case):
    p=demo_payload(case)
    evidence=build_evidence(p);factors=registry();briefs={k:brief(evidence,k) for k in CONTEXTS}
    passport=attach_passport(evidence,evidence,briefs,factors,data_mode='synthetic_demo')
    return {'evidence':evidence,'brief':briefs['entry' if case=='missing' else case],'briefs':briefs,'factor_registry':factors,'passport':passport}

if __name__=='__main__':
    dest=ROOT/'moonlit_sdk'/'fixtures';dest.mkdir(parents=True,exist_ok=True)
    for case in ('entry','downside','upside','missing'):
        out=build_demo(case)
        (dest/(case+'.json')).write_text(json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
        print(case,out['evidence']['evidence_id'])
    from scripts.build_moonlit_showcase import write_showcase
    print('showcase',write_showcase()['evidence']['evidence_id'])
