# Phase 1 Handoff: Codex Forecast Gap

Built locally for independent review. Not release-ready, not approved for publication. No remote, push, sibling edit or Partner Center work.

## Identity And Contract

Directory: `/home/harmsolo/projects/active/pbi-visuals/pbiForecastGap`

Branch: `main`. Read the final commit with `git rev-parse HEAD`; the reply accompanying this report records it without creating a self-referential commit.

GUID: `codexForecastGapd71ce671a71c4c1e810739a9e2104c30`

Manifest version: `1.0.0.0`. API: `5.11.0`.

| Role | Kind | Author's input |
| --- | --- | --- |
| Period | Grouping | One date/ordered period column |
| Actual | Measure | One numeric actual measure |
| Forecast | Measure | One numeric forecast/plan measure |

Observed in `capabilities.json`: one categorical mapping, one bind for each measure, max one field per role, 1,000-row window. No extra windows fetched. Host-delivered order is preserved. A segment or local bound produces a visible disclosure.

Example DAX shape: `Actual Releases = SUM('Period Facts'[Actual Releases])` and `Forecast Releases = SUM('Period Facts'[Forecast Releases])`, with the related Calendar period bound to Period. The input must already contain the appropriate forecast at the same grain; the visual does not calculate a rolling forecast. Rates require meaningful model measures, not automatic sums.

Observed formulas in `src/model.ts`, independently checked through Python Fraction in `tests/reference.py`:

- Gap: `A - F`.
- Per-period absolute percentage error: `100 * abs(A-F) / abs(A)`.
- MAPE: equal-weight mean of those errors over complete, nonzero-actual pairs.
- Forecast bias: `100 * (sum(F)-sum(A)) / sum(A)` over complete pairs.
- Above forecast: strict count `A > F`.
- Blank/text/boolean/nonfinite values are not numeric zero; incomplete pairs are excluded from metrics and gap marks.
- Zero actual remains in gap/bias, but is excluded from MAPE. Zero summed actual makes bias unavailable.
- Signed actuals are accepted; the bias denominator stays signed and negative input gets an explanatory notice.
- Unrepresentable gap/APE produces a range notice. An unrepresentable APE makes MAPE unavailable. Exact binary accumulation protects cancellation and intermediate sums.

## Styles Versus Drawings

Observed implemented: A Shaded gap lines (default), B Gap columns, C Dumbbell month rows.

Deliberate adaptations, visible in the captures:

- The three-number scorecard is consistent across styles rather than unique to B.
- Narrow dumbbells stack and scroll; labels are thinned in dense A/B charts.
- A/B use min/zero/max scale labels rather than the drawing's intermediate nice ticks.
- Source number formats control printed gaps, including rounding and signed-number conventions; positive values do not get a forced plus sign.
- High contrast removes colour shading and neon, uses only system foreground/background and distinguishes series by dashes/rings/dots.
- B's legend states the gap formula; A and C name their actual mark shapes.
- The captures use received month keys 01-10 instead of inventing month names from arbitrary text categories.

The local template lacked licensing and the shared vendor script was not target-isolated. The user approved a target-only helper and canonical licence wiring. `scripts/vendor-local.mjs` copies canonical TypeScript unchanged, verified byte-for-byte. No new dependency outside the sibling set was added.

## Gates: Observed Final Run

Full command/stdout/stderr/duration receipts: `tests/receipts/phase1/gates.json`.

