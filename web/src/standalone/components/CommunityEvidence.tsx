import { useState } from 'react'

const valid=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v)
const pct=(v:unknown,signed=false)=>valid(v)?(signed&&v>0?'+':'')+(v*100).toFixed(1)+'%':'Unavailable'
const label=(s?:string|null)=>s?s.replaceAll('_',' '):'Unavailable'
const horizons=[21,63,126]

type RiskRow={cohort:string;grade:string;frequency_dd10:number;frequency_dd20:number;dd10_interval90:[number,number];n:number;dates:number;coverage_note:string}
type Comparison={horizon:number;cohort:string;target:string;metric:string;n:number;dates:number;values:Array<{model:string;error:number|null;rank_ic:number|null;date_balanced_auc:number|null}>}
export type RiskIntelligence={status:string;reason?:string;phase?:string;reference_cutoff?:string;historical_grade?:Array<{horizon:number;rows:RiskRow[]}>;comparison?:Comparison[];complexity_test?:{latest:{comparisons:number;nominal_improvements:number;positive_lower90:number;bh_below_005:number};interpretation:string};definition?:string;uncertainty?:string;limits?:string[]}
function HorizonControl({h,setH,name}:{h:number;setH:(h:number)=>void;name:string}){return <div className="sg-horizons" role="group" aria-label={name}>{horizons.map(x=><button type="button" key={x} aria-pressed={x===h} onClick={()=>setH(x)}>{x} sessions</button>)}</div>}
function FrequencyChart({row}:{row:RiskRow}){
 const [lo,hi]=row.dd10_interval90??[NaN,NaN],p=row.frequency_dd10
 if(![lo,hi,p].every(x=>valid(x)&&x>=0&&x<=1))return null
 const x=(v:number)=>10+v*180
 return <svg className="sg-ci-chart" viewBox="0 0 200 26" role="img" aria-label={pct(p)+' historical frequency; 90 percent interval '+pct(lo)+' to '+pct(hi)}><line x1="10" y1="10" x2="190" y2="10" stroke="#d7e4f0" strokeWidth="1"/><line x1={x(lo)} y1="10" x2={x(hi)} y2="10" stroke="#285b8f" strokeWidth="3" strokeLinecap="round"/><circle cx={x(p)} cy="10" r="3.5" fill="#285b8f" stroke="white"/><text x="10" y="23" fontSize="8" fill="#526b85">0%</text><text x="190" y="23" textAnchor="end" fontSize="8" fill="#526b85">100%</text></svg>
}
const modelLabels:Record<string,string>={vol63:'63-session volatility',vol126:'126-session volatility',simple_combo:'Six simple indicators',full:'Archived complex model',risk_grade:'R grade only',constant:'Unconditional baseline',legacy_safety:'Archived risk comparator',event:'Event shock risk'}
export function RiskAudit({r}:{r:RiskIntelligence}){
 const [h,setH]=useState(63)
 if(r.status!=='historical_context_only')return <p className="sg-small">Historical risk study: {r.reason??'Unavailable'}</p>
 const rows=r.historical_grade?.find(x=>x.horizon===h)?.rows??[]
 const comparison=r.comparison?.find(x=>x.horizon===h&&x.cohort==='main'&&x.target==='fvol')
 const verdict=r.complexity_test?.latest
 const values=(comparison?.values??[]).filter(v=>['vol63','vol126','simple_combo','full'].includes(v.model)&&valid(v.error))
 return <section className="sg-community-block" aria-label="Historical risk study">
  <div className="sg-community-title"><span>HISTORICAL RISK STUDY</span><strong>How often did a later ≥10% drawdown occur?</strong><small>Historical groups · {r.phase} · not a forecast or loss measured from the first close.</small></div>
  <HorizonControl h={h} setH={setH} name="Historical risk horizon"/>
  {rows.map(row=><div key={row.cohort} className="sg-reference-row"><div><b>{row.cohort==='main'?'Main sample':'Separate group of stocks'}</b><small>{row.n} stock-months / {row.dates} dates{row.coverage_note==='thin historical cell'?' · small sample':''}</small></div><div><strong>{pct(row.frequency_dd10)}</strong><small>90% historical uncertainty interval {pct(row.dd10_interval90?.[0])}–{pct(row.dd10_interval90?.[1])}</small><FrequencyChart row={row}/></div></div>)}
  {!rows.length&&<p>Not enough comparable historical observations.</p>}
  <details className="sg-details sg-research-audit"><summary>Did more complex models improve accuracy in this study?</summary>
   <p>{verdict?`${verdict.nominal_improvements}/${verdict.comparisons} comparisons with lower error before accounting for chance; ${verdict.positive_lower90} with a positive lower 90% historical uncertainty interval. `:''}{r.complexity_test?.interpretation??'Not established.'}</p>
   {comparison&&<><small>{h}-interval future annualized volatility · error in the main sample, equally weighted by date (root mean squared error in percentage points; lower is better) · {comparison.n} observations / {comparison.dates} dates.</small>{values.map(v=><div className="sg-pair" key={v.model}><span>{modelLabels[v.model]??v.model}</span><strong>{valid(v.error)?(v.error*100).toFixed(2)+' pp':'Unavailable'}</strong></div>)}</>}
   <p>{r.definition}</p><p>{r.uncertainty}</p>{r.limits?.map((t,i)=><p key={i}>{t}</p>)}
  </details>
 </section>
}

