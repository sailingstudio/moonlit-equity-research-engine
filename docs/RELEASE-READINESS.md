# Release status

**Moonlit Equity Research Engine · 5.5.0 source edition.**

Moonlit is a reproducible security evidence engine, not a financial-data subscription, personalized investment service, or validated predictor.

## Changes in 5.5.0

- [Shared research verdict and matched forecasts](RESEARCH-55.md) with chronological stabilization counts, duration and comparison of highs and lows with open and close.
- Optional six-method validation using paired dates and a separate forward outcome checker. Existing risk cutoffs, financial-health weights and the equal 24+6 blend stay in place.
- Version 2 verdict and version 4 public source identity. Saved earlier receipts retain their original interpretation. Current demo evidence IDs reflect the additional dated fields.

## Changes in 5.4.2 — Refit consistency

- The optional local refit utility now uses the research-compatible log-ridge specification: unclipped standardized fit, inference-time clipping and RMS ratio calibration on mature training rows.
- Industry tracking fits use month-end origins with 63-session matured spread labels. The 21-session level model continues to use daily origins. Existing fitted artifact inference and score-free boundaries are unchanged.
- Refit artifacts previously generated with the 5.4.1 utility in a new directory; do not overwrite frozen forecasts. The source continues to exclude licensed data and private model parameters.
- Local validation: 462 Python tests passed (one upstream warning), both risk-horizon fictional refits and the verified evidence demo passed, all five existing fictional Evidence Passports matched the selected source, and the locked web production build passed.

## Changes in 5.4.1 — Research verdict

- [Two locally fitted risk models](RISK-VERDICT.md) with separate horizons, reference comparisons, fallback reasons and explicit input checks.
- One interpretation across workbench, copied summaries, HTTP briefs, CLI and agent tools. A changed interpretation fails verification even if a new digest is computed around it.
- Public source identity v3 includes the tracking and interpretation modules. Older public source allowlists remain available. No raw research data, institutional preferences, production model files or private trial records ship with the source.
- Deterministic fictional training and end-to-end example via `python -m scripts.demo_risk_verdict`. No claims of improved investment returns or universal predictive accuracy.
- Release checks covered 459 Python tests, the production web build, browser checks at 1440 and 390 pixels, and offline verification of all five prior 5.3.0 examples. The provider transport check uses simulated inputs.

## Changes in 5.3.0 — Analyst Intelligence

- Independent recency-weighted target price observations, institutional coverage, dispersion and leave-one-out checks. Half-premium and three-quarter-premium sensitivity are conditional research references, not fair value or probabilities.
- Annual current-vintage earnings expectations and provider response lookback revisions, with explicit provenance and withheld estimates for missing verified share-unit comparisons.
- Three visual research instruments in Company & Valuation and the same structured evidence in the optional full-detail HTTP, SDK, CLI and MCP response.
- Public exclusion preferences are empty and off by default. Local opt-in requires an operator-owned private configuration. No private research protocols or raw provider data are included.
- Existing valuation balance, financial health, core evidence semantics and Verdict remain unchanged. P2 scoring work is not included.

### 5.3.0 acceptance

- 435 automated Python tests passed on Linux with one upstream Starlette deprecation warning. The locked frontend installation, TypeScript compilation, production build and 10 Workbench browser scenarios passed.
- An independent release check reproduced 12 browser scenarios across 1440-, 390- and 320-pixel widths with no external requests, page exceptions or document overflow; local HTTP, SDK, CLI and MCP full-detail parity was verified using generated upstream inputs and explicit provider/detail opt-ins.
- Five prior 5.2.0 Evidence Passports remained verifiable; their exact core evidence preimages and existing numerical valuation/financial health observations remained unchanged. Five regenerated fictional receipts match the 5.3.0 selected source bytes.
- The public preference registry is empty; explicit local opt-in accepts only a bounded, versioned private configuration. Invalid config safely withholds the research lane. Private names and protocols were not bundled in source or build artifacts.
- The annual EPS adapter uses the pinned yfinance 1.2.1 private earningsTrend interface with sanitized failure diagnostics. Current-vintage lookbacks are not historical forecast snapshots; missing verified quote share basis withholds next-fiscal-year P/E. No new empirical forecasting or investment-performance advantage is claimed.

## Changes in 5.2.0

