<p align="center">
  <img src="docs/media/intro/moonlit.png" width="100%" alt="Moonlit Equity Research Engine. Bring your own thesis. Inspect the evidence. By Sailing Studio." />
</p>

[![Preprint DOI 10.5281/zenodo.25723946](https://img.shields.io/badge/Preprint-10.5281%2Fzenodo.25723946-214963)](https://doi.org/10.5281/zenodo.25723946) [![Dataset DOI 10.5281/zenodo.25722438](https://img.shields.io/badge/Dataset-10.5281%2Fzenodo.25722438-214963)](https://doi.org/10.5281/zenodo.25722438) · [Cite Moonlit](CITATION.cff)

**Moonlit Equity Research Engine** is an open-source laboratory for studying one stock at a time. It brings price history, financial statements, valuation and analyst expectations into a single dated report. You can run it locally, trace the calculations and share the evidence behind a conclusion.

[Open the workbench](#run-the-browser-workbench) · [Try the offline example](#check-a-claim-yourself) · [Read the research](docs/RESEARCH-55.md) · [Python SDK](#install-the-python-sdk) · [API and MCP](docs/AGENT-INTEGRATION.md)

## What changed besides the price?

We built Moonlit at Sailing Studio around a question that kept coming up in our equity research. **When a company we like falls 20%, are we getting a better deal?**

Imagine its shares fall from &#36;100 to &#36;80. With earnings steady at &#36;5 per share, the price falls from 20 to 16 times earnings. If earnings also fall to &#36;4, we’re still paying 20 times earnings. The same chart can support two very different readings.

Moonlit lets you follow that question from the market back to the business.

<picture>
  <source media="(max-width: 620px)" srcset="docs/media/intro/workbench-compact.png">
  <img src="docs/media/intro/workbench.png" width="100%" alt="Fictional DEMO-E in the Moonlit workbench. Price is 22.2% below its peak, historical risk is R2, annualized historical volatility is 13.6% and annual financial health is 90 out of 100.">
</picture>

*The Moonlit 5.5 workbench. Illustrative Instruments (DEMO-E) is a fictional company. All the measurements come from the engine.*

In this example, the stock is up **4.2%** across its last 20 closes but remains **22.2% below** its highest close in 126 sessions. The business scores **90/100** on eight annual accounting checks. Meanwhile, analysts have cut their estimate of next year's earnings per share by **4.2%** over 90 days.

One way to challenge the thesis is to remove analyst price targets. They carry 40% of the valuation assessment here. Without them, the assessment is still *supportive*. What in the latest accounts might explain the earnings cuts? A strong annual score alone can't answer that.

## Inside the laboratory

Our [early research](docs/METHODOLOGY.md#research-foundations) examined 88 factors across 175 equities and 433,648 daily stock observations. One lesson shaped the engine. **Two measurements can tell you much the same thing.** Counting each as a separate vote can make a conclusion look stronger than it is.

### What does a closing price leave out?

Imagine two stocks that open and close at &#36;100 every day for 21 sessions. Each blue line spans one day's low and high. The circles mark the identical opens and closes.

<picture>
  <source media="(max-width: 620px)" srcset="docs/media/intro/range-compact.svg">
  <img src="docs/media/intro/range.svg" width="100%" alt="Two synthetic 21-session histories. Daily prices between $99 and $101 give a 19.1% annualized range measure. Prices between $96 and $104 give 76.3%. Both open-to-close measures are zero.">
</picture>

The open-to-close measure is zero for both stocks. The high–low measure is about four times as large for the second. Moonlit compares both over **5, 21 and 63 sessions**. The range captures movement that the endpoints miss, although it cannot tell us which extreme came first.

### When do two models disagree?

Suppose two models estimate volatility over the next 21 sessions. The stock's historical reference is 30% annualized. In both experiments the average forecast is **33%**.

<picture>
  <source media="(max-width: 620px)" srcset="docs/media/intro/models-compact.svg">
  <img src="docs/media/intro/models.svg" width="100%" alt="Illustrative annualized volatility forecasts. The pair 28% and 38% straddles the 30% reference. The pair 32% and 34% lies above it. Both pairs average 33%.">
</picture>

Only the first pair disagrees about whether volatility will exceed its reference. Moonlit changes the explanation while keeping the observed risk grade tied to actual losses. The models share price inputs, so agreement earns no extra points.

[Inspect the two experiments](docs/media/README.md#research-figures) · [Compare six forecasting methods](docs/RESEARCH-55.md#compare-methods-on-matched-data) · [Check a forecast after 21 sessions](docs/RESEARCH-55.md#revisit-a-forecast)

## What you can investigate

| Question | Where to look |
| --- | --- |
| Is a recovery lasting? | [Market & risk](docs/RESEARCH-WORKBENCH.md) tracks consecutive sessions of stabilization and counts earlier entries in the prior 63 sessions. A repeated observation can belong to the same decline. |
| What followed similar conditions? | [Historical patterns](docs/HISTORICAL-PATTERNS.md) shows individual paths, returns and losses over 21, 63 or 126 sessions. [Entry timing](docs/STRATEGY-LAB.md) compares immediate entry, a five-session wait and waiting for recovery, with adjustable trading costs. |
| How much depends on the analysts? | [Company & valuation](docs/ANALYST-TARGETS.md) compares valuation with and without analyst targets. Inspect earnings revisions alongside the company's accounts. |
| Can someone else check my work? | [Evidence & validation](docs/NUMERIC-CLAIMS.md) exports a dated record of the inputs, definitions and observations behind the report. |

The browser, Python SDK, command line and AI tools share the same interpretation for the same evidence. Switch between **Entry**, **Downside** and **Upside** to change the questions you ask while holding the data fixed.

## Research publications

Alan Wong’s two studies share a historical test of 261,544 forecasts on 123 US-listed stocks held out from model fitting (2017–2026). They ask different questions about the same evidence.

| Question | Study | Finding |
| --- | --- | --- |
| What does the closing price miss? | *Beyond the Open and Close* · working paper submitted to SSRN | In a 24-predictor model, replacing three open-to-close measures with high–low ranges reduced normalized QLIKE loss by 2.09% for 21-session volatility forecasts. |
| What can one stock teach us about another? | [*Dissecting an Equity Volatility Forecasting Model*](https://doi.org/10.5281/zenodo.25723946) · Zenodo preprint | In a separate 119-stock test, pooling histories reduced root mean squared error by 17.37% versus fitting each stock separately with the same ridge penalty. |

The comparison with benchmark models was inconclusive on normalized QLIKE. These retrospective tests measure volatility forecast errors, not investment returns.

[Heritage 300 data and replication materials](https://doi.org/10.5281/zenodo.25722438) · [Methods, limitations and citations](docs/RESEARCH-55.md#research-and-compatibility)

## Install the Python SDK

To inspect exported reports in Python or from the command line, run these commands in an active Python 3.10+ virtual environment.

```sh
python -m pip install "moonlit-evidence-sdk @ https://github.com/sailingstudio/moonlit-equity-research-engine/archive/refs/tags/v5.5.0.zip"
moonlit tools
```

The second command lists the available tools and their input schemas as JSON. You can verify exported reports offline. For an AI agent, follow the [local MCP setup](docs/AGENT-INTEGRATION.md#install-the-local-mcp-server). To calculate new reports, [run the workbench](#run-the-browser-workbench).

## Check a claim yourself

[Download the source](https://github.com/sailingstudio/moonlit-equity-research-engine/archive/refs/heads/main.zip) and open a terminal in the extracted project folder. This example needs Python 3.10 or later. It runs offline with no packages to install.

```sh
python -m moonlit_sdk demo showcase --json moonlit-demo.json
python -m moonlit_sdk verify moonlit-demo.json
```

The exported file is an **Evidence Passport**. A result of `integrity_verified` means its contents are internally consistent. A separate check can tell you whether the recorded numbers support a specific claim.

**Was DEMO-E at least 20% below its 126-close high?**

```sh
python -m moonlit_sdk audit-claim moonlit-demo.json \
  --ticker DEMO-E --as-of 2026-12-24 --metric depth126 \
  --op ge --threshold 0.20 --unit fraction --basis adj_close_peak126
```

The answer is `supported`. Change `0.20` to `0.23` and it becomes `refuted`. Missing or incompatible evidence can return `unknown`. These checks establish what the record says. Source accuracy and forecast performance need separate tests.

## Run the browser workbench

Follow the [local setup guide](docs/COMMUNITY-QUICKSTART.md#2-browser-workbench) with Python 3.12, Node.js 22.13+ and pnpm 11.7.0. Choose **Open full fictional workbench** to explore the example above. The [integration guide](docs/AGENT-INTEGRATION.md) covers Python, HTTP and the Model Context Protocol (MCP).

Real research requires [authorized data](docs/DATA-RIGHTS.md). Core price analysis covers eligible USD-listed equities using completed sessions. Provider access is opt-in. Historical studies and volatility forecasts require separately configured local data or model files. Moonlit offers research observations and estimates. It does not place trades or issue buy and sell recommendations.

---

Developed by **Sailing Studio** · [Methodology](docs/METHODOLOGY.md) · [Contributing](docs/CONTRIBUTING.md) · [Releases](https://github.com/sailingstudio/moonlit-equity-research-engine/releases)

[Apache 2.0 software license](LICENSE) · [License scope](LICENSE-SCOPE.md) · [Trademarks and artwork](TRADEMARKS.md) · [Notices](NOTICE)
