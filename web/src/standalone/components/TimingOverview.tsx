import { AnalystPanel } from './AnalystPanel'
import { useId } from 'react'
import type { ResearchPayload } from '../../lib/api'
import type { Evidence, ReviewContext } from './TimingCheck'
import { benchmarkName, fictionalDisplay, riskWithholdingMessage } from '../workbench-evidence'

const number = (v:unknown): v is number => typeof v==='number' && Number.isFinite(v)
const pct = (v:unknown,signed=false) => number(v)?(signed&&v>0?'+':'')+(v*100).toFixed(1)+'%':'Not available'
const pp = (v:unknown) => number(v)?(v>0?'+':'')+(v*100).toFixed(1)+' pp':'Not available'
const grades:Record<string,string> = {R1:'Lowest observed risk band',R2:'Second observed risk band',R3:'Third observed risk band',R4:'Highest observed risk band'}
const lifecycle:Record<string,[string,string]> = {
 outside_pullback:['Outside pullback','No active pullback under the stated rule.'],
 initial_or_mixed:['Initial / mixed','The completed price history does not meet a clearer recovery-stage rule.'],
 accelerating:['Accelerating decline','The recent decline meets the rule for an accelerating decline.'],
 panic:['Deep, rapid decline','A sharp decline accompanied by elevated trading volume or volatility.'],
 decay:['Selling pressure easing','The rate of decline has eased under the stated rule.'],
 stable:['Stabilizing','The completed prices meet the rule for stabilization.'],
 early_repair:['Early rebound','A short rebound meets the early recovery rule.'],
 confirmed_observation:['Rebound with SPY outperformance','At least a 5% rebound from the observed pullback low, a positive return over 20 closes and outperformance versus SPY.'],
 extended:['Extended rebound','The rebound has met the stated threshold for an extended rebound.'],
 retest:['Renewed decline after rebound','Price has weakened again after an earlier rebound.'],
 continuing:['Continuing rebound','The observed rebound has continued near the highest close since the rebound.'],
}
const fallback=['Not assessed','The recovery stage cannot be assessed from available data.'] as const
const phase = (e:Evidence, fictional=false):readonly [string,string] => {
 const l=e.market.current?.lifecycle
 if(l?.history_limited)return ["Limited history","The first usable session was already in a pullback. Earlier recovery is unknown."]
 const stage=l?.status==='observed'&&l.state?lifecycle[l.state]??fallback:fallback
 return [fictionalDisplay(stage[0],fictional)??stage[0],fictionalDisplay(stage[1],fictional)??stage[1]]
}
const tone = (r?:string|null)=>r==='R4'?'severe':r==='R3'?'caution':r==='R1'||r==='R2'?'neutral':'unavailable'

