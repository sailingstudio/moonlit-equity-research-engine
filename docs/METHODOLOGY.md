# Moonlit methodology and definitions

Moonlit Equity Research Engine, a project by Sailing Studio, presents independently interpretable financial and market observations from dated inputs, not investment decisions. There is no combined alpha score, buy/hold/sell verdict, fair-value target or probability of future gain. A user's thesis and watchlist membership do not enter the calculation.

## Research foundations

Phase II examined **175 fixed equities** in the initial 115-name and separate 60-name cohorts, encompassing **433,648 valid daily stock-session observations** during 2017–2026, and performed a structural audit of **88 original factor columns**. These are counts of the retrospective research corpus, not independent trials. Both cohorts share market periods already inspected during Phase I. The original reports and underlying market-derived inputs are not bundled; the active methods and synthetic reproducibility examples are.

The research decisions are documented below with their implementation paths. In particular, observed recovery and risk are separated from return prediction; recovery is described chronologically rather than by a hindsight-selected trough; redundant return ranks are not independent confirmations; and financial quality and valuation are separate accounting and pricing questions. These are implemented research choices, not a claim that every rule or cutoff was empirically optimized.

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

## From quantitative research to implemented methods

Earlier exploratory research tested pullback trajectories, recovery classifications, risk measurements and incremental factor extensions. The design evolved from the evidence: retain methods that describe an observable and interpretable phenomenon, keep related observations separate and avoid presenting unvalidated return rules as predictions.

| Research question | Retained implementation | Design decision |
| --- | --- | --- |
| What happens after a substantial pullback? | [Chronological recovery lifecycle](../src/market_evidence.py) | The Phase II episode-state rules are implemented as a descriptive replay of the supplied history. Fixed peaks and running troughs preserve the chronology; the engine does not look forward to identify a bottom. |
| Has a rebound actually begun? | [Observed recovery quadrants and episode states](../src/market_evidence.py) | Earlier predictive classification did not establish adequate validation. A–D instead describes the signs of observed absolute and relative returns, while episode labels describe the current stage of the price path. |
| What risk does the recent price path reveal? | [Six market-risk observations](../src/market_evidence.py) | The simpler risk basis retained 20/63/126-return volatility, beta, downside variation and drawdown. The R band uses the maximum of the two relevant bands rather than averaging away a weakness. No additional risk factor weights are used to predict losses. |
| Is apparent corroboration actually redundant? | [Canonical evidence registry](../src/evidence_registry.py) | A stock return and its difference from a common SPY return have identical ranks in a single eligible cross-section. The registry records this exact dependency instead of treating both as independent votes. |
| Can extra price/volume inputs improve prediction? | [Retained market observations](../src/evidence_registry.py) | Exploratory factor extensions and historical analog matching did not establish incremental forecast skill. Current observations, including volume context where available, are descriptive diagnostics rather than a promoted forecast model. |
| What do business quality and valuation reveal independently of price recovery? | [Annual health](../src/financial_health.py), [peer multiples](../src/valuation_reference.py), [own-history multiples](../src/valuation_history.py) and [dated filing context](../src/filed_quarterly.py) | Transparent accounting and comparison policies are implemented independently. Their cutpoints and equal-pillar design are research heuristics, not empirically calibrated credit ratings or return probabilities. |
| Can independently sourced measurements be compared consistently? | [Evidence assembly](../server/research_evidence_service.py) and [observation changes](../src/research_evidence.py) | The engineering contract binds optional context to the same instrument, completed session and research generation; it revalidates market freshness after obtaining optional evidence. Earlier-session comparisons are recomputed from cutoff prefixes, not claimed archival vendor vintages. |

The registry documents 16 active measurement definitions and their intended roles. Some share inputs or mathematical relationships; the number of registered definitions is not a count of statistically independent factors. No combined score is calculated.

## Research scope

The initial experiments used fixed stock lists over overlapping market periods. They supported further work on risk separation. They did not establish reliable excess returns after accounting for sector and style exposure. Historical analogues had limited coverage. Reusing the same periods to develop a new model makes the results exploratory, even with separate stocks.

The [optional volatility model](RANGE-RISK.md) tests a narrower hypothesis using daily ranges, gaps and market exposure. It reports paired comparisons against simpler baselines and checks the coverage of its historical error range. The observed R grade remains a separate measurement. The workbench only uses fitted parameters when the operator supplies a local file.

The [selected-firm assessment](ANALYST-TARGETS.md) compares valuation with and without dated opinions. A historical log P/E more than three scaled median absolute deviations from its median is flagged as unusual. This is a descriptive heuristic. Analyst weights have no demonstrated predictive value.

See [terminology and compatibility](TERMINOLOGY.md), [data controls](DATA-RIGHTS.md), [numeric claim contract](NUMERIC-CLAIMS.md) and [release status](RELEASE-READINESS.md).

## Observed recovery v2 and supplementary measurements

