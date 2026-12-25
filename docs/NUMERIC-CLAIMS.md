# Evidence Passports and exact numeric claim checks

An Evidence Passport bundles versioned security observations, context briefs, method registry, source manifest and exact canonical JSON preimages. The SHA-256 digests and `verify_bundle` check consistency of the visible content and preimages, not identity or provider truth. Different detail selections may change the selected evidence ID without changing core observations.

A numeric claim check (serialized as a claim card) answers one typed question about **what an already obtained receipt records**.
It is not a general fact checker, valuation model, data-vendor authentication tool,
trade recommendation, forecast, or natural-language claim interpreter. It cannot
establish that a source is true merely because the package's unsigned SHA-256
integrity receipt is consistent. No provider calls, user data or holdings are
accepted by the audit adapter.

## Offline start

```sh
python -m moonlit_sdk claim-specs
python -m moonlit_sdk demo entry --json /tmp/demo-evidence.json
python -m moonlit_sdk audit-claim /tmp/demo-evidence.json \
  --ticker DEMO-A --as-of 2026-12-24 --metric depth126 --op ge \
  --threshold 0.20 --unit fraction --basis adj_close_peak126 \
  --json /tmp/demo-claim.json
python -m moonlit_sdk verify-claim /tmp/demo-evidence.json /tmp/demo-claim.json
```

This fictional teaching example merely tests a calculation on synthetic history.
`DEMO-A` is not a real security. Real cards require an existing authorized local
Moonlit Evidence Passport. See [agent integration](AGENT-INTEGRATION.md) for opt-in rules. The correct completed-session date must be specified explicitly;
`--as-of` is **not** a data-fetch request, live clock, or archived PIT data query.

Use the library directly from an AI workflow or notebook:

```python
from moonlit_sdk import audit_claim, Claim, verify_claim_card, load_demo

receipt = load_demo("entry")
assertion = Claim(ticker="DEMO-A", as_of="2026-12-24", metric_id="depth126",
                  operator="ge", threshold="0.20", unit="fraction",
                  basis="adj_close_peak126")
card = audit_claim(receipt, assertion)
print(card["status"], card["reason_code"])
print(verify_claim_card(card, receipt))
```

A mapping with the same exact fields is accepted. `reference` is optional only
for metrics that do not require a benchmark. `SPY` must be explicitly specified
for `spy_excess20` and `beta126`; a named industry-proxy assertion must explicitly
specify the observed proxy identifier. A different proxy is not interchangeable.
The exact machine-readable `claim-specs` registry lists units, basis tokens,
descriptions, and required detail.

## Decision semantics

- `supported`: the stored numeric token satisfies the typed assertion.
- `refuted`: the stored numeric token does not satisfy the typed assertion.
- `unknown`: metric, operator, unit, basis, source, requested date, referenced
  security/proxy, or observation is unavailable, unsupported or incompatible.
  Missing and unverifiable are **not** counterevidence.

Operators are `ge`, `gt`, `le`, `lt`, `eq`, and `ne`; compare a finite plain decimal
**string**, never a percent sign or fuzzy approximate expression. A 20% drawdown
is `0.20 fraction`; 5 percentage points of excess return is
`0.05 fraction_difference`; annualized 25% historical vol is
`0.25 annualized_fraction`. The exact stored number is compared without
rounding or tolerance. A threshold close to floating-point numerical boundary
therefore refers to the stored token, not mathematical certainty about raw bars.
The corrected v2 live categorical risk grade uses a separate inclusive 1e-12 threshold policy; an exact numeric card at a binary-rounding boundary does not adjudicate or infer an R grade. Both old and corrected market/risk method identities remain separate. The industry-excess consistency check allows only a small numerical tolerance
(1e-12 relative to magnitude); the threshold comparison itself uses none.

A malformed assertion is rejected (not a decision). A syntactically valid but
unsupported predicate returns `unknown` and a reason code. On invalid record
integrity `unknown` has no trusted IDs or observation. The CLI exit code 0 means
a card was emitted (even if refuted/unknown); clients must inspect `status`.
`verify-claim` reconstructs and byte-compares the card with its original verified
record, does not certify the underlying observation. Its exit code is a check
of consistency, not investment value.

## Scope

The adapter verifies the canonical original Evidence Passport preimages and reads the
**exact** numeric token, not UI rounded text or a new estimate. The output is
invariant across entry/downside/upside presentation for the same selected
receipt. A full versus core receipt can have a different selected evidence and
manifest ID, while core facts remain unchanged.

Only verified USD-listed equity snapshot semantics and supported versioned
market/risk/valuation bases are accepted. Required date must match reported
completed and expected session, `market_status=current` *at generation*, and
source receipt identities/retrieval timestamps must be coherent. Missing values
stay independent: lack of a SPY receipt does not erase the available adjusted
stock-path observation. A source may separately report a later partial daily
row than the completed metric cutoff; those are not silently treated as the same
observation. Named proxy evidence requires full detail and same-date receipt;
provider trailing and forward P/E assertions are only separate current matched
provider multiples, not independent EPS/ADR reconciliation, intrinsic value or
forecast. No filing/fundamental/subjective/"cheap"/"good timing" assertions are
supported in v1. R grades and recovery labels are not numeric predicates.

A compact output contains the typed assertion, verdict/reason, exact stored value
and field pointer if observed, explicit metric basis/version, original receipt
IDs, research generation, data mode, and limited source receipt pointers/times.
It does not copy arbitrary provider notes, file paths, raw price arrays, user
records, or the entire Evidence Passport. Its own unsigned `card_id` digest detects
accidental alteration only when reconstructed against the original Evidence Passport. A
new self-consistent but incorrect receipt can still be hashed and can still
support a numerical predicate. This is demonstrated in adversarial tests;
independent source verification and raw-input formula replay remain separate.
Preserve the full receipt privately for later verification. Do not equate this
compact card with an independently authenticated data archive.

### Fictional source roles and historical cards

The complete fictional showcase uses eight distinctly labeled generated input
receipts. Numeric claims select the exact applicable stock, market-reference,
industry-reference or same-session company-profile role. A generated input is
not an available provider receipt; missing, ambiguous or mismatched roles
remain unknown. The four earlier teaching examples preserve their original
aggregate fictional receipt behavior only for their exact integrity-checked
evidence identities. The original 0.4.3 showcase's unknown cards also retain
their original reconstruction behavior; the corrected showcase has a new
evidence identity because its recorded sources are more specific. Numerical
measurements and the existing claim schema are unchanged. Retain the original
passport to reconstruct a previously issued card.

## Research test, not a feature claim

This adapter is a small implementation hypothesis: perhaps structured claims
reduce accidental metric/unit/date drift compared with AI doing the same work
through generic data tools. The hypothesis still requires a paired blind test
against AI using the identical specification, input data, and generic notebook.
Compare critical factual errors, valid-case coverage, appropriate abstention,
independent verification time and cost. A deterministic method bug is not safer
than an AI mistake merely because the answer is repeatable. No unique alpha or
investment edge is claimed.

Exact API identifiers, such as `passport_bundle`, and the current `second-gate-evidence-v4` schema identifier remain compatibility terms, not user-facing labels. See the [terminology guide](TERMINOLOGY.md).

Historical v2/v3 receipts can be checked for their original unsigned integrity without relabeling them. Their historical source-file allowlist and original method implementation belong to the corresponding earlier source version; a current v4 source-root verification is not a historical source reproduction. Exact v4 industry claims require the versioned 20-close matched-proxy method.
