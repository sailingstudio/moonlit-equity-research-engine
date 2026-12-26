"""Matched entry timing experiments, never an optimizer or a trading recommendation.

Each qualifying episode receives an equal starting cash budget. The three
frozen policies have the same terminal date, observed information and fees.
Every decision happens at a close, with execution on the next adjusted open.
"""
from __future__ import annotations

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import numpy as np

from src.historical_patterns import (_manifest,_file_hash,_fictional_database,select_events,
    canonical_hash,digest_file,LIMIT_BYTES,PAGE_SIZE,HORIZONS)
from src.market_hours import _calendar

VERSION='entry-timing-experiment-v1'
POLICIES={'immediate':'Next-session open','wait5':'Wait five sessions','wait_repair':'Wait for recovery and R1–R3'}
LIMITATIONS='Retrospective matched events, not a portfolio backtest or a trade instruction. Overlapping events cannot be compounded into a strategy NAV; selection, survivorship, data vintages and shared regimes matter. No intraday simulation, liquidity capacity, taxes or explicit dividend cash-flow timing/reinvestment transactions are modeled.'


def simulate_event(closes,opens,signals,cost_bps,*,horizon):
    """An event at t=0, common closing exit at t+h. Cash if no repair trigger.

    `signals[j]` contains the already-observed close state and grade at j;
    it is never used until j+1. Prices are on the same adjusted-close basis.
    A missing price for any required session suppresses the paired event.
    """
    if horizon not in HORIZONS or len(closes)!=horizon+1 or len(opens)!=horizon+1 or len(signals)!=horizon+1:raise ValueError('Invalid matched event geometry.')
    if type(cost_bps) is not int or not 0<=cost_bps<=100:raise ValueError('Invalid one-way transaction cost.')
    closes=np.asarray(closes,float);opens=np.asarray(opens,float)
    if not np.isfinite(closes).all() or not (closes>0).all() or not np.isfinite(opens[1:]).all() or not (opens[1:]>0).all():return None
    cost=cost_bps/10000.;trigger=next((j for j in range(1,min(20,horizon-1)+1) if signals[j] is not None and signals[j][0] in (6,7) and signals[j][1] in ('R1','R2','R3')),None)
    entries={'immediate':1,'wait5':6,'wait_repair':None if trigger is None else trigger+1}
    result={}
    for key,entry in entries.items():
        path=np.ones(horizon+1)
        if entry is not None:
            # Equal starting cash; buy-side fee reduces invested notional.
            # Marks after execution are at adjusted close, including entry day.
            path[entry:]=closes[entry:]/opens[entry]/(1+cost)
            path[-1]*=1-cost
            # Explicit execution mark captures the initial fee before close;
            # no unsupported intraday excursion is inferred.
            execution_path=np.r_[path[:entry],1/(1+cost),path[entry:]]
        else:execution_path=path
        if not np.isfinite(path).all() or not (path>0).all():return None
        result[key]={'entry_session':entry,'trigger_session':trigger if key=='wait_repair' else (entry-1),
            'entered':entry is not None,'terminal':float(path[-1]-1),'interim_min':float(execution_path.min()-1),
            'peak_trough':float(np.max(1-execution_path/np.maximum.accumulate(execution_path))),
            'path':(100*path).tolist()}
    return result


def summarize(events):
    n=len(events);summary={}
    if not n:return summary
    for key in POLICIES:
        legs=[e['policies'][key] for e in events];terminal=np.array([v['terminal'] for v in legs]);worst=np.array([v['interim_min'] for v in legs]);draw=np.array([v['peak_trough'] for v in legs]);paths=np.array([v['path'] for v in legs]);traded=[v for v in legs if v['entered']]
        summary[key]={'n':n,'entered':len(traded),'cash_events':n-len(traded),'mean':float(terminal.mean()),'median':float(np.median(terminal)),
            'positive':float((terminal>0).mean()),'p10':float(np.quantile(terminal,.1)),'p90':float(np.quantile(terminal,.9)),
            'entry_loss10':float((worst<=-.1+1e-12).mean()),'entry_loss20':float((worst<=-.2+1e-12).mean()),'peak_trough10':float((draw>=.1-1e-12).mean()),
            'mean_peak_trough':float(draw.mean()),'mean_path':paths.mean(axis=0).tolist(),
            'benchmark_excess':{}}
        for name in ('market','industry'):
            matched=[(e['policies'][key]['terminal'],e.get('benchmarks',{}).get(name)) for e in events if e.get('benchmarks',{}).get(name) is not None]
            summary[key]['benchmark_excess'][name]={'n':len(matched),'mean_excess':float(np.mean([a-b for a,b in matched])) if matched else None,'benchmark_mean':float(np.mean([b for a,b in matched])) if matched else None}
    return summary


