# Forecast Gap: Phase 1 Scope

Observed source: card #1142 and `1142-forecast-vs-actual-gap.js` in the supplied mission-control variants directory. All three approved styles are implemented. This is a local first pass, not a release.

## Data Contract

| Role | Kind | Binding |
| --- | --- | --- |
| Period (`period`) | Grouping | One ordered period/date column |
| Actual (`actual`) | Measure | One numeric actual per period |
| Forecast (`forecast`) | Measure | One numeric forecast or plan per period |

One categorical mapping, one category and two measure binds, max one field per role. Initial data-reduction window: 1,000 rows. No additional windows are fetched. Metadata `segment` produces a received-subset disclosure; reaching the local 1,000-row limit also produces a cautious limit notice. All calculations describe received rows, never an assumed whole model.

The visual preserves host-delivered order. Sort the Period field chronologically in the model; month text alone cannot establish chronology. Duplicate captions retain their separate row identities. It does not sum duplicate categories in JavaScript.

Example DAX shape, using a period-grain fact table:

```dax
Actual Releases = SUM ( 'Period Facts'[Actual Releases] )
Forecast Releases = SUM ( 'Period Facts'[Forecast Releases] )
```

Bind the related Calendar period to Period. A rolling three-month forecast must be supplied as a measure or precomputed series; the visual compares it, not invents it. Actual and Forecast must have compatible units and grain. Do not sum rates unless that aggregation makes business sense.

## Computed Quantities

- Gap per paired period: `Actual - Forecast`.
- Absolute percentage error: `100 * abs(Actual - Forecast) / abs(Actual)`.
- MAPE: equal-weight arithmetic mean of per-period absolute percentage errors. It is an error metric, not `100 - MAPE` accuracy.
- Forecast bias: `100 * (sum(Forecast) - sum(Actual)) / sum(Actual)` over complete numeric pairs. The denominator is signed; negative actuals produce a visible explanation. High/low interpretation is intentionally not asserted for negative or zero aggregate actuals.
- Above forecast: count of complete pairs where Actual is strictly greater than Forecast; equal values do not count.
- Null, text, boolean and nonfinite values are not coerced. A pair missing either numeric value has no gap and contributes to neither aggregate metric. Its existing single-series value can remain visible in the line style, with a break in the missing series.
- Zero actual: valid gap and bias input, excluded from MAPE. All-zero actual sums make bias unavailable. No nonzero actual pairs makes MAPE unavailable.
- Signed values are valid. MAPE uses absolute actual in the denominator, extending the positive-only drawing to negative inputs without negative error percentages.
- Exact binary64 integer accumulation avoids intermediate sum overflow and cancellation. Ratios are converted back to binary64. A truly unrepresentable gap is omitted; unrepresentable individual APE makes MAPE unavailable rather than silently discarding a difficult period. The range notice identifies these cases.

## Style Contract And Adaptations

- Shaded gap lines: solid Actual, dashed Forecast, shaded sign-sensitive difference with correctly split crossings. Shared zero-inclusive scale, scale labels, thinned period labels, optional last Actual label. Neutral is amber; Bad reverses Good polarity.
- Gap columns: signed gaps around zero with the same scorecard. Source-formatted gap labels appear when their columns have enough width; every mark retains its tooltip. The bound measure's format can round displayed values, while the model retains numeric precision. Numeric labels never acquire the MAPE percent unit unless the bound Actual itself is percentage-formatted.
- Dumbbell month rows: forecast ring, sign-coloured connector and Actual dot, Gap and Miss columns. At narrow widths each row stacks its label, track and miss instead of shrinking the text; the content scrolls. Wider layouts use compact rows and a shared scale.
- Additional Above forecast scorecard appears in all styles, not only drawing B.
- High contrast uses system foreground/background, dashed forecasts, ring/dot distinctions and outlined gaps; it removes coloured shading and neon.
- No WAPE or forecast interval roles in this pass, matching the drawing's explicit deferrals.

## Formatting And Integration

Canonical formatting/licensing TypeScript is copied byte-for-byte into `src/shared`. The approved target-only `scripts/vendor-local.mjs` replaces the shared vendor script because that script also writes siblings. The template itself lacks licensing; the canonical `LicenseGate` and licence card are wired using the established sibling pattern. No invented plan identifiers or prices.

Codex Theme, Keep report colours, Background show/colour/transparency, Visual Title and Content padding are available. Padding is inside the two-pixel signature stroke. Explicit card-level colour rules are retained when Keep report colours is on; system high contrast overrides them. ConstantOrRule colour slices use card-level selectors, not per-row wildcard selectors.

Root right-click reaches the host anywhere; row right-click passes the row identity. Click/Enter/Space selects; Ctrl/Meta adds to selection. Focus and hover request tooltips. Escape first closes a tooltip, then clears selection, then passes through when neither action applies. The real host's keyboard tooltip behaviour is not verified.

Each update starts and produces exactly one terminal event, including error/setup/licence paths. Update removes old listeners and tooltips. Destroy first disposes licensing, then clears listeners and content. `supportsHighlight` is false: no unsupported cross-highlight claim.

## Owner Review Questions

1. Keep the 1,000-period initial window? Recommendation: yes for the first pass; normal forecast comparisons are short, and the limit is visible. Consider a measured cap increase only after the reviewer reruns timing.
2. Keep signed inputs with absolute-denominator MAPE? Recommendation: yes, with the existing bias disclosure; a blanket negative-input rejection would discard legitimate net metrics.
3. Keep the provisional numeric defaults and Good polarity? Recommendation: yes; rates/costs can select Bad or Neutral explicitly.
4. Accept stacked narrow Dumbbell rows and thinned labels? Recommendation: yes; they preserve readable marks and tooltips rather than squeezing every label.
5. Scientific notation for extreme/subnormal values currently exposes numeric magnitude rather than all custom currency/literal decorations. Recommendation: review broader format-string support before a release if those formats are required.

## Remaining Phases

Independent review, correction rounds, customer guide, owner Desktop checks, development package/GUID workflow, sample PBIX, offer/licence provisioning, pricing, release/version approval and Partner Center are not done and were not attempted.
