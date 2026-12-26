"""Local, reproducible conditional event studies on authorized adjusted prices.

No network, no accounts, no return forecast. The database is a separately
opted-in research dataset; it is not part of the portable live evidence record.
"""
from __future__ import annotations

from contextlib import closing
from datetime import date
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from typing import Any

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from src.entry_context import native_ohlcv_valid
from src.market_evidence import (lifecycle_features, replay_lifecycle, observed_risk_grade,
    LIFECYCLE_VERSION, LIVE_RISK_VERSION, STATE_NAMES, RISK_BAND_EPSILON)
from src.market_hours import _calendar

VERSION = "conditional-events-v1"
APPLICATION_ID = 0x4D4F4F4E
HORIZONS = (21, 63, 126)
COLUMNS = ("date", "ticker", "industry", "Open", "High", "Low", "Close", "Adj Close", "Volume", "spy", "industry_close")
REFERENCE_OPEN_COLUMNS=("spy_open","industry_open")
SYMBOL = re.compile(r"[A-Z0-9^=.-]{1,20}\Z")
LIMIT_BYTES = 1_000_000_000
PAGE_SIZE = 12
EPS = RISK_BAND_EPSILON
SOURCE_LIMIT = "User-supplied retrospective universe; point-in-time membership, delistings and corporate-action vintages are not independently verified."
STUDY_LIMIT = "Conditional historical associations, not calibrated forecasts or executable investment returns. Events may share market regimes; survivor bias and selection after observing current conditions may affect the estimates."
SCHEMA = """
CREATE TABLE manifest (json TEXT NOT NULL);
CREATE TABLE securities (ticker TEXT PRIMARY KEY, industry TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE prices (ticker TEXT NOT NULL, date TEXT NOT NULL, close REAL NOT NULL, PRIMARY KEY(ticker,date)) WITHOUT ROWID;
CREATE TABLE execution_prices (ticker TEXT NOT NULL, date TEXT NOT NULL, adjusted_open REAL NOT NULL, PRIMARY KEY(ticker,date)) WITHOUT ROWID;
CREATE TABLE reference_execution (reference_key TEXT NOT NULL, date TEXT NOT NULL, adjusted_open REAL NOT NULL, close REAL NOT NULL, PRIMARY KEY(reference_key,date)) WITHOUT ROWID;
CREATE TABLE signals (ticker TEXT NOT NULL, date TEXT NOT NULL, episode INTEGER NOT NULL, industry TEXT NOT NULL,
  state INTEGER NOT NULL, grade TEXT NOT NULL, fixed_depth REAL NOT NULL, rolling_depth REAL NOT NULL,
  rebound REAL NOT NULL, sector_excess REAL, PRIMARY KEY(ticker,date)) WITHOUT ROWID;
CREATE TABLE outcomes (ticker TEXT NOT NULL, date TEXT NOT NULL, horizon INTEGER NOT NULL, end_date TEXT NOT NULL,
  terminal REAL NOT NULL, interim_min REAL NOT NULL, peak_trough REAL NOT NULL, market_excess REAL, industry_excess REAL,
  PRIMARY KEY(ticker,date,horizon)) WITHOUT ROWID;
CREATE INDEX signals_filter ON signals(state,grade,industry,fixed_depth);
CREATE INDEX signals_episode ON signals(ticker,episode,date);
"""


def digest_file(path: Path) -> str:
    h=sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()


def canonical_hash(value: Any) -> str:
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def _date(value: str) -> str:
    if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:raise ValueError('Enter an ISO session date.')
    return value


def _finite(x):
    return float(x) if np.isfinite(x) else None


