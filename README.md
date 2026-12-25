<p align="center">
  <img src="docs/media/moonlit-brand.png" width="100%" alt="Moonlit Equity Research Engine — Bring your own thesis. Inspect the evidence. By Sailing Studio." />
</p>

# Moonlit Equity Research Engine

**Bring your own thesis. Inspect the evidence.**  
By Sailing Studio.

A stock can be far below its recent high and still be expensive. It can outperform the market while continuing to fall.

Moonlit is a local equity research engine for investors, analysts and AI-assisted research. It calculates price position, observed recovery, historical risk, financial health and relative valuation separately. Inspect the dates, sources and gaps in the **Data Spine**, then export an **Evidence Passport** to check an exact recorded measurement.

[Try the Python CLI](#try-it-offline) · [Run the local browser demo](#run-the-browser-workbench) · [Connect an AI agent](docs/AGENT-INTEGRATION.md) · [Read the methodology](docs/METHODOLOGY.md)

> **Release candidate · 5.0.0.** Bundled fictional examples work offline, without an API key or account. Real data access must be independently authorized. Moonlit is not a published package, hosted service, licensed data feed or validated investment predictor. [Release status](docs/RELEASE-READINESS.md).

**Software license: Apache-2.0.** The covered original software may be used, modified, integrated and redistributed, including commercially, under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for project provenance, [license scope](LICENSE-SCOPE.md) for exclusions, and [brand guidance](TRADEMARKS.md) for names and artwork.  

## Try it offline

Open an authorized source checkout in Terminal (macOS/Linux). With Python 3.10+ and no extra dependencies, run:

```sh
python -m moonlit_sdk demo showcase --json /tmp/moonlit-demo.json
python -m moonlit_sdk verify /tmp/moonlit-demo.json
```

Fictional DEMO-E is 22.2% below its highest adjusted close in the last 126 trading sessions (about six months), up 4.2% across 20 closes (19 daily intervals), with 13.6% historical annualized volatility and a separate observed R2 risk band over 20 closes. These facts can coexist. They use generated inputs, not actual market prices.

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

## Explore the workbench

![Actual Moonlit workbench showing fictional DEMO-E: 22.2% below the recent highest adjusted close; a rebound with benchmark outperformance; and 13.6% historical annualized volatility with an observed R2 band.](docs/media/market-evidence.png)

*Actual workbench, fictional data. The example uses generated market, benchmark and financial inputs with the production calculations. No real historical risk cohort is attached.*

| Research question | What Moonlit examines |
| --- | --- |
| **How far has the price fallen?** | Distance below the highest adjusted closing price in the last 126 trading sessions, recent returns and RSI (a momentum measure). |
| **What has changed since the decline?** | Observed recovery, price stages and matched market or industry excess returns. |
| **How volatile has the path been?** | Historical volatility, downside variation, maximum drawdown and benchmark exposure. |
| **What do the company and its valuation look like?** | Eight annual financial health checks where applicable, dated filing evidence and comparable P/E references. |

Entry, Downside and Upside review change the research questions, not the underlying measurements. A Watchlist is your own research shortlist, not an investment ranking. No combined investment score or buy/sell verdict is produced.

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

## From inputs to evidence

**Data Spine** shows which dates, sources and price basis a measurement uses, and where coverage is missing. **Evidence Passport** packages exact measurements, method versions, source manifests and review context into JSON for later inspection. Both a person and an AI can work from the same record; the unsigned digests check consistency, not independent source truth.

![Diagram: data provenance through the Data Spine, deterministic Moonlit calculations, Evidence Passport, and evidence accessible from the browser or configured agent interfaces.](docs/media/evidence-flow.svg)

<details>
<summary><strong>See the Data Spine</strong></summary>
<br/>

![Actual Data Spine expanded to show generated inputs, observation dates, price basis and source coverage. No live market source is connected.](docs/media/data-spine.png)

*Eight generated source inputs with dates and basis. The 252-row history check covers the stated inspection window, not the full 1,250 generated daily price observations.*
</details>

## Run the browser workbench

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

Yahoo Finance via yfinance is the configured default market-data source. The workbench starts offline when provider opt-in is unset; no commercial data adapter is included. Real provider reads require explicit operator opt-in and independently established rights to access, compute on, retain and display that data. Keep the preview on loopback; it is not an authenticated public multi-user service. See the [quickstart](docs/COMMUNITY-QUICKSTART.md) for setup details and the [data controls](docs/DATA-RIGHTS.md) before considering real data.

## Use with an AI or notebook

An AI can form a thesis; Moonlit gives it the same dated measurements a human sees in the workbench. The dependency-free Python SDK and CLI ship demo records and verify or audit existing evidence. The isolated local HTTP/OpenAPI service exposes discovery and reads; optional MCP stdio exposes the SDK tools to configured hosts. HTTP-only clients can retrieve a full receipt and verify it locally; claim auditing is available via the SDK, CLI and MCP tools.

```sh
python -m moonlit_sdk tools
printf '%s\n' '{"case":"showcase"}' | python -m moonlit_sdk invoke moonlit_demo
```

[Choose an integration route](docs/AGENT-INTEGRATION.md). The operator configures and authorizes access. Hosted AI cannot reach an unconnected local engine. The client can be installed from this source checkout (see the [quickstart](docs/COMMUNITY-QUICKSTART.md)); it is not the calculation server, hosted API or published registry package. General computation from arbitrary caller-supplied raw inputs is not yet a polished public contract. 

## What the research has established

Moonlit originated in investment research at **Sailing Capital**, with quantitative experiments conducted by **Sailing Studio Lab**. Historical risk differences were more evident than return prediction. No tested return strategy met every validation condition, and the retrospective samples have survivor-selection and vendor-vintage limitations. Ordinary code and an independent AI also reproduced the known fictional assertions; unique accuracy, adoption or investment advantages are not established. The [methodology](docs/METHODOLOGY.md) summarizes negative findings; historical market-derived datasets and aggregate reference tables are not bundled.

- [Methodology and historical findings](docs/METHODOLOGY.md)
- [Contributing and offline tests](docs/CONTRIBUTING.md)
- [Terminology and compatibility](docs/TERMINOLOGY.md)
- [Data rights and security](docs/DATA-RIGHTS.md)
- [Release status and remaining gates](docs/RELEASE-READINESS.md)

Developed by **Sailing Studio** through human product direction and AI-assisted engineering. Python / FastAPI · React / TypeScript · SQLite.

Original software: [Apache-2.0](LICENSE) · [Notice and project provenance](NOTICE) · [License scope](LICENSE-SCOPE.md) · [Names and brand artwork](TRADEMARKS.md). No market-data entitlement or permission to redistribute excluded materials is granted by the software license. Moonlit does not place orders, access personal holdings, publish a price feed or assure future investment performance.

<details>
<summary>Version lineage</summary>

Version 5.0.0 marks Moonlit’s fifth development generation and first public source edition.

- **Generation 1 — Personal equity research.** The original stock-analysis workbench.
- **Generation 2 — Quantitative evidence.** Factor research, independent price and risk measurements, and dated data provenance.
- **Generation 3 — Independent research workflow.** Separate market, company and valuation evidence in a decision-support interface, without a combined investment score.
- **Generation 4 — Research infrastructure.** Evidence Passport, deterministic verification, Python SDK and agent interfaces.
- **Generation 5 — Community edition.** Audited source, reproducible examples, offline-first onboarding and explicit data-rights boundaries.

The first four generations were developed privately; the version number records product evolution, not earlier public releases.

</details>
