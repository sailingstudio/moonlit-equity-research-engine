# Release status

**Moonlit Equity Research Engine · 5.0.0 local release candidate.**

Moonlit is a reproducible security evidence engine, not a financial-data subscription, personalized investment service, or validated predictor.

## Included

- Local browser workbench with fictional-first onboarding and five generated cases, including a complete operating-company example. Initial Watchlist security identifiers are examples only. No automatic market-provider request on initial navigation. The default Yahoo provider is available through the normal search workflow: the first real query includes an explicit rights acknowledgment, with a session-only Workbench permission separate from the isolated agent service. No market data is fetched until the operator explicitly submits the authorized research request.
- Dependency-free Python SDK and CLI 5.0.0 with offline integrity and typed claim auditing. Local read-only HTTP/OpenAPI and optional MCP stdio adapters use the same calculation core.
- Dated, separate market and business observations, explicit missing evidence, opt-in completed-bar cache and separately opt-in persistent observation history.
- Native OHLC geometry and explicit instrument identity checks; validated provider-facing ticker inputs; bounded local state and navigation generation checks.
- No actual market-derived cohort reference data, historical research datasets or aggregate tables are bundled. Risk bands and other current observations do not depend on them.

The software license is Apache-2.0 for the covered original software. See [license scope](../LICENSE-SCOPE.md), [NOTICE](../NOTICE), and [brand guidance](../TRADEMARKS.md). Third-party and data rights remain distinct.

## Validation scope

Version 5.0.0 marks the fifth internal product generation and the first intended public source release, not four prior public releases. It was prepared as the 0.5.0 source candidate from the validated 0.4.5 development snapshot, with actual historical cohort data omitted. The public version label changed without changing the engine calculations or interfaces. It has a distinct selected-source identity; verification against the earlier source tree is not verification of the release candidate.

Offline automated tests, generated fixture checks, browser workflows, local transport and packaging checks establish software behavior, not investment value or independent source truth. The [quickstart](COMMUNITY-QUICKSTART.md) and [contribution guide](CONTRIBUTING.md) provide commands to verify the current source checkout. A supported OS, dependency installation, local MCP host configuration and any Docker environment still need checks in the intended environment.

Historical research tested alternative return and risk methods. Negative results informed the simpler independent evidence design, but no forecast or comparative investment advantage was established. See [methodology](METHODOLOGY.md). Neither synthetic examples nor qualitative research conclusions validate future outcomes.

## Candidate verification

- 335 automated Python tests passed on Linux, CPython 3.12.16; one dependency deprecation warning was observed. All five fictional receipts match the 35 selected public-source files. The bundled exact evidence and briefing contents are unchanged; provenance and dependency metadata reflect this edition. The showcase now freezes its fictional input observations (including prices and EPS) to avoid platform-specific differences when generating the synthetic series. A fresh arithmetic replay may differ by a few binary floating-point units for 126-return volatility and beta across processors. The replay regression accepts at most eight units in the last place only for those explicitly enumerated paths; every other field and risk classification remains exact. Each receipt independently verifies its own exact canonical bytes and digests, so a replay with different last bits is not the same receipt.
- Fresh frozen pnpm installation, TypeScript/Vite production build and actual local browser checks at 1280, 390 and 320 CSS pixels verified the offline workflow. The four documentation screenshots are captures of the actual fictional workbench, not market data.
- A separately built and installed SDK source archive/wheel verified the fictional showcase and a typed claim check without network or mandatory dependencies. No wheel, container image or package-index release is included in this source candidate.
- The 26 December 2026 [OSV](https://osv.dev/) advisory lookup found affected versions in the initial dependency set; targeted compatible upgrades were tested. The final query reported no known matches across 195 exact Python/npm package coordinates. This is a point-in-time advisory lookup, not exhaustive vulnerability or operating-system certification. The tested Linux Python constraints and frozen npm lock are available; the CI workflow is configured for offline tests. The prior GitHub run exposed the cross-processor replay discrepancy above; the corrected 5.0.0 baseline passed remote validation. The first-use authorization refinement has local mocked and actual server checks; real Yahoo network behavior is not inferred.
- Source-only installation and redistribution of built third-party components have distinct license obligations. Native libraries, Docker images and registry artifacts require separate exact-artifact review. No live market-source requests, real-user testing or cross-platform certification were performed.

## Limitations and future work

1. **Local runtime:** macOS/Linux instructions are supplied; Windows support is not certified. Real provider behavior can differ by instrument and operator rights. Initial release use needs no real provider requests.
2. **Data rights and source quality:** Yahoo Finance via yfinance is the configured default source. Its Workbench session authorization is integrated into the first explicit research request; subsequent research and refresh remain user-initiated. The agent service retains explicit environment and host permissions; SEC filing access is optional and separately configured. There is no included licensed commercial market feed or general-purpose external adapter contract. Applicable source access, computation, retention and sharing rights are the operator's responsibility.
3. **Remote service and package distribution:** no hosted API, registry listing or package-index release is available. Remote multi-user operation would require authentication, tenant isolation, quotas, privacy and verified data entitlements; the local service is not designed for that purpose.
4. **Quantitative claims and agent utility:** prospective independent evaluation and controlled task comparisons remain necessary before making stronger claims. Reward appropriate tool use and abstention, not simply more tool calls.

See [Data rights and security](DATA-RIGHTS.md).
