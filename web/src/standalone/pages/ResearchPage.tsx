import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Star, ShieldCheck, Target, TrendingUp } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ErrorState, LoadingState } from '../../components/States'
import { percent, tone } from '../../lib/format'
import { moonlitApi, type IntradayPayload, type WatchlistPayload } from '../moonlit-api'
import { SourceAccess } from '../components/SourceAccess'
import { SecuritySearch } from '../components/SecuritySearch'
import { OfflineDemo } from '../components/OfflineDemo'
import { HistoricalPatterns } from '../components/HistoricalPatterns'
import { TimingCheck } from '../components/TimingCheck'
import { DataProvenance } from '../components/DataProvenance'
import { FundamentalsTab } from '../components/ResearchEvidenceTabs'
import { quotePrice, savedMarketObservation, marketStateLabel } from '../workbench-evidence'
import { fullMoonAsset } from '../moon-phases'
import { allowResearchRequest, researchWasRequested, rememberResearchTicker } from '../research-session'
import { Wordmark } from '../MoonlitShell'

import { ResearchSectionNav, researchTabs } from '../components/ResearchSectionNav'

export function ResearchPage() {
  const { ticker: rawTicker } = useParams()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const ticker = (rawTicker || '').toUpperCase()
  const queryClient = useQueryClient()
  const preview=useQuery({queryKey:['moonlit-preview-config'],queryFn:moonlitApi.previewConfig,retry:false,staleTime:60_000})
  const liveEnabled=preview.isSuccess&&preview.data?.provider_reads_enabled===true
  const [,setIntentVersion]=useState(0)
  const requested=Boolean(ticker)&&researchWasRequested(ticker)
  const providerRequestAllowed=liveEnabled&&requested
  const startResearch=()=>{allowResearchRequest(ticker);setIntentVersion(x=>x+1)}
  const openResearch=(next:string)=>{allowResearchRequest(next);navigate(`/research/${next}`)}
  const activeTab = researchTabs.some((tab) => tab.id === searchParams.get('tab')) ? searchParams.get('tab')! : 'timing'
  const selectTab=(id:string)=>{setSearchParams({tab:id});window.scrollTo({top:0});requestAnimationFrame(()=>document.querySelector<HTMLButtonElement>('.moonlit-research-tabs button[aria-current="page"]')?.focus({preventScroll:true}))}
  const query = useQuery({ queryKey: ['moonlit-research', ticker], queryFn: () => moonlitApi.research(ticker), enabled: providerRequestAllowed, staleTime: Infinity, refetchOnMount:false, retryOnMount:false, retry:false })
  const valuationQuery=useQuery({queryKey:['moonlit-valuation',ticker,query.data?.fetched_at],queryFn:()=>moonlitApi.valuation(ticker),enabled:providerRequestAllowed&&!!query.data&&activeTab==='fundamentals',staleTime:Infinity,refetchOnMount:false,retryOnMount:false,retry:false})
  const intradayQuery = useQuery({ queryKey: ['moonlit-intraday', ticker], queryFn: () => moonlitApi.intraday(ticker), enabled: providerRequestAllowed, staleTime: Infinity, refetchOnMount:false, retryOnMount:false, retry: false })
  const watchlistQuery = useQuery({ queryKey: ['moonlit-watchlist'], queryFn: moonlitApi.watchlist, enabled: Boolean(ticker)&&liveEnabled, staleTime: 5 * 60_000 })
  const refresh=useMutation({mutationFn:async(input:{symbol:string;previousDate?:string|null})=>{
    await queryClient.cancelQueries({queryKey:["moonlit-research",input.symbol],exact:true})
    return moonlitApi.research(input.symbol,true)
  },onSuccess:(p,input)=>{
    queryClient.setQueryData(["moonlit-research",input.symbol],p);
    for(const key of ["moonlit-intraday"])void queryClient.invalidateQueries({queryKey:[key,input.symbol]});
    void queryClient.invalidateQueries({queryKey:["moonlit-valuation",input.symbol]});
    void queryClient.invalidateQueries({queryKey:["moonlit-timing",input.symbol]});
    void queryClient.invalidateQueries({queryKey:["moonlit-watchlist"],exact:true})
  }})
  const watchlist = useMutation({
    mutationFn: () => moonlitApi.addWatchlist(ticker),
    onSuccess: (response) => {
      queryClient.setQueryData<WatchlistPayload>(['moonlit-watchlist'], (current) => current?({...current,items:response.items}):undefined);void queryClient.invalidateQueries({queryKey:['moonlit-watchlist']})
    },
  })

  useEffect(() => {
    if (ticker&&providerRequestAllowed&&query.data) rememberResearchTicker(ticker)
  }, [ticker,providerRequestAllowed,query.data])

  if (!ticker) return <ResearchLandingPage />
  if(preview.isPending)return <LoadingState label="Checking whether market data access is enabled"/>
  if(preview.isError)return <div className="page moonlit-offline-page"><header className="wb-header"><div><span className="wb-index">SOURCE SETTINGS UNAVAILABLE</span><h2>{ticker} · source configuration unavailable</h2><p role="status">Cannot confirm local market-data access. New research requests are blocked from this view. The fictional examples remain available. <Link to="/method?section=quickstart">Open setup and verification instructions.</Link></p><button className="wb-action" disabled={preview.isFetching} onClick={()=>preview.refetch()}>{preview.isFetching?'Checking…':'Check settings again'}</button></div><Link to="/research">Return to research →</Link></header><OfflineDemo initiallyOpen={true}/></div>
  if(!liveEnabled)return <div className="page moonlit-offline-page"><header className="wb-header"><div><span className="wb-index">OFFLINE PREVIEW</span><h2>{ticker} · live research disabled</h2><p>No request for market data was made. Authorize your first research request, or explore a fictional example.</p></div><Link to="/research">Return to research →</Link></header><SourceAccess key={ticker} request={ticker} onAuthorized={startResearch}/><OfflineDemo initiallyOpen={true}/></div>
  if(!requested)return <div className="page moonlit-offline-page"><header className="wb-header"><div><span className="wb-index">READY TO RESEARCH</span><h2>Research {ticker}</h2><p>Opening this address has not requested market data. Click below when you are ready.</p><button className="wb-action" onClick={startResearch}>Research {ticker}</button></div><Link to="/research">Return to research →</Link></header><SourceAccess/><OfflineDemo initiallyOpen={false}/></div>
  if (query.isPending) return <ResearchLoadingState ticker={ticker} />
  if (!query.data) return <ErrorState error={query.error??new Error("No matching research data was returned.")} onRetry={() => query.refetch()} isRetrying={query.isFetching} />
  const data = query.data!
  // Never display valuation/entry derived from another generation or session.
  const candidate=valuationQuery.data
  const valuation=candidate?.research_generation===data.fetched_at&&candidate?.market_as_of===data.data_spine?.expected_completed_date&&candidate?.target?.ticker===ticker?candidate:undefined
  const valuationPending=valuationQuery.isLoading||valuationQuery.isFetching
  const valuationError=valuationQuery.isError||(!valuationPending&&!!candidate&&!valuation)
  const isSaved = (watchlistQuery.data?.items ?? []).some((item) => item.ticker.toUpperCase() === ticker)
  const intraday = intradayQuery.data
  const intradayValid = typeof intraday?.price === 'number' && Number.isFinite(intraday.price) && intraday.price > 0 && Boolean(intraday.as_of) && Number.isFinite(new Date(intraday.as_of!).getTime())
  const intradayDay=intraday?.as_of?.slice(0,10)
  const completeDay=data.data_spine?.completed_market_date
  const useIntradayQuote=intradayValid&&Boolean(intradayDay)&&intradayDay!>=data.as_of&&(!completeDay||intradayDay!>completeDay)
  const currentPrice = useIntradayQuote ? intraday!.price : data.price
  const currentChange = useIntradayQuote ? intraday!.change : data.change
  const quoteAsOf = useIntradayQuote ? formatQuoteTime(intraday!.as_of!) : data.as_of
  return <div className={"moonlit-research-page"+(activeTab==='timing'?' timing-review-page':'')}>
    <header className="moonlit-research-header">
      <div className="moonlit-header-search"><SecuritySearch variant="compact" initialValue={ticker} onResolve={openResearch} /></div>
      <div className="moonlit-security moonlit-header-cell"><h1>{data.name}</h1><p>{data.ticker}{data.sector ? ` · ${data.sector}` : ''}{data.industry ? ` · ${data.industry}` : ''}</p></div>
      <div className="moonlit-quote moonlit-header-cell"><span>{useIntradayQuote?'Latest 5-minute price':'Latest daily quote'}{!data.quote_currency?' · currency unverified':''}</span><strong>{quotePrice(currentPrice,data.quote_currency)}</strong><small className="moonlit-quote-date">As of {quoteAsOf??'unverified'}</small></div>
      <MiniTrend data={intradayValid&&intradayDay===data.as_of?intraday:useIntradayQuote?intraday:undefined} change={currentChange} isLoading={intradayQuery.isLoading} />
      <button className={`moonlit-watch-action${isSaved ? ' saved' : ''}`} type="button" onClick={() => watchlist.mutate()} disabled={watchlist.isPending || isSaved} aria-pressed={isSaved}><Star size={16} fill={isSaved ? 'currentColor' : 'none'} />{isSaved ? 'Saved' : watchlist.isPending ? 'Saving…' : 'Watchlist'}</button>
    </header>


    <ResearchSectionNav active={activeTab} onSelect={selectTab}/>

    <div hidden={activeTab==='fundamentals'||activeTab==='patterns'}><TimingCheck industryTrackingEnabled={preview.data?.tracking_native===true} view={activeTab==='signals'?'market':activeTab==='evidence'?'evidence':'overview'} key={data.ticker} data={data} onNavigate={selectTab} onRefresh={()=>refresh.mutate({symbol:ticker,previousDate:data.data_spine?.completed_market_date})}/></div>
    <div hidden={activeTab!=='patterns'}><HistoricalPatterns active={activeTab==='patterns'} key={data.ticker+':'+data.fetched_at} data={data}/></div>
    {activeTab==='fundamentals'&&<FundamentalsTab data={data} valuation={valuation} valuationLoading={valuationPending} valuationError={valuationError} onRetryValuation={()=>candidate&&!valuation?query.refetch():valuationQuery.refetch()}/>}
    <DataProvenance spine={data.data_spine} busy={query.isFetching||(refresh.isPending&&refresh.variables?.symbol===ticker)} error={(refresh.variables?.symbol===ticker?refresh.error?.message:null)??query.error?.message} checked={refresh.isSuccess&&refresh.variables?.symbol===ticker?(refresh.data.data_spine?.completed_market_date===refresh.variables.previousDate?'Sources checked · same completed session':'Sources checked · market date updated'):null} onRefresh={()=>refresh.mutate({symbol:ticker,previousDate:data.data_spine?.completed_market_date})}/>
    <footer className="moonlit-provenance"><span><b>Research engine</b>{data.model_identity?.model_version??"Moonlit"}</span><span><b>Research</b>Updated {formatDateTime(data.fetched_at)}</span><span><b>Market data</b>As of {quoteAsOf}</span><strong>{preview.data?.research_history_enabled===true?'Local history enabled':'Temporary research results'}</strong></footer>
  </div>
}

