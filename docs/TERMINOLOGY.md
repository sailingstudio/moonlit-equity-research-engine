# Moonlit terminology and compatibility

**Moonlit Equity Research Engine** is the full product name. Use **Moonlit** after the first mention. **Sailing Studio** is the software development brand and product attribution. See [license scope](../LICENSE-SCOPE.md).

## Plain-language financial names

| User-facing term | Precisely what the term means | Not equivalent to |
|---|---|---|
| Market evidence | A collection of independently interpretable financial/market observations. Entry review, Downside review and Upside review change presentation only. | Entry signal, decision or trade instruction |
| Price position | Distance below the trailing 126-close high, plus RSI and historical returns. The high includes the latest completed adjusted close. | Intrinsic-value discount, maximum drawdown over a path, upside target or expected return |
| Price recovery | Observed signs of absolute and matching benchmark-relative 20-close returns (A–D), and an eligible date-bounded price episode classification. | Recovery confidence, probability of rebound, buy signal, or confirmation of a future recovery |
| Historical price risk | Six historical risk measures. The observed R1–R4 risk band is the worse of the maximum 20-close drawdown and annualized downside RMS bands. | Safety rating, credit rating, future volatility or probability of loss |
| Market & industry | Matched-date stock return minus SPY or a specifically mapped sector/industry ETF return. | Causal company-specific performance, residual alpha, or an extra independent vote for the stock return |
| Financial health | Eight annual accounting checks using disclosed fixed anchors for eligible nonfinancial operating companies; separate dated filing evidence may add business context. | Sector-normalized creditworthiness, total company quality, future earnings or price recommendation |
| Relative valuation | Matched current provider trailing/estimated forward P/E references and separately reconstructed reported-earnings history. | Intrinsic value or a price target; trailing and forward P/E are not interchangeable |
| Price & volume | Dated price and volume observations and the same core market calculations as Market evidence. | Trade signals or a forecast |
| Data Spine | Moonlit’s data provenance and freshness layer: identity, exact completed session, source retrieval, adjustment basis, source coverage and unavailable inputs. | Independent authentication of vendor truth, point-in-time vintage assurance or real-time coverage |
| Evidence Passport | Moonlit’s versioned export of exact recorded observations, method and source manifests, generation, coverage, context views and unsigned SHA-256 integrity digests. | A signed certificate, independent validation, or assurance the recorded measurements are correct |
| Numeric claim check | An exact typed comparison against an already obtained Evidence Passport. | General natural-language fact checking, independent vendor verification or investment advice |

The measurements are separate descriptions, not statistically independent factors. The A–D recovery categories indicate return signs, not ordinal quality ratings. The last 20 closes contain 19 return intervals. Five simple return intervals need six closes. Maximum drawdown is a historical peak-to-subsequent-trough loss, not automatically the depth below the trailing high at the latest close. Excess return and operating margin change are percentage-point differences; percentage changes and annualized risk fractions have distinct units. See [methodology](METHODOLOGY.md).

Use “observed,” “historical,” “current as of the completed session,” or “reported for the annual fiscal period” when appropriate. A provider forward P/E uses a provider earnings estimate: make that basis explicit rather than implying Moonlit forecasts the earnings. A retrospective cohort frequency is a descriptive historical frequency, not per-security forecast probability. Missing, stale, not applicable or unsupported evidence is not zero, negative proof or a signal to buy/sell. For a numerical comparison, `supported` or `refuted` refers only to the exact recorded value and predicate.

## Technical compatibility: deliberate exceptions

Human-readable names can be changed without rewriting the numerical or historical record. Data Spine and Evidence Passport are current named features; plain-language explanations may refer to data provenance or an evidence record. The following strings are legacy **machine** identifiers, exact contract tokens or historical names; they may still appear in serialized receipts, versioned schema checks, fixtures, code, migration records and literal API examples. They should not be used as product headings, navigation labels or marketing claims.

- Evidence schema `second-gate-evidence-v4`, market method `second-gate-market-v2-completed-prefix`, observed risk method `second-gate-observed-risk-v2-inclusive-boundary` and registry `second-gate-factor-registry-v2`; older v2/v3 receipts retain their original schemas, values, digests and source paths.
- Serialized fields such as `data_spine`, `second_gate_market`, `passport_bundle`, and the lane keys `dislocation`, `repair`, `risk`, `relative`, `valuation`, `business` and `change`; the fields map to plain-language reporting labels. The context IDs remain `entry`, `downside`, `upside`.
- Stable package/CLI names `moonlit-evidence-sdk`, `moonlit_sdk`, `moonlit`, `moonlit-mcp`; agent tool identifiers `moonlit_demo`, `moonlit_metric_specs`, `moonlit_audit_claim`, `moonlit_read_security` and the read route `GET /api/research/{ticker}/timing`. Keep exact tokens in runnable examples, not renamed approximations.
- Historical display terms, metric IDs, threshold bases and version labels are provenance, not active branding.

Canonical implementation modules now use descriptive names: `src.research_evidence`, `src.market_evidence`, `src.evidence_registry` and `server.research_evidence_service`. The previous four Python import paths remain compatibility aliases to those same modules. The SDK recognizes the previous selected-source path set and the current set; neither can certify the other checkout. Archived receipts can retain offline unsigned integrity verification; exact source replay requires their original checkout and compatible verifier. Actual historical cohort data is not included.

Do not globally replace machine strings or historical evidence. Keep version identifiers, numeric semantics, threshold boundary rules, exact field types, dates, source basis and integrity verification unchanged when making a presentation-only revision. If a change affects a serialized contract or numerical/source-selection behavior, document and test its compatibility or use an explicit new version; never silently rewrite an original record to match current branding. Regenerate current fictional Evidence Passports against the new selected-source manifest when source paths or bytes change; keep original historical receipts intact. A historical receipt can still verify its original unsigned integrity without reproducing the current source checkout.

See [numeric claim checks](NUMERIC-CLAIMS.md), [agent integration](AGENT-INTEGRATION.md), [data rights](DATA-RIGHTS.md) and [release status](RELEASE-READINESS.md).
