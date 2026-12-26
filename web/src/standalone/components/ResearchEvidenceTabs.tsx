import { useState } from 'react'
import type { EChartsOption } from 'echarts'
import type { ResearchPayload, ValuationPayload } from '../../lib/api'
import { EChart } from '../../components/EChart'
import { FinancialHealthPanel } from './FinancialHealth'
import { AnalystPanel } from './AnalystPanel'
import { AnalystIntelligencePanel } from './AnalystIntelligence'
import { ValuationPanel } from './ValuationReference'
import { ValuationSensitivity } from './ValuationSensitivity'
import { finite, point, quotePrice, signed, benchmarkName } from '../workbench-evidence'

type PriceRow=ResearchPayload['price_history'][number]
const labelStyle={fontSize:12,color:'#455e77'}
const axis=(data:string[])=>({type:'category' as const,data,axisLabel:{...labelStyle,hideOverlap:true},axisLine:{lineStyle:{color:'#dce8f4'}},axisTick:{show:false}})
const valAxis=(formatter?:(v:number)=>string)=>({type:'value' as const,axisLabel:{...labelStyle,...(formatter?{formatter}:{})},splitLine:{lineStyle:{color:'#e9f0f7'}}})
function Header({index,title,copy,aside}:{index:string;title:string;copy:string;aside?:string}){return <header className="wb-header"><div><span className="wb-index">{index}</span><h2>{title}</h2><p>{copy}</p></div>{aside&&<span className="wb-pill">{aside}</span>}</header>}
function Metric({label,value,detail}:{label:string;value:string;detail?:string}){return <div className="wb-metric"><span>{label}</span><strong>{value}</strong>{detail&&<small>{detail}</small>}</div>}
function Empty({children}:{children:string}){return <div className="wb-empty">{children}</div>}
type Basis='native'|'adjusted'
const valueOf=(r:PriceRow,basis:Basis)=>basis==='native'?r.close:r.adjusted_close
const compact=(v:number)=>new Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:2}).format(v)
function priceOption(rows:PriceRow[],basis:Basis,fictional=false):EChartsOption{
 const dates=rows.map(r=>r.date),name=basis==='native'?(fictional?'Fictional native close':'Native close'):(fictional?'Fictional adjusted close':'Provider-adjusted close')
 return {animation:false,legend:{top:0,selectedMode:false,textStyle:labelStyle,itemWidth:16,itemHeight:7},grid:[{left:54,right:14,top:40,height:'57%'},{left:54,right:14,top:'80%',height:'10%'}],tooltip:{trigger:'axis',valueFormatter:v=>typeof v==='number'?v.toLocaleString('en-US',{maximumFractionDigits:2}):'Unavailable'},
 xAxis:[{...axis(dates),boundaryGap:false},{...axis(dates),gridIndex:1,axisLabel:{show:false}}],
 yAxis:[{...valAxis(),scale:true},{...valAxis(compact),gridIndex:1,splitNumber:1,splitLine:{show:false}}],
 series:[{name,type:'line',data:rows.map(r=>finite(valueOf(r,basis))),symbol:'none',connectNulls:false,itemStyle:{color:'#1678c9'},lineStyle:{width:2.8,color:'#1678c9'}},{name:'Volume',type:'bar',xAxisIndex:1,yAxisIndex:1,data:rows.map(r=>finite(r.volume)),itemStyle:{color:'#a7ccef'},barMaxWidth:8}]}
}
export function PriceSignalsTab({data,fictional=false}:{data:ResearchPayload;fictional?:boolean}){
 const [period,setPeriod]=useState(60),[basis,setBasis]=useState<Basis>('native')
 const observedRows=data.price_history.filter(r=>r.completed===true),rows=observedRows.slice(-period),last=rows.at(-1),currency=data.quote_currency
 // Exact same core observations as Market evidence. Never silently substitute a
 // different 20-session calculation or derive new indicator parameters here.
 const obs=data.second_gate_market?.current
 const hasPrice=rows.filter(r=>finite(valueOf(r,basis))!=null).length>=2
 const lastVolume=finite(last?.volume)
 return <section className="wb-page">
  <Header index="Market evidence" title="Price & volume" copy={fictional?"Generated prices and volumes for the frozen example. Same measurements as the overview; not actual market quotes.":"Inspect the dated closing-price and volume records, and the same measurements shown in the overview."} aside={last?'Completed through '+last.date:'Completed data not verified'}/>
  <div className="wb-metric-grid">
   <Metric label={fictional?"Fictional closing price":"Native closing price"} value={quotePrice(last?.close,currency)} detail={last?.date??'Completed date unavailable'}/>
   <Metric label="Adjusted return over 20 closes" value={signed(obs?.return20)} detail="19 close-to-close return intervals"/>
   <Metric label={"Excess return vs "+benchmarkName(fictional)} value={signed(obs?.spy_excess20,' pp')} detail="Percentage-point difference on matching dates"/>
   <Metric label="14-period RSI (Wilder)" value={point(obs?.rsi14,1)} detail="RSI measures recent price momentum."/>
  </div>
  <article className="wb-panel">
   <div className="wb-section-head"><div><h3>Price history and volume</h3><small>{basis==='native'?'Native closing quote ('+(currency??'currency unverified')+'); dividends not reinvested.':(fictional?'Generated adjusted series; no provider quotes.':'Provider-adjusted historical series, not the live quoted price.')}</small></div><div className="wb-segments" aria-label="Visible trading sessions">{[20,60,252].map(n=><button key={n} type="button" aria-pressed={period===n} onClick={()=>setPeriod(n)}>{n}D</button>)}</div></div>
   <div className="wb-toggle-row" aria-label="Price basis">{(['native','adjusted'] as const).map(n=><button key={n} type="button" onClick={()=>setBasis(n)} aria-pressed={basis===n}>{n==='native'?'Native close':'Adjusted close'}</button>)}</div>
   {hasPrice?<EChart option={priceOption(rows,basis,fictional)} height={390}/>:<Empty>Completed price data are not available.</Empty>}
   <div className="wb-chart-foot"><span>{rows.length} completed rows · {rows[0]?.date??'—'} to {last?.date??'—'}</span><span>Latest raw volume: {lastVolume==null?'unavailable':compact(lastVolume)} · half days can differ.</span></div>
  </article>
 </section>
}

