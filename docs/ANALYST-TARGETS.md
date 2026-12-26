# How selected analyst targets affect valuation

Open **Company & valuation** or request additional context in **Market evidence**. The fictional workbench uses four invented firms. For a live USD equity, the authorized detail request uses Yahoo Finance rating events when the provider supplies dated, firm-level targets. Coverage varies. Moonlit never substitutes the provider’s aggregate target for missing firm records.

## Reading the result

A selected target is a weighted mean of published opinions on the same listing. Firms can have different target horizons. The price gap is target divided by the completed-session close, minus one. The gap is neither an expected return nor an estimate of intrinsic value.

The assessment combines four directional comparisons. Each contributes its weight times +1, 0 or −1. A multiple below its reference contributes positively. A target above the close contributes positively.

| Reference | Weight | Positive / negative threshold |
| --- | ---: | --- |
| Selected analyst target | 40% | At least 10% above / below the close |
| Historical trailing P/E | 30% | Existing below / above history bands |
| Peer trailing P/E | 15% | Existing below / above peer bands |
| Peer forward P/E | 15% | Existing below / above peer bands |

Missing or unreliable comparisons contribute zero and reduce coverage. Their weights are never transferred. Below 55% coverage the assessment is withheld. With sufficient coverage a balance of at least +0.25 is supportive, at most −0.25 is stretched, otherwise mixed. These thresholds express a research policy. Historical performance has not been established.

For example, neutral P/E comparisons and a qualifying target 14% above the close give +0.40. Removing that target leaves a mixed reading at 60% coverage. With no P/E evidence, the target alone covers only 40%, so no conclusion is issued. An incomplete annual review takes precedence. Weak checks or accounting flags stay visible even when the target is attractive. Annual cash flow, debt and profitability scores cannot be revised by an analyst opinion.

## Selecting and weighting events

1. Use only a verified USD listing, a matched closing price and a dated event known by that close. The adapter interprets an unmarked target in the listing currency and excludes an explicit currency mismatch. A stock split invalidates earlier calls, including same-day calls whose basis is unclear. Incomplete split history disables the comparison.
2. Match exact normalized firm aliases from [the policy](../src/analyst_targets.py). Keep one latest report per firm. Conflicting same-day calls, withdrawals and invalid latest prices block that firm. An earlier target cannot silently replace one of these.
3. Drop events older than six calendar months. Multiply the configured firm preference by 2 raised to the power −age in days / 90. A 90-day-old call has half its initial weight. Equal-date priors of 1.25 for JPMorgan, Goldman Sachs and the Bernstein research family and 0.75 for Wells Fargo and Jefferies are editable preferences. They do not measure research quality. The Bernstein aliases share one cap by policy.
4. Normalize and redistribute excess weight until every firm is at or below 45%. Require three firms, at least one update within 90 days and effective firm count 1 / Σw² of at least 2.5. If weighted mean absolute deviation exceeds 20% of the mean, the estimate has no vote. For a directional vote, also require that removing any one firm and renormalizing the remaining weights cannot reverse the direction or bring the target to the close.
5. The chart reconstructs the previous five calendar month ends and the current session from the event feed available today. The current point may be a partial month. An earlier point is in its then-current share units. Corporate actions, coverage changes and vendor revisions can affect comparisons. Never treat this reconstruction as an archived point-in-time forecast series.

## Documented analyst adjustments

The default profile set is empty. To override weights locally, pass a policy and profiles to the Python functions, or edit the corresponding source constants in a private checkout. A source change changes the recorded source identity. The following example uses only invented data.

```python
from src.analyst_targets import consensus

policy = {"Example Research": (1.0, ("Example Co",)),
          "Demo Markets": (1.0, ()), "Sample Securities": (1.0, ())}
profiles = {("Example Research", "Demo Analyst"): {
    "source": "Fictional research record and biography",
    "from": "2026-01-01", "through": "2026-12-31",
    "record": "documented", "relevant_training": True}}
events = [
    dict(firm="Example Research", date="2026-11-12", currency="USD", target=108,
         analyst="Demo Analyst", conviction="high", conviction_source="Fictional signed note"),
    dict(firm="Demo Markets", date="2026-11-02", currency="USD", target=100),
    dict(firm="Sample Securities", date="2026-10-12", currency="USD", target=105)]
print(consensus(events, "2026-11-30", policy=policy, profiles=profiles))
```

Profiles match the firm and exact analyst name and require a source and validity dates covering publication. An operator can assign 1.10 for a documented record or 0.95 for a limited record, and a 1.02 adjustment for verified relevant training. Explicitly sourced high or low conviction adjusts by 1.05 or 0.95. Do not infer conviction from price gaps or grades. Unverified or absent inputs default to 1.00. The adapter does not invent biographies, infer individual ability from school names, or infer conviction from firm reputation. These small, optional priors are uncalibrated. Inspect the selected rows, factors, source, retrieval date and sensitivity in the Evidence Passport. Keep private profiles and their exported records private.
