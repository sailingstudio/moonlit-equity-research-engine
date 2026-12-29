import { useState } from 'react'
import './model-validation.css'

type Method = 'vol63' | 'reference' | 'calibrated' | 'har' | 'market' | 'range' | 'complete'
type Score = { method: Method; rmse: number; mae: number; gain?: number; interval_63?: [number, number]; interval_126?: [number, number]; band_dates?: number; coverage?: number; mean_width?: number }
type Cohort = { sample: 'train' | 'check'; rows: number; dates: number; stocks: number; first_signal: string; last_signal: string; last_outcome: string; scores: Score[] }
import { PairedValidation, type PairedReport } from './PairedValidation'
export type ModelValidationResult = PairedReport | { status: 'unavailable'; reason?: string } | { status: 'available'; version: 'range-risk-validation-v1'; model_version: string; model_sha256: string; dataset_sha256: string; dataset_digest_kind: 'csv_file' | 'source_manifest'; report_sha256: string; horizon: number; model_training_end: string; model_observations: number; data_start: string; data_end: string; first_test_year: number; training_signal_start: string | null; cohorts: Cohort[] }

const methods: Method[] = ['vol63','reference','calibrated','har','market','range','complete']
const names: Record<Method,string> = {vol63:'63-return historical volatility',reference:'20/63/126 historical mean',calibrated:'Calibrated simple reference',har:'Three-window ridge',market:'Ridge + market exposures',range:'Ridge + ranges and gaps',complete:'Complete 24-input model'}
const finite = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n)
const points = (v: unknown) => finite(v) ? `${(v * 100).toFixed(2)} pp` : 'Not available'
const percentage = (v: unknown, signed = false) => finite(v) ? `${signed && v > 0 ? '+' : ''}${(100 * v).toFixed(1)}%` : 'Not available'
const count = (v: number) => v.toLocaleString('en-US')
const interval = (v?: [number,number]) => v && v.length===2 && v.every(finite) ? `${percentage(v[0],true)} to ${percentage(v[1],true)}` : 'Not estimated'