The live lifecycle field uses `observed-recovery-v2-bounded-history`. The start, end and rebound thresholds use a 1e-12 absolute tolerance on fractions. On an exact 100 to 90 move, the episode now starts that session. An 80 to 95 recovery from a fixed peak of 100 ends the episode. Previously issued receipts retain their own method versions. An initial eligible observation at least 10% below its rolling peak, including after a coverage gap, has unknown prior repair history. Stage is withheld with `history_limited` until a valid observation below 10% depth establishes a new starting point. Finite history can still affect later replay. The 252-session cap remains.

The additive risk context uses 126 daily simple returns. `ewma_rms` is the annualized square root of the weighted mean square with weights proportional to 2^(-age/20). It assumes zero drift. `tail_loss_5pct` is the historical one-day loss averaged over the worst 5% of empirical probability mass, including 30% of the seventh worst observation. It can be negative. Neither alters the risk grade. The driver reports which input sets the band, including ties.

Positive valuation references include log median absolute deviation and a robust standardized log multiple (scale factor 1.4826). A degenerate scale yields no standardized value. This is a relative distance without a normality or fair-value claim. Complete financial checks include the renormalized seven-check score after dropping each check. This sensitivity diagnostic preserves the original score and cannot establish independence.

## Offline study

Run `python -m scripts.study_paths /path/to/authorized.csv` from the repository root with deployment dependencies. Supply daily XNYS rows with headers `date,ticker,adjusted,close,volume,spy` (ISO date, stable stock identifier, adjusted close, native USD close, native volume and date-matched adjusted SPY close). Use completed sessions and prevalidated data. Missing sessions break windows. Do not remove delisted names or impute later data. Keep inputs and results outside the repository.

The study estimates time from observed onset to a close within 5% of the fixed peak using Kaplan–Meier. A gap, timeout or end of history right-censors an unresolved spell at its last observed age. Informative censoring and repeated spells can bias this descriptive curve.

A separate exploratory experiment samples every 21st market session from the first input date. It tests a peak-to-trough loss of at least 10% from the anchor close through 20 subsequent sessions by default. Set `--horizon` to 21, 63 or 126 for longer windows. Overlapping outcomes share observations. It excludes incomplete horizons. After at least 24 mature training dates, expanding training uses only outcomes ending before each 12-date test block. Single-class training blocks are skipped. Compare training frequency, volatility only, volatility plus depth and two returns, then stage indicators, then additional risk statistics. Logistic fits use training-only standardization and fixed ridge penalty 5 on slopes. Lower Brier scores are better. A second comparison adds the same stages and risk statistics to a stronger baseline of log 20/63/126 volatility, beta, downside variation and drawdown. All models share rows with defined beta and strictly positive volatilities. For at least 24 test dates and six blocks, paired 95% percentile intervals use 1,000 circular bootstrap samples of three consecutive sample dates (six at 126 sessions), keeping stocks together. These intervals condition on fitted forecasts. No adjustment for model selection or data mining is implied.

This protocol is separate from historical cohort studies. It does not reconstruct vendor vintages, corporate actions, survivorship, or delisting outcomes. Reserve independent periods and securities before drawing conclusions. No fitted model is loaded into the application.

Each model reports the mean squared probability error across all stock observations (`brier`) and the mean of per-date errors (`date_weighted_brier`). A large gap indicates sensitivity to how many securities were observed on each date. Calibration groups use fixed probability deciles numbered 0–9. Each includes its lower bound, and the last includes 1. Empty groups are omitted. Compare mean forecast and observed frequency alongside the number of dates contributing to each group.

## Interpreting the research conclusion

The research view, downloadable record and text summary use the same observations. A reconciled R3 or R4 takes precedence over a rebound. With a lower observed band, a recent weighted RMS more than 10% above 63-return annualized volatility calls out higher variation. A ratio at or below 0.90 is lower. The middle range is similar. The displayed volatility reference averages 20-, 63- and 126-return estimates. These cutoffs are descriptive conventions. [Analyst weighting and the valuation assessment](ANALYST-TARGETS.md) describe the separate company review.

## Testing a monthly factor

Run `python -m scripts.factor_screen signals.csv outcomes.csv > screen.csv`. Use one row per decision date and security in each file. Signals need date, ticker, group and numeric feature columns. Outcomes need date, ticker, entry, exit and distinctly named numeric realized outcomes. Use ISO dates. Freeze membership and features at the decision date. The tool checks date ordering and common holding periods. It cannot verify the data vintage or prevent look-ahead inside supplied features.

For each pair of feature and outcome, the screen ranks both across the securities available that date. It subtracts each group’s mean rank, then correlates the residuals. Months with fewer than 40 matched securities or zero residual variance are omitted. Each usable date gets equal weight. The three periods use entry year, split by default at 2020 and 2023. Change the boundaries with `--cutoffs 2021 2024`. Columns n0 through n2 count usable dates and ic0 through ic2 report mean correlations. The screen is exploratory. Shared observations and multiple comparisons require separate statistical validation.