def validate_input(frame: pd.DataFrame, cutoff: str, signal_start: str):
    optional=set(REFERENCE_OPEN_COLUMNS) if set(REFERENCE_OPEN_COLUMNS)<=set(frame.columns) else set()
    if set(frame.columns)!=set(COLUMNS)|optional or frame.empty or len(frame)>2_500_000:raise ValueError('Expected documented local bars columns, optional paired reference opens, and at most 2.5 million rows.')
    if _date(signal_start)>_date(cutoff):raise ValueError('Signal start must precede the cutoff.')
    f=frame.loc[:,list(COLUMNS)+[k for k in REFERENCE_OPEN_COLUMNS if k in optional]].copy()
    if not f.date.astype(str).str.fullmatch(r'\d{4}-\d{2}-\d{2}').all():raise ValueError('Dates must be ISO completed exchange sessions.')
    f['date']=pd.to_datetime(f.date,format='%Y-%m-%d',errors='raise')
    f=f[f.date<=pd.Timestamp(cutoff)]
    if f.empty or f.date.max()!=pd.Timestamp(cutoff):raise ValueError('Cutoff date must be present in the input.')
    if f[['ticker','industry']].isna().any().any() or any(not SYMBOL.fullmatch(str(x)) or x in ('.','..') for x in set(f.ticker)|set(f.industry)):raise ValueError('Invalid ticker or industry reference symbol.')
    if f.duplicated(['ticker','date']).any() or f.ticker.nunique()>1000 or f.groupby('ticker').industry.nunique().gt(1).any():raise ValueError('Duplicate observations, changing reference assignments or too many securities.')
    sessions=_calendar('XNYS').sessions_in_range(f.date.min(),pd.Timestamp(cutoff))
    if not f.date.isin(sessions).all():raise ValueError('Non-exchange session observation.')
    for key in [*COLUMNS[3:],*optional]:
        if f[key].map(lambda v:isinstance(v,(bool,np.bool_))).any():raise ValueError('Boolean price input.')
        f[key]=pd.to_numeric(f[key],errors='raise').astype(float)
    for key in ('spy','industry_close',*optional):
        f[key]=f[key].where(np.isfinite(f[key])&f[key].gt(0))
    if f.groupby('date').spy.nunique().gt(1).any() or f.groupby(['date','industry']).industry_close.nunique().gt(1).any():raise ValueError('Conflicting same-date benchmark observations.')
    if optional and (f.groupby('date').spy_open.nunique().gt(1).any() or f.groupby(['date','industry']).industry_open.nunique().gt(1).any()):raise ValueError('Conflicting same-date benchmark opening observations.')
    return f,sessions


