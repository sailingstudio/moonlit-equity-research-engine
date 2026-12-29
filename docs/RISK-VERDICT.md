# Research verdict and local risk models

[The 5.5 guide](RESEARCH-55.md) covers matched validation and the shared verdict. Moonlit compares each forecast with its own historical reference. A high observed risk grade can coexist with a lower forecast. An equity can also move less overall while moving more independently of its sector. Neither comparison determines the sign of future returns.

## Run both models offline

Use the repository root in a Python 3.12 virtual environment.

```sh
python -m pip install -c constraints-linux-py312.txt -r requirements-deploy.txt
python -m scripts.demo_risk_verdict
```

This fits three temporary files on generated data with sufficient fictional base-pool names for month-end fitting, runs the engine on a separate fictional stock, verifies the full Evidence Passport and prints the same reasoning used by the workbench. The SPY and XLK paths are simulated. The example demonstrates software behavior only. The five existing SDK demos retain their numerical evidence IDs.

## What changes a verdict

- **Observed risk** comes from the existing reconciled historical grade. If the two historical calculations fail to agree, the grade and dependent total-volatility forecast are withheld.
- **21 sessions** uses half the 24-input level forecast plus half the calibrated log forecast. The log branch reuses the 20/63/126 return volatilities and 5/21/63 high-low ranges. It adds a different functional form. Its calibration multiplier is the training root mean square of realized volatility divided by clipped, uncorrected fitted volatility. It targets variance-scale QLIKE calibration; the 50:50 blend itself is not recalibrated. The waterfall explains only the level component. The comparison uses the arithmetic mean of the three trailing return volatilities. If the log branch cannot be tied to the exact level file and training window, the verified level forecast appears as a labeled fallback. Neither the blend nor this refit borrows an older error band.
- **63 sessions** estimates the annualized standard deviation of daily stock returns minus returns on the named industry ETF. The primary nine inputs span three trailing spread volatilities, market, orthogonal sector and residual volatility components, and three range measures. A three-input fit on the expanded pool provides a comparison. The panel also retains the base three-input and equal-log fits, trailing 63 and raw geometric mean. The verdict flags disagreement relative to trailing 63. This measures dispersion in either direction.
- **Analyst expectations** distinguish the conditional target premium, the half-premium MATP sensitivity, expected annual EPS growth and a provider-reported 90-day revision for the next fiscal year. A positive target premium can coexist with declining estimates. The comparison requires both inputs. Missing revisions stay unknown. A single response cannot establish independent historical vintages or a change in the target over time. The existing valuation weights, including the 40% analyst allocation when eligible, stay fixed.
- **Scope** is descriptive. These experimental point estimates have no validated uncertainty interval, performance guarantee, portfolio effect or order function. A forecast may change the description even when the historical grade or valuation label stays the same.

## Fit on authorized data

The source distribution contains no fitted investment parameters or licensed price files. Use the existing [range model CSV](RANGE-RISK.md#run-the-experiment) with three extra columns. Supply native USD OHLC, adjusted stock close, share volume, adjusted SPY and industry closes on completed XNYS dates. Choose the universe and proxy assignments in advance.

```csv
date,ticker,sample,spy,Open,High,Low,Close,Adj Close,Volume,pool,proxy,industry
2020-01-02,DEMO-A,train,100,45,46,44,45,42,1000000,base,XLK,82
2020-01-02,DEMO-B,train,100,40,42,38,41,38,900000,additional,XLK,82
```

Assign each stock a single pool (`base` or `additional`) and one [supported industry proxy](../src/native_tracking.py). The expanded pool contains both groups. Only `sample=train` enters fitting. Include ample prehistory for 253 consecutive stock sessions, liquidity eligibility, 127 aligned benchmark closes and at least 252 fully matured examples per fit (including 252 month-end stock-origins for each industry-tracking fit; supply sufficient base-pool names and history). Missing sessions remain gaps. Supply at least several years of history before the first forecast year.

```sh
# Replace paths and cutoff with your own inputs. The output folder must be new.
export FIT="$HOME/moonlit-models/2026"
python -m scripts.fit_risk_models --csv "$HOME/authorized-bars.csv" --cutoff 2026-01-02 --output "$FIT"
export MOONLIT_RISK_MODEL="$FIT/level.json"
export MOONLIT_RISK_CHALLENGER="$FIT/blend.json"
export MOONLIT_RISK_PRIMARY=24plus6
export MOONLIT_NATIVE_TRACKING_MODEL="$FIT/tracking.json"
# Copy the tracking.json SHA-256 printed at fit time into this setting.
export MOONLIT_NATIVE_TRACKING_SHA256=REPLACE_WITH_RECORDED_DIGEST
```

Start the [workbench](../README.md#run-the-browser-workbench) or [agent server](AGENT-INTEGRATION.md) from that shell. Provider access still requires separate authorization. Core requests can show total volatility. Load full detail for industry tracking and analyst expectations. The tracking fit must match the forecast year, proxy basis, session and recorded digest. It uses outcomes that matured before January 1 of that year. The 21-session fit uses labels strictly before the cutoff date. Refit for a new year. The 21-session model uses daily training origins; the 63-session model uses verified completed month-end origins and strictly matured labels, while both can produce forecasts on eligible daily sessions. Standardized log ridge uses unclipped training predictors, a population-scale floor of 10⁻⁸, log floors of 10⁻⁶, and ±6 clipping for prediction and training-only RMS ratio calibration. These specifications are consistent with the research design, but the locally fitted coefficients and performance depend on the operator’s data and do not automatically reproduce the historical study.

Configuring both total-risk files selects the blend by default. Set `MOONLIT_RISK_PRIMARY=level` to retain the level estimate and compare the log branch. An existing single-file [5.3 setup](RANGE-RISK.md) still works. With no models configured, observed facts and eligible analyst evidence remain available.


### Migrating locally fitted 5.4.1 artifacts

The public 5.4.1 refit utility used an arithmetic mean ratio, clipped standardized training inputs, and daily rather than month-end 63-session training origins. Version 5.4.2 aligns these methods with the research specification. The runtime prediction formula, equal blend, primary nine-input tracking selection, score-free behavior and existing artifact-loading contracts are unchanged. Refit artifacts generated by the former public utility into a new directory using the corrected command, then point the environment variables to the new files and record the new digest. Do not overwrite previously frozen forecasts or receipts. An independently verified pre-existing research-compatible model need not be refitted. The source does not include fitted research parameters.