// Code-native visual, derived only from the same verified snapshot, never a
// forecast or a fabricated placeholder path. Reconcile against API depth.
export function PricePath({data,e}:{data:ResearchPayload;e:Evidence}){
 const id=useId()
 const depth=e.market.current?.depth126
 if(!number(depth)||e.market_status!=='current'||e.research_generation!==data.fetched_at||e.ticker!==data.ticker)return null
 const rows=(data.price_history??[]).filter(row=>row.completed===true&&row.date<=String(e.market_as_of)).slice(-126)
 if(rows.length!==126||rows[125].date!==e.market_as_of||rows.some((row,i)=>!number(row.adjusted_close)||row.adjusted_close<=0||(i>0&&row.date<=rows[i-1].date)))return null
 const values=rows.map(row=>row.adjusted_close!)
 const high=Math.max(...values),last=values[125]
 if(Math.abs(1-last/high-depth)>1e-6)return null
 const points=values.map(v=>v/high*100),floor=Math.min(...points),lo=Math.max(0,Math.floor(floor/10)*10-5),hi=102
 const x=(i:number)=>23+253*i/125,y=(v:number)=>66-56*(v-lo)/(hi-lo)
 return <figure className="sg-path">
   <svg viewBox="0 0 280 76" role="img" aria-labelledby={id}>
     <title id={id}>126 completed adjusted closes indexed to their peak of 100; last reading {(last/high*100).toFixed(1)}</title>
     <line x1="23" x2="276" y1={y(100)} y2={y(100)} stroke="#b6cadd" strokeDasharray="4 4"/>
     <line x1="23" x2="276" y1={y(lo)} y2={y(lo)} stroke="#dce7f1"/>
     <text x="2" y={y(100)+3} fill="#526b85" fontSize="8">100</text><text x="2" y={y(lo)+3} fill="#526b85" fontSize="8">{lo}</text>
     <path d={'M '+points.map((v,i)=>x(i).toFixed(2)+' '+y(v).toFixed(2)).join(' L ')} fill="none" stroke="#285b8f" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke"/>
     <circle cx={x(125)} cy={y(points[125])} r="3" fill="#285b8f" stroke="white" strokeWidth="1"/>
   </svg>
   <figcaption><span>{rows[0].date.slice(5)} – {rows[125].date.slice(5)} · peak = 100</span><b>Now {(last/high*100).toFixed(1)}</b></figcaption>
 </figure>
}
function RiskScale({grade}:{grade?:string|null}){
 if(!grade||!grades[grade])return <div className="sg-risk-scale sg-grade-unavailable" role="status">Risk band unavailable</div>
 return <div className="sg-risk-scale" role="img" aria-label={grade?grade+': '+(grades[grade]??'unavailable'):'Observed risk band unavailable'}>{['R1','R2','R3','R4'].map(x=><div key={x} className={x===grade?'selected '+tone(x):''}><i/><span>{x}</span></div>)}</div>
}
export function TimingOverview({data,e,fictional=false}:{data:ResearchPayload;e:Evidence;fictional?:boolean}){
 const c=e.market.current,r=c?.risk,l=c?.lifecycle,stage=phase(e,fictional),withheld=riskWithholdingMessage(r)
 return <div className="sg-overview" aria-label="Three separate market measurements">
   <section className="sg-reading price"><div className="sg-reading-label"><span>01</span> Price position</div>
     <strong className={number(c?.depth126)?"sg-reading-number":"sg-reading-state"}>{number(c?.depth126)?pct(c.depth126):'Not assessed'}</strong>
     <p>{number(c?.depth126)?'Below the highest close in 126 trading sessions':'Completed price evidence unavailable'}</p>
     <PricePath data={data} e={e}/>
     <div className="sg-reading-foot"><span>Last five daily return intervals</span><b>{pct(c?.return5,true)}</b></div>
     <small>A price decline does not establish undervaluation.</small>
   </section>
   <section className={'sg-reading repair '+(l?.timing_state==='active_pressure'?'caution':l?.timing_state==='stabilizing'||l?.timing_state==='early_repair'||l?.timing_state==='confirmed_observation'?'repairing':'')}>
     <div className="sg-reading-label"><span>02</span> Price recovery</div>
     <strong className="sg-reading-state">{stage[0]}</strong><p>{stage[1]}</p>
     <div className="sg-repair-pairs"><div><span>From the recorded low</span><b>{pct(l?.rebound,true)}</b></div><div><span>Return over 20 closes</span><b>{pct(c?.return20,true)}</b></div></div>
     <div className="sg-reading-foot"><span>Excess return vs {benchmarkName(fictional)}</span><b>{pp(c?.spy_excess20)}</b></div>
     <small>An observed rebound can reverse.</small>
   </section>
   <section className={'sg-reading risk '+tone(r?.grade)}>
     <div className="sg-reading-label"><span>03</span> Historical price risk</div>
     <strong className={number(r?.vol63)?"sg-reading-number":"sg-reading-state"}>{number(r?.vol63)?pct(r.vol63):'Not assessed'}</strong>
     <p>Annualized volatility · 63 daily returns</p>
     {r?.context&&number(r.context.ewma_rms)&&number(r.context.tail_loss_5pct)&&<small>126 daily returns · Annualized RMS (20-session half-life) {pct(r.context.ewma_rms)} · Mean loss in the worst 5% of days {pct(r.context.tail_loss_5pct)}. Negative loss means a gain.</small>}
     {r?.context?.driver&&!withheld&&<small>Band set by {r.context.driver==="both"?"both measures":r.context.driver==="downside"?"downside variation":"maximum drawdown"}.</small>}
     <div className="sg-risk-block"><span className="sg-risk-caption">Separate risk band · last 20 closes</span><RiskScale grade={r?.grade}/></div>{withheld&&<div className="sg-withheld"><span>20-close downside variability</span><b>{pct(r?.downside20)}</b></div>}
     <div className="sg-reading-foot"><span>Maximum drawdown over 20 closes</span><b>{pct(r?.drawdown20)}</b></div>
     <small>{withheld??(r?.grade?r.grade+' · Worse of the drawdown and downside-variability bands; not total investment risk. ':'')} <strong>Not a future loss probability.</strong></small>
   </section>
 </div>
}
function reviewNotes(e:Evidence){
 return e.observations.filter(o=>['path_review_v1','model_review_v1','expanded_risk_review_v1','challenger_review_v1','industry_tracking_v1','fundamental_review_v1','sensitivity_v1'].includes(o.id))
}

