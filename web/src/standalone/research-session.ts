let lastResearchTicker: string | null = null

export function rememberResearchTicker(ticker: string) {
  const normalized = ticker.trim().toUpperCase()
  if (normalized) lastResearchTicker = normalized
}

export function lastResearchPath() {
  return lastResearchTicker ? `/research/${lastResearchTicker}` : '/research'
}

// Browser-process memory only. A pasted or reloaded detail URL must not
// silently start a provider request, even with an authorized source.
const requestedTickers = new Set<string>()
export function allowResearchRequest(ticker: string) {
  requestedTickers.add(ticker.trim().toUpperCase())
}
export function researchWasRequested(ticker: string) {
  return requestedTickers.has(ticker.trim().toUpperCase())
}

export function clearResearchRequests() { requestedTickers.clear() }