export function FundamentalsTab({data,valuation,valuationLoading=false,valuationError=false,onRetryValuation,fictional=false}:{data:ResearchPayload;valuation?:ValuationPayload;valuationLoading?:boolean;valuationError?:boolean;onRetryValuation?:()=>void;fictional?:boolean}){
 const health=data.financial_health,target=valuation?.target??data.valuation_target,forward=finite(target?.forward),peer=finite(valuation?.comparisons.forward?.peer_median)
 return <section className="wb-page ch-company-page">
  <Header index="Company evidence" title="Company & valuation" copy={fictional?"Generated annual statements, filing-format records and valuation comparisons, not real company reports or vendor quotes.":"Separate reported business performance from what the market asks you to pay. Neither determines investment merit alone."}/>
  <section className="ch-company-glance" aria-label="Company research at a glance"><article className="ch-company-health"><span>Annual financial health</span><strong>{health?.status==='complete'&&finite(health.score)!=null?health.score+'/100':'Not complete'}</strong><small>{health?.period?'FY '+health.period.slice(0,4):'Reporting period unavailable'} · {health?.checks_available??0}/8 checks available</small></article><article><span>Forward P/E</span><strong>{forward!=null?forward.toFixed(1)+'×':'Not available'}</strong><small>{peer!=null?'Matched peer median '+peer.toFixed(1)+'×':'Comparable peer median unavailable'}</small></article><article><span>Relative valuation</span><strong>{valuation?.label??'Not loaded'}</strong><small>Independent market references, not intrinsic value.</small></article></section>
  <FinancialHealthPanel health={data.financial_health} fictional={fictional}/>
  <ValuationPanel target={data.valuation_target} valuation={valuation} loading={valuationLoading} error={valuationError} onRetry={onRetryValuation} fictional={fictional}/>
  {data.instrument_scope==='full_equity'&&<ValuationSensitivity data={data} fictional={fictional}/>}
  {valuation?.company_readout?.length?<section className="wb-panel market-evidence ch-company-reading">
    <span className="wb-index">Fundamental assessment</span>
    {valuation.company_readout.map(text=><p key={text}>{text}</p>)}
    <AnalystPanel targets={valuation.analyst_targets}/>
  </section>:null}
  <AnalystIntelligencePanel data={valuation?.analyst_intelligence} fictional={fictional}/>
  {data.instrument_scope!=='full_equity'&&<Empty>Corporate fundamentals and equity valuation are not inferred for funds or unclassified securities.</Empty>}
 </section>
}
