export function LoadingState({ label = 'Loading local data' }: { label?: string }) {
  return (
    <div className="state-panel" role="status">
      <span className="loading-line" />
      <strong>{label}</strong>
    </div>
  )
}

export function ErrorState({ error, onRetry, isRetrying = false }: { error: Error; onRetry?: () => void; isRetrying?: boolean }) {
  return (
    <div className="state-panel error" role="alert">
      <strong>Unable to load this view</strong>
      <span>{error.message}</span>
      {onRetry ? <button className="state-retry" type="button" onClick={onRetry} disabled={isRetrying}>{isRetrying ? 'Trying again…' : 'Try again'}</button> : null}
    </div>
  )
}
