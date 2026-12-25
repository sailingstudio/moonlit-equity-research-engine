import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { MoonStar, ChartNoAxesCombined, Building2 } from 'lucide-react'
import { ErrorState, LoadingState } from '../../components/States'
import { moonlitApi } from '../moonlit-api'
import { TimingCheck } from '../components/TimingCheck'
import { DataProvenance } from '../components/DataProvenance'
import { PriceSignalsTab, FundamentalsTab } from '../components/ResearchEvidenceTabs'
import { quotePrice } from '../workbench-evidence'

const tabs = [
  { id: 'timing', label: 'Market evidence', icon: MoonStar },
  { id: 'signals', label: 'Price & volume', icon: ChartNoAxesCombined },
  { id: 'fundamentals', label: 'Company & valuation', icon: Building2 },
] as const

/** Same production view components, fed exclusively by the frozen synthetic fixture. */
export function DemoResearchPage(){
 const [tab,setTab]=useState<typeof tabs[number]['id']>('timing')
 const q=useQuery({queryKey:['moonlit-demo-workbench'],queryFn:moonlitApi.demoWorkbench,staleTime:Infinity,retry:false})
 if(q.isLoading)return <LoadingState label="Opening the complete fictional example"/>
 if(q.error||!q.data)return <ErrorState error={q.error??new Error('Fictional example unavailable')} onRetry={()=>q.refetch()} isRetrying={q.isFetching}/>
 const {research:data,valuation,bundle}=q.data
 if(bundle.passport?.manifest.data_mode!=='synthetic_demo'||bundle.evidence.ticker!==data.ticker||bundle.evidence.research_generation!==data.fetched_at)return <ErrorState error={new Error('Fictional evidence did not match the example inputs.')} onRetry={()=>q.refetch()} isRetrying={q.isFetching}/>
 const downloadSnapshot=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify({research:data,valuation,bundle},null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="moonlit-fictional-workbench-snapshot.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),500)}
 return <div className={'moonlit-research-page'+(tab==='timing'?' timing-review-page':'')}>
   <header className="demo-workbench-header"><div><span className="wb-index">MOONLIT / FICTIONAL WORKBENCH</span><h1>{data.name}</h1><p>{data.ticker} · {data.industry}</p></div><div className="demo-workbench-quote"><span>Fictional closing price</span><strong>{quotePrice(data.price,data.quote_currency)}</strong><small>{data.as_of}{data.change!=null&&' · '+(data.change>=0?'+':'')+(data.change*100).toFixed(2)+'%'}</small></div><Link className="wb-action" to="/research">Back to examples →</Link></header>
   <div className="demo-workbench-note"><strong>Complete fictional example</strong><span>Frozen generated prices, benchmark, valuation and accounting facts. Actual calculations; no market data or actual company filings.</span></div>
   <nav className="moonlit-research-tabs" aria-label="Research sections">
   {tabs.map(({id,label,icon:Icon})=><button type="button" key={id} className={tab===id?'active':''} aria-current={tab===id?'page':undefined} onClick={()=>setTab(id)}><Icon size={20} aria-hidden="true"/><span>{label}</span></button>)}</nav>
   {tab==='timing'&&<TimingCheck data={data} example={bundle} onRefresh={()=>q.refetch()}/>}
   {tab==='signals'&&<PriceSignalsTab data={data} fictional/>}
   {tab==='fundamentals'&&<FundamentalsTab data={data} valuation={valuation} fictional/>}
   <DataProvenance spine={data.data_spine} busy={false} onRefresh={()=>{}} fictional onDownloadSnapshot={downloadSnapshot}/>
 </div>
}
