# Forecast Gap Local Gates

Run from the repository root. Heavy commands run serially. All generated bundles, captures and receipts stay under `tests/out`; dependencies and package output stay within this repository.

```sh
node tests/gates.cjs
```

The runner records exact commands, stdout, stderr, exit status and elapsed time in `tests/out/receipts/`, and the combined result in `tests/out/gates.json`. It stops after a failed product gate; the shared preflight result is still recorded even if it fails. A nonzero gate makes the final exit nonzero.

## Individual Commands

```sh
npx --no-install tsc --noEmit -p tsconfig.json
npx --no-install eslint src
npm audit --cache .tmp/npm-cache
node tests/schema-check.cjs
node tests/model-tests.cjs --mutations
python3 -B ../scripts/preflight-cert-invariants.py
npm run package
python3 -B tests/package-check.py
node tests/build.cjs
uptime
python3 -B tests/browser.py
uptime
```

The schema gate needs the existing sibling `_shared` directory for byte-comparison of vendored code. The shared preflight is a read-only workspace check; it is not a substitute for a targeted product certification review.

## Independent Arithmetic

`cases.json` contains the predicted fixtures. `reference.py` uses Python exact fractions of binary64 inputs and does not import production TypeScript. `model-tests.cjs` compares numeric results, validity/null states, row cardinality and counts. The tolerance is 2 ulps of the correctly rounded Fraction value over 26 named and 42 seeded random fixtures (`cases-random.json`); this is not proof for every possible input.

Eight source mutations are applied in memory and never touch product files. Each must fail a named case. Compilation/reference/harness failures are errors, not caught mutants.

## Browser And Captures

The harness builds only into `tests/out/bundle`. `host.js` is a mock host, not a production file. The package check rejects its sentinel.

`browser.py` checks text-line intersections clipped to the visible scroll region, not just whole-element bounding boxes. Its layout matrix covers three styles, four real visual themes, five sizes and five fixtures (short, long Unicode, million-scale values, font 24, both), plus the contact-sheet renders. Scrollbars are shown: Chromium launches with `ignore_default_args=["--hide-scrollbars"]` (Playwright adds `--hide-scrollbars` by default; phase-1 and fix-1 runs had it and so hid scrollbars). This matrix uses the default label font and no custom title; it is not an exhaustive formatting-state or font matrix.

Additional probes cover summary figures, identities, multi-select, focus tooltips, two-stage Escape, root/mark context menus, missing fields, duplicate measures, partial data, colour override, high contrast, licensing, bogus Style, overflow, zero actual, interaction-disabled mode, update failures and disposal.

The timing probe updates 1,000 rows five times for each style. The timer includes synchronous update/layout work, not a real Power BI host render. Machine load is recorded before and after.

Captures use the supplied Marketplace-release business fixture: 24 narrow/wide images and one contact sheet per style, under `tests/out/captures/`. They are mock-host evidence, not Desktop screenshots. Each sheet includes light, dark, neon and high contrast.

## Limits

No actual Desktop host, report-page tooltips, screen reader, offer provisioning, host fx evaluation, cross-visual filtering or sample PBIX was exercised. The numeric mutation set does not prove visual paint order, pointer hit-testing or all formatting combinations. The independent reviewer should attack those next.

## Fix Round 1

`python3 -B tests/fix1.py` runs 34 named checks (F1-F10, LOW, drawn look, reviewer mutants, format-pane states); its red run at 3db38d2 is `tests/receipts/fix1/red.log`. `python3 -B tests/mutate.py` copies the repository to scratch space per mutant, applies one source edit, rebuilds and runs the named check that must catch it; the control (no edit) must pass. The harness bundle now builds from `src/visual.ts` alone, so it renders only the stylesheet the entry point imports, exactly like the package.

## Fix Round 3