| Command | Observed result |
| --- | --- |
| `npx --no-install tsc --noEmit -p tsconfig.json` | exit 0; 5,000 ms |
| `npx --no-install eslint src` | exit 0; 3,287 ms |
| `npm audit --cache .tmp/npm-cache` | exit 0; `found 0 vulnerabilities` |
| `node tests/schema-check.cjs` | exit 0; `SCHEMA OK: API 5.11.0; 3 roles; 1 mapping; 1000-row window; canonical vendors byte-identical` |
| `node tests/model-tests.cjs --mutations` | exit 0; `MODEL 20/20 independent fixtures passed`; `MUTATIONS 8/8 caught; 0 harness errors` |
| `python3 -B ../scripts/preflight-cert-invariants.py` | exit 0; includes `ok pbiForecastGap`; workspace known-invariant scan, not certification |
| `npm run package` | exit 0; 13,489 ms |
| `python3 -B tests/package-check.py` | exit 0; `3 archive entries; styles/licence/resources/GUID present; no harness sentinel` |
| `node tests/build.cjs` | exit 0; 6,208 ms |
| `python3 -B tests/browser.py` | exit 0; 120 layout cases, 0 overlaps, 0 page errors, 24 captures; 51,232 ms |
| `node tests/snapshot.cjs` | exit 0; 55 source/package/capture SHA-256 hashes recorded |
| Impeccable `detect --json --target src/visual.ts --target src/renderers.ts --target style/visual.less` | exit 0; `[]`; ran before the final legend-caption correction |

Static source search for fetch/XMLHttpRequest/WebSocket/eval/setInterval calls, innerHTML assignment and new Function returned no matches (`rg` exit 1). This is a narrow source search, not a security proof. Normal Git commits still run the required security hook.

Schema validator emitted the API-schema warning `$ref: keywords ignored in schema at path "#/properties/rule"`. Packaging recommends optional highlighting; it is intentionally disabled rather than falsely advertised.

Mutants and named catches are in the model receipt: gap sign, signed APE, bias sign, above direction, skipped count, zero count, mean denominator and text coercion. No mutant was counted merely because its harness failed.

## Timing

Observed five synchronous update samples per style at 1,000 rows:

| Style | Median | Minimum | Maximum |
| --- | ---: | ---: | ---: |
| Lines | 409.6 ms | 364.2 ms | 493.2 ms |
| Columns | 404.6 ms | 379.3 ms | 450.7 ms |
| Dumbbell rows | 806.0 ms | 785.0 ms | 1,014.3 ms |

`uptime` before: `23:50:10`, load averages `25.81, 22.72, 22.44`; after: `23:51:01`, `28.72, 24.13, 22.95`, on November 16, 2026. Suites ran serially; other builders were active. These are mock-host wall timings, not Desktop guarantees. Inference: the dense dumbbell path deserves optimization or a lower practical bound before release.

## Predictions Versus Results

`PREDICTIONS.md` was written before execution and has not been rebased:

| Prediction | Final observation |
| --- | --- |
| 20 numeric fixtures | 20 passed |
| 8 mutations | 8 caught by named cases; no harness errors |
| 120 layout configurations, no overlap/page errors | 120; zero final findings |
| 24 renders, 3 contact sheets | 24 renders, 3 sheets |
| One package with styles, licence, resources, no harness | verified archive |
| Type/lint/audit/schema/vendors/preflight pass | final run passed |
| 1,000 rows do not hang or generate invalid coordinates | all styles finished; timings above |

## What Running Falsified

1. The first layout run found 24 configurations with overlap: long period captions at 440px and negative column labels colliding with period captions at larger sizes. Period-label thinning/widths and bottom spacing were corrected. The original failing JSON is preserved as `tests/receipts/phase1/browser-first-results.json`.
2. A bogus saved Style produced `TypeError: Cannot read properties of undefined (reading 'value')`. The dropdown parser can return undefined. Both Style and polarity now have defensive fallbacks; the final browser probe uses bogus values for both.
3. The first copied dependency graph reported ten vulnerabilities. Applying the already-used sibling minimatch override produced the recorded clean audit.
4. Image inspection showed a misleading Actual/Forecast legend in the gap-only style. It now states `Gap = Actual - Forecast`; separate shape-specific legends are tested for A and C.
5. The first image lacked useful numeric scale labels and used excessive vertical space in wide dumbbell rows. Scale labels and compact wide rows were included before final verification.

