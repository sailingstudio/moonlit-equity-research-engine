import { useState } from 'react'
import type { ResearchPayload } from '../../lib/api'
import { quotePrice } from '../workbench-evidence'
import './valuation-sensitivity.css'

/** A display-only calculator, not a valuation model. No scenario assumption is
 * written to the research payload, Evidence Passport or analyst targets. */
const positive=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v)&&v>0
const sensible=(v:number)=>Number(v.toPrecision(10))
const numberText=(v:number)=>v.toLocaleString('en-US',{maximumSignificantDigits:10,useGrouping:false})
const roundAxis=(v:number,digits:number)=>{const scale=10**Math.min(10,Math.max(0,digits));return sensible(Math.round((v+Number.EPSILON*Math.abs(v))*scale)/scale)}
const displayDigits=(s:string,step:number,min:number)=>Math.min(10,Math.max(min,(s.split('.')[1]??'').length,Math.ceil(-Math.log10(step))+1))
const defaultDigits=(v:number,min:number)=>Math.max(min,Math.ceil(-Math.log10(v))+2)
const signed=(v:number)=>{const absolute=Math.abs(v*100);const display=absolute.toFixed(absolute<.1?2:1);return (Number(display)===0?'':v>0?'+':'−')+display+'%'}
const positions=[-2,-1,0,1,2]
type Reference={ticker:string;session:string;currency:'USD';price:number;eps:number;multiple:number}

/** Only consume the validated core valuation snapshot. A later optional detail
 * response cannot silently replace it or produce a different starting point. */
export function valuationSensitivityReference(data:ResearchPayload):Reference|null{
 const t=data.valuation_target,s=data.data_spine,day=s?.completed_market_date
 if(data.instrument_scope!=='full_equity'||!t||!day||s?.market_status!=='current'||s.expected_completed_date!==day||t.quote_session!==day||t.ticker!==data.ticker||t.quote_currency!=='USD'||data.quote_currency!==t.quote_currency||!['available','partial'].includes(t.status))return null
 if(!positive(t.price)||!positive(t.forward_eps)||!positive(t.forward))return null
 const closes=data.price_history.filter(r=>r.completed===true&&r.date===day)
 if(closes.length!==1||!positive(closes[0].close)||Math.abs(t.price/closes[0].close-1)>.005||Math.abs(t.price/t.forward_eps/t.forward-1)>.02)return null
 return {ticker:data.ticker,session:day,currency:t.quote_currency,price:t.price,eps:t.forward_eps,multiple:t.forward}
}

type Assumptions={eps:string;multiple:string;epsStep:string;multipleStep:string}
const defaults=(ref:Reference):Assumptions=>({eps:String(roundAxis(ref.eps,defaultDigits(ref.eps,2))),multiple:String(roundAxis(ref.multiple,defaultDigits(ref.multiple,1))),epsStep:'15',multipleStep:String(roundAxis(ref.multiple*.15,defaultDigits(ref.multiple*.15,1)))})
const parse=(s:string)=>s.trim()===''?NaN:Number(s)
function calculate(a:Assumptions){
 const eps=parse(a.eps),multiple=parse(a.multiple),epsStep=parse(a.epsStep),multipleStep=parse(a.multipleStep)
 if(!positive(eps)||!positive(multiple)||!positive(epsStep)||!positive(multipleStep)||epsStep>=50||multiple-2*multipleStep<=0)return null
 const rowDigits=displayDigits(a.eps,eps*epsStep/100,2),columnDigits=Math.max(displayDigits(a.multiple,multipleStep,1),displayDigits(a.multipleStep,multipleStep,1))
 const rows=positions.map(i=>roundAxis(eps*(1+i*epsStep/100),rowDigits))
 const columns=positions.map(i=>roundAxis(multiple+i*multipleStep,columnDigits))
 if(rows.some(x=>!positive(x))||columns.some(x=>!positive(x))||new Set(rows).size!==5||new Set(columns).size!==5)return null
 const values=rows.map(e=>columns.map(pe=>e*pe))
 if(values.some(row=>row.some(v=>!positive(v)||v>1e12)))return null
 return {rows,columns,values}
}