def build_database(con: sqlite3.Connection, bars: pd.DataFrame, *, source_sha256: str, source_label: str,
                   cutoff: str, signal_start: str, mode: str='local_authorized') -> dict:
    """Use the production state replay and exact risk-band classifier; future labels stored separately."""
    if not re.fullmatch(r'[0-9a-f]{64}',source_sha256) or not 1<=len(source_label)<=180 or mode not in ('local_authorized','synthetic_demo'):raise ValueError('Invalid source manifest.')
    source_identity={name:digest_file(Path(__file__).with_name(name)) for name in ('market_evidence.py','historical_patterns.py','entry_context.py','market_hours.py')}
    f,sessions=validate_input(bars,cutoff,signal_start)
    if mode=='synthetic_demo' and not f.ticker.str.startswith('DEMO-').all():raise ValueError('Fictional mode requires fictional symbols.')
    if mode=='local_authorized' and f.ticker.str.startswith('DEMO-').any():raise ValueError('Reserved demo symbols cannot enter a local dataset.')
    spy=f.groupby('date').spy.first().reindex(sessions)
    reference={k:g.groupby('date').industry_close.first().reindex(sessions) for k,g in f.groupby('industry')}
    dates=[d.date().isoformat() for d in sessions];n=len(dates)
    market_returns=spy.pct_change(fill_method=None)
    market_variance=market_returns.rolling(126,min_periods=126).var()
    con.executescript(SCHEMA);con.execute(f'PRAGMA application_id={APPLICATION_ID}');con.execute('PRAGMA user_version=3')
    ref_rows=0;ref_available='spy_open' in f.columns and 'industry_open' in f.columns
    if ref_available:
        refs={'market':(f.groupby('date').spy_open.first().reindex(sessions),spy)}
        refs.update({'industry:'+name:(g.groupby('date').industry_open.first().reindex(sessions),reference[name]) for name,g in f.groupby('industry')})
        for name,(opening,closing_price) in refs.items():
            rows=[(name,dates[j],float(o),float(c)) for j,(o,c) in enumerate(zip(opening,closing_price)) if np.isfinite(o) and np.isfinite(c) and o>0 and c>0]
            con.executemany('INSERT INTO reference_execution VALUES (?,?,?,?)',rows);ref_rows+=len(rows)
    universe=[];signal_count=0;outcome_count=0;price_count=0;execution_count=0
    for ticker,g in f.groupby('ticker',sort=True):
        industry=str(g.industry.iloc[0]);universe.append({'ticker':ticker,'industry':industry})
        con.execute('INSERT INTO securities VALUES (?,?)',(ticker,industry))
        a=g.set_index('date').reindex(sessions)
        valid=native_ohlcv_valid(a)&np.isfinite(a['Adj Close'])&a['Adj Close'].gt(0)
        c=a['Adj Close'].where(valid);features=lifecycle_features(c,a.Close.where(valid),a.Volume.where(valid),valid,spy)
        features['eligible'] &= spy.rolling(20,min_periods=20).count().eq(20)
        path=replay_lifecycle(c,features);sector=reference[industry];values=c.to_numpy(float)
        prices=[(ticker,dates[j],float(v)) for j,v in enumerate(values) if np.isfinite(v) and v>0]
        con.executemany('INSERT INTO prices VALUES (?,?,?)',prices);price_count+=len(prices)
        # Same-day adjustment factor translates the validated native open into
        # the adjusted-close convention. This is not a fill or a native quote.
        opening=(a.Open.where(valid)*c/a.Close.where(valid)).to_numpy(float)
        execution=[(ticker,dates[j],float(v)) for j,v in enumerate(opening) if np.isfinite(v) and v>0]
        con.executemany('INSERT INTO execution_prices VALUES (?,?,?)',execution);execution_count+=len(execution)
        if n<253 or 'episode' not in path:continue
        returns=c.pct_change(fill_method=None);down=np.sqrt((returns.clip(upper=0)**2).rolling(19,min_periods=19).mean()*252)
        dd=np.r_[np.full(19,np.nan),np.max(1-sliding_window_view(values,20)/np.maximum.accumulate(sliding_window_view(values,20),axis=1),axis=1)]
        sector_ex=(features.r20-(sector/sector.shift(19)-1)).where(sector.rolling(20,min_periods=20).count().eq(20))
        # Prior research requires a valid beta/volatility basis even though the
        # filter itself only uses the corrected observed downside band.
        observed=(path.state.notna()&path.episode.notna()&market_variance.gt(0)&returns.rolling(126,min_periods=126).count().eq(126)&(sessions>=pd.Timestamp(signal_start)))
        indices=np.flatnonzero(observed.to_numpy());signal_indices=[];signals=[]
        for j in indices:
            row=path.iloc[j];grade=observed_risk_grade(dd[j],down.iloc[j],corrected=True)
            if grade is None:continue
            sector_value=_finite(sector_ex.iloc[j]);depth=_finite(features.depth126.iloc[j]);fixed=_finite(row.fixed_depth);reb=_finite(row.rebound)
            if depth is None or fixed is None or reb is None:continue
            signals.append((ticker,dates[j],int(row.episode),industry,int(row.state),grade,fixed,depth,reb,sector_value));signal_indices.append(j)
        con.executemany('INSERT INTO signals VALUES (?,?,?,?,?,?,?,?,?,?)',signals);signal_count+=len(signals)
        outcomes=[]
        for h in HORIZONS:
            if n<=h:continue
            window=sliding_window_view(values,h+1);valid_window=np.isfinite(window).all(axis=1)&(window>0).all(axis=1)
            # Missing sessions/invalid bars invalidate an outcome, not the earlier signal.
            for j in signal_indices:
                if j+h>=n or not valid_window[j]:continue
                w=window[j];terminal=float(w[-1]/w[0]-1);interim=float(np.min(w/w[0]-1));peak=float(np.max(1-w/np.maximum.accumulate(w)))
                def excess(ref):
                    segment=ref.iloc[j:j+h+1]
                    return float(terminal-(segment.iloc[-1]/segment.iloc[0]-1)) if len(segment)==h+1 and segment.notna().all() else None
                outcomes.append((ticker,dates[j],h,dates[j+h],terminal,interim,peak,excess(spy),excess(sector)))
        con.executemany('INSERT INTO outcomes VALUES (?,?,?,?,?,?,?,?,?)',outcomes);outcome_count+=len(outcomes)
    if any(digest_file(Path(__file__).with_name(name))!=value for name,value in source_identity.items()):raise ValueError('Calculation source changed during dataset build.')
    manifest={'version':VERSION,'mode':mode,'source_sha256':source_sha256,'source_label':source_label,'cutoff':cutoff,'signal_start':signal_start,
              'history_start':dates[0],'universe_sha256':canonical_hash(universe),'universe_size':len(universe),'input_rows':len(f),'price_rows':price_count,'signal_rows':signal_count,'outcome_rows':outcome_count,
              'execution_version':'adjusted-open-v1','execution_rows':execution_count,
              'reference_execution_version':'adjusted-reference-open-v1' if ref_available else 'not_provided','reference_execution_rows':ref_rows,
              'source_identity':source_identity,'lifecycle_version':LIFECYCLE_VERSION,'risk_version':LIVE_RISK_VERSION,'horizons':list(HORIZONS),
              'basis':'USD native OHLCV and provider-adjusted closes; XNYS completed sessions; explicit same-date adjusted market and industry references.',
              'universe_limitation':SOURCE_LIMIT if mode!='synthetic_demo' else 'Generated fictional securities; no actual market data.'}
    con.execute('INSERT INTO manifest VALUES (?)',(json.dumps(manifest,sort_keys=True,allow_nan=False),));con.commit();return manifest


