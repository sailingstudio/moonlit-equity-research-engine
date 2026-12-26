"""Frozen, paired entry experiments. Fictional data only, no provider or trading."""
import sqlite3
import json
from pathlib import Path
import numpy as np
import pytest
from fastapi.testclient import TestClient
from src.historical_patterns import _fictional_database, _manifest, demo_study, study
from src.strategy_lab import simulate_event, demo_experiment, experiment, local_experiment, paired_comparisons
from server.moonlit_main import app


def fixture_paths(h=21):
    close=np.linspace(100,120,h+1);opening=close.copy();signals=[None]*(h+1)
    opening[1]=101;opening[6]=110;opening[9]=103
    return close,opening,signals


def test_exact_next_open_fee_and_same_exit():
    c,o,s=fixture_paths();s[8]=(6,'R2');result=simulate_event(c,o,s,25,horizon=21)
    f=.9975/1.0025
    assert result['immediate']['entry_session']==1
    assert result['wait5']['entry_session']==6
    assert result['wait_repair']['entry_session']==9
    assert result['wait_repair']['trigger_session']==8
    for k,j in [('immediate',1),('wait5',6),('wait_repair',9)]:
        x=result[k];assert x['terminal']==pytest.approx(c[-1]/o[j]*f-1)
        assert x['path'][:j]==[100.]*j
        assert x['path'][-1]==pytest.approx(100*(1+x['terminal']))
        assert x['interim_min']<=0 and x['peak_trough']>=0


def test_wait_repair_has_no_lookahead_and_no_forced_fill():
    c,o,s=fixture_paths(63);s[0]=(7,'R1');s[5]=(6,'R4');s[21]=(7,'R1')
    no=simulate_event(c,o,s,0,horizon=63)['wait_repair']
    assert no['entry_session'] is None and no['terminal']==0 and no['path']==[100.]*64
    s[15]=(7,'R3');s[17]=(6,'R1');yes=simulate_event(c,o,s,0,horizon=63)['wait_repair']
    assert yes['trigger_session']==15 and yes['entry_session']==16
    s[15]=(7,'R4');assert simulate_event(c,o,s,0,horizon=63)['wait_repair']['entry_session']==18
    # Future conditions after an already executed entry cannot alter that choice.
    s[19]=(7,'R1');assert simulate_event(c,o,s,0,horizon=63)['wait_repair']['entry_session']==18


def test_missing_execution_price_withholds_all_three():
    c,o,s=fixture_paths();o[6]=np.nan;assert simulate_event(c,o,s,25,horizon=21) is None
    c,o,s=fixture_paths();c[-1]=np.nan;assert simulate_event(c,o,s,25,horizon=21) is None
    c,o,s=fixture_paths()
    for cost in [-1,101,True,1.5]:
        with pytest.raises(ValueError):simulate_event(c,o,s,cost,horizon=21)


def test_historical_event_selection_and_cost_sensitivity_exact():
    params={'ticker':'DEMO-E','as_of':'2026-12-24','scope':'same_industry','horizon':63}
    events=demo_study(**params);zero=demo_experiment(**params,cost_bps=0);fees=demo_experiment(**params,cost_bps=25);next_page=demo_experiment(**params,page=1,cost_bps=25)
    assert zero['status']==fees['status']=='available'
    assert fees['summary']['n']==events['summary']['n']>0 and fees['summary']['withheld_execution']==0
    assert fees['study_id']==events['study_id'] and fees['experiment_id']==next_page['experiment_id'] and fees['experiment_id']!=zero['experiment_id']
    assert fees['summary']==next_page['summary']
    assert {(e['ticker'],e['date']) for e in events['events']}=={(e['ticker'],e['date']) for e in fees['events']}
    assert not {(e['ticker'],e['date']) for e in next_page['events']}&{(e['ticker'],e['date']) for e in fees['events']}
    for a,b in zip(zero['events'],fees['events']):
        assert (a['ticker'],a['date'])==(b['ticker'],b['date'])
        for k in a['policies']:
            x,y=a['policies'][k],b['policies'][k]
            assert x['entered']==y['entered'] and x['entry_date']==y['entry_date']
            assert y['terminal']==pytest.approx((1+x['terminal'])*(.9975/1.0025)-1 if x['entered'] else 0)
        assert b['end_date']<='2026-12-24'
        for ref in ('market','industry'):
            assert b['benchmarks'][ref]==pytest.approx((1+a['benchmarks'][ref])*(.9975/1.0025)-1)
    assert sum(x['n'] for x in fees['summary']['time_slices'])==fees['summary']['n']
    assert fees['summary']['policies']['immediate']['benchmark_excess']['market']['n']==fees['summary']['n']


def test_v1_close_only_dataset_never_invents_open():
    raw,manifest=_fictional_database();con=sqlite3.connect(':memory:');con.deserialize(raw)
    m={k:v for k,v in manifest.items() if k not in ('execution_version','execution_rows','reference_execution_version','reference_execution_rows')}
    try:
        con.execute('DROP TABLE execution_prices');con.execute('DROP TABLE reference_execution');con.execute('PRAGMA user_version=1');con.execute('UPDATE manifest SET json=?',(json.dumps(m),))
        assert _manifest(con,'synthetic_demo')==m
        old=study(con,m,'a'*64,ticker='DEMO-E',as_of='2026-12-24');assert old['status']=='available' and old['summary']['n']>0
        result=experiment(con,m,'a'*64,ticker='DEMO-E',as_of='2026-12-24');assert result['status']=='unavailable' and 'no opening-price proxy' in result['reason']
    finally:con.close()


def test_missing_reference_execution_is_not_zero_excess():
    raw,manifest=_fictional_database();con=sqlite3.connect(':memory:');con.deserialize(raw)
    try:
        con.execute('DELETE FROM reference_execution')
        r=experiment(con,manifest,'b'*64,ticker='DEMO-E',as_of='2026-12-24')
        assert r['summary']['n']>0
        for key in r['summary']['policies']:
            assert r['summary']['policies'][key]['benchmark_excess']['market']=={'n':0,'mean_excess':None,'benchmark_mean':None}
    finally:con.close()


def test_maturity_and_zero_matched_cases():
    r=demo_experiment(ticker='DEMO-E',as_of='2022-12-30',horizon=126)
    assert all(e['end_date']<='2022-12-30' for e in r['events'])
    empty=demo_experiment(ticker='DEMO-E',as_of='2026-12-24',depth=80)
    assert empty['summary']['n']==0 and empty['summary']['comparisons']=={}


def test_api_local_only_and_fictional(monkeypatch):
    monkeypatch.delenv('MOONLIT_EVENT_DATASET',raising=False)
    c=TestClient(app,base_url='http://127.0.0.1');base='/api/strategy-lab?ticker=DEMO-E&as_of=2026-12-24&fictional=true&cost_bps=25'
    x=c.get(base);assert x.status_code==200 and x.json()==demo_experiment(ticker='DEMO-E',as_of='2026-12-24')
    assert c.get(base.replace('DEMO-E','AMKR')).status_code==400
    assert c.get(base.replace('cost_bps=25','cost_bps=101')).status_code==422
    assert c.get(base,headers={'Sec-Fetch-Site':'cross-site'}).status_code==403
    r=c.get('/api/strategy-lab?ticker=AMKR&as_of=2026-12-24');assert r.status_code==200 and r.json()['status']=='unavailable'