function ResearchLoadingState({ ticker }: { ticker: string }) {
  const status=useQuery({queryKey:['source-stage',ticker],queryFn:()=>moonlitApi.researchProgress(ticker),refetchInterval:1500,retry:false})
  const stage=status.data?.stage
  const copy=stage==='sources'?'Requesting market and company sources':stage==='computing'?'Computing dated research evidence':stage==='prepared'?'Preparing the research view':'Opening research'
  return <LoadingState label={`${copy} for ${ticker}. Provider response time varies.`} />
}

function ResearchLandingPage() {
  const navigate = useNavigate()
  const watchlist = useQuery({ queryKey: ['moonlit-watchlist'], queryFn: moonlitApi.watchlist, staleTime: 5 * 60_000 })
  const mode=useQuery({queryKey:['moonlit-preview-config'],queryFn:moonlitApi.previewConfig,retry:false,staleTime:60_000})
  const live=mode.isSuccess&&mode.data?.provider_reads_enabled===true
  const openResearch=(next:string)=>{allowResearchRequest(next);navigate(`/research/${next}`)}
  const suggestions = watchlist.data?.items ?? []
  const evidenceByTicker = new Map((watchlist.data?.evidence ?? []).map((record) => [String(record.Ticker ?? '').toUpperCase(), record]))

  useEffect(() => { window.scrollTo({ top: 0 }) }, [])

  return <div className="moonlit-research-landing">
    <div className="moonlit-landing-orbits" aria-hidden="true"><i /><i /><i /><b /><b /></div>
    <section className="moonlit-landing-inner">
      <header className="moonlit-landing-hero">
        <span className="moonlit-landing-brand"><img className="moonlit-landing-full-moon" src={fullMoonAsset} alt="" aria-hidden="true" /><span className="moonlit-landing-mark"><Wordmark caption/></span></span>
        <p>Independent market research.<br/>Your judgment stays yours.</p><span className="moonlit-studio-credit">By Sailing Studio</span>
      </header>

      <SecuritySearch variant="landing" onResolve={openResearch}/>
      <OfflineDemo initiallyOpen={!live}/>

      <section className="moonlit-landing-lenses" aria-label="Independent research evidence">
        <article><span><Target size={21} strokeWidth={1.8} aria-hidden="true" /></span><div><h2>Price position</h2><p>Distance from the recent high and separate valuation context.</p></div></article>
        <article><span><TrendingUp size={22} strokeWidth={1.8} aria-hidden="true" /></span><div><h2>Price recovery</h2><p>Compare observed price recovery with the market and industry.</p></div></article>
        <article><span><ShieldCheck size={22} strokeWidth={1.8} aria-hidden="true" /></span><div><h2>Historical price risk</h2><p>Review historical volatility and drawdown separately from recovery.</p></div></article>
      </section>

      <section className="moonlit-landing-suggestions" aria-labelledby="moonlit-suggestions-title">
        <header><h2 id="moonlit-suggestions-title">Your Watchlist</h2><Link to="/watchlist">View all <span aria-hidden="true">→</span></Link></header>
        <p className="wb-note">The Starter Watchlist for new users contains six editable examples, not recommendations or rankings. {live?'Open a security or refresh evidence explicitly to request market research.':'Real-market research is blocked until authorized source access is enabled.'}</p>
        {watchlist.isLoading ? <div className="moonlit-landing-loading"><i /><span>Opening your Watchlist…</span></div> : watchlist.isError ? <div className="moonlit-landing-empty"><strong>Watchlist could not be loaded</strong><span>Local symbols could not be verified.</span><button type="button" className="wb-action" onClick={()=>watchlist.refetch()}>Try again</button></div> : suggestions.length ? <div className="moonlit-suggestion-grid">
          {suggestions.map((item) => {
            const evidence = evidenceByTicker.get(item.ticker.toUpperCase())
            const observed=savedMarketObservation(evidence)
            return <Link className="moonlit-suggestion-card" to={`/research/${item.ticker.toUpperCase()}`} onClick={()=>{if(live)allowResearchRequest(item.ticker)}} key={item.ticker}>
              <span><strong>{item.ticker.toUpperCase()}</strong><small>{item.name || item.ticker}</small></span>
              <span className="moonlit-suggestion-score"><b>{marketStateLabel(observed?.state)}</b><small>{observed?.grade??'Risk unassessed'}{observed?' · '+observed.date:''}</small></span>
              <ArrowRight size={19} aria-hidden="true" />
            </Link>
          })}
        </div> : <div className="moonlit-landing-empty"><Star size={22} aria-hidden="true" /><strong>Your Watchlist is empty</strong><span>Your Watchlist stays empty until you add securities. Explore a fictional case first, or enable authorized provider reads to search real securities.</span></div>}
      </section>
    </section>
  </div>
}