- Desktop-first instrument-led research overview, chronological price lifecycle, recovery matrix, distinct observed and estimated volatility inputs, and model contribution chart.
- Local [conditional historical event research](HISTORICAL-PATTERNS.md) and [matched entry experiment](STRATEGY-LAB.md), using operator-authorized data or generated offline histories.
- Editable valuation scenarios, optional matched aggregate model validation, and separate Data Spine/Evidence Passport.
- Quiet neutral surfaces, compact fictional-data label, readable disclosure footer, and market/data-rights controls. [Workbench methods](RESEARCH-WORKBENCH.md) preserve dated evidence semantics. The local AMKR research workflow is an example of a real request; no provider snapshot or model weights are distributed.

### 5.2.0 acceptance

- 403 automated Python tests passed on Linux; one upstream deprecation warning. The locked frontend dependency installation, production build and offline first-use browser acceptance passed. Five frozen receipts match the selected public-source files.
- Desktop, tablet and narrow layouts were exercised throughout instrument navigation, historical filters, valuation sensitivity, model details and Evidence Passport exports. The new offline example preserves the existing record and explicitly labels generated inputs.
- A fresh private provider-backed AMKR research run returned a current completed-session record (24 December 2026), including the chronological timeline and matching optional local volatility estimate. The full/core records reconciled and the research view was checked using those saved same-generation responses. Its independently stored historical inputs, provider output and model remain private. Availability varies by source and entitlement.
- Public screenshots use generated data only; the AMKR walkthrough makes an explicit local research request rather than bundling third-party quotes. No trading, brokerage or hosted service is added.

## Changes in 5.1.0

The [local volatility experiment](RANGE-RISK.md) includes offline training, rolling comparisons, empirical error ranges and an opt-in workbench estimate. The [valuation assessment](ANALYST-TARGETS.md) adds dated firm targets, coverage checks and sensitivity to excluding analyst input. New command-line tools screen factors and compare allocations with transaction costs. The data and fitted parameters stay with the operator.

## Changes in 5.0.1

Recovery v2 handles exact threshold crossings and withholds stages when history begins inside a pullback. The Workbench adds recency-weighted RMS, historical tail loss and the driver of the risk band. Valuation and financial checks include robust dispersion and leave-one-out sensitivity. Previous receipts keep their original observations and hashes. Regenerated fictional receipts identify the updated source tree.

