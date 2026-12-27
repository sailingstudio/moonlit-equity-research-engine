import { version } from '../../package.json'
import { ChartCandlestick, Star, Waypoints } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { moonlitApi } from './moonlit-api'
import { lastResearchPath, rememberResearchTicker, researchWasRequested } from './research-session'
const navItems = [
  { to: '/research', label: 'Research', icon: ChartCandlestick },
  { to: '/watchlist', label: 'Watchlist', icon: Star },
  { to: '/method', label: 'Method', icon: Waypoints },
]
export function Wordmark({caption=false}:{caption?:boolean}) {
 return <span className="moonlit-type-mark"><span>Moonlit<span className="moonlit-mark-dot">.</span></span>{caption&&<small>Equity Research Engine</small>}</span>
}
export function MoonlitShell() {
 const location=useLocation()
 const config=useQuery({queryKey:['moonlit-preview-config'],queryFn:moonlitApi.previewConfig,retry:false,staleTime:60_000})
 const live=config.isSuccess&&config.data?.provider_reads_enabled===true
 const [researchDestination,setResearchDestination]=useState(lastResearchPath())
 useEffect(()=>{window.scrollTo({top:0})},[location.pathname])
 useEffect(()=>{const match=location.pathname.match(/^\/research\/([^/]+)$/);if(match&&live&&researchWasRequested(match[1])){rememberResearchTicker(match[1]);setResearchDestination(lastResearchPath())}},[location.pathname,live])
 return <div className="moonlit-shell moonlit-editorial moonlit-chromatic moonlit-instruments">
  <aside className="moonlit-sidebar" aria-label="Moonlit navigation">
   <NavLink to="/research" className="moonlit-wordmark" aria-label="Moonlit Equity Research Engine home"><Wordmark caption/></NavLink>
   <nav className="moonlit-nav">{navItems.map(({to,label,icon:Icon})=><NavLink key={to} to={to==='/research'?(live?researchDestination:'/research'):to} className={({isActive})=>'moonlit-nav-item'+(isActive||(to==='/research'&&(location.pathname.startsWith('/research')||location.pathname.startsWith('/demo')))?' active':'')}><Icon size={20} strokeWidth={1.65} aria-hidden="true"/><span>{label}</span></NavLink>)}</nav>
   <div id="moonlit-research-nav-slot" className="di-nav-slot"/>
   <div className="moonlit-local-status"><i/><span><strong>Sailing Studio</strong><small>Local research · {version}</small></span></div>
  </aside>
  <header className="moonlit-mobile-header"><NavLink to="/research" aria-label="Moonlit home" className="moonlit-mobile-mark"><Wordmark/></NavLink><span className="moonlit-mobile-caption">Equity Research Engine<small>Sailing Studio</small></span></header>
  <main className="moonlit-main"><Outlet/><footer className="di-legal-footer" aria-label="Research use and notices"><span>Moonlit {version} · Sailing Studio</span><span>Research use only. Not investment advice.</span><Link to="/method?section=research-rights">Method &amp; data rights</Link><a href="/third-party-notices.txt" target="_blank" rel="noreferrer">Third-party notices</a></footer></main>
 </div>
}
