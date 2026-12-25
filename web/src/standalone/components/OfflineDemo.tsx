import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Download, ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { displayRecoveryStage, fictionalDisplay, riskWithholdingMessage } from '../workbench-evidence'
import { moonlitApi } from '../moonlit-api'
const cases=[['showcase','Complete example'],['entry','Pullback & rebound'],['downside','Renewed weakness'],['upside','Near previous high'],['missing','Missing evidence']] as const
const pct=(n:unknown)=>typeof n==='number'&&Number.isFinite(n)?(n*100).toFixed(1)+'%':'Unavailable'
export function OfflineDemo({initiallyOpen}:{initiallyOpen:boolean}){
 const [open,setOpen]=useState(false),[selected,setSelected]=useState<string>('showcase')
 const active=initiallyOpen||open
 const q=useQuery({queryKey:['moonlit-fictional-demo',selected],queryFn:()=>moonlitApi.demo(selected),enabled:active,retry:false,staleTime:Infinity})
 const p=q.data?.passport?.manifest.data_mode==='synthetic_demo'?q.data:undefined
 const e=p?.evidence,c=e?.market.current
 const download=()=>{if(!p)return;const url=URL.createObjectURL(new Blob([JSON.stringify(p,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='moonlit-fictional-'+selected+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),500)}
 return <section className="moonlit-demo" aria-label="Fictional research examples">
  <div className="moonlit-demo-heading"><div><span className="wb-index">MOONLIT / OFFLINE EXAMPLES</span><h2>Explore the evidence.</h2><p>Start with the complete fictional example. All stock, benchmark, valuation and filing data are generated. No market data is fetched.</p></div>{!initiallyOpen&&<button type="button" className="wb-action" onClick={()=>setOpen(!open)} aria-expanded={open}>{open?'Hide example':'Try offline'}</button>}</div>
  {active&&<><div className="moonlit-demo-tabs" role="group" aria-label="Fictional case">{cases.map(([id,label])=><button type="button" className="wb-action" aria-pressed={selected===id} key={id} onClick={()=>setSelected(id)}>{label}</button>)}</div>
   {q.isLoading?<p>Opening local example…</p>:!e?<p>Could not open the fictional example. No live data is substituted.</p>:<>
    <div className="moonlit-demo-date">FICTIONAL · {e.ticker} · {e.market_as_of??'Date unavailable'} {e.market_status!=='current'?'· Expected example session '+(e.expected_session??'unavailable')+' not present':'· Frozen example date'}</div>
    {selected==='showcase'&&<div className="demo-open"><Link className="wb-action" to="/demo/showcase">Open full fictional workbench <ArrowRight size={16}/></Link><small>Explore all three research views, the Data Spine and Evidence Passport.</small></div>}
    <div className="moonlit-demo-grid"><div><small>Decline from 126-session closing high</small><strong>{pct(c?.depth126)}</strong><span>Highest close over about six months</span></div><div><small>Price recovery stage</small><strong>{fictionalDisplay(displayRecoveryStage(c?.lifecycle?.state),true)}</strong><span>Descriptive, not predictive</span></div><div><small>Annualized historical volatility (63 returns)</small><strong>{pct(c?.risk?.vol63)}</strong><span>{c?.risk?.grade?c.risk.grade+' separate 20-close risk band; not a loss probability':'Annualized historical volatility'}</span></div></div>
    {selected==='showcase'&&<div className="moonlit-demo-grid demo-company-grid"><div><small>Excess return vs fictional industry</small><strong>{typeof e.relative.market?.industry_excess20==='number'?(e.relative.market.industry_excess20*100).toFixed(1)+' pp':'Unavailable'}</strong><span>Percentage-point difference vs generated reference</span></div><div><small>Financial health checks</small><strong>{e.business.checks_available} / {e.business.checks_total}</strong><span>{e.business.label} on annual assessment</span></div><div><small>Fictional trailing / estimated forward P/E</small><strong>{e.valuation.trailing_pe?.toFixed(1)}× / {e.valuation.forward_pe?.toFixed(1)}×</strong><span>Four fictional peers · generated historical P/E</span></div></div>}
    {riskWithholdingMessage(c?.risk)&&<p className="sg-warning">{riskWithholdingMessage(c?.risk)} Observed 20-close drawdown: {pct(c?.risk?.drawdown20)}; downside variability: {pct(c?.risk?.downside20)}.</p>}{!c&&<p className="sg-warning">The required completed-session evidence is unavailable. Moonlit does not estimate missing values.</p>}
    <details className="demo-coverage"><summary>Why data are available or missing</summary>
      <dl><div><dt>Price history</dt><dd>{c?'Generated completed sessions are available.':'Unavailable: '+(e.market.reason??'required completed example date missing.')}</dd></div>
      <div><dt>Valuation</dt><dd>{e.valuation.trailing_pe!=null||e.valuation.forward_pe!=null?'Generated P/E observations; '+(['available','complete'].includes(e.valuation.detail_status??'')?'comparisons available.':'comparable references may be incomplete.'):'Unavailable: '+(e.valuation.reason??'no comparable generated earnings and price inputs.')}</dd></div>
      <div><dt>Annual financial health</dt><dd>{e.business.checks_available!=null&&e.business.checks_available>0?e.business.checks_available+'/'+(e.business.checks_total??8)+' generated annual checks; '+(e.business.reason??'review reporting period and scope.'):'Unavailable: '+(e.business.reason??'no comparable annual statement inputs.')}</dd></div></dl>
    </details>
    <div className="moonlit-demo-foot"><span>Evidence Passport · fictional record; checksum checks consistency, not source authenticity.</span><button type="button" className="wb-action" onClick={download}><Download size={15}/> Download Evidence Passport</button></div>
   </>}</>}
 </section>
}
