# Estimating volatility over the next 21 sessions

For the combined 21-session model and the separate industry forecast, see the [5.4.1 setup](RISK-VERDICT.md). This page describes the original level model.

Moonlit 5.1.0 adds an optional local model for a specific question. How variable might daily returns be over the next month? A forecast of 0.30 means 30% annualized standard deviation. It says nothing about the direction of returns or the probability of a loss.

## Run the experiment

From the repository root, install the workbench dependencies in a virtual environment. The demonstration uses a fixed random seed, two fictional training names and one separate check name. It runs offline, prints seven comparisons and returns an example with a breakdown by input group. The simplest model can win.

```sh
python -m pip install -r requirements-deploy.txt
python -m scripts.demo_range_risk
```

For a real study, supply daily data you have permission to use. The header is case sensitive.

```csv
date,ticker,sample,spy,Open,High,Low,Close,Adj Close,Volume
2020-01-02,DEMO-A,train,100,45,46,44,45,42,1000000
2020-01-02,DEMO-B,check,100,40,42,38,41,38,900000
```

Use one row per security per XNYS session. Supply native USD OHLC, share volume, adjusted close and the same adjusted SPY close for every name on each date. Assign each stable identifier to one cohort in advance. Only train names can enter the fit or calibration. Supply at least 253 sessions of warm-up and 252 distinct dates with completed labels before the first evaluation year. The prior 20 sessions must have median dollar volume of at least USD 1 million. No missing session is compressed into its neighbors.

```sh
python -m scripts.train_range_risk /path/to/bars.csv --start 2017-01-01 \
  --first-year 2020 --output /path/to/new-model.json > scores.json
```

The optional start date restricts signals after feature calculation. The output path must be new. Retain the source revision, input vintage, membership rule, score file and parameters together. A universe built from current survivors omits failed companies. Excluding missing future bars can bias the evaluation further.

## Calculation

The [feature code](../src/range_risk.py) uses 24 variables in four groups. The target at close t is the sample standard deviation of the following 21 adjusted close returns multiplied by √252.

| Group | Information available by t |
| --- | --- |
| Trailing | Annualized volatility over 20, 63 and 126 returns |
| Market | Market and residual volatility from a 63-return single-index regression, three SPY windows, downside moves and cumulative return |
| Range and gaps | Parkinson high–low variation over 5, 21 and 63 sessions, overnight and intraday moves, four windows of absolute returns |
| Path | Negative moves, cumulative return, distance below the peak and largest absolute daily move |

Systematic volatility is √252 × |cov(stock, SPY)| / sd(SPY). Residual variance subtracts systematic variance from total variance with a floor at zero. Parkinson daily variance is log(high / low)² / (4 log 2). Adjusted overnight growth uses (open / close) × (adjusted close / previous adjusted close).

On the training rows, center and scale each input. Solve ridge regression with an unpenalized intercept and objective mean squared error + 0.01 × sum of squared slopes. At inference, clip each standardized input to ±6 and floor the estimate at zero. Group contributions plus the intercept reconstruct positive predictions. Correlated inputs make those contributions descriptive.

## Validation and uncertainty

The [evaluator](../scripts/train_range_risk.py) refits each January using only labels ending before that year. The two untrained references are 63-return volatility and the equal mean of the three trailing windows. Fitted comparisons use the reference plus 63-return volatility, the three windows separately, each of the market and range extensions, then all four groups. This is a multi-window extension inspired by HAR. It uses daily bars rather than intraday realized variance.

RMSE takes the square root after averaging squared errors within each date and then over dates. MAE gives each date equal weight too. Gain is 1 − full RMSE / comparator RMSE. With at least 378 dates, 5,000 paired circular block resamples use 63 and 126 dates per block. The 2.5th and 97.5th percentiles describe sampling variation conditional on those fits. They cannot correct for repeated model selection.

For each year, the error range uses the preceding 504 available dates of completed walk-forward outcomes on training names, with at least 126 dates. Each date receives equal total weight. Multiply the estimate by the 10th and 90th percentiles of realized volatility divided by positive out-of-time estimates. Inspect coverage alongside mean width. Regime changes, correlated securities and overlapping labels can all reduce coverage. This range has no guaranteed probability.

## Use in the workbench

The final JSON uses training names with labels ending strictly before the last input day. Set the following variable in the environment that starts the [local server](../README.md#run-the-browser-workbench), then restart it. Use only a trusted model you have evaluated. Provider access still requires separate authorization.

```sh
export MOONLIT_RISK_MODEL=/absolute/path/to/new-model.json
```

For eligible current USD equities, **Market & risk** displays the estimate beside the mean of the three trailing windows. Its waterfall plots additive grouped contributions; the expandable explanation displays 24 raw inputs, clipped standardized values, coefficients and their contributions. This optional display extension is keyed by the model digest and research generation and is withheld if it cannot be reconciled. The portable Evidence Passport retains its existing schema. The Evidence Passport records the model digest, training cutoff, forecast, error range when available and grouped contributions in market.current.risk.outlook. Same-day or later training cutoffs, missing required history, incompatible parameters and withheld risk grades suppress the estimate. Without the variable the workbench retains its observed risk assessment. The JSON digest identifies the model bytes but cannot verify their provenance.

## Inspect historical model validation

Pass `--validation-report /absolute/path/to/validation.json` alongside the existing training command to create an aggregate-only sidecar, then configure it with `MOONLIT_RISK_VALIDATION=/absolute/path/to/validation.json` in the same local process as `MOONLIT_RISK_MODEL`. Evidence & validation will show held-out-stock and development-universe date-weighted RMSE/MAE, paired block intervals and empirical historical error-range coverage only when the model digest, training cutoff and evaluation dates match the current estimate. No private observations or final weights are bundled. Evaluated forecasts come from earlier frozen annual fits, not the final deployed weights on unseen future dates. The local report is not a signed independent audit or a directional return-prediction claim.

## Compare equal starting amounts

For a separate allocation sensitivity check, provide a CSV with date, ticker, entry, exit, asset_return and one or more strictly positive risk columns. Use fractional realized returns from entry to exit, including distributions once. Signal dates must precede entry. Every row on a date must share the same holding period. Consecutive periods must meet exactly. Freeze the universe before seeing outcomes and account for delistings.

```sh
python -m scripts.compare_allocations held.csv reference complete --capital 100000 --bps 10 > paths.csv
```

The [simulator](../scripts/compare_allocations.py) uses equal weights and weights proportional to inverse risk, fractional shares, no borrowing, and the same names in each arm. It funds both purchases and sales after costs, tracks drift, and charges final liquidation. It cannot infer missing securities or verify execution prices, taxes, impact or signal vintages. A smaller forecast error need not increase portfolio returns.
