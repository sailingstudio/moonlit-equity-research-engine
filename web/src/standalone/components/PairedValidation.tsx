type Band = {rmse:[number,number]; qlike:[number,number]} | null
type Pair = Record<'63'|'126', Band>
type Method = 'reference'|'level24'|'combined15'|'endpoint24'|'log6'|'blend'
type Metrics = {method:Method; qlike:number; rmse:number; mae:number; bias:number}
type Study = {
  sample:'train'|'check'; scores:Metrics[]; rows:number; stocks:number; dates:number
  first_signal:string; last_signal:string; last_outcome:string
  blend_minus_level:Pair; level_minus_endpoints:Pair; level_minus_small:Pair
}
export type PairedReport = {
  version:'range-risk-validation-v2'; status:'available'; fictional:boolean
  model_sha256:string; level_sha256:string; dataset_sha256:string; report_sha256:string
  coverage:Partial<Record<'train'|'check',{supplied:number;excluded:number}>>
  data_end:string; model_training_end:string; cohorts:Study[]
}
const methods:Record<Method,string> = {
  reference:'Historical mean', endpoint24:'Matched open–close · 24', combined15:'Nested · 15',
  level24:'Level · 24', log6:'Calibrated log · 6', blend:'Equal blend · 24+6'
}
const pp = (v:number)=>(v*100).toFixed(2)
const interval = (b:Band) => b ?
  'RMSE '+b.rmse.map(pp).join(' to ')+' pp · QLIKE '+b.qlike.map(v=>v.toFixed(4)).join(' to ') :
  'Fewer than 378 dates. Interval withheld.'

function Comparison({data}:{data:Study}) {
  const {scores}=data
  const level=scores.find(x=>x.method==='level24')
  const blend=scores.find(x=>x.method==='blend')
  if (!level || !blend || scores.length!==6) return <p>Incomplete comparison.</p>
  const pairs:[string, Pair][] = [
    ['Blend minus level',data.blend_minus_level],
    ['Level minus open–close',data.level_minus_endpoints],
    ['Level minus nested 15',data.level_minus_small]
  ]
  return <>
    <p>{data.rows.toLocaleString('en-US')} paired forecasts · {data.stocks} {data.stocks===1?'stock':'stocks'} · {data.dates} dates</p>
    <p className="mv-note">Forecasts from {data.first_signal} to {data.last_signal}. Outcomes through {data.last_outcome}. Each date carries equal weight.</p>
    <div className="paired-grid" role="region" tabIndex={0} aria-label="Matched methods">
      <table><thead><tr><th>Method</th><th>QLIKE</th><th>RMSE</th><th>MAE</th><th>Bias</th></tr></thead>
        <tbody>{scores.map(s=><tr key={s.method} className={s.method==='blend'?'paired-current':''}>
          <th scope="row">{methods[s.method]}</th><td>{s.qlike.toFixed(4)}</td>
          <td>{pp(s.rmse)}</td><td>{pp(s.mae)}</td><td>{pp(s.bias)}</td>
        </tr>)}</tbody>
      </table>
    </div>
    <p className="mv-note">Lower QLIKE means lower variance loss. RMSE weighs large misses more heavily. MAE is the average absolute miss. Bias is forecast minus realized volatility. The last three columns are annualized volatility points.</p>
    <p>Compared with the level estimate, the blend changed RMSE by {pp(blend.rmse-level.rmse)} points and MAE by {pp(blend.mae-level.mae)} points.</p>
    <details className="mv-detail"><summary>How stable were the differences?</summary>
      <p>Paired 95% intervals use 5,000 draws of complete dates in circular blocks. Negative differences favor the first method. These retrospective comparisons overlap.</p>
      {pairs.map(([name,pair])=><div key={name}><h4>{name}</h4>
        <p>63 dates · {interval(pair['63'])}</p><p>126 dates · {interval(pair['126'])}</p>
      </div>)}
    </details>
  </>
}

export function PairedValidation({report}:{report:PairedReport}) {
  const check = report.cohorts.find(x=>x.sample==='check')
  const train = report.cohorts.find(x=>x.sample==='train')
  return <section className="mv-section" aria-label="Paired validation">
    <div className="mv-kicker">21 sessions · matched historical forecasts</div>
    <h3>How did the blend compare?</h3>
    {report.fictional && <p className="sg-warning">Fictional demonstration only. These numbers test the software.</p>}
    <p>Each year uses outcomes completed before January. The displayed model files identify the method. Earlier annual fits produced these results.</p>
    <details className="mv-detail"><summary>Coverage and exclusions</summary>
      {Object.entries(report.coverage).map(([key,c])=><p key={key}>
        {key==='check'?'Held-out stocks':'Training universe'} · {c.excluded.toLocaleString('en-US')} of {c.supplied.toLocaleString('en-US')} supplied stock-dates excluded.
      </p>)}
      <p>Counts begin in the first test year. Forecasts need eligible history, complete inputs and 21 later sessions. Dates absent from the input file are outside these totals.</p>
    </details>
    <h4>Held-out stocks</h4>
    {check?<Comparison data={check}/>:<p>{report.coverage.check?'No held-out observations qualified.':'No separate-stock test supplied.'}</p>}
    {train&&<details className="mv-detail"><summary>Training universe on later dates</summary><Comparison data={train}/></details>}
    <details className="mv-detail"><summary>Model and input identity</summary>
      <p>Training through {report.model_training_end}</p>
      <p style={{overflowWrap:'anywhere'}}>Blend {report.model_sha256}<br/>Level {report.level_sha256}<br/>Data {report.dataset_sha256}<br/>Report {report.report_sha256}</p>
    </details>
  </section>
}
