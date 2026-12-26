# Instrument-led research presentation

The instrument-led visual system is designed desktop first. The overview prioritizes four separate evidence instruments instead of a composite score: rolling-high distance, categorical historical risk, volatility (observed by default; optional fitted estimate when a matching model is available), and annual financial health.

- Distance and annual health use bounded, labelled scales; an incomplete annual score is a possible range, not a point.
- Historical risk selects one of four categories; it is not a continuous percentage or likelihood of loss.
- Volatility uses a labeled display domain that expands above 100% as needed. The historical error interval, model marker, and trailing reference marker are distinct; the display domain is not a maximum possible volatility.
- Relative valuation uses comparable multiples on a common axis, no inferred fair value. Recovery uses absolute and market-relative axes and the existing calculated quadrant.
- Historical event visuals use one dot per event when the reported frequency reconciles to an integer sample of at most 120 observations. Otherwise 100 dots approximate the frequency and are labeled. Overview subscribes only to a previously computed, identity/parameter-matched default study cache; opening the historical tab retains the explicit study workflow. No additional provider fetch is triggered by rendering a gauge.
- Desktop research navigation appears in the sidebar; smaller windows retain the in-flow tabs. All existing research questions, watchlist, tool and export operations remain available.
- The visual system uses distinct semantic colors and redundant text labels; it is not a buy/sell traffic-light system. The model explanation chart uses additive cumulative contributions as reported by the model, not causal effects.

The source is original SVG/React/CSS implementation; no third-party graphics, privately trained weights, real market snapshots or historical event database are included. The presentation does not redefine the calculation formulas, SDK/MCP evidence schema or immutable archived records. Version 5.2 adds the separate local research services described in the workbench methodology.

## Quiet surface refinement

Large UI surfaces, chart containers, navigation canvas, model sections, financial and historical summaries use neutral white or shallow grey (#F5F5F7). Color is reserved for data marks, semantic readings, selected controls and compact warning accents. The valuation comparison matrix retains meaningful cell colors, and no SVG data values or calculation contracts change.

## Copy hierarchy

General research-use and rights notices appear once in the footer, with an in-app method/data-rights destination and third-party notices. Detailed limits, source notes and verification mechanics stay available in expandable sections. Instrument units, observation date, synthetic/offline data status, stale/missing states, model estimate status, relevant limitations and authorization controls remain explicit. Do not equate subdued secondary text with concealed material limitations.
