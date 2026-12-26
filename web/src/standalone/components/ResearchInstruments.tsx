import { useId } from 'react'

export const instrumentColors={blue:'#278fea',sky:'#78c3fa',teal:'#24b99c',amber:'#ef9238',coral:'#e6685f',violet:'#8372e7',track:'#e9edf1',reference:'#647789'}
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v)
const valid=(v:unknown,min:number,max:number):v is number=>finite(v)&&v>=min&&v<=max
const percent=(v:number)=>`${(v*100).toFixed(1)}%`
const START=135,END=405
const point=(r:number,a:number)=>[110+r*Math.cos(a*Math.PI/180),103+r*Math.sin(a*Math.PI/180)]
function arc(r:number,a:number,b:number){const p=point(r,a),q=point(r,b);return `M ${p.join(' ')} A ${r} ${r} 0 ${b-a>180?1:0} 1 ${q.join(' ')}`}
function Arc({start=START,end=END,color,width=16,radius=77}:{start?:number;end?:number;color:string;width?:number;radius?:number}){
 return end>start?<path d={arc(radius,start,end)} fill="none" stroke={color} strokeWidth={width} strokeLinecap="round"/>:null
}
function Marker({angle,color,r=9}:{angle:number;color:string;r?:number}){const [cx,cy]=point(77,angle);return <circle cx={cx} cy={cy} r={r} fill={color} stroke="#fff" strokeWidth="4"/>}
function Ticks({count=11}:{count?:number}){return <>{Array.from({length:count},(_,i)=>{const a=START+(END-START)*i/(count-1),[x1,y1]=point(64,a),[x2,y2]=point(i%5===0?55:59,a);return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#dce4ea" strokeWidth="1.6" strokeLinecap="round"/>})}</>}
function Gauge({label,children,value,unit,min,max}:{label:string;children?:React.ReactNode;value:string;unit:string;min?:string;max?:string}){
 const id=useId()
 return <svg className="di-gauge" viewBox="0 0 220 205" role="img" aria-labelledby={id}><title id={id}>{label}</title>{children}<text x="110" y="106" textAnchor="middle" className={value.length>6?'di-measure di-measure-small':'di-measure'}>{value}</text><text x="110" y="127" textAnchor="middle" className="di-unit">{unit}</text>{min&&<text x="49" y="176" textAnchor="middle" className="di-tick-label">{min}</text>}{max&&<text x="171" y="176" textAnchor="middle" className="di-tick-label">{max}</text>}</svg>
}
export function DepthDial({value,label='126-close rolling high',drawdown=false}:{value?:number|null;label?:string;drawdown?:boolean}){
 const id=useId(),v=valid(value,0,1)?value:undefined,a=v===undefined?START:START+(END-START)*v
 return <Gauge label={v===undefined?label+': not available':drawdown?`${label}: ${percent(v)} peak-to-trough loss; zero to 100 percent decline.`:`${percent(v)} below ${label}; zero to 100 percent decline.`} value={v===undefined?'—':(v>0?'−':'')+(v*100).toFixed(1)} unit={v===undefined?'Unavailable':drawdown?'% peak-to-trough':'% below high'} min="0%" max="−100%">
 <defs><linearGradient id={id} x1="0" x2="1" y1="0" y2="1"><stop stopColor={instrumentColors.sky}/><stop offset="1" stopColor={instrumentColors.blue}/></linearGradient></defs><Arc color={instrumentColors.track} width={18}/><Ticks/>{v!==undefined&&<><Arc end={a} color={drawdown?instrumentColors.amber:`url(#${id})`} width={18}/><Marker angle={a} color={drawdown?instrumentColors.amber:instrumentColors.blue}/></>}</Gauge>
}
export function RiskBandDial({grade}:{grade?:string|null}){
 const bands=['R1','R2','R3','R4'],i=bands.indexOf(grade??'')
 return <Gauge label={i<0?'Observed historical price risk not assessed':`Observed historical price risk ${bands[i]}, category ${i+1} of four. Not a loss probability.`} value={i<0?'—':bands[i]} unit={i<0?'Not assessed':i===3?'Highest band':i===0?'Lowest band':'Observed band'}>
 {bands.map((b,k)=>{const a=START+k*(END-START)/4+6,z=START+(k+1)*(END-START)/4-6,[x,y]=point(55,(a+z)/2);return <g key={b}><Arc start={a} end={z} color={k===i?k===3?instrumentColors.coral:k===2?instrumentColors.amber:instrumentColors.blue:instrumentColors.track} width={15}/><text x={x} y={y+3} textAnchor="middle" className="di-tick-label">{b}</text></g>})}
 <text x="110" y="176" textAnchor="middle" className="di-tick-label">Observed price risk</text></Gauge>
}
export function VolatilityDial({value,estimate,reference,lower,upper,downside=false}:{value?:number|null;estimate:boolean;reference?:number|null;lower?:number|null;upper?:number|null;downside?:boolean}){
 const v=finite(value)&&value>=0?value:undefined,ref=estimate&&finite(reference)&&reference>=0?reference:undefined
 const range=estimate&&finite(lower)&&finite(upper)&&lower>=0&&upper>=lower?{lower,upper}:undefined
 const max=Math.max(1,Math.ceil(Math.max(v??0,ref??0,range?.upper??0)*5)/5)
 const angle=(n:number)=>START+(END-START)*n/max
 const col=estimate?instrumentColors.violet:downside?instrumentColors.amber:instrumentColors.blue
 const display=v===undefined?'—':(v*100).toFixed(1)
 return <Gauge label={v===undefined?'Volatility unavailable':`${estimate?'Experimental estimated':'Historical observed'} ${downside?'annualized downside RMS':'annualized volatility'} ${percent(v)}. Display scale 0 to ${percent(max)}, not maximum possible.${ref!==undefined?' Trailing reference '+percent(ref)+'.':''}${range?' Historical error range '+percent(range.lower)+' to '+percent(range.upper)+'. Not a prediction interval.':''}`} value={display} unit={v===undefined?'Unavailable':'% annualized'} min="0%" max={`${Math.round(max*100)}%`}>
 <Arc color={instrumentColors.track} width={11}/><Ticks count={25}/>{v!==undefined&&<>{range?<Arc start={angle(range.lower)} end={angle(range.upper)} color="#d9d3ff" width={11}/>:<Arc end={angle(v)} color={col} width={11}/>}<Marker angle={angle(v)} color={col}/>{ref!==undefined&&<Marker angle={angle(ref)} color={instrumentColors.reference} r={6}/>}</>}
 </Gauge>
}
export function HealthDial({score,lower,upper}:{score?:number|null;lower?:number|null;upper?:number|null}){
 const v=valid(score,0,100)?score:undefined,range=v===undefined&&valid(lower,0,100)&&valid(upper,lower,100)?{lower,upper}:undefined
 const angle=(n:number)=>START+(END-START)*n/100
 return <Gauge label={v!==undefined?`Annual financial health score ${v} out of 100.`:range?`Incomplete annual health evidence: possible score range ${range.lower} to ${range.upper} out of 100.`:'Annual financial health score unavailable.'} value={v!==undefined?v.toFixed(0):range?`${Math.floor(range.lower)}–${Math.ceil(range.upper)}`:'—'} unit={v!==undefined?'out of 100':range?'possible /100':'Not complete'} min="0" max="100">
 <Arc color={instrumentColors.track} width={18}/>{v!==undefined?<><Arc end={angle(v)} color={instrumentColors.teal} width={18}/><Marker angle={angle(v)} color={instrumentColors.teal}/></>:range?<Arc start={angle(range.lower)} end={angle(range.upper)} color="#b4e5dc" width={18}/>:null}</Gauge>
}
export function ValuationRuler({value,reference,basis='Forward P/E'}:{value?:number|null;reference?:number|null;basis?:string}){
 const v=finite(value)&&value>0?value:undefined,r=finite(reference)&&reference>0?reference:undefined
 const max=Math.max(1,Math.ceil(Math.max(v??0,r??0)*1.25)),pos=(x:number)=>24+x/max*272
 const n=(x:number|undefined)=>x===undefined?'—':x.toFixed(1)+'×'
 return <svg className="di-mini-svg" viewBox="0 0 320 147" role="img" aria-label={`${basis}: ${n(v)}; matched reference median ${n(r)}. Relative multiple, not fair value.`}><text x="12" y="37" className="di-mini-number">{n(v)}</text><text x="12" y="55" className="di-mini-label">{basis}</text><text x="308" y="37" textAnchor="end" className="di-mini-number di-reference-number">{n(r)}</text><text x="308" y="55" textAnchor="end" className="di-mini-label">Reference median</text><line x1="24" y1="95" x2="296" y2="95" stroke={instrumentColors.track} strokeWidth="12" strokeLinecap="round"/>{v!==undefined&&r!==undefined&&<line x1={pos(Math.min(v,r))} x2={pos(Math.max(v,r))} y1="95" y2="95" stroke="#abdafa" strokeWidth="12" strokeLinecap="round"/>}{v!==undefined&&<circle cx={pos(v)} cy="95" r="9" stroke="#fff" strokeWidth="3" fill={instrumentColors.blue}/>}{r!==undefined&&<circle cx={pos(r)} cy="95" r="6" stroke="#fff" strokeWidth="2" fill={instrumentColors.reference}/>}<text x="24" y="120" className="di-mini-label">0×</text><text x="296" y="120" textAnchor="end" className="di-mini-label">{max}×</text></svg>
}
export function RecoveryMini({absolute,excess,quadrant,benchmark}:{absolute?:number|null;excess?:number|null;quadrant?:string|null;benchmark:string}){
 const match=finite(absolute)&&finite(excess)&&['A','B','C','D'].includes(quadrant??'')
 const lim=match?Math.max(.05,Math.abs(absolute!),Math.abs(excess!))*1.12:1,x=160+(absolute??0)/lim*77,y=72-(excess??0)/lim*57
 return <svg className="di-mini-svg" viewBox="0 0 320 146" role="img" aria-label={match?`Quadrant ${quadrant}; absolute return ${percent(absolute!)}, ${benchmark} excess ${(excess!*100).toFixed(1)} percentage points.`:'Recovery quadrant unavailable.'}><rect x="83" y="12" width="154" height="120" rx="8" fill="#f3f6f8"/>{match&&<rect x={quadrant==='A'||quadrant==='B'?160:83} y={quadrant==='A'||quadrant==='C'?12:72} width="77" height="60" rx="6" fill={quadrant==='D'?'#fff0df':'#e3f2fd'}/>}<path d="M160 12V132M83 72H237" stroke="#b8c5ce" strokeDasharray="3 4"/><text x="226" y="26" textAnchor="end" className="di-mini-label">A</text><text x="93" y="26" className="di-mini-label">C</text><text x="226" y="123" textAnchor="end" className="di-mini-label">B</text><text x="94" y="123" className="di-mini-label">D</text>{match&&<><circle cx={x} cy={y} r="12" opacity=".18" fill={quadrant==='D'?instrumentColors.amber:instrumentColors.blue}/><circle cx={x} cy={y} r="6" fill={quadrant==='D'?instrumentColors.amber:instrumentColors.blue} stroke="white" strokeWidth="2"/></>}<text x="247" y="76" className="di-mini-label">Return</text><text x="160" y="9" textAnchor="middle" className="di-mini-label">{benchmark} excess</text><text x="16" y="42" className="di-mini-number">{match?quadrant:'—'}</text><text x="16" y="58" className="di-mini-label">{match?'Category':'No match'}</text></svg>
}
export function EventDots({n,frequency,label,stress=false}:{n:number;frequency:number;label:string;stress?:boolean}){
 if(!Number.isInteger(n)||n<=0||!valid(frequency,0,1))return null
 const exactCount=Math.round(n*frequency)
 // At large N, show an explicitly proportional 100-dot grid; never imply
 // an individual event per dot. For small N, integer-consistent counts only.
 const exact=n<=120&&Math.abs(exactCount/n-frequency)<1e-8
 const count=exact?n:100,filled=exact?exactCount:Math.round(frequency*100),cols=Math.min(15,Math.max(5,Math.ceil(Math.sqrt(count)*2))),rows=Math.ceil(count/cols)
 return <figure className="di-dot-figure"><svg className="di-dot-grid" viewBox={`0 0 320 ${Math.max(40,rows*17+10)}`} role="img" aria-label={`${label}: ${percent(frequency)} of ${n} events. ${exact?exactCount+' of '+n+' dots, one per event.':'100 dots approximate the percentage.'}`}>{Array.from({length:count},(_,i)=><circle key={i} cx={14+(i%cols)*19} cy={10+Math.floor(i/cols)*17} r="6" fill={i<filled?stress?instrumentColors.amber:instrumentColors.blue:'#dfe5eb'}/>)}</svg><figcaption>{exact?'One dot per event':'100 dots approximate frequency'}</figcaption></figure>
}