export function ModelValidation({ result }: { result?: ModelValidationResult | null }) {
 const [selected, setSelected] = useState<'check'|'train'>('check')
 const available = result?.status === 'available' && result.version === 'range-risk-validation-v1' && Array.isArray(result.cohorts)
 const cohort = available ? result.cohorts.find(x=>x.sample===selected) : undefined
 const byMethod = new Map(cohort?.scores.map(s=>[s.method,s]) ?? [])
 const full = byMethod.get('complete')
 const validScores = methods.every(k=>{const s=byMethod.get(k);return !!s && finite(s.rmse) && s.rmse>=0 && finite(s.mae) && s.mae>=0})
 const max = validScores ? Math.max(...methods.map(k=>byMethod.get(k)!.rmse), .00001) : 1
 if (result?.status==='available' && result.version==='range-risk-validation-v2') return <PairedValidation report={result}/>
 const bestReference=validScores?methods.filter(k=>k!=='complete').sort((a,b)=>byMethod.get(a)!.rmse-byMethod.get(b)!.rmse)[0]:undefined
 return <section className="mv-section" aria-labelledby="model-validation-heading">
  <div className="mv-kicker">Model validation · Volatility, not returns</div>
  <h3 id="model-validation-heading">What has the risk model demonstrated?</h3>
  {!available ? <div className="mv-empty" role="status"><h4>Historical model validation not available</h4><p>{result?.status==='unavailable'?result.reason??'No matching local validation report.':'No matching local validation report.'}</p><p>Train on authorized data and save the aggregate validation sidecar with <code>--validation-report</code>. Configure <code>MOONLIT_RISK_VALIDATION</code> to use it locally. No historical performance is inferred from a live estimate alone.</p></div> : <>
   <div className="mv-cohort-controls" role="group" aria-label="Evaluation cohort">
    <button type="button" aria-pressed={selected==='check'} onClick={()=>setSelected('check')}>Separate stocks</button>
    <button type="button" aria-pressed={selected==='train'} onClick={()=>setSelected('train')}>Training universe</button>
   </div>
   <p className="mv-note">{selected==='check'?'Held-out stocks never used in model fitting or error-range calibration; dates are evaluated by annual walk-forward fits.':'Stocks used for model development, evaluated on later dates with annual walk-forward fits; not an independent universe.'}</p>
   {!cohort || !validScores ? <div className="mv-empty" role="status"><h4>{selected==='check'?'No separate-stock evaluation supplied':'No training-universe evaluation supplied'}</h4><p>No accuracy claim can be made from an absent or incomplete comparison.</p></div> : <>
    <div className="mv-facts ch-validation-facts"><div><span>Evaluated observations</span><strong>{count(cohort.rows)}</strong><small>{count(cohort.stocks)} {cohort.stocks===1?'stock':'stocks'}</small></div><div><span>Distinct signal dates</span><strong>{count(cohort.dates)}</strong><small>{cohort.first_signal} to {cohort.last_signal}</small></div><div><span>Complete model RMSE</span><strong>{points(full?.rmse)}</strong><small>Lower is better · annualized volatility</small>{bestReference&&<span className="ch-model-gain">Best comparator: {points(byMethod.get(bestReference)?.rmse)} · {names[bestReference]}</span>}</div><div><span>Empirical interval coverage</span><strong>{percentage(full?.coverage)}</strong><small>{finite(full?.band_dates) ? `${count(full.band_dates)} dates · mean width ${points(full.mean_width)}` : 'No interval evaluation available'}</small></div></div>
    <div className="mv-chart" aria-label="Date-weighted annualized volatility root mean squared error comparison"><h4>Does the complex model improve on simpler references?</h4><p className="mv-note">RMSE in annualized volatility percentage points · lower is better. Every method sees the same observations and each signal date has equal weight.</p>{methods.map(key=>{const x=byMethod.get(key)!;return <div key={key} className={'mv-bar-row'+(key==='complete'?' mv-complete':'')}><span>{names[key]}</span><div className="mv-track" aria-hidden="true"><i style={{width:`${100*x.rmse/max}%`}}/></div><b>{points(x.rmse)}</b></div>})}</div>
    <details className="mv-detail" open><summary>Paired benchmark comparisons and absolute error</summary><p className="mv-note">Relative improvement = 1 − complete-model RMSE / reference RMSE. Positive favors the complete model. Intervals are retrospective paired 95% block-bootstrap estimates, not predictive ranges.</p><p className="mv-scroll-hint">Scroll horizontally to compare the improvement intervals.</p><div className="mv-table-scroll" tabIndex={0} role="region" aria-label="Scrollable benchmark comparison table"><table><caption className="mv-sr">Volatility model benchmark comparisons</caption><thead><tr><th scope="col">Method</th><th scope="col">MAE</th><th scope="col">Relative improvement</th><th scope="col">63-date blocks</th><th scope="col">126-date blocks</th></tr></thead><tbody>{methods.map(key=>{const x=byMethod.get(key)!;return <tr key={key}><th scope="row">{names[key]}</th><td>{points(x.mae)}</td><td>{key==='complete'?'Reference':percentage(x.gain,true)}</td><td>{key==='complete'?'—':interval(x.interval_63)}</td><td>{key==='complete'?'—':interval(x.interval_126)}</td></tr>})}</tbody></table></div></details>
    <p className="mv-note">Last matured outcome: {cohort.last_outcome}. Interval coverage describes observed historical inclusion, not an investor's probability of a loss or a guaranteed future coverage rate. Overlapping 21-session outcomes and regime changes matter.</p>
   </>}
   <details className="mv-detail"><summary>Model and input provenance</summary><p>This is a local, retrospective method evaluation. The model digest binds the report to the configured final fit, but the tested predictions come from earlier annual fits, not the final weights. The input digest records provenance; it does not authenticate data quality, guarantee point-in-time coverage, or independently verify reported results. Selection and survivorship bias may remain. No prospective performance or return-prediction claim is made.</p><dl className="mv-provenance"><dt>Method version</dt><dd>{result.model_version}</dd><dt>Final fit through</dt><dd>{result.model_training_end} · {count(result.model_observations)} observations</dd><dt>Evaluation method</dt><dd>Yearly frozen walk-forward fits · {result.horizon} trading-session realized volatility · first test year {result.first_test_year}</dd><dt>Input span</dt><dd>{result.data_start} – {result.data_end}{result.training_signal_start?` · eligible signals from ${result.training_signal_start}`:''}</dd><dt>Model SHA-256</dt><dd><code>{result.model_sha256}</code></dd><dt>{result.dataset_digest_kind==='source_manifest'?'Ordered source manifest':'Input CSV'} SHA-256</dt><dd><code>{result.dataset_sha256}</code></dd><dt>Validation report SHA-256</dt><dd><code>{result.report_sha256}</code></dd></dl></details>
   <p className="di-evidence-note">Retrospective volatility evaluation; no prospective or return-prediction claim. Selection and survivorship bias may remain.</p>
  </>}
 </section>
}
export default ModelValidation
