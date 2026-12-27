import type { ModelValidationResult } from './components/ModelValidation'
import type { StrategyLabResult } from './components/StrategyLab'
import type { HistoricalPatternsResult, StudyFilters } from './components/HistoricalPatterns'
import type { TimingPayload } from './components/TimingCheck'
import type { ResearchPayload, ValuationPayload } from '../lib/api'

export type PreviewConfig = {tracking_native?:boolean;provider_reads_enabled:boolean;mode:string;research_history_enabled:boolean;provider_authorization_source:'none'|'environment'|'workbench';provider_authorization_token:string|null}

export type WatchlistRefreshStatus = {persistent_history:boolean;queued_count:number;pending:string[];jobs:Array<{ticker:string;status:'queued'|'running'|'complete'|'failed';requested_at?:string;finished_at?:string;stage?:string;market_as_of?:string;market_status?:string;result?:string;retrieved_at?:string}>}
export type WatchlistPayload = {
  items: Array<{ ticker: string; name: string }>
  evidence: Record<string, unknown>[]
  research_history_enabled: boolean
}

export type SecuritySearchResult = {
  symbol: string
  name: string
  exchange: string
  quote_type: string
}

export type IntradayPayload = {
  ticker: string
  interval: string
  source?:string
  retrieved_at?:string|null
  as_of: string | null
  price: number | null
  change: number | null
  points: Array<{ time: string; price: number }>
}

async function request<T>(path: string, init?: RequestInit, timeoutMs?: number): Promise<T> {
  const controller = timeoutMs ? new AbortController() : undefined
  const timeout = controller ? window.setTimeout(() => controller.abort(), timeoutMs) : undefined
  try {
    const response = await fetch(path, { ...init, signal: controller?.signal ?? init?.signal, headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) } })
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      throw new Error(body.detail ?? `Request failed (${response.status})`)
    }
    return response.json() as Promise<T>
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw new Error('The provider request took too long. Try again.')
    throw error
  } finally {
    if (timeout != null) window.clearTimeout(timeout)
  }
}

export const moonlitApi = {
  historicalPatterns: (ticker:string,asOf:string,filters:StudyFilters,fictional:boolean) => {
    const query=new URLSearchParams({ticker,as_of:asOf,fictional:String(fictional),...Object.fromEntries(Object.entries(filters).map(([k,v])=>[k,String(v)]))});return request<HistoricalPatternsResult>(`/api/historical-patterns?${query}`,undefined,30000)
  },
  strategyLab: (ticker:string,asOf:string,filters:StudyFilters,costBps:number,fictional:boolean) => {
    const query=new URLSearchParams({ticker,as_of:asOf,cost_bps:String(costBps),fictional:String(fictional),...Object.fromEntries(Object.entries(filters).map(([k,v])=>[k,String(v)]))});return request<StrategyLabResult>(`/api/strategy-lab?${query}`,undefined,60000)
  },
  modelValidation: (digest:string,trainingEnd:string,asOf:string)=>request<ModelValidationResult>(`/api/model-validation?${new URLSearchParams({model_sha256:digest,training_end:trainingEnd,as_of:asOf})}`,undefined,10000),
  previewConfig: () => request<PreviewConfig>('/api/preview/config'),
  authorizeProvider: (token:string) => request<PreviewConfig>('/api/preview/provider-authorization',{method:'POST',body:JSON.stringify({acknowledge_provider_rights:true,csrf_token:token})}),
  demo: (name:string) => request<TimingPayload>(`/api/demo/${encodeURIComponent(name)}`),
  demoWorkbench: () => request<{research:ResearchPayload;valuation:ValuationPayload;bundle:TimingPayload}>('/api/demo-workbench/showcase'),
  search: (query: string) => request<{ query: string; results: SecuritySearchResult[] }>(`/api/moonlit/search?q=${encodeURIComponent(query)}`, undefined, 9_000),
  research: (ticker: string,force=false) => request<ResearchPayload>(`/api/research/${encodeURIComponent(ticker)}${force?'?refresh=true':''}`),
  timing: (ticker:string,generation:string,detail:"core"|"full"="core") => request<TimingPayload>(`/api/research/${encodeURIComponent(ticker)}/timing?generation=${encodeURIComponent(generation)}&detail=${detail}`,undefined,180000),
  researchProgress: (ticker:string)=>request<{stage:string;changed_at:string|null}>(`/api/research/${encodeURIComponent(ticker)}/progress`,undefined,5000),
  intraday: (ticker: string) => request<IntradayPayload>(`/api/research/${encodeURIComponent(ticker)}/intraday`, undefined, 13_000),
  valuation: (ticker: string) => request<ValuationPayload>(`/api/research/${encodeURIComponent(ticker)}/valuation`, undefined, 150000),
  watchlist: () => request<WatchlistPayload>('/api/watchlist'),
  refreshWatchlist: () => request<{ queued: string[]; status: WatchlistRefreshStatus }>('/api/moonlit/watchlist/refresh', { method: 'POST' }),
  refreshStatus: () => request<WatchlistRefreshStatus>('/api/moonlit/watchlist/refresh'),
  addWatchlist: (ticker: string) => request<Pick<WatchlistPayload, 'items'>>('/api/watchlist', { method: 'POST', body: JSON.stringify({ ticker }) }),
  removeWatchlist: (ticker: string) => request<Pick<WatchlistPayload, 'items'>>(`/api/watchlist/${encodeURIComponent(ticker)}`, { method: 'DELETE' }),
}
