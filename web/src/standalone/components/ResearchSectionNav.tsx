import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { MoonStar, ChartNoAxesCombined, History, Building2, FileCheck2 } from 'lucide-react'

export const researchTabs=[
 {id:'timing',label:'Overview',icon:MoonStar},
 {id:'signals',label:'Market & risk',icon:ChartNoAxesCombined},
 {id:'patterns',label:'Historical patterns',icon:History},
 {id:'fundamentals',label:'Company & valuation',icon:Building2},
 {id:'evidence',label:'Evidence & validation',icon:FileCheck2},
] as const
const desktop='(min-width: 1180px) and (min-height: 660px)'
export function ResearchSectionNav({active,onSelect}:{active:string;onSelect:(key:typeof researchTabs[number]['id'])=>void}){
 const [wide,setWide]=useState(()=>window.matchMedia(desktop).matches)
 useEffect(()=>{const q=window.matchMedia(desktop),change=()=>setWide(q.matches);q.addEventListener('change',change);return()=>q.removeEventListener('change',change)},[])
 const slot=wide?document.getElementById('moonlit-research-nav-slot'):null
 const nav=<nav className="moonlit-research-tabs" aria-label="Research sections">{researchTabs.map(({id,label,icon:Icon})=><button type="button" key={id} className={active===id?'active':''} aria-current={active===id?'page':undefined} onClick={()=>onSelect(id)}><Icon size={19} strokeWidth={1.7} aria-hidden="true"/><span>{label}</span></button>)}</nav>
 return slot?createPortal(nav,slot):nav
}
