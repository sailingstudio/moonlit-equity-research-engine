"""Conditional events: local, deterministic, prefix-only selection and mature labels."""
import json
from pathlib import Path
import sqlite3
import numpy as np
import pytest
from fastapi.testclient import TestClient
from src.historical_patterns import (_fictional_database, _manifest, demo_study, local_study, study,
    canonical_hash, build_database, VERSION, PAGE_SIZE)
from src.market_evidence import observed_risk_grade, risk_metrics
from server.moonlit_main import app


@pytest.fixture(scope='module')
def demo_db():return _fictional_database()


def test_fictional_filters_and_distribution(demo_db):
    p=demo_study(ticker='DEMO-E',as_of='2026-12-24',scope='same_industry')
    assert p['status']=='available' and p['dataset']['mode']=='synthetic_demo'
    assert p['dataset']['universe_size']==8 and p['summary']['n']>0
    assert p['summary']['n']==sum(p['summary']['histogram'])
    assert p['summary']['matched']==p['summary']['n']+p['summary']['withheld_or_immature']
    assert len(p['events'])<=PAGE_SIZE and all(x['ticker']!='DEMO-E' and x['industry']==p['industry'] for x in p['events'])
    for e in p['events']:
        assert len(e['path'])==64 and e['path'][0]==pytest.approx(100)
        assert e['path'][-1]/100-1==pytest.approx(e['terminal'])
        assert min(e['path'])/100-1==pytest.approx(e['interim_min'])
        assert e['peak_trough']==pytest.approx(max(1-np.array(e['path'])/np.maximum.accumulate(e['path'])))
        assert e['end_date']<='2026-12-24'
    p2=demo_study(ticker='DEMO-E',as_of='2026-12-24',scope='same_industry',page=1)
    assert p2['study_id']==p['study_id'] and p2['summary']==p['summary']
    assert not {x['date']+x['ticker'] for x in p2['events']} & {x['date']+x['ticker'] for x in p['events']}
    q=demo_study(ticker='DEMO-E',as_of='2022-12-30',scope='same_industry',horizon=126)
    assert q['dataset']['effective_cutoff']=='2022-12-30' and all(x['end_date']<='2022-12-30' for x in q['events'])
    assert demo_study(ticker='DEMO-E',as_of='2026-12-24',scope='same_industry',depth=80)['summary']['n']==0


def test_first_match_selected_before_outcome_maturity(demo_db):
    raw,manifest=demo_db;con=sqlite3.connect(':memory:');con.deserialize(raw)
    try:
        # Select earlier point with no matured outcome. A later qualifying
        # signal from the same episode must NOT replace it.
        con.execute('DELETE FROM signals');con.execute('DELETE FROM outcomes');con.execute('DELETE FROM prices')
        candidates=[('DEMO-A','2026-01-02',1,'DEMO-I1',9,'R4',.50,.50,.05,-.10),('DEMO-A','2026-01-05',1,'DEMO-I1',9,'R4',.52,.52,.06,-.10)]
        con.executemany('INSERT INTO signals VALUES (?,?,?,?,?,?,?,?,?,?)',candidates)
        con.execute('INSERT INTO outcomes VALUES (?,?,?,?,?,?,?,?,?)',('DEMO-A','2026-01-05',21,'2026-02-05',.25,0.,0.,.20,.20))
        result=study(con,manifest,'a'*64,ticker='DEMO-E',as_of='2026-12-24',horizon=21)
        assert result['summary']['matched']==1 and result['summary']['n']==0
    finally:con.close()


def test_local_access_fail_closed(tmp_path,demo_db):
    assert local_study(None,ticker='AMKR',as_of='2026-12-24')['status']=='unavailable'
    bad=tmp_path/'not-research.sqlite3';bad.write_text('not a database')
    assert local_study(str(bad),ticker='AMKR',as_of='2026-12-24')['status']=='unavailable'
    fake=tmp_path/'demo.sqlite3';fake.write_bytes(demo_db[0])
    assert local_study(str(fake),ticker='AMKR',as_of='2026-12-24')['status']=='unavailable'


def test_http_local_mode_and_demo(monkeypatch,demo_db):
    monkeypatch.delenv('MOONLIT_EVENT_DATASET',raising=False)
    client=TestClient(app,base_url='http://127.0.0.1')
    base='/api/historical-patterns?ticker=DEMO-E&as_of=2026-12-24&fictional=true&horizon=63'
    r=client.get(base);assert r.status_code==200
    assert r.json()==demo_study(ticker='DEMO-E',as_of='2026-12-24')
    assert client.get(base.replace('horizon=63','horizon=64')).status_code==400
    assert client.get(base.replace('DEMO-E','AMKR')).status_code==400
    assert client.get(base.replace('fictional=true','fictional=false')).status_code==400
    assert client.get(base,headers={'Sec-Fetch-Site':'cross-site'}).status_code==403
    r=client.get('/api/historical-patterns?ticker=AMKR&as_of=2026-12-24');assert r.status_code==200 and r.json()['status']=='unavailable'
