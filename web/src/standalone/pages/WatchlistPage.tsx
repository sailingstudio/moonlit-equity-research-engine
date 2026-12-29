import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Pencil, RefreshCw, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ErrorState, LoadingState } from '../../components/States'
import { moonlitApi, type WatchlistPayload } from '../moonlit-api'
import { allowResearchRequest } from '../research-session'
import { SourceAccess } from '../components/SourceAccess'
import { marketStateLabel, percentValue, savedMarketObservation, signed } from '../workbench-evidence'

export function WatchlistPage(){
 const qc=useQueryClient()
 const config=useQuery({queryKey:['moonlit-preview-config'],queryFn:moonlitApi.previewConfig,retry:false,staleTime:60_000})
 const live=config.isSuccess&&config.data?.provider_reads_enabled===true
 const [editing,setEditing]=useState(false)
 const status=useQuery({queryKey:['moonlit-refresh-status'],queryFn:moonlitApi.refreshStatus,refetchInterval:q=>q.state.data?.pending?.length?5000:false,retry:false})
 const pending=status.data?.pending??[]
 const query=useQuery({queryKey:['moonlit-watchlist'],queryFn:moonlitApi.watchlist,refetchInterval:pending.length?5000:false})
 const priorPending=useRef(pending.length)
 useEffect(()=>{if(priorPending.current>0&&pending.length===0)void qc.invalidateQueries({queryKey:['moonlit-watchlist']});priorPending.current=pending.length},[pending.length,qc])
 const refresh=useMutation({mutationFn:()=>moonlitApi.refreshWatchlist(),onSuccess:r=>{qc.setQueryData(['moonlit-refresh-status'],r.status);void qc.invalidateQueries({queryKey:['moonlit-watchlist']})}})
 const remove=useMutation({mutationFn:(t:string)=>moonlitApi.removeWatchlist(t),onSuccess:r=>qc.setQueryData<WatchlistPayload>(['moonlit-watchlist'],cur=>cur?({...cur,items:r.items}):undefined)})
 if(query.isLoading)return <LoadingState label="Opening the watchlist"/>
 if(query.error)return <ErrorState error={query.error} onRetry={()=>query.refetch()} isRetrying={query.isFetching}/>
 const historyEnabled=query.data?.research_history_enabled===true
 const evidence=new Map((query.data?.evidence??[]).map(r=>[String(r.Ticker??'').toUpperCase(),r]))
 const jobs=new Map((status.data?.jobs??[]).map(j=>[j.ticker,j]))
 const all=(query.data?.items??[]).map(item=>{const row=evidence.get(item.ticker.toUpperCase());return{item,row,observed:savedMarketObservation(row)}}).sort((a,b)=>a.item.ticker.localeCompare(b.item.ticker))
 return <div className="page wb-watchlist">
  <header className="wb-header"><div><span className="wb-index">SAVED SECURITIES</span><h2>Watchlist</h2><p>Your editable local list of securities. The Starter Watchlist for new users contains six examples, not recommendations. Price position, recovery and risk are shown separately.</p></div><span className="wb-pill">{all.length} saved securities</span></header>
  <div className="wb-metric-grid">
   <div className="wb-metric"><span>Available market observations</span><strong>{all.filter(r=>r.observed).length}/{all.length}</strong><small>Comparable dated records</small></div>
   <div className="wb-metric"><span>R3 / R4 risk bands</span><strong>{all.filter(r=>['R3','R4'].includes(r.observed?.grade??'')).length}</strong><small>Historical price risk, not a forecast</small></div>
   <div className="wb-metric"><span>No assessment</span><strong>{all.filter(r=>!r.observed).length}</strong><small>No comparable evidence available</small></div>
   <div className="wb-metric"><span>Refresh queue</span><strong>{status.data?pending.length:'—'}</strong><small>{status.isError?'Status unavailable':pending.length?'Working sequentially':'No pending jobs reported'}</small></div>
  </div>
  <article className="wb-panel">
   <div className="wb-section-head"><div><h3>Market evidence</h3><small>{live?'Opening the list does not request market data. Refresh evidence explicitly requests research for these securities.':config.isError?'Source configuration unavailable. New market-data refreshes are blocked.':config.isPending?'Checking local source settings; refresh remains blocked.':'Market data access disabled. No market data requested by opening this list.'}</small></div><div className="wb-toggle-row"><button type="button" className="wb-action" disabled={!live||refresh.isPending||pending.length>0||!all.length} onClick={()=>refresh.mutate()}><RefreshCw size={13}/> {pending.length?'Refreshing…':'Refresh evidence'}</button>{config.isError&&<button type="button" className="wb-action" onClick={()=>config.refetch()} disabled={config.isFetching}>Check settings again</button>}<button type="button" className="wb-action" onClick={()=>setEditing(x=>!x)} aria-pressed={editing}>{editing?<Check size={13}/>:<Pencil size={13}/>} {editing?'Done':'Edit'}</button></div></div>
   {!live&&!config.isPending&&!config.isError&&<SourceAccess/>}
   <div className="wb-table-wrap"><table className="wb-table wb-watch-table"><thead><tr><th>Security</th><th>Price recovery stage</th><th>Below 126-close high</th><th>Return over 20 closes</th><th>Excess return vs SPY</th><th>Observed risk band</th><th>Completed date</th><th>{editing?'Remove':'Open'}</th></tr></thead><tbody>
    {all.map(({item,row,observed})=><tr key={item.ticker}>
     <td data-label="Security"><Link to={'/research/'+item.ticker} onClick={()=>{if(live)allowResearchRequest(item.ticker)}}><b>{item.ticker}</b></Link><small>{item.name||String(row?.Company??'')}</small></td>
     <td data-label="Price recovery stage">{marketStateLabel(observed?.state)}
      {observed && typeof row?.research_summary==='string' && <details className="wl-reading"><summary>Core verdict</summary><p>{row.research_summary}</p></details>}</td>
     <td data-label="Below 126-close high">{percentValue(observed?.depth)}</td>
     <td data-label="Return over 20 closes">{signed(observed?.absolute)}</td>
     <td data-label="Excess return vs SPY">{signed(observed?.excess,' pp')}</td>
     <td data-label="Observed risk band"><span className={'wb-risk-pill '+(observed?.grade==='R3'||observed?.grade==='R4'?'caution':'unknown')}>{observed?.grade??'Unavailable'}</span></td>
     <td data-label="Completed date">{observed?.date??'—'}{jobs.get(item.ticker)?.status==='failed'&&<small className="wb-error-text">Refresh failed</small>}{row?.market_data_status==='behind'&&<small className="wb-error-text">Newer session expected</small>}{pending.includes(item.ticker)&&<small>{jobs.get(item.ticker)?.stage??'Refresh queued'}</small>}{jobs.get(item.ticker)?.result==='same_session'&&<small>Checked · same date</small>}</td>
     <td data-label="Action">{editing?<button type="button" className="wb-action" disabled={remove.isPending} onClick={()=>remove.mutate(item.ticker)} aria-label={'Remove '+item.ticker}><Trash2 size={14}/></button>:<Link to={'/research/'+item.ticker} onClick={()=>{if(live)allowResearchRequest(item.ticker)}} aria-label={'Open research '+item.ticker}>Open →</Link>}</td>
    </tr>)}
   </tbody></table></div>
   {!all.length&&<div className="wb-empty">Your watchlist is empty. {live?<Link to="/research">Search a security →</Link>:<Link to="/research">Explore the fictional examples →</Link>}</div>}
   {refresh.error&&<p className="wb-error-text">Refresh could not start: {refresh.error.message}</p>}
   {remove.error&&<p className="wb-error-text">Removal failed: {remove.error.message}</p>}
   <p className="wb-note">Sorted by ticker, not investment merit. Measurements describe completed market sessions, not predictions.</p>
  </article>
  <footer className="source-line">{historyEnabled?'Research history is enabled; dated evidence may be retained by the local app server.':'Research history is disabled. Current research results are temporary in the running server.'} Watchlist symbols are saved locally regardless.</footer>
 </div>
}