function ScenarioMatrix({reference:r,fictional}:{reference:Reference;fictional:boolean}){
 const [assumptions,setAssumptions]=useState<Assumptions>(()=>defaults(r))
 const [selected,setSelected]=useState<[number,number]>([2,2])
 const result=calculate(assumptions)
 const [row,column]=selected,choice=result?.values[row][column]
 const fields:{key:keyof Assumptions;label:string;unit:string;step:string}[]=[
  {key:'eps',label:'Centre EPS',unit:`${r.currency} / share`,step:'any'},
  {key:'epsStep',label:'EPS change per row',unit:'%',step:'any'},
  {key:'multiple',label:'Centre P/E',unit:'×',step:'any'},
  {key:'multipleStep',label:'P/E change per column',unit:'×',step:'any'},
 ]
 return <>
   <div className="vs-reference" aria-label="Reference inputs">
    <div><span>{fictional?'Fictional closing quote':'Completed quote'} · {r.session}</span><strong>{quotePrice(r.price,r.currency)}</strong></div>
    <div><span>{fictional?'Fictional forward EPS estimate':'Provider forward EPS estimate'}</span><strong>{r.currency} {numberText(roundAxis(r.eps,defaultDigits(r.eps,4)))}</strong></div>
    <div><span>Matched forward P/E</span><strong>{numberText(roundAxis(r.multiple,defaultDigits(r.multiple,2)))}×</strong></div>
   </div>
   <div className="vs-assumptions-heading"><div><h4>Set your assumptions</h4><small>Centre values start from the rounded matched estimate and multiple. The matrix multiplies the displayed row and column assumptions. Ranges are editable illustrative choices, not statistically calibrated intervals.</small></div><button type="button" className="wb-action" onClick={()=>{setAssumptions(defaults(r));setSelected([2,2])}}>Reset assumptions</button></div>
   <div className="vs-assumptions" aria-label="Valuation assumptions">{fields.map(({key,label,unit,step})=><label key={key}><span>{label}</span><span className="vs-input-wrap"><input type="number" step={step} min="0" value={assumptions[key]} onChange={ev=>setAssumptions(previous=>({...previous,[key]:ev.target.value}))}/><small>{unit}</small></span></label>)}</div>
   {result&&choice!=null?<>
    <div className="vs-matrix-wrap" tabIndex={0} role="region" aria-label="Scrollable valuation sensitivity matrix">
     <table className="vs-matrix"><caption>Implied price in {r.currency} per share · EPS × P/E</caption><thead><tr><th scope="col">EPS / P/E</th>{result.columns.map((pe,i)=><th key={i} scope="col">{numberText(pe)}×</th>)}</tr></thead><tbody>
      {result.rows.map((eps,i)=><tr key={i}><th scope="row">{numberText(eps)}</th>{result.values[i].map((value,j)=>{
        const comparison=Math.abs(value/r.price-1)<.0005?'near':value>r.price?'above':'below'
        const pressed=row===i&&column===j
        return <td key={j}><button type="button" data-comparison={comparison} aria-pressed={pressed} aria-label={`EPS ${numberText(eps)} times P/E ${numberText(result.columns[j])}: ${quotePrice(value,r.currency)} (${comparison} reference quote)`} onClick={()=>setSelected([i,j])}>{quotePrice(value,'')}</button></td>
      })}</tr>)}
     </tbody></table>
    </div>
    <div className="vs-legend" aria-label="Cell shading legend"><span><i data-comparison="below"/>Below reference</span><span><i data-comparison="near"/>Within 0.05% of reference</span><span><i data-comparison="above"/>Above reference</span></div>
    <div className="vs-selected" aria-live="polite" aria-atomic="true"><div><span>Selected scenario</span><strong>{quotePrice(choice,r.currency)}</strong><small>{numberText(result.rows[row])} EPS × {numberText(result.columns[column])} P/E</small></div><div><span>Difference from reference quote</span><strong>{signed(choice/r.price-1)}</strong><small>{quotePrice(r.price,r.currency)} completed quote · not a forecast</small></div></div>
   </>:<p className="vs-invalid" role="status">Enter positive EPS and P/E, a positive EPS step below 50%, and a P/E step that keeps all five multiples positive. Assumptions must yield five distinct finite values and prices no greater than 1 trillion {r.currency}.</p>}
   <p className="vs-limitation">Illustrative arithmetic only. Not a forecast, price target, intrinsic value or probability; no discounting, earnings revisions, time horizon or risk is modelled. Relative shading indicates numerical distance from the dated quote, not a buy or sell signal. The provider EPS is an estimate on the listing basis; its horizon and per-share units are not independently audited. Inputs remain temporary; the calculated scenarios are not provider observations and are not written to the Evidence Passport.</p>
 </>
}

export function ValuationSensitivity({data,fictional=false}:{data:ResearchPayload;fictional?:boolean}){
 const reference=valuationSensitivityReference(data)
 return <article className="wb-panel valuation-sensitivity" aria-label="Valuation sensitivity matrix">
   <div className="health-panel-title"><div><span className="wb-index">MOONLIT / VALUATION SCENARIOS</span><h3>Earnings × Valuation</h3><p>Explore how alternative earnings and valuation assumptions change an illustrative price.</p></div><span className="wb-pill">{fictional?'Fictional scenario':'Illustrative scenario'}</span></div>
   {reference?<ScenarioMatrix key={`${reference.ticker}:${data.fetched_at}:${reference.session}:${reference.price}:${reference.eps}:${reference.multiple}`} reference={reference} fictional={fictional}/>:<p className="vs-invalid" role="status">Sensitivity is unavailable: a current, matched completed-session USD equity quote and positive, reconciled forward EPS and P/E are required. No substitute estimate is assumed.</p>}
 </article>
}