def paired_comparisons(events):
    if not events:return {}
    groups={}
    for e in events:
        d=e['date'];q=(d[:4],(int(d[5:7])-1)//3);groups.setdefault(q,[]).append(e)
    results={}
    for key in ('wait5','wait_repair'):
        delta=lambda e:e['policies'][key]['terminal']-e['policies']['immediate']['terminal']
        a=np.array([delta(e) for e in events]);result={'mean_difference':float(a.mean()),'median_difference':float(np.median(a)),'win_frequency':float((a>0).mean()),'quarters':len(groups),'interval':None}
        if len(events)>=20 and len(groups)>=8:
            sums=np.array([sum(delta(e) for e in g) for g in groups.values()]);counts=np.array([len(g) for g in groups.values()]);rng=np.random.default_rng(42);idx=rng.integers(len(counts),size=(5000,len(counts)));means=sums[idx].sum(1)/counts[idx].sum(1)
            result['interval']=np.quantile(means,[.025,.975]).tolist()
        results[key]=result
    return results


def time_slices(events):
    groups={'Before 2020':[], '2020–2022':[], '2023 onward':[]}
    for e in events:
        y=int(e['date'][:4]);groups['Before 2020' if y<2020 else '2020–2022' if y<2023 else '2023 onward'].append(e)
    return [{'label':k,'n':len(g),'means':{p:float(np.mean([x['policies'][p]['terminal'] for x in g])) for p in POLICIES} if g else {}} for k,g in groups.items()]


def experiment(con,manifest,dataset_digest,*,cost_bps=25,**parameters):
    if type(cost_bps) is not int or not 0<=cost_bps<=100:raise ValueError('Invalid one-way transaction cost.')
    base,matched,mature=select_events(con,manifest,dataset_digest,**parameters)
    if base['status']!='available':return {**base,'version':VERSION}
    if manifest.get('execution_version')!='adjusted-open-v1':return {**base,'version':VERSION,'status':'unavailable','reason':'This earlier dataset has only adjusted closes. Rebuild from the authorized OHLCV CSV with the current builder; no opening-price proxy is substituted.'}
    horizon=base['parameters']['horizon'];page=base['parameters']['page'];events=[];withheld=0
    # Bound server-side interactive work; broad studies must narrow the query.
    if len(mature)>10000:return {**base,'version':VERSION,'status':'unavailable','reason':'More than 10,000 mature events match. Narrow the declared sample before running the entry experiment.'}
    calendar=_calendar('XNYS')
    for event in mature:
        ticker=event['ticker'];start=event['date'];end=event['end_date']
        dates=[x.date().isoformat() for x in calendar.sessions_in_range(start,end)]
        if len(dates)!=horizon+1:raise ValueError('Outcome horizon does not match the exchange calendar.')
        prices=con.execute('SELECT p.date,p.close,x.adjusted_open FROM prices p LEFT JOIN execution_prices x ON p.ticker=x.ticker AND p.date=x.date WHERE p.ticker=? AND p.date BETWEEN ? AND ? ORDER BY p.date',(ticker,start,end)).fetchall()
        if [x[0] for x in prices]!=dates:withheld+=1;continue
        closes=[x[1] for x in prices];opens=[x[2] for x in prices]
        if abs(closes[-1]/closes[0]-1-event['terminal'])>1e-8:raise ValueError('Historical terminal path does not reconcile.')
        states={x[0]:(x[1],x[2]) for x in con.execute('SELECT date,state,grade FROM signals WHERE ticker=? AND date BETWEEN ? AND ? ORDER BY date',(ticker,start,end))}
        policies=simulate_event(closes,opens,[states.get(d) for d in dates],cost_bps,horizon=horizon)
        if policies is None:withheld+=1;continue
        for leg in policies.values():
            leg['entry_date']=dates[leg['entry_session']] if leg['entry_session'] is not None else None
            leg['trigger_date']=dates[leg['trigger_session']] if leg['trigger_session'] is not None else None
        benchmarks={'market':None,'industry':None}
        if manifest.get('reference_execution_version')=='adjusted-reference-open-v1':
            for k,ref in (('market','market'),('industry','industry:'+event['industry'])):
                rows=con.execute('SELECT date,adjusted_open,close FROM reference_execution WHERE reference_key=? AND date BETWEEN ? AND ? ORDER BY date',(ref,start,end)).fetchall()
                if [x[0] for x in rows]==dates and all(np.isfinite(x[1]) and x[1]>0 and np.isfinite(x[2]) and x[2]>0 for x in rows):
                    cost=cost_bps/10000.;benchmarks[k]=float(rows[-1][2]/rows[1][1]*(1-cost)/(1+cost)-1)
        events.append({'ticker':ticker,'date':start,'end_date':end,'episode':event['episode'],'industry':event['industry'],'policies':policies,'benchmarks':benchmarks,
            'signal_close_market_excess':event['market_excess'],'signal_close_industry_excess':event['industry_excess']})
    params={**base['parameters'],'cost_bps':cost_bps};experiment_id=canonical_hash({'version':VERSION,'dataset':dataset_digest,'parameters':{k:v for k,v in params.items() if k!='page'},'source_sha256':digest_file(Path(__file__))})
    return {**base,'version':VERSION,'parameters':params,'experiment_id':experiment_id,'experiment_source_sha256':digest_file(Path(__file__)),
        'limitations':LIMITATIONS,'assumptions':{'allocation':'Equal independent initial cash per event (not a portfolio)',
        'cash_return':0,'execution':'First eligible next-session adjusted open; common adjusted close at signal+horizon; fixed one-way proportionate fee on entry and exit, applied only to traded events.',
        'risk_measure':'Net cash-to-close marks including initial cash and execution fee; intraday high/low not modeled.',
        'repair':'First close in next 1–20 sessions (before exit) with early/confirmed recovery and R1–R3; next open; otherwise remains cash.',
        'benchmarks':'When explicitly supplied, SPY and named industry reference buy at next adjusted open, sell at common exit close with identical fees. Missing reference opens/paths are withheld; separate matched denominators. Not a risk-matched portfolio benchmark.',
        'time_slices':'Fixed retrospective signal-date groups, not independent holdout validation.',
        'bootstrap':'Paired calendar-quarter cluster resampling, 5,000 fixed-seed draws; intervals require at least 20 paired events and eight quarters. Descriptive only.'},
        'summary':{'matched':len(matched),'mature':len(mature),'n':len(events),'withheld_execution':withheld,'tickers':len({e['ticker'] for e in events}),'dates':len({e['date'] for e in events}),
                   'policies':summarize(events),'comparisons':paired_comparisons(events),'time_slices':time_slices(events)},
        'events':events[page*PAGE_SIZE:(page+1)*PAGE_SIZE],'page_size':PAGE_SIZE,'pages':max(1,(len(events)+PAGE_SIZE-1)//PAGE_SIZE)}


def local_experiment(path,**params):
    if not path:return {'version':VERSION,'status':'unavailable','reason':'No local historical dataset configured. Build a dataset from authorized OHLCV and set MOONLIT_EVENT_DATASET.'}
    try:
        file=Path(path).resolve(strict=True);before=file.stat()
        if not file.is_file() or not 0<before.st_size<=LIMIT_BYTES:raise ValueError('Dataset unavailable.')
        digest=_file_hash(str(file),before.st_size,before.st_mtime_ns,before.st_ino)
        with closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as con:
            con.execute('PRAGMA query_only=ON');con.execute('PRAGMA trusted_schema=OFF')
            record=experiment(con,_manifest(con,'local_authorized'),digest,**params)
        after=file.stat()
        if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise ValueError('Dataset changed during research.')
        return record
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,OverflowError,ArithmeticError):
        return {'version':VERSION,'status':'unavailable','reason':'Configured dataset or execution assumptions could not be verified.'}


def demo_experiment(**params):
    data,manifest=_fictional_database()
    with closing(sqlite3.connect(':memory:')) as con:
        con.deserialize(data);con.execute('PRAGMA query_only=ON');return experiment(con,manifest,sha256(data).hexdigest(),**params)