function MiniTrend({ data, change, isLoading }: { data?: IntradayPayload; change?: number | null; isLoading: boolean }) {
  const values = (data?.points ?? []).map((point) => Number(point.price)).filter(Number.isFinite)
  if (values.length < 2) return <div className="moonlit-mini-trend moonlit-header-cell unavailable"><span>{data?'Session trend':'Daily move'}</span><em className={tone(change)}>{change == null ? '—' : percent(change)}</em><small>{isLoading ? 'Loading intraday data…' : 'Intraday trend unavailable'}</small></div>
  const width = 132
  const height = 32
  const intradayChange = values[0] ? values.at(-1)! / values[0] - 1 : 0
  return <div className="moonlit-mini-trend moonlit-header-cell">
    <span>Intraday price change</span><em className={tone(change)}>{change == null ? '—' : percent(change)}</em><small>Last bar {data?.as_of?.slice(11,16)??'—'} exchange time</small>
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Five-minute intraday price trend ${formatSignedPercent(intradayChange)}`} preserveAspectRatio="none"><path d={`M0 ${height / 2}H${width}`} className="baseline" /><path d={sparklinePath(values, width, height)} className={intradayChange >= 0 ? 'up' : 'down'} /></svg>
  </div>
}

function sparklinePath(values: number[], width: number, height: number) {
  let min = values[0]
  let max = values[0]
  for (const value of values) { if (value < min) min = value; if (value > max) max = value }
  const range = max - min || 1
  return values.map((value, index) => `${index ? 'L' : 'M'}${(index * width / Math.max(1, values.length - 1)).toFixed(1)} ${(height - 2 - (value - min) / range * (height - 4)).toFixed(1)}`).join(' ')
}

function formatSignedPercent(value: number) { const display = (value * 100).toFixed(1); return `${value > 0 ? '+' : ''}${display}%` }

function formatQuoteTime(value: string) {
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  return new Intl.DateTimeFormat('en-US', { year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short' }).format(parsed)
}

function formatDateTime(value: string) { return new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) }

