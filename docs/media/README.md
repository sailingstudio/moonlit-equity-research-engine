# README visuals

The [Moonlit header](intro/moonlit.png) is Sailing Studio’s approved 6400 × 2000 artwork. See [Trademarks and artwork](../../TRADEMARKS.md) for terms of use.

The [wide](intro/workbench.png) and [compact](intro/workbench-compact.png) captures show the Moonlit 5.5 workbench through the verdict. Both use the bundled fictional DEMO-E example. The browser viewports were 1230 and 558 CSS pixels wide, respectively, at double resolution.

## Research figures

Both experiments use synthetic inputs. The compact figures use the same values as the wide versions.

1. **[Daily range](intro/range.svg)** · Hold the open and close at 100. Repeat a low and high of 99 and 101 for 21 sessions, then repeat with 96 and 104. With identical days, the [annualized measure](../../src/path_evidence.py) simplifies to `ln(high / low) × sqrt(252 / (4 × ln(2)))`. The values round to 19.1% and 76.3%.
2. **[Model pairs](intro/models.svg)** · Fix the annualized reference at 30%. The equal-weight means of 28% and 38%, and of 32% and 34%, both equal 33%. Only the first pair falls on opposite sides of the reference.

Run the [corresponding tests](../../tests/test_research_integration.py) from the repository root with the development dependencies installed.

```sh
python -m pytest tests/test_research_integration.py \
  -k 'same_endpoints_different_daily_ranges or equal_blend_preserves_component_disagreement'
```

## Workbench archive

The 5.2.0 and 5.3.0 captures below use generated market, company, analyst and event-study inputs.

| Asset | Capture |
| --- | --- |
| market-evidence.png | 1440 × 1000 desktop overview, after computing the generated default event study. Ordinary offline mode, no model estimate. |
| market-structure.png | Chronological lifecycle and recovery matrix from the same generated input. |
| historical-patterns.png | Generated conditional outcomes and interim downside. |
| entry-lab.png | Generated matched-event policy comparison, identical fees and exit horizon. |
| financial-health.png | Annual financial health and eight generated checks. |
| relative-valuation.png | Fictional peer and reconstructed historical multiples. |
| analyst-targets.png | Fictional monthly target reconstructions and the four contributing firms, not real analyst opinions. |
| risk-intelligence.png | A separately trained, completely fictional test model showing the optional 21-session estimate, empirical error range and additive grouped contributions. Not the default offline result. |
| mobile-preview.png | 390 × 844 responsive overview featuring the same generated test model. |
| data-spine.png | Generated source statuses, dates and price basis; no market source is connected. |

Reproduce the ordinary offline example through `scripts/qa_offline_preview.py`; reproduce the generated test model through `scripts/qa_model_validation.py`. The screens illustrate calculation and presentation, not future performance or market data rights. Device scale 1, bundled fonts, local browser.

- `moonlit-brand.png`: Sailing Studio promotional layout using owner-supplied original lunar visual and Manrope type; source `moonlit-brand.html`, background `moonlit-brand-background.jpg`. The graphic is a code-assembled brand composition, not a purported screenshot. Reserved brand artwork; not part of the Apache software license.
- `evidence-flow.svg`: Original explanatory diagram, not a deployment topology or prediction.
- The in-app decorative moon is an original vector illustration in `web/src/standalone/assets/moonlit-orb.svg`.

See [license scope](../../LICENSE-SCOPE.md), [brand guidance](../../TRADEMARKS.md), and [data rights](../DATA-RIGHTS.md).
