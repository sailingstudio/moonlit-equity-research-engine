# Moonlit 5.5 · What did the close leave out?

A stock can open and close at $100 every day. With highs of $101 and lows of $99 the annualized range measure is about 19%. Change the extremes to $104 and $96 and it reaches 76%. The endpoints alone record no movement. The highs and lows tell us how far the price travelled, although the order of those movements is unknown.

## Start with a fictional stock

From the source root, using Python 3.12, run `python -m moonlit_sdk demo showcase`. The bundled example works without a provider account or fitted models. For the charts, [open the local workbench](COMMUNITY-QUICKSTART.md) and select the complete fictional example. The overview gives the research verdict. **Market & risk** shows the matched daily measurements and stabilization history.

With the [local Python dependencies](RISK-VERDICT.md) installed, use a new output directory for this reproducible experiment.

```sh
python -m scripts.demo_risk_verdict --scenarios
python -m scripts.fit_risk_models --demo --validate-from 2023 --output /tmp/moonlit-example-55
python -m json.tool /tmp/moonlit-example-55/validation.json
python -m pytest -q tests/test_research_integration.py
```

The first command reproduces the $100 example above. The archived fictional workbench stock uses equal daily opens, highs, lows and closes, so its two within-day measures are zero even as prices change between days. The command then shows five cases.

| Fictional case | Expected reading |
|---|---|
| No local model | R2 remains visible without a forecast. |
| Both branches | The two estimates fall on opposite sides of their reference. |
| Missing log branch | The level estimate appears with a fallback warning. |
| First entry in this window | Zero previous entries in 63 sessions. |
| Repeat entry | One previous entry and a caution. The grade remains R2. |

The last two cases give the interpreter controlled state histories. They produce no new passport. Keep generated examples separate from real security research.

## How the evidence works together

The SDK's [interpreter](../moonlit_sdk/verdict.py) produces the headline, dated evidence, warnings and explanation for the active brief. The watchlist saves a compact core summary when the user enables local history. Additional company or industry evidence can qualify a full verdict. A saved observation behind the current session cannot supply a current watchlist verdict.

| New information | How to read it |
|---|---|
| A stock begins to stabilize | Count consecutive sessions in the easing or stable states. A transition between these states continues the same spell. |
| The stock returns to stabilization | Count transitions from outside to inside during the previous 63 sessions, excluding today. Missing states make the count unknown. Both endpoints of each transition must be known. A left-censored run gives a lower bound. |
| A recent rebound coexists with elevated downside risk | Show both. A change in the path description cannot cancel an observed loss. R1–R4 still follow the reconciled drawdown and downside thresholds. |
| Two estimates straddle the trailing mean | Report their disagreement even if the average looks ordinary. Both consume the same daily prices. Their agreement earns no extra points. |
| A valuation changes when analyst targets are omitted | Flag the dependency. Price movement leaves the annual financial-health checks unchanged. |

These are stock observations. The existing matched entry experiment retains its own later repair trigger. Stabilization frequency gives no estimate of return direction. A repeated observation may come from another decline in the same security.

## Compare methods on matched data

For daily high, low, open and close, form two series, log(H/L) and absolute log(C/O). Apply the same transformation to each over 5, 21 and 63 complete sessions.

```text
measure = sqrt(252 * mean(x²) / (4 * log(2)))
```

The display uses the same session grid and withholds a window containing invalid observations. These descriptive quantities are available without a forecast. Refit both models to study predictive differences. Removing a contribution from an already fitted regression answers a different question.

The six-method comparison uses the historical mean, the endpoint substitution with 24 inputs, the nested 15-input fit, the 24-input level fit, the calibrated log-six and their equal blend. The smaller fit drops the seven market fields, drawdown and jump. The endpoint fit changes three range fields and retains the common day-move input. The log branch reuses six level inputs. The blend still has 24 distinct predictors.