## Captures And Visual Review

Folder: `tests/out/captures/`.

- `lines-contact.png`
- `columns-contact.png`
- `rows-contact.png`

Each sheet contains 300x200 and 720x400 in light, dark, neon and high contrast. The source fixture is the supplied Marketplace-release series in `tests/cases.json` (`business`). The final capture hashes are committed in `tests/receipts/phase1/sha256.json`; PNGs are local generated artifacts, not committed release assets.

Observed by image inspection: all three contact sheets show nonblank plots with theme differences, sign-sensitive marks and legible summary figures. The final B caption was separately inspected after correction. Narrow captures show the initial scroll position, not all content. Correction (fix round 2, item 7): these captures and every phase-1/fix-1 browser run used Playwright's default Chromium flag `--hide-scrollbars`, so scrollbars were hidden; this line previously said otherwise. From fix round 2 every harness (`tests/browser.py`, `tests/fix1.py`, `tests/fix2.py`) launches with `ignore_default_args=["--hide-scrollbars"]`, and scrollbars are shown.

A separate finish-review agent could not be started because the agent thread limit was reached. Independent visual review is still owed; the author's image inspection is not a substitute.

## Owner Questions And Recommendations

1. **1,000-period limit:** keep provisionally for phase-1 review, but optimize or lower the dense-row cost before release; the measured dumbbell median is 806 ms.
2. **Signed actuals:** keep absolute-denominator MAPE and the negative-bias disclosure; legitimate net measures should not be rejected automatically.
3. **Good polarity default:** keep, since it matches the approved releases example; costs and neutral comparisons can change it explicitly.
4. **Narrow stacked rows and label thinning:** keep; scrolling preserves readable marks rather than squeezing all periods into the frame.
5. **Extreme-value formatting:** the scientific fallback loses custom currency/literal decorations. Require format-string review before release if those formats are part of the supported contract.

These are recommendations, not owner approval.

## Not Done

Independent review/fix rounds, customer guide, actual Power BI data mapping/fx/licensing/tooltips/context menus/cross-filtering/screen reader, development package workflow, sample PBIX, offer provisioning, pricing, release approval and Partner Center. The inherited suite icon and template metadata still need owner review.

The browser matrix does not cover every font/title/padding combination; numeric mutation tests do not prove every rendering or interaction property. No paid-subscriber compatibility or certification claim is made for this new GUID.

## Fix Round 1 Results (2026-11-17, gates at be15849 + tests at 9cbca75)

- fix1.py 34/34 (red 4/34 at 3db38d2). Model 68/68, worst 2 ulps (tolerance 2); model mutations 11/11.
- tests/mutate.py: control passed, 29/29 caught. Falsified on the first run: F6-rows-always-scroll survived (28 mutants then, 27 caught) because fitting rows never overflow, so a "scroll on" flag was invisible to the scroll probe; the check now also asserts overflowY and that all rows sit inside the body, and a second mutant (rows never compress) was added.
- Package: content keys css/iconBase64/js, css length 2776. Capabilities diff vs 3db38d2: additions only (comparison.displayUnits).
- Browser: 345 layout cases, 0 overlaps, 0 page errors, 60 captures + 3 contact sheets. Rows x1,000 median 145 ms in browser.py (fix1 F10 median 199.6 ms) at load average 24-27; was 799 ms at 3db38d2.
- Receipts: tests/receipts/fix1/.

## Fix Round 2 Results (2026-11-17, all gates at db90738, `node tests/gates.cjs`)

