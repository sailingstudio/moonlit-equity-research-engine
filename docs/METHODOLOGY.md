# Moonlit methodology and definitions

Moonlit Equity Research Engine, a project by Sailing Studio, presents independently interpretable financial and market observations from dated inputs, not investment decisions. There is no combined alpha score, buy/hold/sell verdict, fair-value target or probability of future gain. A user's thesis and watchlist membership do not enter the calculation.

## Reading the evidence

The Market evidence view has three primary sections: Price position, Price recovery and Historical price risk. Financial health and relative valuation follow as separate measurements. These categories may share inputs and are not assumed to be statistically independent. Entry review, Downside review and Upside review merely select the order of explanations; all three contexts bind to the same selected evidence identity. Core measurements can be available while optional industry, filing or valuation-reference data are unavailable.

### Market basis and eligibility

Verified USD-listed equities in the XNYS completed-session scope; at least 200 contiguous valid stock closes for core observations. Returns use provider-adjusted closes; native OHLCV is not substituted for an adjusted history. No future, partial-session, missing/nonpositive or invented price is used to calculate a completed reading. Benchmarks must match the specific dates and price basis; missing benchmark data withholds relative observations but not independent stock facts. Native OHLC geometry must be consistent: the low and high bound the native open and close, including a flat bar; the independently adjusted close is not compared with native high/low. Explicit source-symbol contradictions withhold the corresponding evidence. Numeric component comparisons to one or five earlier completed sessions are recomputed from the contiguous prefix available at that earlier cutoff (each component must have its required observations, with at least 127 closes for the prior market component set); they are not complete prior 200-close research snapshots or archived provider vintages.

| Measurement | Definition |
|---|---|
| `depth126` | 1 − latest close / maximum of last 126 adjusted closes. This is a point-in-time depth below the trailing high, not maximum drawdown over a path. A hypothetical rise to the old high is peak / close − 1, not a target. |
| `RSI14` | Wilder 14-period smoothed gain/loss oscillator, 0–100; zero losses with gains → 100, both zero → 50. |
| `return5`, `return20` | Five simple return intervals (six closes); and last 20 closes (19 intervals), respectively. |
| `spy_excess20` | Stock 20-close simple return minus SPY's matching return. At any date this gives the same cross-sectional ordering as stock return; not an independent extra vote. |
| `industry_excess20` | Stock minus explicitly mapped ETF 20-close simple return, with matching days. Exactly 20 contiguous matched positive finite closes of the stock and named proxy; no broad-proxy substitution merely to improve coverage. This is v3 industry-only evidence, separate from the retired earlier method. |

20-close returns and 20-return volatility have different interval counts. Fractions, annualized fractions and percentage-point differences are different units. Source versions and the runtime factor registry record the exact token and basis.

### Price recovery: observed movement, not a forecast

Price recovery A–D describes return-sign categories, not an ordinal rating:

- **A:** positive return and outperformance.
- **B:** positive return, no outperformance.
- **C:** nonpositive return, outperformance.
- **D:** neither positive return nor outperformance.

A separate recent five-return comparison describes subsequent movement. A price episode classification uses only data already available by the observation date, describing an observed retreat, extension, stabilization, repair or retest. It is not causal inference or a prediction. It requires 253 contiguous rows, prior 20 native-dollar median ≥ USD1m, and matched SPY 20-close path. A retreat of 10% from the trailing 126-close peak starts an episode with a fixed peak and running low. Reset on a coverage gap, recovery to ≤5% episode depth or 252 sessions; re-arm only below the 10% threshold. The rebound-with-outperformance state requires a rebound of at least 5% from the observed running low, positive 20-close stock return, and positive matched excess return versus SPY. State labels can recur and reverse; higher-priority conditions may take precedence. A running low is not a hindsight-selected bottom.

### Historical price risk: separate observed measurements