export type BusinessModel={status:string;model:string;model_label:string;reason?:string;note?:string;accounting_basis?:{filing_framework?:string;filing_scope?:string;provider_earnings_basis?:string;comparison_status?:string;reason?:string};coverage?:{available:number;required:number;diagnostic?:number};metrics?:Array<{id:string;label:string;value:number|null;unit:string;status:string;diagnostic_only?:boolean;period_end?:string;filing_date?:string;source?:string;source_kind?:string;form?:string;basis?:string;reason?:string}>}
function businessFormat(v:number|null,unit:string,id:string){if(!valid(v))return 'Unavailable';if(unit==='ratio'||unit==='fraction'||unit==='ratio_fraction')return id.includes('margin_change')?(Math.abs(v*100)<.05?'≈0.0':(v*100).toFixed(1))+' pp':pct(v);if(unit==='percent'||unit==='%')return v.toFixed(1)+'%';if(unit==='USD')return new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',notation:'compact',maximumFractionDigits:2}).format(v);if(unit==='USD/share')return new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:2}).format(v)+'/share';return new Intl.NumberFormat('en-US',{maximumFractionDigits:2}).format(v)+' '+unit}
const businessKeys:Record<string,string[]>={homebuilding:['home_sales_margin','new_orders_growth','release_quarter_eps','homebuilding_debt_to_capital'],asset_management:['aum','net_flows_quarter','organic_base_fee_growth'],ifrs_foundry:['annual_statutory_eps','current_quarter_statutory_eps','eps_bridge_approx']}
type BusinessMetric=NonNullable<BusinessModel['metrics']>[number]
function MetricRow({x,compact=false}:{x:BusinessMetric;compact?:boolean}){
 const observed=x.status==='available'||x.status==='observed',diagnostic=x.status==='diagnostic'&&x.diagnostic_only
 return <div className="sg-reference-row" key={x.id}><div><b>{x.label}</b><small>{x.period_end?<span className="sg-date">Period {x.period_end}</span>:'Period unverified'}{x.filing_date&&<> · <span className="sg-date">filed {x.filing_date}</span></>}{x.source_kind==='furnished_earnings_release'?' · Issuer earnings release furnished to the SEC':x.form?' · '+x.form:''}</small></div><div><strong>{diagnostic?'≈'+businessFormat(x.value,x.unit,x.id):observed?businessFormat(x.value,x.unit,x.id):label(x.status)}</strong>{diagnostic&&<small>Approximation only; not a verified earnings figure for valuation.</small>}{(!compact||!observed&&!diagnostic)&&<small>{observed||diagnostic?x.basis:x.reason||x.basis}</small>}{typeof x.source==='string'&&x.source.startsWith('https://')&&<a href={x.source} target="_blank" rel="noreferrer">Filing source</a>}</div></div>
}
export function BusinessModelEvidence({m}:{m?:BusinessModel}){
 if(!m)return null
 if(m.status==='not_applicable')return <p className="sg-small">General operating company · no additional issuer-specific adapter applies. Annual and dated financial evidence is shown above.</p>
 const selected=(businessKeys[m.model]??[]).flatMap(id=>{const x=m.metrics?.find(y=>y.id===id);return x?[x]:[]}),all=m.metrics??[]
 return <section className="sg-community-block" aria-label="Business model information">
  <div className="sg-community-title"><span>BUSINESS MODEL</span><strong>{m.model_label||'No business-specific information'}</strong><small>{label(m.status)} {m.coverage?.required?`· ${m.coverage.available}/${m.coverage.required} reported dated metrics${m.coverage.diagnostic?` · ${m.coverage.diagnostic} approximation`:""}`:''}</small></div>
  {m.accounting_basis?.filing_framework&&<p className="sg-small">{m.accounting_basis.filing_framework} · {m.accounting_basis.filing_scope}</p>}
  {m.accounting_basis?.comparison_status==='not_reconciled'&&<p className="sg-small">Provider earnings per share could not be reconciled with statutory filings.</p>}
  {selected.map(x=><MetricRow x={x} key={x.id} compact/>)}
  {all.length>0&&<details className="sg-details sg-research-audit"><summary>All {all.length} dated fields, definitions & sources</summary>{all.map(x=><MetricRow x={x} key={x.id}/>)}{m.accounting_basis?.reason&&<p>{m.accounting_basis.reason}</p>}</details>}
  {m.reason&&<p className="sg-small">{m.reason}</p>}{m.note&&<p className="sg-small">{m.note}</p>}
 </section>
}
