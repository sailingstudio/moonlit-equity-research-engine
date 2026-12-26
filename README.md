<p align="center">
  <img src="docs/media/moonlit-brand.png" width="100%" alt="Moonlit Equity Research Engine — Bring your own thesis. Inspect the evidence. By Sailing Studio." />
</p>

# Moonlit Equity Research Engine

Moonlit is a local equity research workbench and Python toolkit. Trace a stock’s decline and recovery, compare it with its industry, and inspect the earnings and assumptions behind its valuation. The browser, Python client and AI tools can all use the same dated record.

[Run the offline example](#try-it-offline) · [Open the workbench](#run-the-browser-workbench) · [Explore the methods](docs/METHODOLOGY.md) · [Use the API](docs/AGENT-INTEGRATION.md)

## New in 5.1.0

**Estimate next-month volatility with your own data.** The [risk model](docs/RANGE-RISK.md) separates market exposure, trading ranges, overnight gaps and the recent price path. Test it against six alternatives on later dates and separate stocks. Inspect how often realized volatility falls inside its historical error range. Run the fictional example with `python -m scripts.demo_range_risk` after installing the workbench dependencies.

**See what moves the valuation.** The [analyst comparison](docs/ANALYST-TARGETS.md) reconstructs monthly targets, caps each firm's influence and reports the assessment with and without analyst input. The example uses fictional firms.

![Company assessment with six monthly targets and a breakdown of the four contributing firms](docs/media/analyst-targets.png)

[Screen factors within industries](docs/METHODOLOGY.md#testing-a-monthly-factor) · [Compare equal starting amounts after costs](docs/RANGE-RISK.md#compare-equal-starting-amounts)

## Reading a rebound

**How much of a recovery is specific to the company?** In the fictional example below, DEMO-E has gained 4.2% over 20 closes. It still trades 22.2% below its 126-session high. You can compare the move with the market and industry over the same dates, inspect recent downside risk, then check whether the valuation tells a similar story.

![Actual Moonlit workbench showing fictional DEMO-E: 22.2% below the recent highest adjusted close; a rebound with benchmark outperformance; and 13.6% historical annualized volatility with an observed R2 band.](docs/media/market-evidence.png)

*Fictional prices and company data, processed by the same calculation code used for a real research request.*

| Question | Where to look |
| --- | --- |
| Did the rebound hold? | **Market evidence** tracks the peak, the lowest close observed so far and any renewed decline. |
| Has risk changed? | **Research conclusion** compares recent weighted variation with 63-session volatility and shows the average loss on the worst 5% of days. |
| What supports the valuation? | **Company & valuation** shows dated financial checks, peer and historical P/E, and eligible firm targets with their weights. |
| Can I check a claim? | **Evidence Passport** records the measurements, dates, source details and calculation versions in JSON. |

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

## What goes into the assessment

Moonlit keeps the original peak fixed while a pullback unfolds. Two shares can finish 19% below their highs on different paths. A move from 100 to 90 to 81 is a continuing decline. A move from 100 to 80 to 90 to 81 includes a failed rebound. The [replay code](src/market_evidence.py) tracks that distinction using only information available at each close.

The [valuation review](docs/ANALYST-TARGETS.md) shows how the conclusion changes with analyst coverage. Inspect who contributed a target, how old it is and how far the average moves when one firm is removed. Corporate financial health comes from reported accounts. An analyst revision can change the valuation assessment while those accounts stay the same.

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

Open [the local workbench](http://127.0.0.1:8765) and choose **Open full fictional workbench**. To research a real company, enter its ticker, choose **Research** and confirm your data rights. The first authorized query enables Yahoo Finance via yfinance for this session. Additional context loads on request. Restarting the server clears authorization. See [data controls](docs/DATA-RIGHTS.md) for provider terms and agent configuration.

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