- `vol20/63/126`: sample standard deviation (ddof 1) of 20, 63 or 126 simple returns × √252; each requires one more close than returns.
- `beta126`: covariance of 126 matched stock/SPY returns divided by SPY variance.
- `downside20`: √mean(min(return, 0)²) × √252 over 19 returns (20 closes).
- `drawdown20`: largest peak-to-subsequent-trough fractional loss over 20 closes; distinct from the lowest price relative to the first close.

The observed risk band uses the more severe of two bands (no weighted mean). Inclusive cutpoints:

| Observed risk band | Maximum drawdown (20 closes) | Annualized downside root mean square (RMS; 19 returns) |
|---|---:|---:|
| R1 | <5% | <15% |
| R2 | 5–<10% | 15–<30% |
| R3 | 10–<20% | 30–<50% |
| R4 | ≥20% | ≥50% |

R1 describes a lower historical band; it is not evidence that a security is safe. R4 describes a higher historical band; it is not a prediction of loss. The versioned live rubric uses absolute tolerance 1e-12 for inclusive floating-point boundaries. No actual historical cohort distributions or reference aggregates are bundled with this release candidate. An observed grade can be computed without a cohort; absence of a cohort is not absence of current risk evidence.

### Financial health and relative valuation: separate accounting and pricing

Annual financial health uses eight policy checks across earning power (operating margin, return on average assets), cash generation (free cash flow margin, CFO minus net income over average assets), financial capacity (gross debt/CFO, current ratio) and direction (annual revenue growth, margin change). Two checks per pillar, four equal pillars. Eight complete comparable checks and a period no older than 550 days are required for an overall score; coverage bounds make missing inputs explicit. Financial-stress flags are separate; the rubric is not a credit or future return model.

Optional dated SEC facts use exact filing accessions and fiscal dates. The USD GAAP operating-company annual + current YTD − adjacent comparable prior YTD bridge accepts only filings strictly before the completed market date; missing or ambiguous tags are withheld. Interim/annual freshness limits are 180/550 days. The six metrics describe operating margin, FCF margin, cash accrual, liabilities/assets, revenue change and margin change, not a new fundamental score. Business-model-specific disclosures vary by issuer and accounting basis.

Current provider trailing P/E and provider estimated forward P/E are separate relative references, alongside reconstructed reported-earnings history; none measures intrinsic value. Comparable current peer P/Es require matched completed quote session, currency and positive earnings. Relative gap = target / peer median − 1; the ±20% inclusive reference bands are descriptive. No invented historical consensus, same-period assumption or averaging across incompatible reference bases.

## Historical evidence and explicit negative findings

Earlier exploratory research motivated the decision to retain simple independent observations instead of a complex investment score. It was retrospective, subject to surviving-name selection, unverified vendor vintages and overlapping market periods. No actual cohort tables, market-derived aggregate results, or source datasets are bundled. The following qualitative findings explain design choices, not independently reproducible performance claims for this release:

- Historical risk separation was more evident than return prediction. Comparisons did not establish a reliable incremental benefit from complex risk inputs beyond simple baselines.
- No tested return strategy met all validation conditions. Apparent selection effects were not reliably distinguished from broader industry/style/risk exposures.
- Matching historical episodes suffered limited coverage. Additional price/volume features did not establish incremental forecast skill; this experiment is not an active product measurement.
- Known fictional numeric assertions could also be reproduced by ordinary arithmetic and an independent AI. Engineering stress tests exposed discrepancies and motivated explicit versioned corrections. No unique accuracy, adoption or investment advantage has been established.

No model is fitted in the serving application to forecast future security performance. Existing evidence, software tests and numerical replay cannot establish investability or future calibration. A missing/stale measurement is unknown rather than a zero, failed investment thesis or negative conclusion.

See [terminology and compatibility](TERMINOLOGY.md), [data controls](DATA-RIGHTS.md), [numeric claim contract](NUMERIC-CLAIMS.md) and [release status](RELEASE-READINESS.md).