- `node tests/build.cjs` now fails on TypeScript syntax errors in `src/` (before this round, `const q = 1 2;` built with exit 0).
- `node tests/fix3-unit.cjs` runs the production `format.ts` and `renderers.ts` in memory. U1 checks sign and value for 440 values across ar-EG, fa-IR, bn-BD and en-US, read back by an independent locale reader. U2 runs 70 `niceTicks` calls on subnormal and extreme domains with a 500 ms bound. U5 checks 32 extreme percent values.
- `python3 -B tests/fix3.py` runs the browser checks: ITEM1, ITEM2, ITEM4-ITEM8, ROOM (data area at 200x150) and the five MUT3 pins for Codex's review-3 survivors. ITEM7 checks each glyph with `getExtentOfChar` against the bar rectangles, plus a repaint pixel diff. ITEM8 composites the rendered fill attribute over the computed backgrounds.
- `python3 -B tests/sheets.py --fix3` renders 3 styles x (light, dark, hc, bare page light, bare page dark) x (200x150, 300x200, 640x360, 1280x720) into `tests/out/captures/fix3/`.
- Every runner uses the same exit semantics: an assertion failure prints `FAIL` and exits 1; any other exception prints `ERROR` and exits 2; an empty selection exits 2. Each run ends with a summary line `... x/y checks passed; N harness errors`.
- `tests/mutate.py` counts a mutant as killed only on exit 1 with a summary line and a `FAIL` line for a selected check. Build failure, ERROR, exit 2, a missing summary, zero selected checks or an unknown case are reported as HARNESS ERROR, and the run exits nonzero. Each JSON line keeps a `legacy` field with what the old rule would have said.
  - `--anchors` checks that every mutant anchor occurs exactly once. Run it after every source edit.
  - `--self-test` injects 12 controls (build failure, syntax error, a harness exception in each runner, an unknown case, a real kill, a survivor) and checks each is classified correctly.

## Fix Round 5

- Item 7: every browser suite loads one harness page (`tests/harness_page.py`), now `<!doctype html>` (standards mode, as Power BI hosts a visual). Before the change every suite ran in quirks mode. `FG_DOCTYPE=quirks` reproduces the old page for comparison only; each suite prints `DOCUMENT CSS1Compat` (or `BackCompat`) and refuses to run if the page is in the other mode. Suites load the bundle from `$FG_OUT/bundle` when FG_OUT is set (else `tests/out/bundle`); `mutate.py` strips FG_OUT from each mutant's environment so a mutant always builds and runs its own copy.
- The paint (`fix1.PAINT`) and glyph (`fix4.GLYPHS`) checks no longer trust `display` alone: a text element or svg that asks for a size but has an empty bounding box is reported as `zero`.

## Fix Round 7

- `python3 -B tests/fix7.py` (Codex review 7). `F1-reviewer-inputs-summary-whole`: the reviewer's two 120x80 cards, all styles. `F1-fit-order-pad-gives-way-before-lines-go`: a height ladder that checks the fit order (one line with ellipsis, smaller type, padding gives way, then lines are shed) and that a taller card never draws fewer summary lines. `F1-marker-whole-beside-the-bias-on-a-short-card`: at 120x40 and 120x44 the notes marker sits whole on the bias line, so all three summary pieces show. `F2-last-label-em-box-inside-the-svg`: the Lines last-value label's em box, descender units included.
- `GATE-html-fit-every-text-whole-or-absent` is the permanent HTML-fit gate. It runs with real scrollbars in standards and quirks: 3 styles x 10 sizes (90x60 to 1280x720) x padding 0/16/32 x title off/on x 3/17/200 rows x blanks off/on, which is 2,160 cards. Every visible HTML text node's line boxes must lie inside the card and every clipping ancestor. An ellipsised line is judged by its own box and must carry its full text in a tooltip. Every SVG glyph's em box must lie inside its svg. Every data-quality notice must be drawn whole, or be named both in a tooltip on a drawn element and in accessible text. Three planted breaks run first and must each be caught: a summary line 6 px below the card, a notice marker below the card, and a tick baseline at the svg bottom. At this host's load the gate takes about 30 minutes.

## Fix Round 8

- `python3 -B tests/fix8.py` (Codex review 8). `F8-1-reviewer-rows-110x420-miss-whole`: the reviewer's two 110x420 Rows cards; the one-row card draws the whole 68.8% on its own line with the side padding at the 2 px stroke, the seven-row card draws Miss beside every category once part of the side padding has given way. `F8-3-lines-last-label-160x107-whole-and-160x110-clip-rejected`: the whole "50 kg" is drawn at 160x107; at 160x110 (padding 0, font 24) the last label is absent or whole. `F8-3-lines-last-label-sweep-384`: the reviewer's 384-card last-label sweep; prints how many are drawn and writes the rest to `tests/out/fix8_last_missing.txt`.
- `F8-ROWS-GATE-numbers-whole-in-column-no-overlap` is the permanent Rows gate, with real scrollbars: widths 90 to 200 in 10 px steps x heights 80/200/420 x padding 0/16/32 x font 8/12/24/40 x title off/on x 1/7/60 rows x standards and quirks (5,184 cards). Every number text (Miss, Gap, scale) is whole (no ellipsis) and its em box lies inside its svg, the row body beside the scrollbar and the card; every Miss value ends at its column's edge and every Gap value at its heading's; headings lie inside their strip; every row keeps its category; no two text em boxes intersect. Two planted breaks run first and must be caught: a percentage moved 10 px left of its column, and a category moved over Miss. `FG_ROWS_DOCS=standards` (or `quirks`) runs one page mode, so the two modes can run as two processes.
