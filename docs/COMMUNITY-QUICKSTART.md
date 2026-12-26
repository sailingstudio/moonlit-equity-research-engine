# Moonlit quickstart

**Moonlit Equity Research Engine · a project by Sailing Studio.** This source edition runs locally. Start with generated examples; no provider credentials or real data are required for testing. A local checkout does not grant data-source or redistribution rights.

From the repository page, use GitHub’s **Code → Download ZIP** and extract it, or clone it with Git. Open a terminal in the folder containing `README.md`. These recipes are written for macOS/Linux; availability on Windows and other platforms is not certified. If your system uses `python3` rather than `python`, substitute `python3` before activating the virtual environment.

Choose one route:

- **Just see the evidence:** [offline CLI](#1-offline-cli-no-installation).
- **Explore the interface:** [browser workbench](#2-browser-workbench).
- **Build an integration:** [SDK, HTTP or MCP](#3-sdk-and-agent-integration).

## 1. Offline CLI (no installation)

From the authorized source checkout, use Python 3.10+ (the following examples use a macOS/Linux shell):

```sh
python --version
python -m moonlit_sdk --version
python -m moonlit_sdk demo showcase --json /tmp/moonlit-demo.json
python -m moonlit_sdk verify /tmp/moonlit-demo.json
```

Expected: fictional `DEMO-E`; 22.2% below its trailing 126-close high, 13.6% annualized historical volatility, R2 observed risk band, eight annual financial checks; `integrity_verified` for the exported record. The example uses generated data and actual calculations, not an observed market or validated forecast.

Check whether the exact recorded decline is at least 20%:

```sh
python -m moonlit_sdk audit-claim /tmp/moonlit-demo.json \
  --ticker DEMO-E --as-of 2026-12-24 --metric depth126 \
  --op ge --threshold 0.20 --unit fraction --basis adj_close_peak126 \
  --json /tmp/moonlit-claim.json
python -m moonlit_sdk verify-claim /tmp/moonlit-demo.json /tmp/moonlit-claim.json
```

Expected: `supported` for the numeric comparison. The stored depth is approximately 22.16%. Valid comparisons can also return `refuted` or `unknown`. Treat `unknown` as missing or incompatible evidence, never as zero or a negative conclusion. The ordinary exit code can be 0 in all three cases, so check the returned status.

```sh
python -m moonlit_sdk demo missing
python -m moonlit_sdk verify /tmp/moonlit-demo.json --source-root .
```

The first command demonstrates unavailable observations. The second matches the recorded manifest against selected source file bytes in this checkout; its result is not formula replay, dependency verification, source authenticity or predictive validation. See [Evidence Passports and numeric claims](NUMERIC-CLAIMS.md) for exact units, dates and comparison behavior.

## 2. Browser workbench

For the full local interface, use Python 3.12+, Node 22.13+ (compatible LTS recommended), and pnpm 11.7.0 as pinned in `web/package.json`. This recipe targets macOS/Linux shells. Obtain Python and Node from their official sources. Install pnpm 11.7.0 using your normal package manager (for example, npm in a user-writable installation: `npm install --global pnpm@11.7.0`), then check its version. Alternatively, use `npx --yes pnpm@11.7.0` instead of `pnpm` below. Do not silently substitute an untested toolchain. A new dependency installation requires access to the relevant package registries; the fictional application data and calculations themselves do not.

From the repository root:

```sh
python --version
node --version
pnpm --version
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-deploy.txt
cd web
pnpm install --frozen-lockfile
pnpm build:moonlit
cd ..
```

Start the local Workbench. Yahoo Finance is selected as the default market-data source; no market requests occur until you explicitly enable access and request research:

```sh
unset MOONLIT_ENABLE_PROVIDER_READS MOONLIT_ENABLE_FULL_DETAIL MOONLIT_ENABLE_RESEARCH_HISTORY
python -m uvicorn server.moonlit_main:app --host 127.0.0.1 --port 8765 --no-proxy-headers
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) in a browser on the same machine.

**For real research:** enter a ticker or company and choose **Research**. On the first real request, if you have the applicable rights to use the data for your intended purpose, acknowledge them and choose **Authorize and research**. This submits the requested query and authorizes Yahoo Finance for the running Workbench. Subsequent queries and refreshes are direct user actions. No market data is fetched merely by opening the Workbench, typing a symbol or displaying the confirmation. Restart the local server with the opt-in environment variable unset to end session access. The isolated agent service retains its separate environment/host authorization.

**To explore the fictional method without market data:**

1. Choose **Open full fictional workbench**. The initial fictional case has example values in the market, company and valuation sections.
2. Compare Entry, Downside and Upside review. The evidence identity and measurements stay the same; only research framing changes.
3. Open **Market & risk** and move the lifecycle date slider, compare the two drawdown definitions and inspect the recovery matrix. The optional volatility estimate appears only with a valid local model. Open **Historical patterns** for generated example event distributions and the separate Entry timing lab (real event research requires a [local dataset](HISTORICAL-PATTERNS.md)). Open **Company & valuation** for peer and historical P/E and illustrative valuation scenarios, then **Evidence & validation** for measured facts, Data Spine and optional matching local model validation.
4. Download the Evidence Passport. Use `python -m moonlit_sdk verify FILE.json` with the exported file, then run an exact claim check as above.
5. Return to the examples and choose **Missing evidence**. Moonlit should show unavailable measurements rather than estimate them.
6. Open Watchlist to see six editable example securities (TSM, ASML, AAPL, PFE, BN and CRH). Opening the list is offline; market refresh requires explicit permission and action. Your existing list is never replaced.
7. Stop the local server with `Ctrl+C` when done.

If the browser cannot connect, check that the server terminal has no startup errors and port 8765 is free. If the interface is absent, verify that `pnpm build:moonlit` completed and produced `web/dist-moonlit/index.html`. Do not work around the offline preview by binding to every network interface. See the [release gate](RELEASE-READINESS.md) for the actual tested platforms and remaining installation checks.

## 3. SDK and agent integration

The zero-runtime-dependency client can run from the source checkout or be installed locally in a virtual environment. From the repository root:

```sh
python -m venv /tmp/moonlit-sdk-venv
source /tmp/moonlit-sdk-venv/bin/activate
python -m pip install .
moonlit --version
moonlit tools
printf '%s\n' '{"case":"showcase"}' | moonlit invoke moonlit_demo
```

`moonlit tools` lists the offline capabilities. A default local SDK exposes demo, metric specifications and numeric claim audit. Read-only provider operations require separate server and host permission. Installing the client does **not** install the calculation server, publish a package, or grant access to vendor data.

For integrations that do not use Python, the isolated read-only HTTP service offers OpenAPI, capabilities and receipt reads (not HTTP claim-audit operations). For MCP-compatible local hosts, an optional stdio adapter exposes SDK tools, including typed numeric claim auditing. See [Agent integration](AGENT-INTEGRATION.md) for installation, configuration and exact offline capability checks. A hosted AI cannot connect to localhost without a configured connection, and hosted Moonlit service is not available.

## Reproduce the fictional example

The full showcase is rebuilt by [the showcase builder](../scripts/build_moonlit_showcase.py) using frozen fictional input observations and the production calculation functions. The original mathematical generator remains documented in the builder; the frozen inputs prevent platform-specific last-bit differences in synthetic price generation. With engine dependencies installed, `python -m scripts.build_moonlit_showcase` regenerates the fictional showcase artifacts (write only in a clean development checkout). The bundled workbench snapshot contains generated stock-price bars and displayed research fields, not every raw input or a provider-data archive. For a real-data formula replay, keep separately authorized inputs; a valid Evidence Passport alone is not proof of formula execution.

## Before real data or sharing

The configured default market-price source is Yahoo Finance via yfinance. The local browser Workbench supports first-use session authorization; the isolated agent service and compatible local client retain independent explicit environment/host flags. SEC filing access uses a separate configuration. Installing Moonlit does not grant data rights or trigger market requests. Persistent research history is separately opt-in via `MOONLIT_ENABLE_RESEARCH_HISTORY=1`; leave it unset unless retention is authorized. No commercial market-data adapter is included. Keep these previews local and offline unless the operator establishes rights to access, compute on, retain, display and export the relevant data and explicitly opts in. A package/library license or a completed-session timestamp is not a data entitlement. Keep exported real receipts private; do not share passwords, cookies, personal data or provider keys. Moonlit has no brokerage access or trade execution, and the local service is not authenticated for multiple users. General arbitrary caller-supplied raw-input computation is not yet a polished public contract.

- [Data rights and security](DATA-RIGHTS.md)
- [Methodology and research limitations](METHODOLOGY.md)
- [Contributing and offline tests](CONTRIBUTING.md)
- [Terms and stable machine identifiers](TERMINOLOGY.md)
- [Release status](RELEASE-READINESS.md)
