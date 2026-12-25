import { useEffect } from "react"
import { Link, useSearchParams } from "react-router-dom"
const riskBands = [
  ['R1', 'Below 5%', 'Below 15%'],
  ['R2', '5% to <10%', '15% to <30%'],
  ['R3', '10% to <20%', '30% to <50%'],
  ['R4', '20% or more', '50% or more'],
]

export function MethodPage() {
  const [params]=useSearchParams()
  useEffect(()=>{if(params.get("section")==="quickstart"){const timer=window.setTimeout(()=>document.getElementById("quickstart")?.scrollIntoView({block:"start"}),100);return()=>window.clearTimeout(timer)}},[params])
  return <div className="page wb-method">
    <header className="wb-header">
      <div><span className="wb-index">Moonlit Equity Research Engine</span><h2>Method</h2><p>A research tool by Sailing Studio for investors, analysts and AI-assisted research.</p></div>
      <span className="wb-pill">Research preview</span>
    </header>

    <section className="wb-panel" id="quickstart">
      <span className="wb-index">START HERE / LOCAL PREVIEW</span>
      <h3>Try the fictional examples first.</h3>
      <p>You are using the local browser workbench. No API key, account or real market data is needed to explore the generated examples. <Link className="wb-action" to="/demo/showcase">Open the complete fictional workbench →</Link></p>
      <p>To open the workbench on another computer, use an authorized source checkout and follow <code>docs/COMMUNITY-QUICKSTART.md</code> (Python and local browser setup). Moonlit is not a hosted service. Real securities require applicable data-source rights and explicit authorization; they are disabled by default.</p>
      <p><b>Configured default market-data source:</b> Yahoo Finance via yfinance, only when real reads are explicitly enabled and independently authorized. Search a company or ticker from Research. On first use, acknowledge applicable rights and authorize that research request via Yahoo Finance. Source access lasts until the local server restarts; subsequent searches require no extra setup. Environment configuration remains available for SDK/CLI and separately authorized use. SEC filing access is separate. Professional licensed adapters are not yet production-supported.</p>
      <p>The Starter Watchlist for new users includes six editable securities as examples, not investment recommendations. Opening the list does not request market data. Watchlist symbols are saved locally, while research history is disabled by default; current results are temporary in the running server. Export the Evidence Passport explicitly if you need a record for later review.</p>
      <p>To inspect an exact number, download the Evidence Passport, then run <code>python -m moonlit_sdk verify FILE.json</code> from your authorized checkout. This checks record consistency, not source authenticity or independent replay. Details below.</p>
    </section>
    <section className="wb-panel">
      <span className="wb-index">01 / Purpose</span>
      <h3>Separate the evidence. Keep the judgment yours.</h3>
      <p>Moonlit measures the price path, recovery, risk, valuation and company information separately. A large decline is not proof of undervaluation, a rebound is not a forecast, and strong business results cannot cancel observed market risk.</p>
      <div className="community-method-grid">
        <div><span>01</span><h4>Read</h4><p>In the offline preview, choose a fictional example. For a real security, an authorized local operator must enable eligible data sources. Review Market evidence and the completed evidence date, then inspect Price &amp; volume and Company &amp; valuation.</p></div>
        <div><span>02</span><h4>Interpret</h4><p>Entry review, Downside review and Upside review reorder the same facts and questions. The underlying measurements and record identity stay the same. Your watchlist is only a shortlist.</p></div>
        <div><span>03</span><h4>Cross-check</h4><p>Load available industry, valuation and filing references separately. Compare the readings with your own investment thesis.</p></div>
        <div><span>04</span><h4>Verify</h4><p>Open the evidence drawer for definitions, sources and coverage. Copy the research summary or export the exact Evidence Passport for verification.</p></div>
      </div>
      <p className="wb-note">No account holdings, cost basis, order decisions, combined ranking or recommendation enter this research engine.</p>
    </section>

    <section aria-label="Current market evidence">
      <div className="wb-section-head"><div><span className="wb-index">02 / Core market evidence</span><h3>Three separate market measurements</h3></div></div>
      <div className="wb-flow">
        <article className="wb-panel"><span className="wb-index">Price position</span><h3>How far has price fallen?</h3><p>Distance below the highest adjusted close in the last 126 completed sessions: 1 − current close / peak close. A price 20% below its peak requires a 25% rise to revisit that peak; neither is a fair-value estimate.</p></article>
        <article className="wb-panel"><span className="wb-index">Price recovery</span><h3>Has the price begun to recover?</h3><p>Return over five daily intervals, absolute return over 20 closes (19 intervals) and excess return versus SPY on the same dates. A–D are non-ranked categories showing the signs of those two returns, not a probability that the rebound will continue.</p></article>
        <article className="wb-panel"><span className="wb-index">Historical price risk</span><h3>How volatile has the price been?</h3><p>The main number is annualized historical volatility over 63 daily return intervals. The separate R1–R4 band reflects recent peak-to-trough loss and downside variability. Neither bounds a future loss.</p></article>
      </div>
      <details className="wb-details"><summary>Recovery stages and return categories</summary>
        <div className="wb-method-quads">
          <div><b>A</b><span>Positive and outperforming</span><small>Absolute &gt; 0 · excess &gt; 0</small></div>
          <div><b>B</b><span>Positive, not outperforming</span><small>Absolute &gt; 0 · excess ≤ 0</small></div>
          <div><b>C</b><span>Nonpositive, outperforming</span><small>Absolute ≤ 0 · excess &gt; 0</small></div>
          <div><b>D</b><span>Nonpositive, not outperforming</span><small>Absolute ≤ 0 · excess ≤ 0</small></div>
        </div>
        <p>Recovery stage is a separate, chronological classification using only data available at the time of each observation. A 10% decline from the recent 126-close high starts an eligible episode with a starting peak and lowest price recorded so far. Early or mixed decline, active decline, stabilization, early rebound, rebound with SPY outperformance, and extended or continuing rebound may reverse, recur or be skipped. Renewed weakness after a rebound is another observed decline, not a guaranteed progression. The pullback ends on a data gap, a close within 5% of its fixed peak or after 252 sessions; another pullback can begin once the 10% decline condition is met again. Eligibility requires 253 consecutive valid trading sessions, at least US$1m median traded dollars in the prior 20 native sessions, and matching SPY price dates.</p>
        <p className="wb-note">A 20-close return spans 19 daily intervals. Relative return is subtraction, expressed in percentage points: +8% less +3% is +5 pp. The SPY comparison is arithmetic, not a ranking. Recovery stages use only completed data available at each session; no future low is used.</p>
      </details>
      <details className="wb-details"><summary>Risk band definitions and thresholds</summary>
        <div className="wb-metric-grid" style={{marginTop:10}}>{riskBands.map(([grade, drawdown, downside])=><div className="wb-metric" key={grade}><strong>{grade}</strong><span>Drawdown: {drawdown}</span><small>Downside variability (RMS): {downside}</small></div>)}</div>
        <p>The higher of the two bands determines the observed risk band. Drawdown measures the largest chronological peak-to-later-trough decline across the last 20 adjusted closes; it is a positive loss magnitude, not loss from the first close. Downside variability is calculated as the root mean square of the negative part of the 19 daily simple returns (positive returns count as zero), annualized by √252.</p>
        <p>Volatility over 20, 63 and 126 return intervals is the sample standard deviation of daily simple returns × √252, displayed as a percentage. Beta over 126 matched returns is covariance with SPY divided by SPY variance, a unitless sensitivity. The observed risk band uses inclusive thresholds with a 10⁻¹² numerical tolerance. Historical study results are shown only when the observed band matches the original study classification.</p>
        <p className="wb-note">R1 is the lowest band in this classification, not a safety guarantee. R4 is the highest band, not a predicted loss. No weighting, continuous confidence gauge or future loss estimate is implied.</p>
      </details>
    </section>

    <section className="wb-panel">
      <span className="wb-index">03 / Additional company and market context</span><h3>How do the other measurements compare?</h3>
      <div className="community-method-grid">
        <div><span>Market &amp; industry</span><h4>How did the stock perform relative to its benchmarks?</h4><p>Same-date SPY and explicitly mapped industry-proxy excess returns. Industry comparison uses 20 exact completed adjusted closes, the same dates for both securities, and no broad-proxy substitution to fill a gap. It measures relative performance, not causal attribution or risk-adjusted alpha.</p></div>
        <div><span>Relative valuation</span><h4>How do the multiples compare?</h4><p>Trailing P/E uses reported provider earnings; forward P/E uses provider-estimated future earnings. Compare named peer medians and available historical references separately. Different EPS horizons remain separate; ±20% relative P/E multiple bands do not measure intrinsic value.</p></div>
        <div><span>Financial health</span><h4>What do annual statements show?</h4><p>The financial health assessment uses annual statements from operating companies: earning power, cash generation, financial capacity and business direction (two checks each). All eight matching checks are required for its separate 0–100 score; missing checks produce a possible score range, not invented points.</p></div>
        <div><span>Dated business evidence</span><h4>What has actually been disclosed?</h4><p>Optional exact SEC filing facts and applicable issuer-specific metrics identify fiscal periods and dated sources. Earnings releases furnished to the SEC, formal filings and approximate EPS calculations remain distinct. Missing or ambiguous filed facts are withheld.</p></div>
      </div>
      <details className="wb-details"><summary>Coverage and reference rules</summary>
        <p>Provider P/E requires positive EPS reconciled with the same completed USD listing quote within 2%; ADR accounting and the provider's EPS horizon are not independently certified. Peer medians require at least three eligible peers and 75% of the declared group, excluding the target. Named references are not point-in-time index constituents. Differences in business models, growth or risks may explain the relative gaps.</p>
        <p>The financial health assessment assigns points for each of eight checks using stated reference values, 12.5 points per check. The annual period is not a verified filing date; the assessment is not used for companies outside its applicable industries. Warnings may change the descriptive label but never change the points. Exact filing metrics require matching issuer, periods, units and eligible filings dated before the completed session; ambiguous or same-day facts are withheld. An approximate EPS calculation is not exact trailing twelve-month EPS or a fair value estimate.</p>
      </details>
    </section>

    <section className="wb-panel">
      <span className="wb-index">04 / Data Spine</span><h3>Missing information stays missing.</h3>
      <p>The Data Spine documents instrument identity, observation dates, sources, price basis and gaps. Current market evidence is limited to eligible USD-listed ordinary equities with verified completed exchange sessions and provider-adjusted closes. The main market measurements require at least 200 contiguous valid sessions. Missing bars and invalid prices are not filled. Partial intraday quotes are not completed observations. Optional detail must reconcile to the same security, completed date and retrieval version.</p>
      <p>Not loaded, unavailable, stale and not applicable are different states. A missing SPY series may withhold beta or recovery classification without erasing valid absolute facts; missing valuation does not invalidate price or risk. Earlier-session comparisons are recomputed from the same retrieved history, not separate historical snapshots from the provider.</p>
    </section>

    <section className="wb-panel">
      <span className="wb-index">05 / Evidence Passport</span><h3>Challenge one exact claim.</h3>
      <p>The compact research summary is for discussion. The complete Evidence Passport (JSON) preserves exact recorded measurements, method versions, sources, retrieval time, coverage, all three review summaries and an unsigned checksum. Export is explicit; nothing is automatically shared. An unsigned checksum checks consistency with the recorded digest; it cannot establish authenticity, a tamper-proof origin or independent verification.</p>
      <details className="wb-details" open><summary>Verify and test an exact numerical claim locally</summary>
        <p>From the source checkout, discover available metrics and their units, then verify the exported Evidence Passport:</p>
        <p><code>python -m moonlit_sdk claim-specs</code><br/><code>python -m moonlit_sdk verify FILE.json</code></p>
        <p>Try this fictional teaching example offline (DEMO-A is not a real security):</p>
        <p><code>python -m moonlit_sdk demo entry --json demo-evidence.json</code></p>
        <p><code>python -m moonlit_sdk audit-claim demo-evidence.json --ticker DEMO-A --as-of 2026-12-24 --metric depth126 --op ge --threshold 0.20 --unit fraction --basis adj_close_peak126 --json demo-claim.json</code></p>
        <p><code>python -m moonlit_sdk verify-claim demo-evidence.json demo-claim.json</code></p>
        <p>A typed threshold on a verified record returns supported, refuted or unknown; an unknown observation is not refutation. Specify the exact completed date, basis, metric and benchmark where required. Use 0.20 fraction for 20%, 0.05 fraction_difference for five percentage points, and 0.25 annualized_fraction for 25% annualized volatility. The exact stored number, not rounded screen text, is compared. It cannot adjudicate a subjective claim, a trade or a categorical grade, or fetch historical data for a requested date.</p>
      </details>
      <details className="wb-details"><summary>Use Moonlit with an AI or notebook</summary><p>The same calculation engine is reachable through the local SDK/CLI, isolated HTTP API or optional local MCP adapter. Use <code>python -m moonlit_sdk tools</code> and <code>python -m moonlit_sdk invoke</code> for structured tool discovery and invocation. Local provider reads require operator authorization and explicit host opt-in; additional detail has a separate opt-in. The offline demo needs no provider or AI key. Hosted remote access is not available in this preview.</p><p className="wb-note">Keep full records privately when re-verification is needed. A matching unsigned checksum checks consistency with its recorded digest; it does not prove authenticity or independent source truth. No provider data may be redistributed without appropriate rights. See the source documentation: <code>docs/AGENT-INTEGRATION.md</code>, <code>docs/NUMERIC-CLAIMS.md</code>, <code>docs/DATA-RIGHTS.md</code>.</p></details>
    </section>

    <section className="wb-panel">
      <div className="wb-section-head"><div><span className="wb-index">06 / Sailing Studio Lab research</span><h3>What testing has established</h3></div><span className="wb-risk-pill caution">Predictive value not established</span></div>
      <div className="community-method-grid">
        <div><span>Historical risk study</span><h4>Observed differences between historical groups</h4><p>Historical group comparisons are not individual probabilities. More complex risk factors have no established advantage over simple baselines. This public source version omits historical cohort data and their computed results; the workbench reports those statistics as unavailable.</p></div>
        <div><span>Retired recovery experiment</span><h4>No forecasting improvement</h4><p>The earlier recovery experiment did not establish forecasting improvement over broader matched references. It is not part of this engine; historical experiment records are not included here.</p></div>
        <div><span>Measurement accuracy</span><h4>Correctness, not superiority</h4><p>Fictional fixtures and engineering checks exercise the reproducibility and accuracy of exact numerical claims. Software tests are not evidence of an investment advantage.</p></div>
        <div><span>Prospective research</span><h4>Separate frozen collection</h4><p>Prospective research requires a pre-defined collection of dated observations and missingness before outcomes occur, without retrospectively filling gaps or changing the rules. Such independent data collections and outcomes are not bundled in this source version; the engine places no orders.</p></div>
      </div>
      <p>Changing stock names does not create an independent time holdout for periods already examined. Survivor selection, incomplete delisting coverage and reconstructed vendor histories limit the evidence. Moonlit does not make return predictions, claim a trading edge or estimate individual loss probabilities. Software checks and numerical replay test correctness, not investment value.</p>
      <p className="wb-note">Public method and research notes: <code>docs/METHODOLOGY.md</code>. Historical datasets and derived cohort results are excluded.</p>
      <p><a href="/third-party-notices.txt" target="_blank" rel="noreferrer">Third-party software and font notices</a></p>
    </section>
  </div>
}
