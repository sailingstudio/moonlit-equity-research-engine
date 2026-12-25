export function finite(v:unknown):number|null { return typeof v==='number'&&Number.isFinite(v)?v:null }
export function signed(v:unknown,unit='%',digits=1):string {
  const n=finite(v)
  return n==null?'—':(n>0?'+':'')+(n*100).toFixed(digits)+unit
}
export function percentValue(v:unknown,digits=1):string { const n=finite(v);return n==null?'—':(n*100).toFixed(digits)+'%' }
export function point(v:unknown,digits=0):string {const n=finite(v);return n==null?'—':n.toFixed(digits)}
export function quotePrice(v:unknown,currency:unknown):string {const n=finite(v);if(n==null)return '—';return (typeof currency==='string'&&/^[A-Z]{3}$/.test(currency)?currency+' ':'')+n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})}
export function moneyAmount(v:unknown,currency:unknown):string {
  const n=finite(v);if(n==null)return '—'
  const prefix=typeof currency==='string'&&/^[A-Z]{3}$/.test(currency)?currency+' ':'Currency unverified · '
  const a=Math.abs(n),unit=a>=1e12?'T':a>=1e9?'B':a>=1e6?'M':''
  const div=unit==='T'?1e12:unit==='B'?1e9:unit==='M'?1e6:1
  return prefix+(n<0?'−':'')+(a/div).toFixed(unit?1:0)+unit
}
export const marketStateLabels:Record<string,string>={outside_pullback:'Outside active pullback',initial_or_mixed:'Initial / mixed',active_pressure:'Active decline',stabilizing:'Stabilizing',early_repair:'Early rebound',confirmed_observation:'Rebound with SPY outperformance',extended_or_continuing:'Extended or continuing rebound',unknown:'Not assessed'}
export const marketStateLabel=(state?:string|null)=>state?marketStateLabels[state]??'Not assessed':'Not assessed'
export type SavedMarketObservation={date:string;state:string|null;grade:string|null;depth:number|null;absolute:number|null;excess:number|null}
export function savedMarketObservation(row:Record<string,unknown>|undefined):SavedMarketObservation|null {
 if(!row||row.market_data_status!=='current'||typeof row.completed_market_date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(row.completed_market_date))return null
 const state=typeof row.timing_state==='string'&&row.timing_state in marketStateLabels?row.timing_state:null
 const grade=typeof row.risk_grade==='string'&&/^R[1-4]$/.test(row.risk_grade)?row.risk_grade:null
 if(!state&&!grade&&finite(row.depth126)==null)return null
 return {date:row.completed_market_date,state,grade,depth:finite(row.depth126),absolute:finite(row.return20),excess:finite(row.spy_excess20)}
}

const recoveryStageLabels:Record<string,string>={outside_pullback:'Outside active pullback',initial_or_mixed:'Initial or mixed',accelerating:'Accelerating decline',panic:'Deep, rapid decline',decay:'Decline easing',stable:'Stabilizing',early_repair:'Early rebound',confirmed_observation:'Rebound with SPY outperformance',extended:'Extended rebound',retest:'Renewed decline',continuing:'Continuing rebound'}
export function displayRecoveryStage(state?:string|null){return state?recoveryStageLabels[state]??'Not assessed':'Unavailable'}

// Display-only qualification: the fixture's benchmark plays the market-reference
// role of SPY but contains no observations from SPY or any real market.
export const benchmarkName=(fictional=false)=>fictional?'fictional market reference':'SPY'
export function fictionalDisplay(value:string|undefined|null,fictional=false){
 if(!value||!fictional)return value
 return value.replace(/Rebound with SPY outperformance/g,'Rebound outperformed fictional benchmark').replace(/\bSPY\b/g,'fictional market reference')
}
export function riskWithholdingMessage(r?:{grade?:string|null;grade_reconciliation?:string|null;drawdown20?:number|null;downside20?:number|null}|null){
 if(!r||r.grade||!r.grade_reconciliation)return null
 return 'Risk band not reported: the independent checks disagree. The measured drawdown and downside variability remain available; do not infer a band.'
}
