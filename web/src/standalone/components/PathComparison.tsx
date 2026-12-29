import './path-comparison.css'

export type PathEvidence = {
  as_of: string
  windows: { sessions: number; high_low: number; open_close: number }[]
  stabilization: {
    active: boolean | null; entry: boolean | null; prior_entries_63: number | null
    run_sessions: number | null; lower_bound: boolean
  }
}

const pct = (x:number) => (100*x).toFixed(1)+'%'

export function PathComparison({path}:{path?: PathEvidence | null}) {
  if (!path?.windows.length) return null
  const maximum = Math.max(0.0001,...path.windows.map(w => w.high_low))
  const s = path.stabilization
  return <section className="rw-section path-compare" aria-label="Matched daily price measures">
    <div className="rw-kicker">Observed price path · {path.as_of}</div>
    <h3>What did the close leave out?</h3>
    <p className="rw-note">Compare daily highs and lows with opens and closes using the same sessions and annualized scale. A wider range tells us how far prices travelled. It cannot establish which extreme came first.</p>
    <div className="pc-grid">
      <b>Sessions</b><b>High to low</b><b>Open to close</b>
      {path.windows.map(w=><div key={w.sessions} className="pc-row">
        <strong>{w.sessions}</strong>
        {[w.high_low,w.open_close].map((value,i)=><div className="pc-value" key={i}>
          <span>{pct(value)}</span>
          <div className="pc-track"><i style={{width:100*value/maximum+'%'}}/></div>
        </div>)}
      </div>)}
    </div>
    <div className="pc-history">
      <div><b>Stabilization today</b>
        <p>{s.active===null?'Unknown':s.active?(s.entry?'New entry':s.entry===false?'Continuing':'Start unknown'):'Outside stabilization'}</p></div>
      <div><b>Consecutive sessions</b><p>{s.run_sessions===null?'Unknown':(s.lower_bound?'At least ':'')+s.run_sessions}</p></div>
      <div><b>Entries in the prior 63 sessions</b><p>{s.prior_entries_63??'Insufficient history'}</p></div>
    </div>
    <p className="rw-note">One spell can include both easing pressure and stable prices. A new entry requires a previous session outside both states. Earlier entries exclude today. Repetition adds no extra weight.</p>
  </section>
}