export function ReviewFocus({context,e,fictional=false}:{context:ReviewContext;e:Evidence;fictional?:boolean}){
 const c=e.market.current,delta=e.changes.comparisons?.['5'],stage=phase(e,fictional),r=c?.risk
 const title={entry:'Separate price decline from business valuation.',downside:'Check what has changed before interpreting the decline.',upside:'Distinguish price recovery from valuation.'}[context]
 let facts:string[]=[]
 if(!c) facts=['Comparable completed price data are unavailable. Refresh or verify the source before drawing conclusions.']
 else if(context==='entry'){
   facts=[number(c.depth126)?(fictional?'Compare the fictional closing price with an independent business valuation, not its former high.':'Compare the current quote with your independent business valuation, not its former high.'):'The decline from the recent high is unverified.',
     c.lifecycle?.state==='retest'?'An earlier rebound has weakened; examine whether the business thesis or industry backdrop has changed.':'Examine whether the recovery evidence is consistent with the business and industry backdrop.',
     r?.grade&&grades[r.grade]?'Assess the historical price risk separately from valuation.':(riskWithholdingMessage(r)??'Observed risk band unavailable.')]
 }else if(context==='downside'){
   facts=[delta&&number(delta.depth126_delta)?'Decline from the recent high changed '+pp(delta.depth126_delta)+' versus five completed sessions earlier.':'A five-session comparison is unavailable.',
     delta?.grade_previous&&delta?.grade_current?'Observed risk band: '+delta.grade_previous+' → '+delta.grade_current+' (same retrieved history; older observations may have rolled out of the window).':'Earlier comparable risk band unavailable.',
     stage[0]+'. '+stage[1]]
 }else{
   facts=[number(c.return20)?'Return over 20 closes: '+pct(c.return20,true)+'; excess versus '+benchmarkName(fictional)+' '+pp(c.spy_excess20)+'.':'Comparable absolute and benchmark-relative returns are unavailable.',
     number(e.valuation.forward_pe)?(fictional?'Fictional estimated forward P/E: ':'Forward P/E: ')+e.valuation.forward_pe.toFixed(1)+'×. Compare with independent valuation, not the old high.':'Comparable forward multiple is unavailable.',
     stage[0]+'. '+stage[1]]
 }
 const notes=reviewNotes(e)
 return <>
 {notes.length>0&&<section className="sg-synthesis" aria-label="Research conclusion">
   <span className="wb-index">Research conclusion · {e.market_as_of}</span>
   {notes.map(o=><p key={o.id}><b>{o.id==='model_review_v1'?'Volatility outlook':o.lane==='risk'?'Risk and recovery':o.lane==='valuation'?'Fundamentals':'Sensitivity'}</b> {o.text}</p>)}
 </section>}
 <AnalystPanel targets={e.valuation.analyst_targets}/>
 <section className="sg-focus" aria-live="polite"><div className="sg-focus-heading"><span>Review questions</span><h3>{title}</h3></div><ul>{facts.map((fact,i)=><li key={i}>{fact}</li>)}</ul></section></>
}
function fmtMultiple(v:unknown){return number(v)?v.toFixed(1)+'×':null}
export function ContextChecks({e,activeDetail,loading,onDetails,fictional=false}:{e:Evidence;activeDetail:boolean;loading:boolean;onDetails:()=>void;fictional?:boolean}){
 const rel=e.relative,va=e.valuation,b=e.business
 const contextStatus=loading?'Checking…':activeDetail?'Additional data loaded':'Additional data not loaded'
 const industry=number(rel.market?.industry_excess20)?pp(rel.market.industry_excess20)+' vs '+(rel.proxy??'industry reference'):activeDetail?'Industry evidence unavailable':loading?'Checking industry…':'Industry comparison not yet loaded'
 const valuation=fmtMultiple(va.forward_pe)??fmtMultiple(va.trailing_pe)
 const coverage=number(b.checks_available)?b.checks_available+' of '+(b.checks_total??8)+' annual checks':'Data coverage unavailable'
 const business=b.status==='complete'&&b.label?b.label+' on annual health assessment':(b.status==='partial'||b.status==='limited')?'Incomplete annual financial data':b.status==='not_applicable'?'Not applicable':b.status==='stale'?'Annual financial data out of date':'Annual financial data unavailable'
 const referenceLabels=(['forward','trailing','history'] as const).flatMap(k=>{const cl=va.references?.[k]?.class;return cl&&['below','near','above'].includes(cl)?[(k==='history'?'Own history':k==='forward'?'Forward':'Trailing')+' '+cl+' reference']:[]})
 const referenceStatus=activeDetail?(referenceLabels.length?referenceLabels.join(' · ')+(referenceLabels.length<3?' · Some comparisons unavailable':''):'Comparable P/E data unavailable'):loading?'Checking P/E comparisons…':'Peer and historical comparisons not loaded'
 const model=e.business_model
 const specialized=!!model&&(model.status==='observed'||model.status==='partial')
 const filingPrefix=fictional?'Fictional filing-format information':'Financial filing information'
 const filingStatus=e.filed_context?({'not_applicable':'Filed-period calculation not applicable','unavailable':filingPrefix+' unavailable','unbridged_quarter':'Comparable quarterly calculation unavailable','stale':filingPrefix+' stale','observed':filingPrefix+' available','partial':filingPrefix+' partial'}[e.filed_context.status]??filingPrefix+' checked'):activeDetail?filingPrefix+' unavailable':filingPrefix+' not yet loaded'
 return <section className="sg-crosschecks"><header><div><h3>Additional company and market context</h3><p>Price, business and valuation can disagree.</p></div><span className="sg-cross-status">{contextStatus}</span></header>
   <div className="sg-cross-rows">
     <div><span>Market & industry</span><strong>{industry}</strong><small>{number(e.market.current?.spy_excess20)?pp(e.market.current!.spy_excess20)+' vs '+benchmarkName(fictional):benchmarkName(fictional)+' comparison unavailable'}</small></div>
     <div><span>Valuation</span><strong>{valuation?valuation+(number(va.forward_pe)?(fictional?' fictional estimated forward P/E':' forward P/E'):(fictional?' fictional trailing P/E':' trailing P/E')):va.status==='not_applicable'?'Not applicable':'Multiple unavailable'}</strong><small>{referenceStatus}</small></div>
     <div><span>Company information</span><strong>{specialized?model!.model_label:business}</strong><small>{specialized&&model?.coverage?`${model.coverage.available}/${model.coverage.required} reported dated metrics${model.coverage.diagnostic?`, ${model.coverage.diagnostic} diagnostic`:""} · `:''}{b.period?'FY '+b.period+' · ':''}{coverage} · {filingStatus}</small></div>
   </div>
   {!activeDetail&&<button type="button" className="sg-detail-action" disabled={loading} onClick={onDetails}>{loading?'Checking optional evidence…':'Load industry, valuation & filing information'} <span aria-hidden="true">→</span></button>}
 </section>
}

