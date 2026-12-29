# Research workbench presentation

The five research sections are **Overview**, **Market & risk**, **Historical patterns**, **Company & valuation**, and **Evidence & validation**. They share one dated security snapshot. Entry, Downside and Upside change the reading context, not the calculation. The Watchlist remains a user-defined list; no holdings or trades are required.

![Actual fictional workbench: chronological drawdown and current recovery matrix.](media/market-structure.png)

## Display contract

The [5.5 verdict](RESEARCH-55.md) adds matched price measurements to the portable current and prior observations. Whole-record digests change when these fields are present.

The additive `market_presentation` workbench field is separate from the existing portable Evidence Passport. Its `workbench-presentation-v1` envelope binds the ticker, completed date and generation. `market-timeline-v1` carries at most 252 chronological rows from the same existing lifecycle replay, with adjusted close, rolling-high depth, fixed-episode state, 20-close absolute and benchmark-relative returns and quadrant. Missing or censored observations remain unavailable. A past display is reconstructed from the presently supplied data, not a contemporaneously archived vendor vintage. It must not be interpreted as a backtest.

`risk-explanation-v1` is available only for a valid local model. It includes the 24 raw features, clipped standardized values, coefficients and additive contributions from the same estimation call. The browser checks the date, model digest and group sums against the outlook in the original evidence. It does not fit or replicate the model. The waterfall compares the intercept and contributions with the estimate, not the historical baseline. The empirical range is not a guaranteed prediction interval. No weights or historical reference dataset come bundled with the production engine.

Date or generation mismatch suppresses the new presentation. Existing SDK and MCP tools retain their names and mathematical thresholds. Updated examples carry new evidence identifiers and source checksums. The offline example has actual arithmetic on fictional generated inputs and intentionally has no trained real-market estimate. The human-facing display extension does not imply a new predictive method or claim verification format.

[Historical Patterns](HISTORICAL-PATTERNS.md) runs reproducible conditional studies on explicitly configured local data; the fictional workbench has generated research histories. Company & valuation includes an adjustable earnings × multiple sensitivity matrix, not an intrinsic valuation or price target. Evidence & validation displays an optional locally generated [model-validation report](RANGE-RISK.md), matched to the current model digest and cutoff. Historical Patterns also contains an independent [Entry timing lab](STRATEGY-LAB.md) for frozen matched-event budgets, next-open executions and editable cost assumptions. No portfolio backtest, prospective validation or allocation decision is implied by these features.

See [instrument-led visual design](WORKBENCH-DESIGN.md) for scope and presentation semantics.
