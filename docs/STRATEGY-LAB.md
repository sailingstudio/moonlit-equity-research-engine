# Research Laboratory · matched entry timing experiments

Historical Patterns asks what happened after a defined episode. The **Entry timing lab** uses the same first qualifying event per security/episode and the same maturity cutoff to compare three frozen entry policies. It is an exploratory independent-event experiment, not a portfolio backtest, advice, an automatic decision engine or a recommendation.

![Actual fictional entry experiment policy comparison. Generated histories only; not a market backtest.](media/entry-lab.png)

## Fixed design

- Start at the close of the observed signal session with equal independent cash for each event and each policy; cash earns 0%. All positions exit at the adjusted close of session `h` (21, 63 or 126 completed XNYS intervals after the signal). No interim portfolio rebalancing, compounding of overlapping events or sizing optimization is modeled.
- Immediate: submit the hypothetical entry at the signal's close, execute at session 1's adjusted open.
- Wait five sessions: execute at session 6's adjusted open, with no additional discretionary condition.
- Wait for recovery: examine completed closes at sessions 1–20 (only before the terminal session). First observed early or confirmed relative recovery (lifecycle state 6/7) and R1–R3 triggers entry at the next open. Missing/unavailable observations do not create a trigger; if none occurs, stay in cash. This compares the specified policy, not all possible forms of waiting.
- Transaction costs are editable (0–100 bps per side). Default 25 bps. For a traded event, net terminal return = `(exit adjusted close / entry adjusted open) × (1 − one-way cost) / (1 + one-way cost) − 1`. Uninvested cash events return zero and remain in the denominator. This avoids conditioning on eventual successful entry.
- Adjusted open uses the validated native open multiplied by that session's adjusted-close/native-close ratio; this is the same price basis as the completed adjusted close, including provider adjustments, not the actual historic broker fill. Missing dates, invalid required prices or incompatible schema suppress the entire paired comparison, not only one policy. Slippage is approximated by the proportional fee; actual intraday range/market impact, capacity, tax, cash yield and explicit dividend cash-flow timing/reinvestment transactions are not modeled.

For matched benchmarks, supply both additional optional adjusted opening reference columns (`spy_open`, `industry_open`) described below. An equal starting cash buy-and-hold SPY and designated industry reference enters the same next-session open, exits the same terminal close and pays the same proportional fees. Each policy's mean paired benchmark excess has a separately disclosed matched denominator; missing reference prices remain unavailable. These are execution-matched contextual baselines, not risk-matched portfolio benchmarks.

## Dataset preparation and reproducibility

Use the local authorized OHLCV CSV and [Historical Patterns builder](HISTORICAL-PATTERNS.md). New builds retain valid adjusted opening quotes (schema 3); older schema 1 adjusted-close datasets remain usable for historical observations but cannot simulate next-open execution. Schema 2 retains stock opening prices but no reference opening series; stock comparisons work, benchmark excess is withheld. Rebuild to a new path; no prior database is overwritten. For matched reference execution, add `spy_open` and `industry_open` (both or neither), the valid provider-adjusted opening prices corresponding to the same-date `spy` and `industry_close`; their identities, native/adjusted basis and currency must match. A real licensed source is the user's responsibility. Blank reference rows stay missing. The generated fictional workbench has synthetic stock and reference openings; no real data or trained model weights are bundled.

```bash
python -m scripts.historical_patterns build /path/authorized-bars.csv /path/events-v3.sqlite3 \
  --source-label 'Dated authorized local data' --as-of 2026-12-24 \
  --signal-start 2017-01-01 --acknowledge-data-rights
export MOONLIT_EVENT_DATASET=/path/events-v3.sqlite3

python -m scripts.historical_patterns experiment /path/events-v3.sqlite3 AMKR \
  --as-of 2026-12-24 --scope same_industry --depth 40 --state retest \
  --risk R4 --horizon 63 --weak-rebound --negative-industry --cost-bps 25
```

The local Workbench and CLI call the same engine. The export records the dataset SHA-256, calculation-source hash, frozen execution rules, study/experiment IDs, sample coverage, exact filters, fees, results and this page's event paths. Export subsequent pages separately. No private histories become part of the live Evidence Passport or the existing SDK/MCP tools, and no new provider fetches occur. An authorized AI agent with local file/command access can reproduce the CLI query.

## What the outputs do and do not show

Report event count, paired execution coverage, entered/cash count, mean/median/p10/p90 terminal returns, positive frequency, worst loss from starting cash, mean and frequency of peak-to-trough declines, and an indexed **mean independent event-budget path**. The path is not a strategy NAV: events may overlap and event allocation is not a capital-constrained calendar portfolio. Interim net risk marks use the initial cash budget, the execution fee, completed close marks and the common exit fee; they are not intraday maximum losses. Different exposure durations explain part of differences; a lower mean drawdown from staying cash does not establish a superior risk-adjusted policy. No Sharpe ratio or annualized portfolio return is fabricated for event observations.

Compare paired mean and median policy differences against immediate entry, and the historical win frequency. For at least 20 paired events/eight quarters, 5,000 fixed-seed calendar-quarter cluster resamples retain events within quarters; intervals are descriptive retrospective differences, not prediction intervals or multiple-testing-adjusted discoveries. Fixed chronological sensitivity groups (before 2020, 2020–2022, 2023 onward) prevent mixing periods, but the project's historical data have already been explored. No independent new date holdout has occurred. Users may change hypotheses; subsequent inspection remains exploratory. Keep all results, including unsuccessful trials.

There is no trading route, no brokerage connection, no portfolio recommendation and no change to the live mathematical verdict. The model's optional volatility validation is a distinct capability; this experiment does not validate the experimental return classifier or create a forecast.