Use the [authorized CSV format](RISK-VERDICT.md#fit-on-authorized-data), including separate training and check tickers. Choose the dates and stock lists before looking at outcomes. For example, with sufficient history and a new directory, run

```sh
export FIT="$HOME/moonlit-models/comparison-55"
python -m scripts.fit_risk_models --csv "$HOME/authorized-bars.csv" \
  --cutoff 2026-01-02 --validate-from 2023 --output "$FIT"
export MOONLIT_RISK_MODEL="$FIT/level.json"
export MOONLIT_RISK_CHALLENGER="$FIT/blend.json"
export MOONLIT_RISK_PRIMARY=24plus6
export MOONLIT_RISK_VALIDATION="$FIT/validation.json"
```

Restart the local workbench with those settings. Open **Evidence & validation** on a qualifying security. The v2 report must match the installed blend, underlying level file, training cutoff and observation date. The [v1 report](RANGE-RISK.md#inspect-historical-model-validation) remains available for the level-only workflow. A fallback cannot claim blend results.

For each test year, fit on training stocks whose full 21-session outcomes matured before January 1. Each annual fit needs at least 252 distinct mature training dates. Score the same eligible stock-dates for every method, averaging within dates before weighting dates equally. Training-universe and held-out results stay separate. Open **Coverage and exclusions** to see how many supplied rows in each group were omitted, including immature outcomes and incomplete inputs. Absent rows are outside these totals. Missing check stocks mean no independent stock comparison. A report describes the historical fitting procedure. The final coefficients do not generate the historical results.

RMSE penalizes large misses, MAE describes average absolute error and signed bias measures systematic under- or overestimation. Normalized QLIKE is u − log(u) − 1, with u equal to squared realized volatility divided by squared forecast volatility, flooring both variances at 1e−8. Signed differences compare the first method with the second. Below 378 dates the interval is withheld. Otherwise 5,000 paired circular resamples use 63- and 126-date blocks. Overlap, selection and the choice of sample affect these retrospective comparisons.

## Revisit a forecast

If local evidence storage is appropriate, export a new Evidence Passport from the workbench before the outcome. Keep the original bytes and date under your own control. With a local CSV containing ticker, date and Adj Close on a consistent corporate-action basis, run

```sh
python -m scripts.check_forecast /path/to/passport.json \
  --csv /path/to/adjusted-closes.csv --as-of 2026-12-24
```

Use the last completed exchange date. The checker verifies the receipt, then requires the origin close and exactly the next 21 exchange closes. It reports pending or incomplete observations without compressing missing sessions. The outcome is the annualized sample standard deviation of those 21 simple returns. The checker reports one outcome at a time and never changes the source file. The user is responsible for matching the listing and verifying price history. A local digest cannot establish a timestamp or independent forward validation.

## Research and compatibility

Cite the release you ran for software results. For the historical forecasts, cite the relevant study and the archived data. Both studies draw on the same research sample and share some analyses and figures.

- **Software** · Sailing Studio (2026). [Moonlit Equity Research Engine v5.5.0](https://github.com/sailingstudio/moonlit-equity-research-engine/releases/tag/v5.5.0). [Citation metadata](../CITATION.cff).
- **Model study** · Wong, A. (2026). [Dissecting an Equity Volatility Forecasting Model: Predictive Information, Cross-Stock Pooling and Model Parsimony](https://doi.org/10.5281/zenodo.25723946). Zenodo preprint, version 1.0.
- **Price study** · Wong, A. (2026). *Beyond the Open and Close: High–Low Price Ranges and 21-Session Equity Volatility Forecasts*. Working paper submitted to SSRN.
- **Dataset** · Wong, A. (2026). [Heritage 300: Data and Replication Materials for Equity Volatility Forecasting](https://doi.org/10.5281/zenodo.25722438). Zenodo, version 1.0. Start with the archive’s `README.txt` and `verify_archives.py` to check the price and research files.

The matched price comparison follows Alan Wong, *Beyond the Open and Close*, §4. The nested benchmark, pooling and forecast comparison follow Wong, *Dissecting an Equity Volatility Forecasting Model*, §§5–8 and Appendix A. The signed error and variance loss can favor different methods. The historical results do not establish that 15 and 24 inputs are equivalent. The recurrence check extends the question of how much additional evidence a repeated observation supplies.

New calculations produce new evidence IDs. Earlier source identities and their original verdicts remain verifiable. A source comparison requires the corresponding checkout. See [calculation code](../src/path_evidence.py), [evaluation code](../scripts/validate_forecasts.py) and [integration tests](../tests/test_research_integration.py).
