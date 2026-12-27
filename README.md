<p align="center">
  <img src="docs/media/moonlit-brand.png" width="100%" alt="Moonlit Equity Research Engine — Bring your own thesis. Inspect the evidence. By Sailing Studio." />
</p>

# The price is recovering. Are expectations?

**Moonlit Equity Research Engine** helps investors and AI agents test an investment thesis. It reconstructs a sell-off one close at a time, checks whether the valuation holds up without analyst targets, and shows where risk models disagree. Every conclusion comes with a dated record you can inspect locally.

[Example](#run-the-example) · [Research](#how-the-research-shaped-the-engine) · [Workbench](#run-the-browser-workbench) · [AI agents](docs/AGENT-INTEGRATION.md)

Take **DEMO-E**, the fictional stock in Moonlit’s [worked example](scripts/demo_risk_verdict.py). It has rebounded **12.9%** from its low but still trades **22.2%** below its high. The broad analyst consensus sits **15.0%** above the latest close.

<p>
<picture>
  <source media="(max-width: 640px)" srcset="docs/media/research/price-path-compact.svg">
  <img src="docs/media/research/price-path.svg" width="100%" alt="Fictional DEMO-E over 126 adjusted closes. The price falls from a September peak of $119.62 to a December low of $82.50, then rebounds to $93.11 on December 24, 2026.">
</picture>
</p>

**Earnings expectations have only partly recovered.** The estimate of next year’s earnings per share rose **2.2%** in 30 days. It is still **4.2%** lower than it was 90 days ago.

| 90 days ago | 30 days ago | Latest EPS estimate |
| ---: | ---: | ---: |
| $4.80 | $4.50 | **$4.60** |

A falling share price can widen the gap to a target even if no analyst has raised it. Moonlit tests how much the valuation depends on those opinions by running it twice.

## Would the valuation survive without analysts?

**Yes, in this case.** Eligible targets from selected firms carry 40% of the assessment. Removing them lowers the valuation score from **+0.85 to +0.45**. Comparisons with the company’s past P/E ratios and those of its peers still put the score above the +0.25 threshold for a supportive reading.

The next question is whether the earnings behind those multiples are durable. Moonlit checks profitability, cash generation, financial capacity and growth separately from price. Omit any one of the eight annual checks and DEMO-E’s financial health score stays between **88.5 and 91.8 out of 100**.

<details>
<summary><strong>How Moonlit weighs disagreement and missing evidence</strong></summary>

- **One firm, one current opinion.** Moonlit takes the latest eligible report per firm. A withdrawal blocks the older call. A 90-day-old target carries half its initial weight, and no firm can carry more than 45% of the consensus.
- **Test concentration.** Counting firms alone can hide a dominant opinion. Moonlit requires at least three firms and an effective count of at least 2.5, calculated as $1 / \sum_i w_i^2$ for normalized weights $w_i$. It removes each firm in turn and checks whether the others still put the target on the same side of the close.
- **Keep the missing weight visible.** Historical P/E has 30% weight. Trailing and forward peer P/E have 15% each. Removing the analyst component leaves their weights intact. Below 55% coverage, Moonlit withholds the assessment.
- **Separate price sensitivity from valuation.** The broader, recency-weighted consensus in the opening example is $107.08 against a $93.11 close. The half-premium MATP scenario moves halfway to that consensus, a 7.5% gap. Halving every premium preserves the ranking of stocks. It supplies no additional ranking evidence.

The EPS history above comes from lookback fields in one response. Independently archived estimates would be needed to establish what an investor could have retrieved on each earlier date.

[Analyst methodology](docs/ANALYST-TARGETS.md) · [Valuation calculation](src/analyst_targets.py) · [Eight annual financial checks](src/financial_health.py)

</details>

## What gets lost in a single risk estimate?

Moonlit estimates **17.5% annualized volatility** over the next 21 trading sessions. Its two models disagree on whether volatility will rise or fall relative to the recent average.

<p>
<picture>
  <source media="(max-width: 640px)" srcset="docs/media/research/model-comparison-compact.svg">
  <img src="docs/media/research/model-comparison.svg" width="100%" alt="Fictional 21-session annualized volatility estimates. The log model is at 9.7%, below the 13.8% trailing mean. The level model is at 25.4%. Their equal blend is 17.5%.">
</picture>
</p>

The **24+6 model** gives equal weight to two estimates. One fits volatility directly using 24 inputs. The other fits its logarithm using six of the same inputs. The first puts risk well above the **13.8%** trailing mean. The second puts it below. An investor relying on the average alone would miss that disagreement.

A separate **63-session forecast** asks how widely the stock’s daily returns might diverge from its industry ETF. A stock can be volatile yet track its industry closely. Neither forecast predicts return direction.

<details>
<summary><strong>Inside the models and their validation</strong></summary>

**What closing prices miss.** Two stocks can both finish flat. One barely moved. The other traded through a wide range. Moonlit uses the [Parkinson range measure](src/range_risk.py) to capture that difference. Each day contributes $\ln^2(H/L) / (4 \ln 2)$ to the variance estimate, where $H$ and $L$ are the high and low. The model measures overnight gaps separately.

**Total volatility.** The reference is the mean of annualized volatility over 20, 63 and 126 daily returns. The level model uses ridge regression to limit sensitivity to correlated inputs. It combines trailing volatility, market exposure, intraday ranges, overnight gaps and the path of losses. The log model reuses three trailing volatility windows and three high–low range measures. Moonlit converts its estimate back to volatility units, applies a calibration factor learned from training data and averages the two estimates before rounding.

**Industry tracking.** The nine-input model combines three measures of historical stock-minus-ETF volatility, three range measures and three estimates of variation attributable to market, industry and residual movements. Moonlit removes the market component from the industry series before measuring its additional contribution. A smaller three-input model provides a comparison.

**Validation.** The original level-model study refits each January using only outcomes completed before that year. It evaluates alternatives on matched stocks and dates, gives each date equal weight and resamples blocks of dates together. The newer blend has no validated error interval. Moonlit withholds the older model’s interval and labels any fallback to the level estimate.

[Model specifications](docs/RISK-VERDICT.md) · [Local fitting code](scripts/fit_risk_models.py) · [Walk-forward evaluation](scripts/train_range_risk.py)

</details>

## How the research shaped the engine

In [Phase II](docs/METHODOLOGY.md#research-foundations), Sailing Studio studied **433,648 daily observations across 175 equities** from 2017 to 2026 and audited **88 factor columns**. Even separate groups of stocks experienced many of the same market shocks. The study helped distinguish different kinds of risk, but it did not establish reliable excess returns after accounting for sector and style exposure.

Those limits shaped three [design decisions](docs/METHODOLOGY.md#from-quantitative-research-to-implemented-methods) you can inspect in the code.

**A bottom is obvious in hindsight.** At a 10% decline, Moonlit fixes the episode’s peak and tracks the lowest close seen so far. A later low can change the interpretation. If available history starts halfway through a sell-off, the [chronological replay](src/market_evidence.py) can leave the recovery stage unknown.

**The same evidence can appear twice.** Subtracting the same market return from every stock leaves their order unchanged. Moonlit [records that dependency](src/evidence_registry.py). The market comparison adds context without counting as a second confirmation.

**The first qualifying date matters.** One prolonged decline can trigger the same condition for weeks. The [historical study](docs/HISTORICAL-PATTERNS.md) selects the first match before checking whether a future outcome is available. If that outcome is missing, a later date cannot take its place.

## What an AI agent can verify

The browser, Python SDK and [MCP tools](docs/AGENT-INTEGRATION.md) share a [Research Verdict](moonlit_sdk/verdict.py) and an [Evidence Passport](moonlit_sdk/passport.py). The verdict explains where the evidence agrees or conflicts. The passport records the measurements, dates, methods and source identities used to produce it.

For DEMO-E, an agent can [test a precise claim](docs/NUMERIC-CLAIMS.md) against the same record.

| Claim about the closing price | Result |
| --- | --- |
| At least 20% below its 126-close high | **Supported** |
| At least 23% below that high | **Refuted** |
| Same comparison with an incompatible price basis | **Unknown** |

Verification checks internal consistency. It cannot authenticate a provider’s data or establish forecast accuracy.

## Run the example

From a [source checkout](https://github.com/sailingstudio/moonlit-equity-research-engine/releases/latest), use Python 3.10+ to inspect the fictional company and verify its record. This step needs no installation, credentials or market connection.

```sh
python -m moonlit_sdk demo showcase --json demo-e.json
python -m moonlit_sdk verify demo-e.json --source-root .
```

To reproduce the **volatility forecasts**, run the full example in a Python 3.12 virtual environment. It fits the models on generated data and prints the verified interpretation.

```sh
python -m pip install -c constraints-linux-py312.txt -r requirements-deploy.txt
python -m scripts.demo_risk_verdict
```

### Run the browser workbench

Follow the [local setup guide](docs/COMMUNITY-QUICKSTART.md#2-browser-workbench) to explore the fictional company, review the evidence and export a record. For live research, enable provider access only where you have permission. Real historical studies and fitted forecasts require [your own authorized inputs](docs/RISK-VERDICT.md#fit-on-authorized-data).

[Historical event studies](docs/HISTORICAL-PATTERNS.md) · [Strategy experiments](docs/STRATEGY-LAB.md) · [Release history](https://github.com/sailingstudio/moonlit-equity-research-engine/releases) · [Contributing](docs/CONTRIBUTING.md)

---

**Sailing Studio** · [Apache 2.0](LICENSE) · [License scope](LICENSE-SCOPE.md) · [Attribution](NOTICE) · [Trademarks](TRADEMARKS.md) · [Data rights](docs/DATA-RIGHTS.md) · [Security](SECURITY.md)

Moonlit supports independent research. The examples illustrate calculations and do not establish investment performance.
