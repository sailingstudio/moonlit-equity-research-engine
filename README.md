<p align="center">
  <img src="docs/media/moonlit-brand.png" width="100%" alt="Moonlit Equity Research Engine — Bring your own thesis. Inspect the evidence. By Sailing Studio." />
</p>

# Moonlit Equity Research Engine

**Bring your own thesis. Inspect the evidence.**  
By Sailing Studio.

Moonlit is a quantitative equity research engine for investors and AI agents. It brings market and financial data, established quantitative indicators and methods developed through our own research into a single analytical workflow.

**Research-derived methodology.** Our historical studies of price corrections, recovery trajectories, downside risk and factor relationships informed Moonlit's own price episode classification, observed recovery framework and separate risk assessment. These methods give the engine a coherent analytical perspective, beyond individual indicators.

**Data and quantitative analysis, ready for AI.** From a security research request, Moonlit provides structured, dated measurements including returns, momentum, volatility, drawdown, relative performance, financial health and valuation, where data are available. Investors can explore the results in the Workbench; configured AI agents can retrieve them through the SDK, local API or optional MCP integration, without rebuilding the data and calculation pipeline. The Data Spine and Evidence Passport make the evidence inspectable and portable.

| Research universe | Daily observations | Factor audit |
| :--- | :--- | :--- |
| **175 equities** | **433,648** valid stock-session observations | **88** original factor columns audited |

*Historical research, 2017–2026. Two fixed stock cohorts share the same historical market conditions; the observation count is not a count of independent trials.*

