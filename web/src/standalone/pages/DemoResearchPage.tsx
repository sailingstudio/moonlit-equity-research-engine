import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ResearchSectionNav, researchTabs as tabs } from '../components/ResearchSectionNav'
import { ErrorState, LoadingState } from '../../components/States'
import { moonlitApi } from '../moonlit-api'
import { HistoricalPatterns } from '../components/HistoricalPatterns'
import { TimingCheck } from '../components/TimingCheck'
import { DataProvenance } from '../components/DataProvenance'
import { FundamentalsTab } from '../components/ResearchEvidenceTabs'
import { quotePrice } from '../workbench-evidence'

export function DemoResearchPage(){
 const [tab,setTab]=useState<typeof tabs[number]['id']>('timing')
 const selectTab=(id:typeof tabs[number]['id'])=>{setTab(id);window.scrollTo({top:0});requestAnimationFrame(()=>document.querySelector<HTMLButtonElement>('.moonlit-research-tabs button[aria-current="page"]')?.focus({preventScroll:true}))}
 const q=useQuery({queryKey:['moonlit-demo-workbench'],queryFn:moonlitApi.demoWorkbench,staleTime:Infinity,retry:false})
 if(q.isLoading)return <LoadingState label="Opening the complete fictional example"/>
 if(q.error||!q.data)return <ErrorState error={q.error??new Error('Fictional example unavailable')} onRetry={()=>q.refetch()} isRetrying={q.isFetching}/>
 const {research:data,valuation,bundle}=q.data
 if(bundle.passport?.manifest.data_mode!=='synthetic_demo'||bundle.evidence.ticker!==data.ticker||bundle.evidence.research_generation!==data.fetched_at)return <ErrorState error={new Error('Fictional evidence did not match the example inputs.')} onRetry={()=>q.refetch()} isRetrying={q.isFetching}/>
 const downloadSnapshot=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify({research:data,valuation,bundle},null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="moonlit-fictional-workbench-snapshot.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),500)}
 return <div className={'moonlit-research-page'+(tab==='timing'?' timing-review-page':'')}>
   <header className="demo-workbench-header"><div><span className="di-demo-label">Fictional demo · generated data</span><h1>{data.name}</h1><p>{data.ticker} · {data.industry}</p></div><div className="demo-workbench-quote"><span>Fictional closing price</span><strong>{quotePrice(data.price,data.quote_currency)}</strong><small>{data.as_of}{data.change!=null&&' · '+(data.change>=0?'+':'')+(data.change*100).toFixed(2)+'%'}</small></div><Link className="wb-action" to="/research">Back to examples →</Link></header>
   <ResearchSectionNav active={tab} onSelect={selectTab}/>
   <div hidden={tab==='fundamentals'||tab==='patterns'}><TimingCheck view={tab==='signals'?'market':tab==='evidence'?'evidence':'overview'} data={data} onNavigate={selectTab} example={bundle} onRefresh={()=>q.refetch()}/></div>
   <div hidden={tab!=='patterns'}><HistoricalPatterns active={tab==='patterns'} data={data} fictional/></div>
   {tab==='fundamentals'&&<FundamentalsTab data={data} valuation={valuation} fictional/>}
   <DataProvenance spine={data.data_spine} busy={false} onRefresh={()=>{}} fictional onDownloadSnapshot={downloadSnapshot}/>
 </div>
}