def build_file(csv: Path, destination: Path, *, source_label: str, cutoff: str, signal_start: str):
    if destination.exists() or not csv.is_file() or csv.stat().st_size>LIMIT_BYTES:raise ValueError('Input unavailable/too large or output already exists.')
    # Never overwrite an earlier dataset; atomically reserve a new path.
    source_digest=digest_file(csv)
    bars=pd.read_csv(csv,dtype={'date':str,'ticker':str,'industry':str},float_precision='round_trip')
    if digest_file(csv)!=source_digest:raise ValueError('Input changed during read.')
    destination.touch(exist_ok=False)
    try:
        with closing(sqlite3.connect(destination)) as con:result=build_database(con,bars,source_sha256=source_digest,source_label=source_label,cutoff=cutoff,signal_start=signal_start)
    except BaseException:
        destination.unlink(missing_ok=True);raise
    return {**result,'dataset_sha256':digest_file(destination)}


def _manifest(con: sqlite3.Connection, expected: str) -> dict:
    schema_version=con.execute('PRAGMA user_version').fetchone()[0]
    if con.execute('PRAGMA application_id').fetchone()[0]!=APPLICATION_ID or schema_version not in (1,2,3):raise ValueError('Incompatible historical dataset.')
    rows=con.execute('SELECT json FROM manifest LIMIT 2').fetchall()
    if len(rows)!=1 or len(rows[0][0])>16000:raise ValueError('Invalid manifest.')
    m=json.loads(rows[0][0]);keys={'version','mode','source_sha256','source_label','cutoff','signal_start','history_start','universe_sha256','universe_size','input_rows','price_rows','signal_rows','outcome_rows','source_identity','lifecycle_version','risk_version','horizons','basis','universe_limitation'}
    if schema_version>=2:keys|={'execution_version','execution_rows'}
    if schema_version>=3:keys|={'reference_execution_version','reference_execution_rows'}
    if not isinstance(m,dict) or set(m)!=keys or m['version']!=VERSION or m['mode']!=expected or m['horizons']!=list(HORIZONS) or m['lifecycle_version']!=LIFECYCLE_VERSION or m['risk_version']!=LIVE_RISK_VERSION:raise ValueError('Incompatible dataset manifest.')
    for k in ('cutoff','signal_start','history_start'):_date(m[k])
    for k in ('source_sha256','universe_sha256'):
        if not isinstance(m[k],str) or not re.fullmatch(r'[0-9a-f]{64}',m[k]):raise ValueError('Missing source digest.')
    for k in ('universe_size','input_rows','price_rows','signal_rows','outcome_rows'):
        if type(m[k]) is not int or not 0<=m[k]<=7_500_000:raise ValueError('Invalid coverage.')
    if m['history_start']>m['cutoff'] or m['signal_start']>m['cutoff'] or not isinstance(m['source_label'],str) or len(m['source_label'])>180:raise ValueError('Manifest date or source error.')
    if not isinstance(m['source_identity'],dict) or set(m['source_identity'])!={'market_evidence.py','historical_patterns.py','entry_context.py','market_hours.py'} or not all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x) for x in m['source_identity'].values()):raise ValueError('Source identity missing.')
    # Exclude tables supplied as views/virtual tables and do not load arbitrary extensions.
    tables={r[0] for r in con.execute("SELECT name FROM sqlite_schema WHERE type='table' AND sql NOT LIKE 'CREATE VIRTUAL TABLE%'")}
    if not {'manifest','securities','prices','signals','outcomes'}<=tables:raise ValueError('Invalid database schema.')
    if schema_version>=2 and ('execution_prices' not in tables or m['execution_version']!='adjusted-open-v1' or type(m['execution_rows']) is not int or not 0<=m['execution_rows']<=m['price_rows']):raise ValueError('Invalid execution-price manifest.')
    if schema_version>=3 and ('reference_execution' not in tables or m['reference_execution_version'] not in ('adjusted-reference-open-v1','not_provided') or type(m['reference_execution_rows']) is not int or not 0<=m['reference_execution_rows']<=7_500_000 or (m['reference_execution_version']=='not_provided' and m['reference_execution_rows']!=0)):raise ValueError('Invalid reference-execution manifest.')
    return m


