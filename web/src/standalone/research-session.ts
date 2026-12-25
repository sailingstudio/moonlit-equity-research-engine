let lastResearchTicker: string | null = null

export function rememberResearchTicker(ticker: string) {
  const normalized = ticker.trim().toUpperCase()
  if (normalized) lastResearchTicker = normalized
}

export function lastResearchPath() {
  return lastResearchTicker ? `/research/${lastResearchTicker}` : '/research'
}