The [offline study](METHODOLOGY.md#offline-study) compares classification and risk measurements against common baselines. It uses user-supplied data and runs separately from the application. No private research files or trained models are distributed. The older verification sections below describe 5.0.0 only.

## Included

- Local browser workbench with fictional-first onboarding and five generated cases, including a complete operating-company example. Initial Watchlist security identifiers are examples only. No automatic market-provider request on initial navigation. The default Yahoo provider is available through the normal search workflow: the first real query includes an explicit rights acknowledgment, with a session-only Workbench permission separate from the isolated agent service. No market data is fetched until the operator explicitly submits the authorized research request.
- Dependency-free Python SDK and CLI 5.4.2 with offline integrity and typed claim auditing. Local read-only HTTP/OpenAPI and optional MCP stdio adapters use the same calculation core.
- Dated, separate market and business observations, explicit missing evidence, opt-in completed-bar cache and separately opt-in persistent observation history.
- Native OHLC geometry and explicit instrument identity checks; validated provider-facing ticker inputs; bounded local state and navigation generation checks.
- No actual market-derived cohort reference data, historical research datasets or aggregate tables are bundled. Risk bands and other current observations do not depend on them.

The software license is Apache-2.0 for the covered original software. See [license scope](../LICENSE-SCOPE.md), [NOTICE](../NOTICE), and [brand guidance](../TRADEMARKS.md). Third-party and data rights remain distinct.

## Validation scope

Moonlit began as a personal financial analysis tool. The fifth generation was the first public release.


Offline automated tests, generated fixture checks, browser workflows, local transport and packaging checks establish software behavior, not investment value or independent source truth. The [quickstart](COMMUNITY-QUICKSTART.md) and [contribution guide](CONTRIBUTING.md) provide commands to verify the current source checkout. A supported OS, dependency installation, local MCP host configuration and any Docker environment still need checks in the intended environment.

Historical research tested alternative return and risk methods. Negative results informed the simpler independent evidence design, but no forecast or comparative investment advantage was established. See [methodology](METHODOLOGY.md). Neither synthetic examples nor qualitative research conclusions validate future outcomes.

## Historical candidate verification · 5.0.0

- 335 automated Python tests passed on Linux, CPython 3.12.16; one dependency deprecation warning was observed. All five fictional receipts match the 35 selected public-source files. The bundled exact evidence and briefing contents are unchanged; provenance and dependency metadata reflect this edition. The showcase now freezes its fictional input observations (including prices and EPS) to avoid platform-specific differences when generating the synthetic series. A fresh arithmetic replay may differ by a few binary floating-point units for 126-return volatility and beta across processors. The replay regression accepts at most eight units in the last place only for those explicitly enumerated paths; every other field and risk classification remains exact. Each receipt independently verifies its own exact canonical bytes and digests, so a replay with different last bits is not the same receipt.
- Fresh frozen pnpm installation, TypeScript/Vite production build and actual local browser checks at 1280, 390 and 320 CSS pixels verified the offline workflow. The four documentation screenshots are captures of the actual fictional workbench, not market data.
- A separately built and installed SDK source archive/wheel verified the fictional showcase and a typed claim check without network or mandatory dependencies. No wheel, container image or package-index release is included in this source edition.
- The 26 December 2026 [OSV](https://osv.dev/) advisory lookup found affected versions in the initial dependency set; targeted compatible upgrades were tested. The final query reported no known matches across 195 exact Python/npm package coordinates. This is a point-in-time advisory lookup, not exhaustive vulnerability or operating-system certification. The tested Linux Python constraints and frozen npm lock are available; the CI workflow is configured for offline tests. The prior GitHub run exposed the cross-processor replay discrepancy above; the corrected 5.0.0 baseline passed remote validation. The first-use authorization refinement has local mocked and actual server checks; a separate real-provider acceptance run is recorded below.
- Source-only installation and redistribution of built third-party components have distinct license obligations. Native libraries, Docker images and registry artifacts require separate exact-artifact review. No external real-user testing or cross-platform certification was performed.

## Historical product acceptance · 5.0.0 · 26 December 2026

- **First-time Workbench:** passed on a fresh extracted 5.0.0 source checkout, Python 3.12.16, Node 24.24.0 and pnpm 11.7.0. Fresh Python dependencies and frozen frontend installation succeeded; the production build started locally with provider flags unset. An explicit first search authorized Yahoo Finance, resolved a real US-listed equity, and completed a real provider-backed market and annual company-health research view using the latest completed session. The exported live Evidence Passport passed integrity and all 35 selected-source checks. No responses were mocked, no prior market cache was used, and no market records are included here. This is one successful real-provider test, not a guarantee of upstream availability.
- **Independent AI onboarding:** passed. An independent agent following only the release documentation installed the SDK in a new environment, used the CLI outside the checkout, connected through actual MCP stdio, discovered the offline tools, and audited supported, refuted and unknown claims. It also independently consumed the Workbench's real exported receipt and reconstructed six typed claims. This confirms usable browser-to-agent evidence and offline MCP integration, not unattended live retrieval through an AI host or comparative AI superiority.
- **Alternative sources:** compatible external receipts can be verified and audited; normalized developer-supplied price frames and accounting tables can be evaluated through the existing calculation modules. Focused offline tests and an injected synthetic data probe passed. The live research pipeline remains Yahoo-specific: source-specific ingress and provenance must be adapted and tested before supporting another vendor. No turnkey commercial connector, generic raw-data import or public provider adapter contract ships in this release. Optional SEC filings are a separate evidence lane, not a replacement market feed.

Acceptance covered the existing product and did not change its calculation policies, API behavior or research claims. Real-provider records remain private.

## Limitations and future work

1. **Local runtime:** macOS/Linux instructions are supplied; Windows support is not certified. Real provider behavior can differ by instrument and operator rights. Initial release use needs no real provider requests.
2. **Data rights and source quality:** Yahoo Finance via yfinance is the configured default source. Its Workbench session authorization is integrated into the first explicit research request; subsequent research and refresh remain user-initiated. The agent service retains explicit environment and host permissions; SEC filing access is optional and separately configured. There is no included licensed commercial market feed or general-purpose external adapter contract. Applicable source access, computation, retention and sharing rights are the operator's responsibility.
3. **Remote service and package distribution:** no hosted API, registry listing or package-index release is available. Remote multi-user operation would require authentication, tenant isolation, quotas, privacy and verified data entitlements; the local service is not designed for that purpose.
4. **Quantitative claims and agent utility:** prospective independent evaluation and controlled task comparisons remain necessary before making stronger claims. Reward appropriate tool use and abstention, not simply more tool calls.

See [Data rights and security](DATA-RIGHTS.md).