def _quarter_intervals(rows):
    groups={}
    for row in rows:
        d=row['date'];k=(d[:4],(int(d[5:7])-1)//3);groups.setdefault(k,[]).append(row['terminal'])
    if len(rows)<20 or len(groups)<8:return None
    a=[np.array(g) for g in groups.values()];rng=np.random.default_rng(42);medians=[];positive=[]
    for _ in range(1000):
        x=np.concatenate([a[i] for i in rng.integers(len(a),size=len(a))]);medians.append(np.median(x));positive.append(np.mean(x>0))
    return {'quarters':len(a),'replicates':1000,'seed':42,'median_interval':np.quantile(medians,[.025,.975]).tolist(),'positive_interval':np.quantile(positive,[.025,.975]).tolist(),'method':'Quarter-cluster resampling; descriptive, not a forward prediction interval.'}


def select_events(con:sqlite3.Connection, manifest:dict, dataset_digest:str, *, ticker:str, as_of:str, horizon:int=63, depth:int=40,
          state:str='retest', risk:str='R4', scope:str='all', weak_rebound:bool=True, negative_industry:bool=True, page:int=0):
    """First qualifying signal per episode BEFORE outcome maturity; mature labels at the requested cutoff only."""
    ticker=ticker.upper();_date(as_of)
    if not SYMBOL.fullmatch(ticker) or ticker in ('.','..') or horizon not in HORIZONS or not 10<=depth<=80 or state not in ('any',*list(STATE_NAMES.values())[1:]) or risk not in ('any','R1','R2','R3','R4') or scope not in ('all','same_industry','own') or not 0<=page<=10000:raise ValueError('Invalid study parameters.')
    cutoff=min(as_of,manifest['cutoff']);params={'ticker':ticker,'as_of':as_of,'horizon':horizon,'depth':depth,'state':state,'risk':risk,'scope':scope,'weak_rebound':weak_rebound,'negative_industry':negative_industry,'page':page}
    source_matches=sum(digest_file(Path(__file__).with_name(name))==value for name,value in manifest['source_identity'].items())
    meta={**manifest,'dataset_sha256':dataset_digest,'effective_cutoff':cutoff,'source_matches':source_matches,'source_files':len(manifest['source_identity'])}
    ident=con.execute('SELECT industry FROM securities WHERE ticker=?',(ticker,)).fetchone();industry=ident[0] if ident else None
    base={'version':VERSION,'status':'available','parameters':params,'dataset':meta,'industry':industry,'limitations':STUDY_LIMIT,'study_id':canonical_hash({'dataset':dataset_digest,'parameters':{k:v for k,v in params.items() if k!='page'}})}
    if scope=='same_industry' and industry is None:return {**base,'status':'unavailable','reason':'The requested security has no industry assignment in this local dataset.'},[],[]
    where=['date<=?','fixed_depth>=?'];args=[cutoff,depth/100]
    if state!='any':where.append('state=?');args.append(next(k for k,v in STATE_NAMES.items() if v==state))
    if risk!='any':where.append('grade=?');args.append(risk)
    if weak_rebound:where.append('rebound<=?');args.append(.10)
    if negative_industry:where.append('sector_excess<0')
    where.append('ticker=?' if scope=='own' else 'ticker<>?');args.append(ticker)
    if scope=='same_industry':where.append('industry=?');args.append(industry)
    if scope=='own':
        current=con.execute('SELECT episode FROM signals WHERE ticker=? AND date=?',(ticker,cutoff)).fetchone()
        if current is not None:where.append('episode<>?');args.append(current[0])
    query=f'''WITH ranked AS (SELECT *,ROW_NUMBER() OVER(PARTITION BY ticker,episode ORDER BY date) AS selection FROM signals WHERE {' AND '.join(where)})
      SELECT s.ticker,s.date,s.episode,s.industry,s.state,s.grade,s.fixed_depth,s.rolling_depth,s.rebound,s.sector_excess,
      o.end_date,o.terminal,o.interim_min,o.peak_trough,o.market_excess,o.industry_excess
      FROM ranked s LEFT JOIN outcomes o ON s.ticker=o.ticker AND s.date=o.date AND o.horizon=? AND o.end_date<=? WHERE s.selection=1 ORDER BY s.date DESC,s.ticker'''
    con.row_factory=sqlite3.Row
    selected=[dict(row) for row in con.execute(query,(*args,horizon,cutoff))]
    # An industry-matched terminal comparison is required if the signal filter
    # uses relative industry weakness; missing reference outcome is not zero.
    rows=[r for r in selected if r['end_date'] is not None and (not negative_industry or r['industry_excess'] is not None)]
    if any(not all(np.isfinite(r[k]) for k in ('terminal','interim_min','peak_trough','fixed_depth','rebound')) or not -1<=r['interim_min']<=0 or not 0<=r['peak_trough']<1 or r['terminal']<=-1 for r in rows):raise ValueError('Invalid outcome values in local dataset.')
    return base,selected,rows


def study(con:sqlite3.Connection, manifest:dict, dataset_digest:str, **parameters):
    """Historical observation study on the shared, immutable event selection."""
    base,selected,rows=select_events(con,manifest,dataset_digest,**parameters)
    if base['status']!='available':return base
    page=base['parameters']['page'];horizon=base['parameters']['horizon']
    n=len(rows);summary={'matched':len(selected),'n':n,'withheld_or_immature':len(selected)-n,'tickers':len({r['ticker'] for r in rows}),'dates':len({r['date'] for r in rows})}
    if n:
        terminal=np.array([r['terminal'] for r in rows]);loss=np.array([r['interim_min'] for r in rows]);dd=np.array([r['peak_trough'] for r in rows]);q=np.quantile(terminal,[.1,.25,.5,.75,.9]);sector=[r['industry_excess'] for r in rows if r['industry_excess'] is not None];market=[r['market_excess'] for r in rows if r['market_excess'] is not None]
        counts=np.histogram(terminal,[-np.inf,-.5,-.3,-.2,-.1,0,.1,.2,.3,.5,1,np.inf])[0].tolist()
        summary.update(mean=float(terminal.mean()),median=float(q[2]),p10=float(q[0]),p25=float(q[1]),p75=float(q[3]),p90=float(q[4]),positive=float((terminal>0).mean()),entry_loss10=float((loss<=-.10+EPS).mean()),entry_loss20=float((loss<=-.20+EPS).mean()),peak_trough10=float((dd>=.10-EPS).mean()),median_sector_excess=float(np.median(sector)) if sector else None,sector_n=len(sector),median_market_excess=float(np.median(market)) if market else None,market_n=len(market),histogram=counts,intervals=_quarter_intervals(rows))
    items=[]
    for row in rows[page*PAGE_SIZE:(page+1)*PAGE_SIZE]:
        prices=con.execute('SELECT close FROM prices WHERE ticker=? AND date BETWEEN ? AND ? ORDER BY date',(row['ticker'],row['date'],row['end_date'])).fetchall()
        path=[float(x[0]) for x in prices]
        if len(path)!=horizon+1 or not all(np.isfinite(x) and x>0 for x in path) or abs(path[-1]/path[0]-1-row['terminal'])>1e-8:raise ValueError('Outcome path does not reconcile.')
        items.append({**row,'state':STATE_NAMES[row['state']],'path':[100*x/path[0] for x in path]})
    return {**base,'summary':summary,'events':items,'page_size':PAGE_SIZE,'pages':max(1,(n+PAGE_SIZE-1)//PAGE_SIZE)}


@lru_cache(maxsize=3)
def _file_hash(path:str,size:int,modified:int,inode:int) -> str:
    return digest_file(Path(path))


def local_study(path:str|None, **params):
    if not path:return {'version':VERSION,'status':'unavailable','reason':'No local historical dataset configured. Build a dataset from authorized prices and set MOONLIT_EVENT_DATASET.'}
    try:
        file=Path(path).resolve(strict=True);st=file.stat()
        if not file.is_file() or not 0<st.st_size<=LIMIT_BYTES:raise ValueError('Dataset unavailable.')
        digest=_file_hash(str(file),st.st_size,st.st_mtime_ns,st.st_ino)
        with closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as con:
            con.execute('PRAGMA query_only=ON');con.execute('PRAGMA trusted_schema=OFF')
            record=study(con,_manifest(con,'local_authorized'),digest,**params)
        after=file.stat()
        if (st.st_size,st.st_mtime_ns,st.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise ValueError('Dataset changed during query.')
        return record
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,OverflowError):
        return {'version':VERSION,'status':'unavailable','reason':'Configured dataset could not be verified or opened. Check the local dataset format and manifest.'}


@lru_cache(maxsize=1)
def _fictional_database():
    """Build small data from generated paths; no external data, no actual securities."""
    sessions=_calendar('XNYS').sessions_in_range('2019-01-02','2026-12-24');n=len(sessions);t=np.arange(n)
    # Stable synthetic price paths with repeated declines and recovery/retest phases.
    market=100*np.exp(.0001*t+.015*np.sin(t/19));groups={'DEMO-I1':100*np.exp(.00012*t+.02*np.sin(t/14)),'DEMO-I2':100*np.exp(.00013*t+.02*np.cos(t/18))}
    frames=[]
    for k in range(8):
        ticker=f'DEMO-{chr(65+k)}';industry='DEMO-I1' if k<5 else 'DEMO-I2';price=90*np.exp(.0002*t+.006*np.sin(t/(7+k*.2)))
        for start in range(310+7*k,n-180,320):
            anchor=price[start-1];low=.36+.025*(k%4);segments=[np.linspace(anchor,anchor*low,30),np.linspace(anchor*low,anchor*(low+.20),12),np.linspace(anchor*(low+.20),anchor*(low+.02),9),np.linspace(anchor*(low+.02),anchor*(.23+.14*(k%5)),76),np.linspace(anchor*(.23+.14*(k%5)),price[min(start+159,n-1)],33)];price[start:start+160]=np.concatenate(segments)
        # Add varied daily moves to create diverse path risk and rebound outcomes.
        price*=1+.012*np.sin(t*(.67+k*.06))
        d=pd.DataFrame({'date':sessions.strftime('%Y-%m-%d'),'ticker':ticker,'industry':industry,'Open':price,'High':price*1.01,'Low':price*.99,'Close':price,'Adj Close':price,'Volume':1_500_000,'spy':market,'industry_close':groups[industry],'spy_open':market,'industry_open':groups[industry]});frames.append(d)
    bars=pd.concat(frames,ignore_index=True);b=bars.to_csv(index=False).encode();con=sqlite3.connect(':memory:')
    try:
        manifest=build_database(con,bars,source_sha256=sha256(b).hexdigest(),source_label='Deterministic generated research examples',cutoff='2026-12-24',signal_start='2020-01-02',mode='synthetic_demo');return con.serialize(),manifest
    finally:con.close()


def demo_study(**params):
    data,manifest=_fictional_database();con=sqlite3.connect(':memory:')
    try:
        con.deserialize(data);con.execute('PRAGMA query_only=ON');return study(con,manifest,sha256(data).hexdigest(),**params)
    finally:con.close()
