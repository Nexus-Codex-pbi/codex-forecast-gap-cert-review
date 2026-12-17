# Forecast Gap: Phase 1 Scope

Observed source: card #1142 and `1142-forecast-vs-actual-gap.js` in the supplied mission-control variants directory. All three approved styles are implemented. This is a local first pass, not a release.

## Data Contract

| Role | Kind | Binding |
| --- | --- | --- |
| Period (`period`) | Grouping | One ordered period/date column |
| Actual (`actual`) | Measure | One numeric actual per period |
| Forecast (`forecast`) | Measure | One numeric forecast or plan per period |

One categorical mapping, one category and two measure binds, max one field per role. Initial data-reduction window: 1,000 rows. No additional windows are fetched. The row-limit notice appears only when the host reports `metadata.segment` (data was cut) or more than 1,000 categories arrive; a report with exactly 1,000 periods and no segment shows no notice. All calculations describe received rows, never an assumed whole model.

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
- Forecast bias: `100 * (sum(Forecast) - sum(Actual)) / |sum(Actual)|` over complete numeric pairs. Dividing by the absolute total makes the sign mean the same thing for every input: positive = the forecast ran high, negative = it ran low. Example: actuals -100, -50 and forecasts -80, -40 give +20% (forecast ran high). The definition is the bias figure's tooltip. A notice explains the absolute denominator only when the sum of actuals is below zero; a zero sum makes bias unavailable.
- Above forecast: count of complete pairs where Actual is strictly greater than Forecast; equal values do not count.
- Null, text, boolean and nonfinite values are not coerced. A pair missing either numeric value has no gap and contributes to neither aggregate metric. Its existing single-series value can remain visible in the line style, with a break in the missing series.
- Zero actual: valid gap and bias input, excluded from MAPE. All-zero actual sums make bias unavailable. No nonzero actual pairs makes MAPE unavailable.
- Signed values are valid. MAPE uses absolute actual in the denominator, extending the positive-only drawing to negative inputs without negative error percentages.
- Sums accumulate as integers in units of the smallest binary64 subnormal, so intermediate sums never overflow and cancellation loses nothing. Each ratio (APE, MAPE, bias) is then converted back to binary64 within 2 ulps of the correctly rounded value (tested against Python Fraction on 68 fixtures; worst observed 2 ulps). A truly unrepresentable gap is omitted; unrepresentable individual APE makes MAPE unavailable rather than silently discarding a difficult period. The range notice identifies these cases.

## Style Contract And Adaptations

- Shaded gap lines: solid Actual, dashed Forecast, shaded sign-sensitive difference with correctly split crossings. Shared zero-inclusive scale with nice ticks (1/2/2.5/5 x 10^n), period labels thinned from the last period back, a sign-coloured last-point dot and a bold last Actual label (optional). Neutral is amber; Bad reverses Good polarity.
- Gap columns: signed gaps around zero with the same scorecard. Bold gap labels appear when they fit inside their own column; every mark retains its tooltip. A Forecast caption sits on the zero line. The bound measure's format can round displayed values, while the model retains numeric precision. Numeric labels never acquire the MAPE percent unit unless the bound Actual itself is percentage-formatted.
- Dumbbell month rows: forecast ring, sign-coloured connector and Actual dot, Gap and Miss columns. Rows compress to fit before anything scrolls; only the row list scrolls, with the Gap/Miss header and the scale axis fixed above and below it. Below 400 px wide each row puts its label, gap and bold miss on one line with the dumbbell under it.
- Additional Above forecast scorecard appears in all styles, not only drawing B.
- High contrast uses system foreground/background, dashed forecasts, ring/dot distinctions and outlined gaps; it removes coloured shading and neon.
- No WAPE or forecast interval roles in this pass, matching the drawing's explicit deferrals.

## Formatting And Integration

Canonical formatting/licensing TypeScript is copied byte-for-byte into `src/shared`. The approved target-only `scripts/vendor-local.mjs` replaces the shared vendor script because that script also writes siblings. The template itself lacks licensing; the canonical `LicenseGate` and licence card are wired using the established sibling pattern. No invented plan identifiers or prices.

Codex Theme, Keep report colours, Background show/colour/transparency, Visual Title and Content padding are available. Padding is inside the two-pixel signature stroke. Explicit card-level colour rules are retained when Keep report colours is on; system high contrast overrides them. ConstantOrRule colour slices use card-level selectors, not per-row wildcard selectors.

Root right-click reaches the host anywhere; row right-click passes the row identity. The marks are one tab stop (roving tabindex): arrow keys move between periods, Home/End jump to the ends. Click/Enter/Space selects; Ctrl/Meta adds to selection. Focus and hover request tooltips. Escape first closes a tooltip, then clears selection, then passes through when neither action applies. The real host's keyboard tooltip behaviour is not verified.

Each update starts and produces exactly one terminal event, including error/setup/licence paths. Update removes old listeners and tooltips. Destroy first disposes licensing, then clears listeners and content. `supportsHighlight` is false: no unsupported cross-highlight claim.

## Owner Review Questions

1. Keep the 1,000-period initial window? Recommendation: yes for the first pass; normal forecast comparisons are short, and the limit is visible. Consider a measured cap increase only after the reviewer reruns timing.
2. Keep signed inputs with absolute-denominator MAPE? Recommendation: yes, with the existing bias disclosure; a blanket negative-input rejection would discard legitimate net metrics.
3. Keep the provisional numeric defaults and Good polarity? Recommendation: yes; rates/costs can select Bad or Neutral explicitly.
4. Accept stacked narrow Dumbbell rows and thinned labels? Recommendation: yes; they preserve readable marks and tooltips rather than squeezing every label.
5. Scientific notation for extreme/subnormal values currently exposes numeric magnitude rather than all custom currency/literal decorations. Recommendation: review broader format-string support before a release if those formats are required.

## Remaining Phases

Independent review, correction rounds, customer guide, owner Desktop checks, development package/GUID workflow, sample PBIX, offer/licence provisioning, pricing, release/version approval and Partner Center are not done and were not attempted.

## Fix Round 1 Additions

- Display units (Comparison card): Auto (default), None, Thousands, Millions, Billions. Auto uses K from 10,000, M from 1,000,000 and bn from 1,000,000,000 on the axis, value labels and row gaps; tooltips keep the full source format. Axis margins are measured from the widest tick label; a number is never shortened with an ellipsis (a label that cannot fit is dropped instead, and None falls back to Auto when its labels would take more than 40% of the width).
- Percentages (MAPE, bias, APE): one decimal in the visual, two in tooltips; a tiny non-zero value prints `<0.1%`, never `-0%`; from 1,000,000% an exponent is used.
- Date periods honour the Period column's format string (for example `MMM yyyy`, `dd/MM/yyyy`; Long/Short/General Date map to locale styles).
- Show Background off: no surface is painted in any Codex mode; ink, grid and bracket chrome derive from the host page palette (foreground if it reads at 4.5:1, else the better of dark/light ink). A forced mode keeps only its mark colours.
- Colour guards: with Keep report colours on (default), every colour the author set is painted verbatim. With it off, Automatic still paints author colours verbatim; a forced mode keeps a mark colour (Actual, Forecast, Positive, Negative, Neutral) only while it separates from the surface at 1.3:1 and the title colour only at 4.5:1. Sign-coloured text (row gaps, the zero-line caption) falls back to ink below 4.5:1 unless the author set that colour with Keep on.
