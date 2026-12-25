import { ChevronDown, CircleHelp, TriangleAlert } from 'lucide-react'
import type { FinancialHealthCheck, FinancialHealthPayload } from '../../lib/api'

const real=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v)
const fmt=(v:number|null|undefined,unit:string):string=>!real(v)?'—':unit==='multiple'?v.toFixed(2)+'×':(v*100).toFixed(1)+(unit==='pp'?' pp':'%')
const short:Record<string,string>={profitability:'Earning power',cash:'Cash',balance:'Capacity',resilience:'Direction'}
function Track({value,low,high,label}:{value:number|null;low?:number;high?:number;label:string}){
  const cap=(n:number)=>Math.min(100,Math.max(0,n))
  return <div className="health-track" role="img" aria-label={label}>
    {real(value)?<i style={{width:cap(value)+'%'}}/>:real(low)&&real(high)?<><i className="health-known" style={{width:cap(low)+'%'}}/><i className="health-unknown" style={{left:cap(low)+'%',width:cap(high-low)+'%'}}/></>:null}
  </div>
}
function ScoreValue({health,compact=false}:{health?:FinancialHealthPayload;compact?:boolean}){
  if(health?.status==='complete'&&real(health.score))return <span className={'health-number '+(compact?'compact':'')}>{health.score}<small>/100</small></span>
  if(health?.status==='limited'&&real(health.lower)&&real(health.upper)&&health.checks_available>0)return <span className={'health-number health-range '+(compact?'compact':'')}>{Math.floor(health.lower)}–{Math.ceil(health.upper)}<small>/100</small></span>
  return <span className={'health-number '+(compact?'compact':'')}>—</span>
}
const money=(v:number|null|undefined,ccy:string|null|undefined)=>{
 if(!real(v)||!ccy)return '—'
 const a=Math.abs(v),factor=a>=1e12?1e12:a>=1e9?1e9:a>=1e6?1e6:1
 return (v<0?'−':'')+ccy+' '+(a/factor).toFixed(2)+(factor===1e12?'T':factor===1e9?'B':factor===1e6?'M':'')
}
const factNames:Record<string,string>={revenue:'Revenue',operating_income:'Operating income',net_income:'Net income',assets:'Total assets',debt:'Gross debt',current_assets:'Current assets',current_liabilities:'Current liabilities',equity:'Reported equity',cashflow:'Operating cash flow',capex:'Capital expenditure'}
function CheckRow({c}:{c:FinancialHealthCheck}){
 return <details className="health-check"><summary><div><b>{c.label}</b><small>{c.formula}</small></div><strong>{fmt(c.value,c.unit)}</strong><div className="health-check-score"><Track value={c.score} label={c.label+' score '+(c.score??'unavailable')}/><span>{c.points==null?'Unknown':c.points.toFixed(2)+' / '+c.weight}</span></div><ChevronDown size={15}/></summary>
   <div className="health-check-content"><p>{c.note??'Calculated from the matched fiscal-period statement values. Reference points are policy choices, not fitted model coefficients.'}</p><div className="health-anchors" aria-label="Scoring reference values">{c.anchors.map(a=><div key={a.value}><span>{fmt(a.value,c.unit)}</span><b>{a.score}</b><Track value={a.score} label={'Score at reference value '+a.score}/></div>)}</div><p>Points increase or decrease linearly between the stated reference values, with limits at either end. Any additional rules are listed above.</p></div>
 </details>
}
export function FinancialHealthPanel({health:h,fictional=false}:{health?:FinancialHealthPayload;fictional?:boolean}){
 if(!h)return <article className="wb-panel"><h3>Financial health unavailable</h3><p>Refresh research to calculate the financial health assessment from annual statements.</p></article>
 const complete=h.status==='complete',applicable=h.scope==='operating_company'
 return <article className="health-panel wb-panel" aria-label="Financial health assessment methodology">
  <div className="health-panel-title"><div><span className="wb-index">MOONLIT / FINANCIAL HEALTH</span><h3>Financial health</h3><p>Rule-based annual assessment of financial capacity, not a credit rating, probability, or recommendation. Market price, P/E and market capitalization are excluded.</p></div><span className="wb-pill">{fictional?"Fictional annual statements":"Annual statements"}</span></div>
  <div className="health-overview">
    <div className="health-total"><span>{complete?'Annual health score':h.status==='limited'&&h.checks_available?'Possible score range':'Score unavailable'}</span><ScoreValue health={h}/><strong>{h.label} on annual assessment</strong><small>{h.period?'FY '+h.period+' · '+(h.age_days??'—')+' days since period end'+(fictional?' as of the frozen example date':''):'No applicable reporting period'}</small><small>{h.checks_available}/8 checks · {h.financial_currency??'currency unverified'}</small></div>
    {h.pillars.length?<div className="health-pillar-grid">{h.pillars.map(p=><div key={p.id}><span>{p.label}</span><b>{p.score==null?p.lower.toFixed(0)+'–'+p.upper.toFixed(0):p.score}<small>/100</small></b><Track value={p.score} low={p.lower} high={p.upper} label={p.label+' '+(p.score??'incomplete')}/><small>{p.checks_available}/2 checks · {p.score==null?p.points.toFixed(2)+' known':p.points.toFixed(2)+'/25 points'}</small></div>)}</div>:<div className="health-scope"><CircleHelp size={26}/><h4>{h.status==='not_applicable'?'This assessment does not apply':'Evidence unavailable'}</h4><p>{h.reason}</p></div>}
  </div>
  {!!h.flags.length&&<div className="health-flags" role="note"><TriangleAlert size={18}/><div><b>Financial warning flags</b><ul>{h.flags.map(f=><li key={f.id}>{f.title}</li>)}</ul><small>A weak category or any check below 20 can change the label to Uneven. Warnings do not change the calculation.</small></div></div>}
  {applicable&&h.checks.length>0&&<><div className="health-method-line"><div><b>4 categories × 25 points</b><span>8 checks × 12.5 points · fixed weights</span></div><small>{complete?'All checks observed':'Missing checks produce a range, not a default score'}</small></div>
   <div className="health-check-groups">{h.pillars.map(p=><section key={p.id}><h4>{p.label}<small>{p.checks_available}/2 checks</small></h4>{h.checks.filter(c=>c.pillar===p.id).map(c=><CheckRow key={c.id} c={c}/>)}</section>)}</div>
   {h.weight_sensitivity&&<details className="wb-details"><summary>Weight sensitivity <small>{h.weight_sensitivity.lower.toFixed(1)}–{h.weight_sensitivity.upper.toFixed(1)} under alternative weights</small></summary><p>Allow each of the four pillar weights to vary from 15% to 35%, with a total of 100%. The range shows sensitivity to our chosen weighting policy, not a probability, confidence interval, or prediction. The displayed score retains equal 25% weights.</p></details>}
   <details className="wb-details"><summary>Financial statement sources and figures <small>{fictional?"Generated annual financial facts":"Native reporting currency · provider annual financials"}</small></summary>
    <p>Reported source dates: {Object.entries(h.source_dates).map(([name,d])=>name+" "+(d??"unverified")).join(" · ")}.</p><p>Annual dates are matched exactly across statements. A missing value is not carried over from a different period. Prior-period data are used only across adjacent annual dates. Total assets may be derived by same-date accounting identities when the total is omitted and identities reconcile.</p>
    <div className="wb-table-wrap"><table className="wb-table health-facts"><thead><tr><th>Input</th><th>Fiscal period</th><th>Value</th><th>{fictional?"Generated source field / derivation":"Provider field / derivation"}</th></tr></thead><tbody>{Object.entries(h.facts).map(([k,v])=><tr key={k}><td>{factNames[k.replace('_prior','')]??k}{k.endsWith('_prior')?' · prior':''}</td><td>{v.period??'—'}</td><td>{money(v.value,v.currency)}</td><td>{v.field??'Unavailable'}</td></tr>)}</tbody></table></div>
   </details></>}
   <details className="wb-details"><summary>What the score means, and what it does not mean</summary><p>{h.method}</p><p>{h.limitations} The threshold policy is an analytical prototype, not a statistically validated default or return probability. Cash-flow timing, capital intensity, accounting differences, recent quarterly developments and one-off items matter. Financial institutions, real estate and utilities require tailored frameworks.</p><p>Original research informs the choice of evidence, not the scoring anchors: <a href="https://www.ivey.uwo.ca/media/3775523/value_investing_the_use_of_historical_financial_statement_information.pdf" target="_blank" rel="noreferrer">Piotroski (2000)</a> · <a href="https://doi.org/10.1111/j.1540-6261.1968.tb00843.x" target="_blank" rel="noreferrer">Altman (1968)</a> · <a href="https://www.sec.gov/about/reports-publications/beginners-guide-financial-statements" target="_blank" rel="noreferrer">SEC financial statements</a>. None establishes this assessment as a predictor of returns or defaults.</p></details>
  </article>
}
