type TargetFirm = {firm:string; target:number; date:string; weight?:number; age?:number; explicit_currency?:boolean; analyst_identity_available?:boolean}
type Noncontributor = {firm:string; date:string; weight?:number; reason?:string; target?:number|null; observations?:Array<{target?:number|null;analyst?:string|null;currency?:string|null}>}
type ForecastPeriod = {period:string; fiscal_end:string; eps:number; analyst_count:number; currency:string|null;
 methodology:string|null; share_basis:string|null; revisions?:Array<{days_ago:number;reported_eps:number;change:number}>}
export type AnalystIntelligence = {
 version:string;ticker:string;market_as_of:string;research_generation:string;score_effect:false;
 production_score_eligible:false;
 targets?:{status:string;reason:string;count:number;raw_consensus:number|null;matp_half_premium:number|null;
  matp_threequarter_premium:number|null;range_min?:number;range_max?:number;close?:number;dispersion?:number;
  effective_n?:number;without_min?:number;without_max?:number;firms?:TargetFirm[];excluded?:Noncontributor[];withheld?:Noncontributor[];
  outside_window_counts?:Record<string,number>;registry_version?:string;registry_enabled?:boolean;registry_sha256?:string;registry_basis?:string;retrieved_at?:string;source?:string;unit_status:string;
  analyst_identity_count?:number;explicit_currency_count?:number;median?:number|null}|null;
 expectations?:{status:string;reason:string;periods:ForecastPeriod[];growth:number|null;growth_status:string;
  market_multiple:number|null;multiple_status:string;retrieved_at:string;source:string;vintage?:string;diagnostics?:{kind?:string;message?:string;missing_eps_metadata?:string[];market_multiple_reason?:string}}|null;
}
type Targets=NonNullable<AnalystIntelligence['targets']>
type Expectations=NonNullable<AnalystIntelligence['expectations']>
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)
const cash=(x:unknown)=>finite(x)?'$'+x.toFixed(2):'—'
const pct=(x:unknown)=>finite(x)?(x>0?'+':'')+(x*100).toFixed(1)+'%':'—'
const weight=(x:unknown)=>finite(x)?(x*100).toFixed(1)+'%':'Not calculated'
const shortDate=(s?:string|null)=>s?.slice(0,10)??'—'
const text=(s?:string|null)=>s?s.replaceAll('_',' '):'—'
function targetReason(t?:Targets|null){
 if(!t)return 'Dated institutional targets are unavailable.'
 if(t.status==='conditional_reference')return 'Conditional on provider listing units; not fair value.'
 if(t.status==='insufficient')return 'Insufficient timely firm coverage. At least three eligible institutions and one update within 90 days are required.'
 if(t.status==='fragile')return 'Research reference withheld: the concentration, dispersion or single-firm sensitivity checks did not pass.'
 return t.reason||'A usable research reference was not established.'
}
function readableReason(reason?:string){
 const map:Record<string,string>={configured_research_preference:'Configured research preference',ambiguous_latest_record:'Ambiguous latest record',ambiguous_latest_observations:'Conflicting latest observations',withdrawn_latest_observation:'Latest target withdrawn',target_currency_mismatch_or_missing:'Target currency differs or is missing',invalid_or_missing_latest_target:'Latest target invalid or missing',undated_or_missing_institution:'Undated record or institution missing',outside_six_month_window:'Outside six-month window',future_or_post_close:'Future or after completed session',at_or_before_split:'At or before corporate-action split',ambiguous_latest:'Ambiguous latest record',withdrawn:'Target withdrawn',invalid_target:'Invalid or unavailable target',non_usd:'Currency not USD',currency_mismatch:'Currency not aligned',missing_target:'Target missing',unusable_latest:'Latest record unusable'}
 return reason?map[reason]??reason.replaceAll('_',' '):'Eligibility requirements not met'
}
function TargetDistribution({t,reference}:{t?:Targets|null;reference:boolean}){
 const firms=(t?.firms??[]).filter(f=>finite(f.target))
 const range=finite(t?.range_min)&&finite(t?.range_max)&&t.range_min<=t.range_max?{lo:t.range_min,hi:t.range_max}:undefined
 const values=[...firms.map(f=>f.target),range?.lo,range?.hi,t?.close,t?.raw_consensus,reference?t?.matp_half_premium:undefined].filter(finite)
 if(values.length<2)return null
 const lo=Math.min(...values),hi=Math.max(...values),span=hi-lo||1
 const pos=(n:number)=>hi===lo?150:24+252*(n-lo)/span
 const close=finite(t?.close)?t.close:undefined,consensus=finite(t?.raw_consensus)?t.raw_consensus:undefined,matp=reference&&finite(t?.matp_half_premium)?t.matp_half_premium:undefined
 return <div className="ai-distribution">
 <div className="ai-range-label"><span>{range?'Eligible firm target range':'Individual eligible targets'}</span>{range&&<b>{cash(range.lo)}–{cash(range.hi)}</b>}</div>
 <svg viewBox="0 0 300 67" role="img" aria-label={`Individual analyst target prices: ${firms.map(f=>f.firm+' '+cash(f.target)).join(', ')}. ${range?'Min-max opinion range '+cash(range.lo)+' to '+cash(range.hi)+'. ':''}Completed close ${cash(close)}; raw recency consensus ${cash(consensus)}; ${reference?'MATP half-premium reference '+cash(matp):'MATP withheld'}. Range describes opinions, not a forecast interval.`}>
 <line x1="24" x2="276" y1="39" y2="39" stroke="#e0e5eb" strokeWidth="8" strokeLinecap="round"/>
 {range&&<line x1={pos(range.lo)} x2={pos(range.hi)} y1="39" y2="39" stroke="#a9cbea" strokeWidth="8" strokeLinecap="round"/>}
 {firms.map((f,i)=><circle key={f.firm+f.date+i} cx={pos(f.target)} cy="15" r="3.3" fill="#428aca"><title>{f.firm}: {cash(f.target)}</title></circle>)}
 {close!==undefined&&<circle cx={pos(close)} cy="39" r="6" fill="#6c7786" stroke="white" strokeWidth="1.7"/>}
 {consensus!==undefined&&<rect x={pos(consensus)-4.5} y="34.5" width="9" height="9" transform={`rotate(45 ${pos(consensus)} 39)`} fill="#428aca" stroke="white" strokeWidth="1.5"/>}
 {matp!==undefined&&<circle cx={pos(matp)} cy="39" r="7" fill="#795bab" stroke="white" strokeWidth="2"/>}
 </svg><div className="ai-legend"><span><i className="ai-mark opinion"/>Firm targets</span>{close!==undefined&&<span><i className="ai-mark close"/>Close</span>}{consensus!==undefined&&<span><i className="ai-mark consensus"/>Consensus</span>}{matp!==undefined&&<span><i className="ai-mark matp"/>MATP</span>}</div>
 <small>Analysts’ opinions, not a future price range.</small></div>
}
function NoncontributorRows({rows,label}:{rows:Noncontributor[];label:string}){
 if(!rows.length)return null
 return <div className="ai-records"><h3>{label} <small>{rows.length}</small></h3><div className="ai-table-scroll"><table><thead><tr><th>Institution</th><th>Published</th><th>Reported target</th><th>Weight</th><th>Reason</th></tr></thead><tbody>
 {rows.map((r,i)=>{
 const raw=r.observations?.length?r.observations:finite(r.target)?[{target:r.target}]:[]
 return <tr key={r.firm+r.date+i}><td>{r.firm}</td><td>{shortDate(r.date)}</td><td>{raw.length?raw.map((ob,j)=><div key={j} className="ai-raw-target">{finite(ob.target)?ob.target.toFixed(2):'Target unavailable'}{finite(ob.target)&&<small>{ob.currency??'Currency unverified'}</small>}{ob.analyst&&<small>{ob.analyst}</small>}</div>):'—'}</td><td>{finite(r.weight)?weight(r.weight):'—'}</td><td>{readableReason(r.reason)}</td></tr>
 })}</tbody></table></div></div>
}
function PolicyDetails({t}:{t:Targets}){
 return <div className="ai-policy-detail"><div><span>Research exclusion preference</span><strong>{t.registry_enabled===true?'Enabled':t.registry_enabled===false?'Disabled':'Not reported'}</strong></div><p>Disabled by default; optional and configurable. Exclusions reflect research preferences, not findings of misconduct or universally inferior forecasting ability.</p>
 <small>Local configuration: an explicit opt-in and a private registry file are required. No names are bundled.</small>
 {t.registry_version&&<small>Registry version: {t.registry_version}</small>}{t.registry_sha256&&<small className="ai-policy-digest">Policy SHA-256: <code>{t.registry_sha256}</code></small>}</div>
}
function TargetDetails({t}:{t:Targets}){
 const firms=t.firms??[],excluded=t.excluded??[],withheld=t.withheld??[],outside=Object.entries(t.outside_window_counts??{}).filter(([,n])=>finite(n)&&n>0)
 return <details className="ai-method-details"><summary>Review target observations &amp; methodology</summary>
 <div className="ai-check-summary">
 <div><span>Effective institutional count</span><b>{finite(t.effective_n)?t.effective_n.toFixed(2):'—'}</b><small>Minimum 2.5</small></div>
 <div><span>Weighted dispersion</span><b>{finite(t.dispersion)?(t.dispersion*100).toFixed(1)+'%':'—'}</b><small>Maximum 20%</small></div>
 <div><span>Leave-one-out target range</span><b>{finite(t.without_min)&&finite(t.without_max)?cash(t.without_min)+'–'+cash(t.without_max):'—'}</b><small>One institution removed at a time</small></div>
 </div>
 <div className="ai-records"><h3>Eligible observations <small>{firms.length}</small></h3>
 {firms.length?<div className="ai-table-scroll"><table><thead><tr><th>Institution</th><th>Published</th><th>Target</th><th>Age</th><th>Weight</th></tr></thead><tbody>
 {firms.map((f,i)=><tr key={f.firm+f.date+i}><td>{f.firm}</td><td>{shortDate(f.date)}</td><td>{cash(f.target)}</td><td>{finite(f.age)?f.age+'d':'—'}</td><td>{weight(f.weight)}</td></tr>)}</tbody></table></div>:<p>No eligible target observations.</p>}</div>
 <NoncontributorRows rows={excluded} label="Excluded by research preference"/><NoncontributorRows rows={withheld} label="Withheld by evidence requirements"/>
 {!excluded.length&&!withheld.length&&<p className="ai-record-note">No excluded or withheld latest records reported in this evidence snapshot.</p>}
 {outside.length>0&&<div className="ai-records"><h3>Events outside eligibility <small>Event counts, not institutions</small></h3><div className="ai-outside-list">{outside.map(([reason,count])=><div key={reason}><span>{readableReason(reason)}</span><b>{count}</b></div>)}</div></div>}
 <PolicyDetails t={t}/>
 <p className="ai-method-note">Recency weighting: 90-day half-life, maximum 45% per institution, one latest eligible observation per institution. The half-premium reference retains 50% of the gap between the close and consensus; 75% is a secondary sensitivity, not a separate forecast. No weights are assumed when the evidence does not meet coverage requirements.</p>
 {finite(t.explicit_currency_count)&&finite(t.analyst_identity_count)&&<p className="ai-method-note">Explicit target currency: {t.explicit_currency_count}/{t.count} firms · identified individual analysts: {t.analyst_identity_count}/{t.count} firms.</p>}
 {t.retrieved_at&&<small>Target source response: {shortDate(t.retrieved_at)} · completed-session cutoff applies.</small>}
 </details>
}
function EarningsDetails({e}:{e:Expectations}){
 const periods=e.periods??[]
 const d=e.diagnostics
 if(!periods.length&&!e.reason&&!d?.message)return null
 return <details className="ai-method-details"><summary>Review earnings evidence &amp; observation dates</summary>
 {e.reason&&<p className="ai-method-note">{e.reason}</p>}
 {d?.message&&<p className="ai-method-note"><b>Provider status: </b>{d.message}</p>}
 {Array.isArray(d?.missing_eps_metadata)&&d.missing_eps_metadata.length>0&&<p className="ai-method-note">Missing estimate metadata: {d.missing_eps_metadata.map(x=>typeof x==='string'?x.replace('0y.','Current FY · ').replace('+1y.','Next FY · ').replaceAll('_',' '):'').filter(Boolean).join('; ')}.</p>}
 {e.multiple_status!=='aligned_next_fiscal_year'&&d?.market_multiple_reason&&<p className="ai-method-note">{d.market_multiple_reason}</p>}
 {periods.length>0&&<div className="ai-table-scroll"><table><thead><tr><th>Fiscal period end</th><th>EPS</th><th>Analysts</th><th>Accounting basis</th><th>Provider share basis</th></tr></thead><tbody>{periods.map(p=><tr key={p.period}><td>{shortDate(p.fiscal_end)}</td><td>{finite(p.eps)?p.eps.toFixed(2):'—'} {p.currency??''}</td><td>{p.analyst_count}</td><td>{p.methodology==='nongaap'?'Adjusted EPS':p.methodology==='gaap'?'GAAP EPS':'Unverified'}</td><td>{p.share_basis?text(p.share_basis):'Unverified'}</td></tr>)}</tbody></table></div>}
 <p className="ai-method-note">These annual estimates and reported lookback revisions were retrieved in one current-vintage provider response on {shortDate(e.retrieved_at)}. They are not independently dated historical snapshots. An unverified share basis prevents a strict EPS-to-price comparison; same-source growth may remain conditional.</p>
 </details>
}
export function AnalystIntelligencePanel({data,fictional=false}:{data?:AnalystIntelligence|null;fictional?:boolean}){
 if(!data)return null
 const t=data.targets,e=data.expectations,reference=t?.status==='conditional_reference'&&finite(t.matp_half_premium)
 const periods=(e?.periods??[]).filter(p=>finite(p.eps)),magnitude=Math.max(1,...periods.map(p=>Math.abs(p.eps)))
 const next=periods.find(p=>p.period==='+1y'),revisions=(next?.revisions??[]).filter(v=>finite(v.change))
 const revisionMax=Math.max(.005,...revisions.map(v=>Math.abs(v.change)))
 return <section className="wb-panel market-evidence analyst-intelligence" aria-label="Analyst Intelligence">
 <header className="ai-header"><div><h2>Analyst Intelligence</h2><p>{fictional?'Fictional research example':'Dated targets and current-vintage earnings expectations'}</p></div><span className="ai-tag">Research reference</span></header>
 <div className="ai-columns">
 <article><span className="ai-label">Target price</span>
 <div className={'ai-hero '+(!reference?'ai-hero-unavailable':'')}>{reference?cash(t?.matp_half_premium):'Withheld'}<small>MATP · half-premium reference</small></div>
 <p className={'ai-status '+(!reference?'ai-status-withheld':'')}>{targetReason(t)}</p>
 <div className="ai-pair"><div><span>Recency consensus</span><b>{cash(t?.raw_consensus)}</b></div><div><span>Completed close</span><b>{cash(t?.close)}</b></div></div>
 {reference&&finite(t?.matp_threequarter_premium)&&<div className="ai-sensitivity"><span>75% gap sensitivity</span><b>{cash(t.matp_threequarter_premium)}</b></div>}
 <TargetDistribution t={t} reference={reference}/>
 <div className="ai-pair"><div><span>Firm coverage</span><b>{t?.count??'—'}</b></div><div><span>Weighted dispersion</span><b>{finite(t?.dispersion)?(t.dispersion*100).toFixed(1)+'%':'—'}</b></div></div>
 {t&&<small className="ai-policy-status">Exclusion preference: {t.registry_enabled===true?'enabled':t.registry_enabled===false?'disabled':'not reported'}{t.registry_enabled!==undefined?' · configurable':''}</small>}
 </article>
 <article><span className="ai-label">Earnings expectations</span><div className={'ai-hero '+(!finite(e?.growth)?'ai-hero-unavailable':'')}>{pct(e?.growth)}<small>Next fiscal-year EPS growth {e?.growth_status==='conditional_same_provider'?'· conditional':''}</small></div>
 {e?.growth_status==='conditional_same_provider'&&<small className="ai-status">Same-source growth · share basis unverified.</small>}
 {periods.length?<div className="ai-eps">{periods.map(p=><div key={p.period}><div><span>FY {shortDate(p.fiscal_end).slice(0,4)}</span><b>{p.eps.toFixed(2)} {p.currency??''}</b></div><div className="ai-track"><span style={{width:100*Math.abs(p.eps)/magnitude+'%',background:p.eps<0?'#c86f64':'#83b5df'}}/></div><small>{p.analyst_count} analysts · {p.methodology==='nongaap'?'Adjusted EPS':p.methodology==='gaap'?'GAAP EPS':'Accounting basis unverified'}</small><small>{p.share_basis?'Provider share basis: '+text(p.share_basis):'Share basis unverified'}</small></div>)}</div>:<p>{e?.diagnostics?.message??e?.reason??'Annual estimates unavailable.'}</p>}
 <div className="ai-pair"><div><span>Next-FY P/E</span><b>{e?.multiple_status==='aligned_next_fiscal_year'&&finite(e.market_multiple)?e.market_multiple.toFixed(1)+'×':'—'}</b></div><div><span>Response date</span><b>{shortDate(e?.retrieved_at)}</b></div></div>
 <small>{e?.multiple_status==='aligned_next_fiscal_year'?'Matched currency and share unit.':'Per-share unit must be verified before joining estimates to market price.'}</small><small className="ai-vintage">Current-vintage response · not a historical snapshot.</small>
 </article>
 <article><span className="ai-label">Earnings revisions</span><div className={'ai-hero '+(!finite(revisions.find(v=>v.days_ago===90)?.change)?'ai-hero-unavailable':'')}>{pct(revisions.find(v=>v.days_ago===90)?.change)}<small>Next fiscal-year estimate · 90 days</small></div>
 {revisions.length?<div className="ai-revisions">{[...revisions].sort((a,b)=>b.days_ago-a.days_ago).map(v=><div key={v.days_ago}><span>{v.days_ago}d</span><div className="ai-diverging"><i style={{left:v.change<0?(50-48*Math.abs(v.change)/revisionMax)+'%':'50%',width:48*Math.abs(v.change)/revisionMax+'%',background:v.change<0?'#c86f64':'#62a6d9'}}/></div><b>{pct(v.change)}</b></div>)}</div>:<p>No comparable provider revision fields.</p>}
 <small>Lookback fields from the provider’s current response, not independent historical snapshots.</small><small className="ai-vintage">Response date: {shortDate(e?.retrieved_at)}</small>
 </article>
 </div>
 {t&&<TargetDetails t={t}/>}
 {e&&<EarningsDetails e={e}/>}
 <small>{fictional?'Synthetic data only.':'Yahoo Finance via yfinance · Target dates cut off at completed session.'} The research verdict compares these estimates separately. Valuation weights stay fixed.</small>
 </section>
}
