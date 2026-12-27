<p align="center">
  <img src="docs/media/moonlit-brand.png" width="100%" alt="Moonlit Equity Research Engine — Bring your own thesis. Inspect the evidence. By Sailing Studio." />
</p>

# Moonlit Equity Research Engine

Moonlit is a local equity research workbench and Python toolkit. Trace a stock’s decline and recovery, compare it with its industry, and inspect the earnings and assumptions behind its valuation. The browser, Python client and AI tools can all use the same dated record.

[Run the offline example](#try-it-offline) · [Open the workbench](#run-the-browser-workbench) · [Explore the methods](docs/METHODOLOGY.md) · [Research workbench](docs/RESEARCH-WORKBENCH.md) · [Use the API](docs/AGENT-INTEGRATION.md)

## New in 5.4.1 · Research verdict

See when forecast risk differs from recent history and when analyst target premiums conflict with earnings revisions. The workbench, SDK and AI tools share one dated interpretation. Optional local models estimate **21-session total volatility** and **63-session industry tracking volatility**. The historical risk grade and valuation weights keep their existing definitions.

[Run both models offline or train your own](docs/RISK-VERDICT.md) · [Read the release notes](docs/RELEASE-READINESS.md)

## Research workbench

**A clearer way to read a stock's evidence.** Four independent instruments put price position, historical risk, volatility and annual company health at a glance. Explore the chronological market structure, conditional historical patterns, company valuation and model validation without combining them into a single recommendation.

![Moonlit 5.2 research overview showing interactive price, risk, volatility and financial health instruments. The example uses generated data.](docs/media/market-evidence.png)

*Actual desktop workbench, fictional DEMO-E data. The same calculation pipeline is available for authorized real-stock research.*

## Explore a real company

Try **Amkor Technology (NASDAQ: AMKR)** as a research case. Open the [local workbench](http://127.0.0.1:8765/#/research/AMKR) after [starting the server](#run-the-browser-workbench), then choose **Research AMKR** and authorize the first request. The engine retrieves available market and company evidence for the latest verified completed session. No market history is bundled; users bring their own data rights.

Start with these questions: how far is the stock from its rolling high? Is its observed episode still declining or beginning to repair? How do historical risk, industry-relative performance and valuation disagree? If you configure a local historical dataset, explore comparable historical episodes and test frozen entry policies on that cohort.

## From observation to research

| Question | Where to look |
| --- | --- |
| Did the rebound hold? | **Market & risk** overlays chronological lifecycle states on the adjusted-price path and separates the fixed episode peak from the rolling 126-close high. |
| Has risk changed? | **Market & risk** separates historical risk bands from the optional, locally trained volatility estimate. Inspect the estimate, empirical error range and additive feature contributions. |
| What followed similar market conditions? | **[Historical patterns](docs/HISTORICAL-PATTERNS.md)** queries a user-authorized local historical dataset for conditional return distributions, downside and individual event paths. The fictional example works offline. The separate [entry timing lab](docs/STRATEGY-LAB.md) compares frozen hypothetical policies using matched execution assumptions and costs. |
| What supports the valuation? | **Company & valuation** shows dated financial checks, peer and historical P/E, and eligible firm targets with their weights, broad analyst consensus and a separate conditional calibration reference, dated earnings expectations, plus editable earnings/multiple scenarios. |
| Can I check a claim? | **Evidence Passport** records the measurements, dates, source details and calculation versions in JSON. |

<details>
<summary><strong>Explore market structure, historical patterns and model reasoning</strong></summary>

![Chronological market structure and recovery matrix; generated example.](docs/media/market-structure.png)

![Conditional event outcomes, distribution and downside; generated example.](docs/media/historical-patterns.png)

![Matched hypothetical entry-policy comparison; generated example.](docs/media/entry-lab.png)

The historical event explorer and entry timing laboratory use a separate user-authorized dataset; the offline case uses generated histories.

![Volatility model estimate, historical error range and additive feature contributions. A separately generated test model is used.](docs/media/risk-intelligence.png)

A trained volatility model and its matching validation report can be configured locally. No trained market model or historical dataset is bundled.

</details>

<details>
<summary><strong>See the mobile interface</strong></summary>
<br/>
<p align="center">
  <img src="docs/media/mobile-preview.png" width="350" alt="Moonlit mobile browser interface with its fictional research instruments." />
</p>
</details>

<details>
<summary><strong>See the relative valuation view</strong></summary>
<br/>

![Annual financial health and eight source checks using generated financial inputs.](docs/media/financial-health.png)

![Actual relative valuation panel showing fictional peer multiples and reconstructed 36-month valuation history.](docs/media/relative-valuation.png)

*Four fictional peers and 36 fictional historical month-end P/E observations use the production comparison methods. The example also includes all eight financial health checks and six dated filing-format metrics. These are not actual issuer filings.*

![Selected analyst targets and firm weights for the generated miniature case.](docs/media/analyst-targets.png)

![Analyst Intelligence: separate calibration reference, target distribution, earnings expectations and revisions using generated fictional inputs.](docs/media/analyst-intelligence.png)
</details>

## Research-derived methods

Moonlit keeps the original peak fixed while a pullback unfolds. Two shares can finish 19% below their highs on different paths. A move from 100 to 90 to 81 is a continuing decline. A move from 100 to 80 to 90 to 81 includes a failed rebound. The [replay code](src/market_evidence.py) tracks that distinction using only information available at each close.

The [local volatility model](docs/RANGE-RISK.md) separates market exposure, trading ranges, overnight gaps and the price path. The original level model supports historical error ranges and additive contributions. The 24+6 blend separates its two estimates and withholds an unvalidated range. The [valuation review](docs/ANALYST-TARGETS.md) shows how the conclusion changes with analyst coverage. Inspect who contributed a target, how old it is and how far the average moves when one firm is removed. Corporate financial health comes from reported accounts. The existing selected-firm valuation assessment remains independent. Analyst Intelligence separately shows the recency-only consensus, half-premium and three-quarter-premium sensitivity, annual EPS estimates, revisions and eligibility reasons; the research verdict interprets these references separately from the valuation balance.

For independent testing, [run the offline study](docs/METHODOLOGY.md#offline-study) on your own daily data. It compares price stages and risk measurements against common baselines on later dates. The project makes no claim of excess returns.

## Trace a result

The **Data Spine** shows when the inputs were observed, their price basis and any gaps in coverage.

**Evidence Passport** packages the exact measurements, method versions, source manifests and review context into a portable JSON record. Inspect the result in the browser, verify it in Python or hand the same record to an AI agent. Unsigned digests check internal consistency, not independent source truth.

![Diagram: data provenance through the Data Spine, deterministic Moonlit calculations, Evidence Passport, and evidence accessible from the browser or configured agent interfaces.](docs/media/evidence-flow.svg)

<details>
<summary><strong>See the Data Spine</strong></summary>
<br/>

![Actual Data Spine expanded to show generated inputs, observation dates, price basis and source coverage. No live market source is connected.](docs/media/data-spine.png)

*Eight generated source inputs with dates and basis. The 252-row history check covers the stated inspection window, not the full 1,250 generated daily price observations.*
</details>

## Try it offline

Run these commands from the repository root with Python 3.10 or later. The fictional example works offline with no extra dependencies or credentials.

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

The result is `supported`. DEMO-E’s recorded decline is about 22.16%. Try changing the threshold to `0.23` to see the same evidence refute the claim. If a required input is missing or incompatible, the result is `unknown`.

[More offline commands and expected results](docs/COMMUNITY-QUICKSTART.md) · [Numeric claim contract](docs/NUMERIC-CLAIMS.md)

## Run the browser workbench

Use Python 3.12+, Node.js 22.13+ and pnpm 11.7.0. See the [quickstart](docs/COMMUNITY-QUICKSTART.md) for prerequisites. On macOS or Linux, run these commands from the repository root.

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

Open [the local workbench](http://127.0.0.1:8765) and choose **Open full fictional workbench**. To research a real company, try [AMKR](http://127.0.0.1:8765/#/research/AMKR), choose **Research AMKR** and confirm your data rights. The first authorized query enables Yahoo Finance via yfinance for this session. Additional context loads on request. Restarting the server clears authorization. See [data controls](docs/DATA-RIGHTS.md) for provider terms and agent configuration.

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

## Why version 5?

Moonlit began as a personal financial analysis tool. Over several rounds of experiments, it grew from a way to review individual holdings into a workbench for comparing companies and testing research ideas. The fifth generation was the first released as open source.

## Project resources

- [Methodology and historical findings](docs/METHODOLOGY.md)
- [Contributing and offline tests](docs/CONTRIBUTING.md)
- [Terminology and compatibility](docs/TERMINOLOGY.md)
- [Data rights and security](docs/DATA-RIGHTS.md)
- [Release status and verification](docs/RELEASE-READINESS.md)

Developed by **Sailing Studio**. Original software is available under [Apache 2.0](LICENSE). See [NOTICE](NOTICE), [license scope](LICENSE-SCOPE.md) and [brand guidance](TRADEMARKS.md) for attribution and exclusions. Market data and private research records are outside the software license.
