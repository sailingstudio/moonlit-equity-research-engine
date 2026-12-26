# Historical Patterns · local conditional event studies

Explore the distribution of outcomes that followed specified market conditions: fixed-peak decline, observed lifecycle stage, recent risk band, weak rebound and industry-relative return. Select 21, 63 or 126 completed sessions. The event explorer shows individual indexed close paths, terminal returns, worst loss from the signal close and peak-to-trough loss. The historical comparison excludes the requested ticker for all-equity and same-industry studies; the own-stock view excludes its episode observed at the effective cutoff, if any.

![Actual fictional event-study result; no market data.](media/historical-patterns.png)

## Data: bring your own authorized history

The Workbench's generated example is calculated from deterministic fictional prices. Real historical studies require a local dataset explicitly configured by its operator. No Yahoo Finance history, historic cohort, licensed data, or model weights are bundled. This feature does not download prices; use your own authorized data with the appropriate rights. The existing first-use market-data workflow is unchanged.

Provide a UTF-8 CSV with these required columns (optionally include both `spy_open` and `industry_open` for [matched entry experiments](STRATEGY-LAB.md)):

```text
date,ticker,industry,Open,High,Low,Close,Adj Close,Volume,spy,industry_close
```

- `date`: ISO exchange session; completed daily observations on XNYS only, no intraday rows. `ticker` and `industry`: stable uppercase symbols; industry is the reference ETF or explicitly designated series, not a sector name. Keep one stable assignment per security. The historical dataset represents supplied membership, not proof of point-in-time inclusion.
- Native USD OHLCV and provider-adjusted closing prices; no replacement for missing fields. `spy` is the matched adjusted market close; `industry_close` the adjusted close of the named reference. Same date and reference must agree across rows. Do not mix currency, splits, adjustments, company identities or vendor vintages.
- Include sufficient earlier history for the 253-session lifecycle eligibility and preceding liquidity. Leave absent or invalid rows blank; the calendar preserves missing sessions. The importer refuses inconsistent references, duplicate security dates and off-calendar observations.

From the source checkout after installing the engine dependencies, use new paths (existing datasets are not overwritten):

```bash
python -m scripts.historical_patterns build /path/authorized-bars.csv /path/events.sqlite3 \
  --source-label 'Dated authorized local data' --as-of 2026-12-24 \
  --signal-start 2017-01-01 --acknowledge-data-rights
export MOONLIT_EVENT_DATASET=/path/events.sqlite3
```

Restart the local server. The path is never selected by a web request. The database is opened read-only, with local loopback protections; do not expose the Workbench publicly. Retain the source CSV and the original dataset file privately, together with the emitted manifest. The source and dataset SHA-256, calculation-source hashes, versions, dates, universe fingerprint and coverage are included in study exports. The dataset may be much smaller than the original input; the saved database is not a full raw-price archive. Rebuild on a different file for a new snapshot.

## Reproduction and AI-assisted research

The same query runs through the Workbench and the local command line without any provider requests. For example:

```bash
python -m scripts.historical_patterns query /path/events.sqlite3 AMKR \
  --as-of 2026-12-24 --scope same_industry --depth 40 --state retest \
  --risk R4 --horizon 63 --weak-rebound --negative-industry
```

The returned JSON includes the exact filter, effective cutoff, immutable dataset digest, study identifier, aggregate statistics and one page of event records with indexed paths. Export subsequent pages separately, keeping their study ID. The API is local Workbench-only; the existing SDK/MCP schema is unchanged. An authorized AI agent with local file/command access can run the exact same CLI. No agent can use it to automatically access a private dataset by guessing a remote path.

## Calculation and interpretation

1. Apply the same chronological lifecycle replay and corrected observed risk band as the current engine; no future data define stages or peak/low. Require valid native bars, 253 consecutive usable sessions, prior traded-dollar liquidity and matched market comparisons. The rolling 126-close peak and the episode's fixed peak remain separate.
2. A condition is applied to observed active episodes. Select the **first matching session** per ticker/episode *before* assessing outcome availability. Never replace an immature or missing outcome with a later matching event. Restrict results to the earlier of the requested cutoff and dataset cutoff. Exclude missing future stock bars; if negative industry-relative return is requested, require a valid matched industry horizon. Missing benchmark outcomes otherwise remain null with their own denominators.
3. Terminal return is adjusted close at the future horizon divided by the signal close, minus 1. Worst from initial close is the minimum path return relative to that close (includes day zero); peak-to-trough is the largest chronological loss along that path. These are observational close-to-close returns, not trade simulations. Histograms use fixed bins and include the tails. Report distinct securities/dates and excluded/immature events.
4. If at least 20 events and eight quarterly clusters exist, present fixed-seed 1,000 whole-quarter cluster resamples of the median and fraction positive as descriptive intervals. This preserves intra-quarter dependence, not all time or cross-sectional dependence. No confidence in prospective return prediction is implied.

The user may explore filters, but selection after observing current market conditions is exploratory. Results can be sparse, regime-dependent, surviving-company biased, and incomparable across snapshots or vendor vintages. Do not infer a future probability, causal relationship or investment advantage from a historical event frequency. The study record is separate from the live Evidence Passport; dataset digest ensures reproducible identity, not independent data authenticity or predictive validity.
