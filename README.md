# Codex Forecast Gap

Local phase-1 build. Not approved for release or publication.

Compare Period, Actual and Forecast through Shaded gap lines, Gap columns or Dumbbell month rows. The visual calculates gap, MAPE and aggregate forecast bias; it does not generate a forecast.

Forecast bias = (sum of forecast - sum of actual) / |sum of actual| over complete pairs, so a positive bias always means the forecast ran high and a negative bias that it ran low, including when the actuals sum below zero. Sums are accumulated without rounding; each reported ratio is within 2 ulps of the correctly rounded value.

Known design choice: every style's value axis always includes zero (Shaded gap lines too), so the shaded area and the bars are drawn to honest proportion. When actual and forecast are large and close together, the Lines gap is therefore thin; Gap columns and Dumbbell rows are the styles for reading small gaps. A Lines option to fit the axis to the data instead of zero was reviewed and is not built.

## Number formats

Currency: when the model's format names Currency (or a .NET standard string with digits, such as `C0` or `c2`) without a symbol of its own, the symbol comes from the host locale Power BI passes to the visual, by that locale's stated region only (en-US and en-AU pay dollars, en-GB pays pounds). A locale with no region (plain `en`) is never guessed into a country: the value prints as a general number and the visual shows a notice that the currency is unknown. For a fixed currency regardless of the viewer, write the symbol into the format string (for example `"£"#,0.00`). A bare `C` with no digits prints as Power BI Desktop prints it: a plain number with two decimals and no symbol (`-431.00`, measured in Desktop 2.159).

Standard .NET format strings (`C`, `D`, `E`, `F`, `G`, `N`, `P`, `X`, each with optional precision digits) render through the same paths as the named formats. `X` (hexadecimal) applies to integers; an axis in `X` labels its integer ticks only.

Exponent form: a value axis switches to exponent notation (an uppercase `E`, as Scientific) only when its tick step needs more than 20 decimals, or the values reach 1e15. One axis never mixes notations; zero prints as `0` on an exponent axis. Display units (K, M, bn) are dropped from any value printed in exponent form, and an engineering mask such as `##0.0E+0` keeps the exponent a multiple of three.

See [BUILD_SCOPE.md](BUILD_SCOPE.md) for field bindings, formulas, handling of missing and extreme values, style adaptations and the remaining owner decisions. See [tests/README.md](tests/README.md) for reproducible local gates and evidence.

## Build

```sh
npm ci --cache .tmp/npm-cache
npm run package
```

Dependencies follow the existing suite, including its minimatch override. API version is 5.11.0. Packaging emits a local `.pbiviz` under `dist/`; do not distribute this first-pass production-GUID package.

The GUID in `pbiviz.json` was generated once for this visual. Do not regenerate it. Later Desktop development packages follow the owner's development-GUID workflow.

## Shared Code

`src/shared` is an unchanged copy of canonical formatting and licensing TypeScript. Refresh only with:

```sh
node scripts/vendor-local.mjs
```

This target-only helper was explicitly approved because the shared vendor script writes sibling directories. Do not edit vendored files. `scripts/bootstrap.mjs` records the one-time scaffold process and refuses an already-generated GUID before writing anything.

`scripts/schema.mjs` generates capabilities and English resources from local definitions and canonical shared schema. Regeneration requires the sibling `_shared` directory; normal builds use the committed files.

## Review

The local harness is not Power BI Desktop. Mapping, conditional-format evaluation, actual licensing, cross-filtering, host tooltips, screen readers and offer provisioning need the subsequent review phases. See [CHECKLIST.md](CHECKLIST.md).
