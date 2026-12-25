import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { LoadingState } from '../components/States'
import { MoonlitShell } from './MoonlitShell'

const ResearchPage = lazy(() => import('./pages/ResearchPage').then(module => ({ default: module.ResearchPage })))
const DemoResearchPage = lazy(() => import('./pages/DemoResearchPage').then(module => ({ default: module.DemoResearchPage })))
const WatchlistPage = lazy(() => import('./pages/WatchlistPage').then(module => ({ default: module.WatchlistPage })))
const MethodPage = lazy(() => import('./pages/MethodPage').then(module => ({ default: module.MethodPage })))
const pending = <LoadingState label="Opening Moonlit" />

export function MoonlitApp() {
  return <Routes><Route element={<MoonlitShell />}>
    <Route index element={<Navigate to="/research" replace />} />
    <Route path="research" element={<Suspense fallback={pending}><ResearchPage /></Suspense>} />
    <Route path="research/:ticker" element={<Suspense fallback={pending}><ResearchPage /></Suspense>} />
    <Route path="demo/showcase" element={<Suspense fallback={pending}><DemoResearchPage /></Suspense>} />
    <Route path="watchlist" element={<Suspense fallback={pending}><WatchlistPage /></Suspense>} />
    <Route path="method" element={<Suspense fallback={pending}><MethodPage /></Suspense>} />
    <Route path="*" element={<Navigate to="/research" replace />} />
  </Route></Routes>
}
