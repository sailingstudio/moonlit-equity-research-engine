import { Database, RefreshCw, ShieldCheck, TriangleAlert, Download } from 'lucide-react'
import type { DataProvenancePayload } from '../../lib/api'

const formattedTime=(value?:string|null)=>value&&Number.isFinite(Date.parse(value))
  ? new Date(value).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',timeZoneName:'short'}) : 'Not verified'

export function DataProvenance({spine,busy,error,checked,onRefresh,fictional=false,onDownloadSnapshot}:{spine?:DataProvenancePayload;busy:boolean;error?:string|null;checked?:string|null;onRefresh:()=>void;fictional?:boolean;onDownloadSnapshot?:()=>void}){
  const state=spine?.market_status??'unverified'
  const current=state==='current'
  const integrityLimited=spine?.history_integrity?.status==='limited'||spine?.reference_status==='unmatched'
  const healthy=current&&!integrityLimited
  const available=spine?.sources?.filter(s=>(fictional?s.status==='synthetic':s.status==='available')).length??0
  const applicable=spine?.sources?.filter(s=>s.status!=='not_applicable').length??0
  const sourceDate=spine?.completed_market_date
  const expected=spine?.expected_completed_date
  return <section className={'spine-section '+(healthy?'spine-current':'spine-limited')} aria-label="Data Spine">
    <div className="spine-top">
      <div className="spine-title"><span className="spine-symbol">{healthy?<ShieldCheck size={22}/>:<TriangleAlert size={20}/>}</span><div><span className="wb-index">DATA SPINE</span><h3>{current?(fictional?'Frozen example session matched':integrityLimited?'Latest session available · incomplete history':'Latest completed session available'):state==='behind'?(fictional?'Expected example session missing':'Price history is out of date'):'Market date unverified'}</h3><p>{current?(fictional?'Dates match within this frozen example. It is not current market data.':'Latest scheduled completed session matches.'):state==='behind'?(fictional?'The generated history does not contain its expected example date.':'Historical evidence only. A newer completed session is expected.'):'Cannot verify the latest completed session.'}{spine?.latest_row_partial?' The current incomplete trading session is excluded.':''}{spine?.reference_status==='unmatched'?' Benchmark dates do not match.':''}{spine?.history_integrity?.status==='limited'?' Some historical prices are missing or invalid.':''}</p></div></div>
      <div className="spine-dates"><div><span>{fictional?"Available example date":"Available date"}</span><b>{sourceDate??'—'}</b></div><div><span>{fictional?"Expected example date":"Expected date"}</span><b>{expected??'—'}</b></div>{fictional?<span className="wb-pill">Frozen fictional inputs</span>:<button className="wb-action" type="button" onClick={onRefresh} disabled={busy} aria-busy={busy}><RefreshCw className={busy?'spine-spin':''} size={15}/>{busy?'Checking…':'Refresh research'}</button>}</div>
    </div>
    {!busy&&!error&&checked&&<p className="spine-check" role="status">{checked}</p>}{!!error&&<p className="spine-alert" role="status">Refresh failed. Showing the previous dated data, not an updated result.</p>}
    {spine&&<details className="spine-receipts"><summary><Database size={14}/><span>Sources and dates</span><small>{available}/{applicable} {fictional?'fictional inputs supplied':'sources available'} · {spine.calendar}</small></summary>
      <p>{fictional?'All dates, prices and accounting inputs in this example are generated and frozen locally. No provider request was made.':'A trading date, a financial reporting period and a retrieval time mean different things. Refresh re-requests target data; shared benchmarks and intraday bars have independent five-minute caches. Data availability is not an investment rating.'}</p>
      {spine.history_integrity&&<p>History check: {spine.history_integrity.completed_rows_checked} completed rows · {spine.history_integrity.invalid_native_rows} invalid native rows · {spine.history_integrity.missing_scheduled_sessions??"unverified"} missing scheduled sessions · adjusted basis {spine.history_integrity.adjusted_complete?"complete":"limited"}.</p>}<div className="spine-receipt-grid">{spine.sources.map(s=><article key={s.name}><div><b>{s.name}</b><span className={s.status==='available'||(fictional&&s.status==='synthetic')?'':'spine-warn'}>{s.status}</span></div><strong>{s.observation??'Date unavailable'}</strong><small>{s.provider} · {s.currency??'Currency unverified'}{s.observations!=null?' · '+s.observations+(s.observations===1?' row':' rows'):''}</small><small>{s.basis}</small>{s.note&&<small>{s.note}</small>}<small>{fictional?"Fixture timestamp":"Retrieved"} {formattedTime(s.retrieved_at)}</small></article>)}</div>
      <p className="wb-note">Prepared {formattedTime(spine.prepared_at)}. {spine.policy} {fictional?"The timestamps in this dataset are illustrative, not actual provider retrievals.":"A matching exchange date does not certify the provider’s final price."}</p>
      {fictional&&onDownloadSnapshot&&<div className="spine-snapshot"><button className="wb-action" type="button" onClick={onDownloadSnapshot}><Download size={15}/> Download fictional workbench snapshot (JSON)</button><p>Includes generated price bars and displayed research data. Not a full raw-input replay archive. For deterministic reconstruction see <code>scripts/build_moonlit_showcase.py</code> in the source checkout.</p></div>}
    </details>}
  </section>
}

export type ReferenceReceiptsData={research_prepared_at?:string|null;market_sources:Array<{ticker:string;observation:string;retrieved_at?:string|null;basis:string}>}
export function ReferenceReceipts({data,title='Reference prices and sources'}:{data?:ReferenceReceiptsData;title?:string}){
  if(!data?.market_sources?.length)return null
  return <details className="wb-details"><summary>{title}<small>{data.market_sources.length} returned histories · adjusted basis</small></summary>
    <div className="wb-table-wrap"><table className="wb-table"><thead><tr><th>Security</th><th>Completed market date</th><th>Basis</th><th>Retrieved</th></tr></thead><tbody>{data.market_sources.map(s=><tr key={s.ticker}><td>{s.ticker}</td><td>{s.observation}</td><td>{s.basis==='adjusted_close'?'Provider adjusted Close':s.basis}</td><td>{formattedTime(s.retrieved_at)}</td></tr>)}</tbody></table></div>
    <p>Parent research prepared {formattedTime(data.research_prepared_at)}. Missing benchmark prices are not estimated.</p>
  </details>
}
