export type Targets = {
  status:string; reason?:string; mean?:number|null; close?:number; gap?:number
  count?:number; source?:string; retrieved_at?:string; dispersion?:number
  effective_n?:number; without_min?:number; without_max?:number; as_of:string
  firms?:Array<{firm:string;date:string;weight?:number;target:number;age:number;prior:number}>
  monthly?:Array<{as_of:string;mean:number|null;count:number;status:string}>
}

const monthLabel=(day:string)=>new Date(day+'T00:00:00Z').toLocaleDateString('en-US',{month:'short',year:'2-digit',timeZone:'UTC'})
const usd=(n?:number|null)=>typeof n==='number' && Number.isFinite(n)?'$'+n.toFixed(2):'—'
const percent=(n?:number)=>typeof n==='number'?(n*100).toFixed(1)+'%':'—'

export function AnalystPanel({targets:t}:{targets?:Targets}){
 if(!t)return null
 const history=[...(t.monthly??[]),t]
 const top=Math.max(1,...history.map(x=>x.mean??0))
 return <section className="sg-analysts" aria-label="Selected analyst targets">
   <div className="sg-analyst-head">
    <div><span className="wb-index">Selected analyst targets · USD</span>
      <h3>{t.status==='available'?usd(t.mean):'No valuation vote'}</h3>
      <p>{t.status==='available'?percent(t.gap)+' vs completed close '+usd(t.close)+' · '+t.count+' firms':t.reason}</p>
    </div>
    {t.monthly&&<div className="di-analyst-history"><div className="sg-monthly" aria-label="Monthly reconstructed targets">{history.map(x=>
      <div key={x.as_of} title={x.as_of+' · '+x.status+' · '+x.count+' firms'}>
       <b>{usd(x.status==='available'?x.mean:null)}</b>
       <span style={{height:(x.status==='available'&&x.mean?44*x.mean/top:0)+'px'}}/>
       <small>{monthLabel(x.as_of)}</small>
      </div>)}</div><small>Reconstructed from current records</small></div>}
   </div>
   {t.firms?.length?<details><summary>Review firm weights and sensitivity</summary>
     <table><thead><tr><th>Firm</th><th>Updated</th><th>Target</th><th>Weight</th></tr></thead>
      <tbody>{t.firms.map(f=><tr key={f.firm}><td>{f.firm}</td><td>{f.date}</td><td>{usd(f.target)}</td><td>{percent(f.weight)}</td></tr>)}</tbody>
     </table>
     {t.mean!=null&&<p>Omitting one firm at a time gives {usd(t.without_min)} to {usd(t.without_max)}. Weighted dispersion {percent(t.dispersion)}. Effective firm count {t.effective_n?.toFixed(2)}.</p>}
     <p>Each firm contributes its latest target, with a 45% cap. Weight halves every 90 days and expires after six calendar months. Earlier months are reconstructed from today’s feed, not point-in-time archived views. Gaps indicate insufficient evidence. The accounting score is unchanged.</p>
   </details>:null}
   <small>{t.source} · {t.as_of} · Selected opinions, not expected return. Target horizons may vary.</small>
 </section>
}