[Explore the workbench](#explore-the-workbench) · [Research behind the engine](#research-led-by-design) · [Run locally](#run-the-browser-workbench) · [Try the CLI](#try-it-offline) · [Connect an AI agent](docs/AGENT-INTEGRATION.md)

**5.0.1 · Observed recovery and risk diagnostics** · [Apache-2.0](LICENSE) · [Release status](docs/RELEASE-READINESS.md)

## Explore the workbench

### One stock, several independent observations

In the fictional example below, DEMO-E is 22.2% below its 126-session adjusted-close high, yet has risen 4.2% across its last 20 closes. Its annualized historical volatility is 13.6%, and its recent observed risk band is R2. A rebound can coexist with a substantial distance from the previous high and a separate historical risk reading. Moonlit keeps all three visible.

![Actual Moonlit workbench showing fictional DEMO-E: 22.2% below the recent highest adjusted close; a rebound with benchmark outperformance; and 13.6% historical annualized volatility with an observed R2 band.](docs/media/market-evidence.png)

*Actual Moonlit workbench, generated example inputs and production calculations. The R band describes observed risk; it is not a forecast or a cohort-based loss probability.*

| Research question | What Moonlit examines |
| --- | --- |
| **How far has the price fallen?** | Distance below the highest adjusted closing price in the last 126 trading sessions, recent returns and RSI (a momentum measure). |
| **What has changed since the decline?** | Observed recovery, price stages and matched market or industry excess returns. |
| **How volatile has the path been?** | Historical volatility, downside variation, maximum drawdown and benchmark exposure. |
| **What do the company and its valuation look like?** | Eight annual financial health checks where applicable, dated filing evidence and comparable P/E references. |

**Entry, Downside and Upside review** adapt the questions to the situation without changing the underlying measurements. Use the Watchlist to research securities you have selected. Moonlit provides evidence for your own investment thesis, not a combined score or buy/sell verdict.

<details>
<summary><strong>See the mobile interface</strong></summary>
<br/>
<p align="center">
  <img src="docs/media/mobile-preview.png" width="350" alt="Moonlit mobile browser interface with its offline fictional example and Evidence Passport download." />
</p>
</details>

<details>
<summary><strong>See the relative valuation view</strong></summary>
<br/>

![Actual relative valuation panel showing fictional peer multiples and reconstructed 36-month valuation history.](docs/media/relative-valuation.png)

*Four fictional peers and 36 fictional historical month-end P/E observations use the production comparison methods. The example also includes all eight financial health checks and six dated filing-format metrics. These are not actual issuer filings.*
</details>

## Research-led by design

Moonlit originated in investment research at **Sailing Capital**, with quantitative experiments conducted by **Sailing Studio Lab**. Phase II studied 115 initial equities and 60 separate-name replication equities. The aim was to understand which measurements offered distinct information about the market, rather than to accumulate indicators.

Five research findings and design decisions shaped the current engine, from observations to implementation:

| Research finding | Implemented method |
| --- | --- |
| **A recovery is a process, not an oscillator threshold.** The lifecycle study examined 3,330 episodes and 20,189 first state visits. | [Chronological price episodes](src/market_evidence.py) preserve a fixed episode peak, update the running low and distinguish observed pressure, stabilization, repair and retests without hindsight. |
| **Historical risk was more distinguishable than future returns.** Complex risk models did not consistently improve forecasts over simpler measures. | [Observed recovery and risk](src/market_evidence.py) retain six risk observations. The R band uses the more severe drawdown or downside-variation band, rather than averaging away risk. |
| **Two signals can carry the same information.** A stock return and its difference from the same SPY return have identical cross-sectional ranks on a common date. | [Evidence roles](src/evidence_registry.py) record that dependency. Observed A–D recovery separates absolute price movement and benchmark outperformance without treating them as two independent votes. |
| **Industry exposure can explain apparent stock-selection performance.** | [Industry-relative evidence](src/relative_evidence.py) uses a named proxy and matched completed sessions; it does not silently substitute a broad-market benchmark when the industry proxy is missing. |
| **Business quality, relative valuation and immediate timing are different research questions.** | [Accounting checks](src/financial_health.py), [dated filing context](src/filed_quarterly.py), [peer valuation](src/valuation_reference.py) and [historical valuation references](src/valuation_history.py) apply separate, inspectable rules instead of collapsing them into an investment score. |

[Dated evidence assembly](server/research_evidence_service.py) combines eligible context without letting a missing optional observation erase available market observations.

The result is a set of independently interpretable observations, not an optimized composite score. The experiments informed the design but did not establish sustained incremental return prediction. Read the [methodology](docs/METHODOLOGY.md) for definitions, evidence strength and open questions. Original historical market datasets and aggregate cohort tables are not bundled.

## From inputs to evidence

**Data Spine** shows the inputs behind an observation: its dates, sources, price basis and gaps in coverage.

**Evidence Passport** packages the exact measurements, method versions, source manifests and review context into a portable JSON record. Inspect the result in the browser, verify it in Python or hand the same record to an AI agent. Unsigned digests check internal consistency, not independent source truth.

![Diagram: data provenance through the Data Spine, deterministic Moonlit calculations, Evidence Passport, and evidence accessible from the browser or configured agent interfaces.](docs/media/evidence-flow.svg)

<details>
<summary><strong>See the Data Spine</strong></summary>
<br/>

![Actual Data Spine expanded to show generated inputs, observation dates, price basis and source coverage. No live market source is connected.](docs/media/data-spine.png)

*Eight generated source inputs with dates and basis. The 252-row history check covers the stated inspection window, not the full 1,250 generated daily price observations.*
</details>

## Try it offline

The fastest way to experience the engine is its bundled fictional example. No data-provider account or credentials are required. Open an authorized source checkout in Terminal (macOS/Linux). With Python 3.10+ and no extra dependencies, run:

```sh
python -m moonlit_sdk demo showcase --json /tmp/moonlit-demo.json
python -m moonlit_sdk verify /tmp/moonlit-demo.json
```

The CLI returns the same DEMO-E observations shown in the workbench and an Evidence Passport you can inspect. The example uses generated inputs, not actual market prices.

`verify` checks the unsigned record's internal consistency. It does not authenticate a source or rerun the model. To see how missing evidence is handled, run `python -m moonlit_sdk demo missing`.

### Check one exact claim

Is fictional DEMO-E at least 20% below its highest adjusted close in the last 126 trading sessions?

```sh
python -m moonlit_sdk audit-claim /tmp/moonlit-demo.json \
  --ticker DEMO-E --as-of 2026-12-24 --metric depth126 \
  --op ge --threshold 0.20 --unit fraction --basis adj_close_peak126
```

Expected: `supported` (the recorded depth is approximately 22.16%). `supported` means an exact stored value satisfies the comparison; `refuted` means it does not; `unknown` means the necessary observation is unavailable or incompatible. This does not predict a return or independently establish source truth.

[More offline commands and expected results](docs/COMMUNITY-QUICKSTART.md) · [Numeric claim contract](docs/NUMERIC-CLAIMS.md)

## Run the browser workbench

**Research a real security:** the Workbench uses Yahoo Finance via yfinance as its default market-data source. Once installed, enter a ticker or company, confirm your applicable data rights on the first request, and the engine runs the research. No separate data-source configuration is needed for this browser workflow.

Requirements: Python 3.12+, Node.js 22.13+ (compatible LTS recommended), and pnpm 11.7.0 (pinned in `web/package.json`). See the [quickstart](docs/COMMUNITY-QUICKSTART.md) for installing and checking prerequisites. From the authorized source checkout on macOS/Linux:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-deploy.txt
cd web
pnpm install --frozen-lockfile
pnpm build:moonlit
cd ..
unset MOONLIT_ENABLE_PROVIDER_READS MOONLIT_ENABLE_FULL_DETAIL MOONLIT_ENABLE_RESEARCH_HISTORY
python -m uvicorn server.moonlit_main:app --host 127.0.0.1 --port 8765 --no-proxy-headers
```

Open [the local workbench](http://127.0.0.1:8765). Choose **Open full fictional workbench**, inspect Market evidence, Price & volume and Company & valuation, then open the Data Spine and download the Evidence Passport. On first launch the editable starter Watchlist contains TSM, ASML, AAPL, PFE, BN and CRH as examples, not recommendations. No market data is fetched automatically. Existing lists, including intentionally empty lists, are preserved. Press `Ctrl+C` in the server terminal when finished.

**First real research request.** Enter a ticker or company and choose **Research**. On the first real query, acknowledge your applicable data rights and choose **Authorize and research** to submit that query and enable Yahoo Finance for the running session. Opening the app, entering a symbol and reading the confirmation do not fetch market data. Subsequent research and refresh remain user-initiated; no periodic provider refresh is enabled. Restarting the local server ends the Workbench authorization. Agent access retains separate host and service configuration; no commercial data adapter is included. See the [quickstart](docs/COMMUNITY-QUICKSTART.md) and [data controls](docs/DATA-RIGHTS.md).

## Use with an AI or notebook

Use Moonlit to ground AI-assisted equity research in the same versioned, dated calculations available to a human in the Workbench. A configured agent can discover tools, retrieve evidence, and check a specific numerical claim rather than rely on an unstructured summary.

| Interface | What you can do |
| --- | --- |
| **Python SDK / CLI** | Inspect bundled examples, verify receipts and audit exact numerical claims. No mandatory runtime dependencies. |
| **MCP stdio** | Expose SDK tools to a configured local AI host; discover tools and audit claims. |
| **Local HTTP / OpenAPI** | Discover capabilities and retrieve research receipts through the separately authorized service. Claim auditing is performed using the SDK, CLI or MCP. |

```sh
python -m moonlit_sdk tools
printf '%s\n' '{"case":"showcase"}' | python -m moonlit_sdk invoke moonlit_demo
```

[Choose an integration route](docs/AGENT-INTEGRATION.md). The operator configures and authorizes access. Hosted AI cannot reach an unconnected local engine. The client can be installed from this source checkout (see the [quickstart](docs/COMMUNITY-QUICKSTART.md)); it is not the calculation server, hosted API or published registry package. A general-purpose external raw-data adapter is not included; see the [acceptance findings](docs/RELEASE-READINESS.md). 

## Project resources

- [Methodology and historical findings](docs/METHODOLOGY.md)
- [Contributing and offline tests](docs/CONTRIBUTING.md)
- [Terminology and compatibility](docs/TERMINOLOGY.md)
- [Data rights and security](docs/DATA-RIGHTS.md)
- [Release status and verification](docs/RELEASE-READINESS.md)

Developed by **Sailing Studio** through human product direction and AI-assisted engineering. Python / FastAPI · React / TypeScript · SQLite.

**Software license:** the covered original software may be used, modified, integrated and redistributed, including commercially, under [Apache-2.0](LICENSE). See [NOTICE](NOTICE) for project provenance, [license scope](LICENSE-SCOPE.md) for exclusions, and [brand guidance](TRADEMARKS.md) for names and artwork. No market-data entitlement or permission to redistribute excluded materials is granted by the software license. Moonlit is a local source-distributed research engine, not a hosted API, licensed data feed or validated investment predictor. It has no brokerage access or trade execution.

<details>
<summary>Version lineage</summary>

Version 5.0.0 marks Moonlit’s fifth development generation and first public source edition.

- **Generation 1 — Personal equity research.** The original stock-analysis workbench.
- **Generation 2 — Quantitative evidence.** Factor research, independent price and risk measurements, and dated data provenance.
- **Generation 3 — Independent research workflow.** Separate market, company and valuation evidence in a decision-support interface, without a combined investment score.
- **Generation 4 — Research infrastructure.** Evidence Passport, deterministic verification, Python SDK and agent interfaces.
- **Generation 5 — Public source edition.** Audited source, reproducible examples, offline-first onboarding and explicit data-rights boundaries.

The first four generations were developed privately; the version number records product evolution, not earlier public releases.

</details>