// Plain-language handoff of exactly the visible evidence, not a saved decision.
export function readingForDiscussion(e:Evidence,context:ReviewContext,dataMode?:string,manifestId?:string,verdict?:{headline:string;lines:string[]}):string{
 const fictional=dataMode==='synthetic_demo'
 const bench=benchmarkName(fictional)
 const c=e.market.current,r=c?.risk,l=phase(e,fictional),b=e.business,v=e.valuation,rel=e.relative,d=e.changes.comparisons?.["5"]
 const model=e.business_model;const idsByModel:Record<string,string[]>={homebuilding:['home_sales_margin','new_orders_growth','release_quarter_eps'],asset_management:['aum','net_flows_quarter','organic_base_fee_growth'],ifrs_foundry:['annual_statutory_eps','current_quarter_statutory_eps','eps_bridge_approx']};const keyFields=(idsByModel[model?.model??'']??[]).flatMap(id=>{const x=model?.metrics?.find(y=>y.id===id);if(!x||!number(x.value)||!['observed','diagnostic'].includes(x.status))return [];const v=x.unit==='ratio'?pct(x.value,true):x.unit==='USD'?new Intl.NumberFormat('en-US',{notation:'compact',style:'currency',currency:'USD',maximumFractionDigits:2}).format(x.value):x.unit==='USD/share'?'$'+x.value.toFixed(2)+'/share':x.value+' '+x.unit;return [`${x.label}: ${x.diagnostic_only?'approx. ':''}${v} (period ${x.period_end??'unverified'}; filed ${x.filing_date??'unverified'}${x.source_kind==='furnished_earnings_release'?'; furnished earnings release':''}).`]});const lines=[`Moonlit Equity Research Engine · Sailing Studio | ${e.ticker} | ${context} review`,
    `Data type: ${dataMode==='synthetic_demo'?'FICTIONAL DEMO (generated securities, benchmark, valuation and accounting facts; no real market or filing data)':dataMode==='offline_replay'?'Offline user-supplied data':dataMode==='live_provider'?'Provider snapshot':'Unverified mode'}.`,
    `Completed market date: ${e.market_as_of??"unavailable"} (${e.market_status}); expected: ${e.expected_session??"unavailable"}.`,
    ...(verdict?[verdict.headline,...verdict.lines]:[]),
    ...reviewNotes(e).map(o=>o.text),
    `Price: ${pct(c?.depth126)} below 126-close high; last 5 sessions ${pct(c?.return5,true)}.`,
    `Recovery: ${l[0]}; ${l[1]} Return over 20 closes ${pct(c?.return20,true)}; vs ${bench} ${pp(c?.spy_excess20)}.`,
    `Observed risk band: ${r?.grade??"unavailable"} (${r?.grade?grades[r.grade]??"not assessed":"not assessed"}); Maximum drawdown over 20 closes ${pct(r?.drawdown20)}; 63-return annualized volatility ${pct(r?.vol63)}. ${riskWithholdingMessage(r)??""}`,
    `Change versus five completed sessions earlier: decline from high ${pp(d?.depth126_delta)}; grade ${d?.grade_previous??"unavailable"} → ${d?.grade_current??"unavailable"}.`,
    `Industry: ${number(rel.market?.industry_excess20)?pp(rel.market.industry_excess20)+" vs "+(rel.proxy??"industry reference"):e.detail_requested?"unavailable":"not yet loaded"}.`,
    `Valuation: ${fictional?"fictional ":""}trailing P/E ${fmtMultiple(v.trailing_pe)??"unavailable"}; ${fictional?"fictional estimated ":""}forward P/E ${fmtMultiple(v.forward_pe)??"unavailable"}; peer / history ${v.detail_status??"not yet loaded"}.`,
    `Annual business: ${b.label??b.status}; fiscal period ${b.period??"unavailable"}; ${b.checks_available??"unavailable"}/${b.checks_total??8} checks. ${fictional?"Fictional filing-format information":"Dated filing"}: ${e.filed_context?.status??"not yet loaded"}.`,
    "Historical risk-study results, where available, describe past groups only. They are not forecasts.",
    `Business model information: ${model?.model_label??"not yet loaded"} (${model?.status??"unavailable"})${model?.coverage?.required?`; ${model.coverage.available}/${model.coverage.required} reported dated metrics${model.coverage.diagnostic?`, ${model.coverage.diagnostic} approximation`:""}`:""}${model?.accounting_basis?.comparison_status==='not_reconciled'?"; provider earnings per share not reconciled with filings":""}.`,
    ...keyFields,
    `Evidence ID: ${e.evidence_id}. Research generation timestamp: ${e.research_generation}. Evidence Passport checksum: ${manifestId??"not supplied"}.`,
    "This is a display-rounded discussion summary, not an exact numerical verification.",
    "Experimental estimates concern volatility only. No return prediction, holding, investment decision or trade instruction. A price decline is not proof of undervaluation. Use the complete Evidence Passport to verify exact values and definitions; independently challenge the sources."];
 if(!c)lines[lines.findIndex(line=>line.startsWith("Price:"))]="Price: unavailable — "+(e.market.reason??"current comparable completed evidence is unavailable.");
 return lines.map(line=>fictionalDisplay(line,fictional)??line).join("\n")
}
