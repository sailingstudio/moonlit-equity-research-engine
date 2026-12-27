# How selected analyst targets affect valuation

Open **Company & valuation** or request additional context in **Overview**. The fictional workbench uses four invented firms. For a live USD equity, the authorized detail request uses Yahoo Finance rating events when the provider supplies dated, firm-level targets. Coverage varies. Moonlit never substitutes the provider’s aggregate target for missing firm records.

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

## Analyst Intelligence (research reference)

The optional additional detail lane now exposes a broad recency-only consensus,
separate from the existing selected-institution balance. It uses the same
six-calendar-month age, 90-day half-life, 45% concentration, three-firm,
effective-count 2.5, 20% dispersion and directional leave-one-out safeguards.
The research-only, versioned exclusion registry is **disabled by default**.
No institutions or individuals are bundled in the public preference registry.
To opt in with a private local configuration, set
`MOONLIT_ENABLE_RESEARCH_EXCLUSIONS=1` and
`MOONLIT_RESEARCH_EXCLUSIONS_FILE` to an operator-owned JSON file outside the
repository before starting the local server. Example (fictional names only):

```json
{"version":"local-example-v1","enabled":true,"institutions":["Example Research LLC","Example Research"],"analysts":["Demo Researcher"]}
```

Include the exact verified aliases you wish to match, not speculative
substring matches. No remote or HTTP-provided paths are supported. Invalid or
missing enabled configuration withholds the research lane without changing
production valuation or guessing a preference. Remove the opt-in flag and
restart to restore broad coverage. A private Python caller may also supply a
versioned registry to the calculation function. The selected state and hash
are recorded; keep the local configuration private.
It is a preference, not a finding of inferior research or misconduct. Latest excluded or withdrawn targets do not revive older
calls. Unavailable individual analyst identity remains unknown. Excluded and otherwise withheld latest observations
are retained with zero weight and a reason for auditing. There is no separate sentiment
vote inferred from target-price premiums.

The half-premium reference is `P + 0.5 * (T - P)`, where P is the matched
completed-session native close and T is the eligible broad recency consensus.
A three-quarter premium reference is also available for sensitivity.
A retrospective research check found lower average absolute target-price error
for half-premium on a selected independent-stock cohort, but this transformation
preserves the ordering of target premiums and does not establish improved
investment decisions or future forecasting performance. It remains a conditional
same-listing research reference, not fair value. The provider does not reliably
supply an independently verified target currency/share basis; explicit
currency mismatches and targets predating the last split are rejected.
Do not treat the derived reference as a forecast or execute a trade from it.

The earnings lane reads the pinned yfinance earningsTrend module using the
existing bounded provider transport. The normalized public dataframes omit
fiscal dates, accounting methodology and currency, so the version-pinned adapter
reads those fields from its underlying response and fails closed if unavailable.
Each response carries structured `expectations.diagnostics` with a bounded
kind, message, missing metadata fields, and the explicit reason a next-FY
P/E is withheld. The adapter distinguishes an unavailable interface, typed
permission/rate/transient failures, an open request gate, response shape and
parse errors, and missing metadata. The pinned library may suppress an HTTP
error and return an empty response; that is identified as unclassified, not
fabricated into a known rate-limit or permission error. No alternative
endpoint is attempted.
Two positive comparable annual estimates with at least two contributors each
yield conditional same-provider FY0-to-FY1 growth. Explicit currency, accounting
basis and share-unit alignment are required for a verified EPS/price join.
The provider lookback fields are reported in a current response; they are not
independent historical snapshots. They are never backfilled as dated evidence
known at the completed market close. A missing or mismatched share unit
withholds the next-fiscal-year multiple. Current quote profiles contain no
trusted listing-share denominator for this join, so this lane deliberately
withholds the ratio in live production data, even when both currency labels
match. A provider share label alone is insufficient to identify an ADR ratio
or share-class denominator. The existing provider-forward P/E remains
separate and unaffected. Growth is not actual reported earnings.

Financial health and selected-firm valuation weights remain unchanged.
The [research verdict](RISK-VERDICT.md) identifies conflicting target and EPS evidence. Both the Human Gateway and the existing full-detail SDK/MCP
read return these exact observations under `valuation.analyst_intelligence`.
The Evidence Passport records the lane's own version and same-generation identity.
Public source identity v3 retains both analyst modules and supports verification of earlier receipts. No raw research archives or personal data are
distributed. The offline example is generated from fictional inputs.
