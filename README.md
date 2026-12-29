<p align="center">
  <img src="docs/media/moonlit-brand.png" width="100%" alt="Moonlit Equity Research Engine — Bring your own thesis. Inspect the evidence. By Sailing Studio." />
</p>

# NVIDIA rebounded 8.9%. Did its risk change?

**Moonlit Equity Research Engine** helps investors and AI agents test an investment thesis. It reconstructs a sell-off one close at a time, separates changes in analyst expectations from changes in price, and shows which conclusions survive when you remove an assumption.

[Research a stock](#run-the-browser-workbench) · [The research](#how-the-research-shaped-moonlit) · [Models](#what-the-models-measure) · [AI agents](docs/AGENT-INTEGRATION.md)

On January 27, 2025, NVIDIA lost **$24.20 per share**. The next day it gained **$10.57**. That 8.93% rally recovered **43.7% of Monday’s loss**.

<p>
<picture>
  <source media="(max-width: 640px)" srcset="docs/media/research/nvda-rebound-compact.svg">
  <img src="docs/media/research/nvda-rebound.svg" width="100%" alt="NVIDIA closed at $142.62 on Friday January 24, $118.42 on Monday January 27 and $128.99 on Tuesday January 28, 2025. The January 6 closing high was $149.43.">
</picture>
</p>

By Tuesday’s close, NVIDIA was **13.68% below its January 6 high**. The worst drawdown over the last 20 closes was still **20.75%**, measured from January 6 to Monday’s close.

In a replay with Moonlit’s current risk model, NVIDIA stayed in **R4**, the highest of four historical risk bands. The rebound reduced the distance from the high. It could not erase the loss investors had already lived through. The grade describes that experience without assigning a probability to another fall.

<details>
<summary><strong>Check the calculation against the public record</strong></summary>

The January 6 high of $149.43 and January 27 low of $118.42 both fall inside the 20 trading closes ending January 28. The high also falls inside the longer 126-close window.

| Measure | Math | Result |
| --- | --- | ---: |
| Loss recovered | 10.57 ÷ 24.20 | 43.68% |
| Below high | 1 − 128.99 ÷ 149.43 | 13.68% |
| Worst drawdown | 1 − 118.42 ÷ 149.43 | 20.75% |

Moonlit takes the more severe band from maximum drawdown and annualized downside root mean square. A 20% drawdown reaches R4 on its own. Monday’s 16.97% fall alone also puts the downside measure at or above $0.16968 \sqrt{252/19}$, about 61.8%, above its 50% R4 threshold. Tuesday’s positive return cannot cancel a negative return in that calculation.

The figures use published closing prices. No split or ex-dividend adjustment intervened between January 6 and 28. The [current risk rules](src/market_evidence.py) are applied retrospectively.

</details>

*NVIDIA prices in SEC filings* · [January 24 close](https://www.sec.gov/Archives/edgar/data/895421/000183988225004258/ms5862_424b2-02136.htm) · [January 27 close](https://www.sec.gov/Archives/edgar/data/1666268/000183988225004561/ms5956_424b2-02397.htm) · [January 28 close](https://www.sec.gov/Archives/edgar/data/895421/000183988225005039/ms5679_424b2-02544.htm)

## A lower price target left more apparent upside

On January 28, [Morgan Stanley cut its NVIDIA target](https://www.investing.com/news/stock-market-news/morgan-stanley-cuts-nvidia-stock-target-after-deepseek-release-3833846) from **$166 to $152**. Yet the percentage gap between its target and the share price **grew**.

<p>
<picture>
  <source media="(max-width: 640px)" srcset="docs/media/research/nvda-premium-compact.svg">
  <img src="docs/media/research/nvda-premium.svg" width="100%" alt="On January 24 the prior $166 target was 16.39% above the $142.62 close. On January 28 the new $152 target was 17.84% above the $128.99 close.">
</picture>
</p>

The target fell **8.43%**. The stock fell **9.56%** over the same Friday-to-Tuesday comparison. The dollar gap narrowed from $23.38 to $23.01, but dividing by a lower share price made the percentage look more attractive.

Morgan Stanley [kept its Overweight rating](https://www.tipranks.com/news/the-fly/nvidia-price-target-lowered-to-152-from-166-at-morgan-stanley). The wider gap tells us little about the analyst’s conviction. Moonlit examines the target, the share price and revisions to earnings estimates separately.

<details>
<summary><strong>How much influence should an analyst have?</strong></summary>

Moonlit keeps the latest opinion from each firm. A withdrawal blocks the older call. A 90-day-old target carries half its initial weight, and a 45% cap limits the influence of any one firm.

- **Check concentration.** Moonlit requires at least three firms and an effective count of at least 2.5. The effective count is $1 / \sum_i w_i^2$ for normalized weights $w_i$. Three names on a report can still represent fewer than three equally weighted opinions.
- **Remove one firm.** If dropping a single firm erases or reverses a directional assessment, the selected target loses its valuation weight.
- **Remove every target.** Moonlit reruns the valuation using historical and peer P/E comparisons. It leaves the missing 40% unassigned. Below 55% coverage it withholds the assessment.
- **Test a smaller premium.** The separate MATP sensitivity takes half the gap between the broad consensus and the close. Halving every premium preserves the ranking of stocks, so it adds no independent ranking evidence.

The NVIDIA example illustrates one firm’s target change. A single report cannot establish consensus, an earnings revision or a Moonlit valuation score.

[Analyst methodology](docs/ANALYST-TARGETS.md) · [Consensus calculation](src/analyst_intelligence.py) · [Valuation weights](src/analyst_targets.py)

</details>

## New in 5.5

**What did the close leave out?** Compare the daily high–low range with the move between open and close on identical dates. Check how long a stock has been stabilizing and how often it returned to that state. The same research verdict explains those observations across the workbench, Python and agent tools.

[Try the offline example and compare six forecast methods](docs/RESEARCH-55.md). If you save a dated forecast, you can check it against the next 21 sessions with a local price file.

## How the research shaped Moonlit

In [Phase II](docs/METHODOLOGY.md#research-foundations), Sailing Studio studied **433,648 daily observations across 175 equities** from 2017 to 2026 and audited **88 factor columns**. Even separate groups of stocks experienced many of the same market shocks. The study helped distinguish different kinds of risk, but it did not establish reliable excess returns after accounting for sector and style exposure.

Three [research decisions](docs/METHODOLOGY.md#from-quantitative-research-to-implemented-methods) shape what the engine reports.

**A bottom is obvious in hindsight.** At a 10% decline, Moonlit fixes the episode’s peak and tracks the lowest close seen so far. A later low can change the interpretation. If available history starts halfway through a sell-off, the [chronological replay](src/market_evidence.py) can leave the recovery stage unknown.

**The same evidence can appear twice.** Subtracting the same market return from every stock leaves their order unchanged. Moonlit [records that dependency](src/evidence_registry.py). The market comparison adds context without counting as a second confirmation.

**The first qualifying date matters.** One prolonged decline can trigger the same condition for weeks. The [historical study](docs/HISTORICAL-PATTERNS.md) selects the first match before checking whether a future outcome is available. If that outcome is missing, a later date cannot take its place.

## What the models measure

**How volatile might the stock be?** When both local model artifacts are configured, the primary 21-session **24+6 model** averages two estimates. One uses 24 inputs to fit volatility directly. The other fits its logarithm using six of those same inputs. Moonlit shows both estimates and flags when they fall on opposite sides of recent volatility.

**How much might the stock diverge from its industry?** A stock can be volatile yet track its industry closely. A separate nine-input model estimates the volatility of daily stock returns minus the named industry ETF’s returns over the next 63 sessions. Neither forecast predicts return direction.

**Can the business support its valuation?** Moonlit evaluates [eight annual financial checks](src/financial_health.py) across profitability, cash generation, financial capacity and growth. Share price never enters that score. Removing each check in turn shows how sensitive the result is to a single accounting measure.

<details>
<summary><strong>Inside the mathematics and model validation</strong></summary>

**What closing prices miss.** Two stocks can both finish flat. One barely moved. The other traded through a wide range. Moonlit uses the [Parkinson range measure](src/range_risk.py) to capture that difference. Each day contributes $\ln^2(H/L) / (4 \ln 2)$ to the variance estimate, where $H$ and $L$ are the high and low. The model measures overnight gaps separately.

**Total volatility.** The reference is the mean of annualized volatility over 20, 63 and 126 daily returns. The level model uses ridge regression to limit sensitivity to correlated inputs. The log model reuses three trailing volatility windows and three high–low range measures. Moonlit converts its estimate back to volatility units and applies a training-only RMS ratio calibration. The blend addresses different error behavior across market conditions; its advantage is not guaranteed in every regime.

**Industry tracking.** Moonlit removes the market component from the industry series before measuring its additional contribution. A smaller three-input model provides a comparison against the nine-input estimate.

**Validation.** The original level-model study refits each January using only outcomes completed before that year. It evaluates alternatives on matched stocks and dates, gives each date equal weight and resamples blocks of dates together. The newer blend has no validated error interval. Moonlit withholds the older model’s interval and labels any fallback to the level estimate.

[Model specifications](docs/RISK-VERDICT.md) · [Local fitting code](scripts/fit_risk_models.py) · [Walk-forward evaluation](scripts/train_range_risk.py)

**5.4.2 refit correction.** Locally fitted models generated by the 5.4.1 refit utility should be regenerated using the corrected [research-compatible training method](docs/RISK-VERDICT.md#migrating-locally-fitted-541-artifacts). Existing verified compatible artifacts and frozen evidence remain unchanged.

</details>

## What an AI agent can verify

The browser, Python SDK and [MCP tools](docs/AGENT-INTEGRATION.md) share a [Research Verdict](moonlit_sdk/verdict.py) and an [Evidence Passport](moonlit_sdk/passport.py). The verdict explains where the evidence agrees or conflicts. The passport records the measurements, dates, methods and source identities behind the conclusion.

In the NVIDIA case, “down more than 20%” needs a definition. It was true of the worst loss in the 20-close window and false of the distance from the high on January 28. Moonlit’s [claim checker](docs/NUMERIC-CLAIMS.md) requires a metric, date, unit and price basis. It returns **unknown** when the evidence cannot support the comparison. Verification checks the record’s internal consistency. It cannot authenticate a provider’s data.

## Run the browser workbench

1. [Download Moonlit](https://github.com/sailingstudio/moonlit-equity-research-engine/releases/latest) and follow the [local setup guide](docs/COMMUNITY-QUICKSTART.md#2-browser-workbench).
2. Open [NVIDIA in your local workbench](http://127.0.0.1:8765/#/research/NVDA) or enter another ticker. If you have permission to use the data, choose **Authorize and research**.
3. Start with **Market & risk** to compare the latest price with the worst drawdown. Then open **Company & valuation** to see whether the assessment survives without analyst targets.

A live request uses the latest verified completed session. The January 2025 case above is a retrospective illustration. The optional forecasts require [locally fitted models](docs/RISK-VERDICT.md#fit-on-authorized-data).

An [offline demo](docs/COMMUNITY-QUICKSTART.md#1-offline-cli-no-installation) is also available to test the setup without market data.

---

**Sailing Studio** · [Apache 2.0](LICENSE) · [License scope](LICENSE-SCOPE.md) · [Attribution](NOTICE) · [Trademarks](TRADEMARKS.md) · [Data rights](docs/DATA-RIGHTS.md) · [Security](SECURITY.md) · [Contributing](docs/CONTRIBUTING.md)
