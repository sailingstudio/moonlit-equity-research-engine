export type NativeTracking={status:string;proxy?:string|null;session?:string|null;estimate?:number;reason?:string;comparison?:Record<string,number>;historical_tracking?:Record<string,number>;fit_receipts?:Record<string,{names:number;rows:number;last_label:string;fit_identity:string}>}
const pct=(x?:number)=>typeof x==='number'&&Number.isFinite(x)?(x*100).toFixed(1)+'%':'—'
export function IndustryTracking({r}:{r:NativeTracking}){
 const c=r.comparison??{},h=r.historical_tracking??{},fit=r.fit_receipts??{}
 const measurements=[['20 sessions',h.tr20],['63 sessions',h.tr63],['126 sessions',h.tr126]] as const
 const max=Math.max(.01,...measurements.map(([,v])=>v??0),r.estimate??0,c.expanded_three??0)
 return <section className="wb-panel rw-section" aria-label="Industry-relative risk"><div className="rw-kicker">Experimental · 63-session horizon</div><h3>Industry-relative risk</h3>
 {r.status!=='estimated'?<p className="rw-note">{r.reason??'Matching industry history unavailable.'}</p>:<>
 <div className="sg-facts"><div className="sg-value"><span>Forecast · {r.proxy}</span><strong>{pct(r.estimate)}</strong><small>Original nine-input specification · annualized</small></div><div className="sg-value"><span>Expanded three-input challenger</span><strong>{pct(c.expanded_three)}</strong><small>Same completed session</small></div></div>
 <div aria-label="Observed annualized industry tracking risk">{measurements.map(([label,v])=><div className="sg-pair" key={label}><span>{label}</span><span style={{flex:1,margin:'0 12px',height:6,background:'#edf0f3',borderRadius:8}}><span style={{display:'block',height:'100%',width:((v??0)/max*100)+'%',background:'#79b6e4',borderRadius:8}}/></span><strong>{pct(v)}</strong></div>)}</div>
 <details className="sg-details"><summary>Compare methods and training cutoffs</summary>
 {[['Original nine inputs','old_nine'],['Expanded three inputs','expanded_three'],['Original three inputs','old_three'],['Equal log inputs (fitted)','old_equal'],['Trailing 63 sessions (raw)','trailing63'],['Geometric mean (raw)','geometric_mean_raw']].map(([label,key])=><div key={key} className="sg-receipt"><div className="sg-pair"><span>{label}</span><strong>{pct(c[key])}</strong></div>{fit[key]&&<small>{fit[key].names} training equities · {fit[key].rows.toLocaleString()} matured observations · through {fit[key].last_label}</small>}</div>)}
 </details><p className="rw-note">How widely daily stock returns may diverge from the named industry fund, in either direction. Not a forecast of excess returns or total stock volatility. No score effect, no validated uncertainty interval, and not a prospective trial receipt.</p></>}
 </section>
}