- Red at 1281945 (tests/receipts/fix2/red-full.txt): FIX2 4/16; every ITEM and the DEV check red; MUT2 pins green except background-click, which the DEV bug blocks (a value label swallowed the click). Green at db90738: FIX2 16/16, FIX2-UNIT 12/12, FIX1 34/34.
- Mutations: control passed, 63/63 caught, 0 anchor errors. The reviewer's survivors bg-click-clear-gone, placer-tolerance-12, yy-is-yyyy, exp-threshold-1e30, allow-interactions-ignored and seps-always are each caught by a non-timing check. none-units-fallback-removed is retired, since its edit is the item 3 fix; the inverse, ITEM3-none-fallback-restored, is caught. minus-zero-strip-gone is retired as equivalent: a fuzz of 80,808 floor-adjacent values gave 0 zero-looking outputs, both at head and on 1281945 with the strip removed (tests/receipts/fix2/minus-zero-equivalence.txt).
- Tools: tsc and eslint exit 0; npm audit found 0 vulnerabilities; schema OK; model mutations 11/11; preflight reported "All 22 clean against 5 known findings"; package css length 3331 with the licence call present.
- Browser, with scrollbars shown: 345 layout cases, 0 overlaps, 60 captures. Contact sheets (tests/sheets.py) rendered 72 times, 0 overlaps. F10 rows x1,000 median was 160.9 ms at load average 29.8.
- What running falsified:
  - Showing scrollbars changed no browser.py or fix1.py result; at 1281945, fix1 is 34/34 with them shown too.
  - Item 2 needed falling and last-point-drop fixtures before an "above only" placer could fail.
  - My first item-4 min-height code was dead code; its mutant survived.
  - Mutation and visual review found two defects outside the brief, now fixed: labels intercepting clicks, and 200x150 period labels ellipsised to stubs.
  - The full run found 2 stale fix-1 anchors (F3, F8) from the item 9 edits.
- Not built: a Lines option to fit the axis to the data instead of zero (README design note). Remaining: review 3, the guide, the owner's Desktop check, release.

## Fix Round 3 Results (2026-11-17, all gates at 6728189, `node tests/gates.cjs`, 16:26:43-16:52:02, load 21.7-49.8)

- Red at e520f53 (tests/receipts/fix3/red-fix3.txt, red-fix3-unit.txt): FIX3 5/12 and FIX3-UNIT 0/3. The five MUT3 pins were green, as predicted. Green at head: FIX3 13/13 (including ROOM), FIX3-UNIT 3/3, FIX1 34/34, FIX2 16/16, FIX2-UNIT 12/12, model 71/71 with 11/11 model mutations.
- Mutations: under the strict rule, control passed, 89/89 killed, 0 harness errors (tests/receipts/fix3/mutations-head.txt). The self-test classified 12/12 injected controls correctly. The legacy rule would have counted 7 harness errors as kills (tests/receipts/fix3/selftest.txt).
- Tools: tsc, eslint, schema and preflight exit 0 ("All 22 clean against 5 known findings"); npm audit found 0 vulnerabilities; PACKAGE OK with css length 3331 and the licence call present. Browser and sheets: 0 overlap findings; 72 fix-2 renders and 60 fix-3 renders.
- Item 8 design: the 0.3 fill stays. Lines adds a full-opacity gap connector per period while periods are at least 4 px apart; dense Lines raise a default fill to the lowest opacity that reaches 3:1. Author colours stay verbatim.
- Axis room at 200x150: plot 172x83.6 = 47.9% of the tile. The data area was 48 px and is now 54 px, after tightening the plot-to-period gap from 12 to 6 px on plots under 120 px tall.
- What running falsified:
  - webpack does not reject every TypeScript syntax error.
  - en-US was not clean either: -0.04 at "0.0" printed "-0.0".
  - The model runner printed no summary on failure, so the strict rule first read a real kill as a harness error.
  - A 0% format overflow first printed "2e+310%".
  - The plan to raise the fill to 3:1 alone would have needed 0.64-0.82 opacity on light surfaces, which buries the lines.
- Remaining: Desktop check by the owner (real locale hosts, high contrast, selection and context menu, gap connectors at report sizes), the guide, release. Two open items: the Codex note on timezone-shifted date periods, and literal text in custom formats, which is still dropped.
