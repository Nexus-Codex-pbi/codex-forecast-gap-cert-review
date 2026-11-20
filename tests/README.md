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

## Fix Round 10

- `python3 -B tests/fix9.py` and `python3 -B tests/fix10.py` are permanent gates (both in `tests/gates.cjs`). fix10 answers review 9 finding A1 (a larger card showed less).
- **Priority when room is short, highest first** (orchestrator ruling, round 10): (1) data marks and rows; (2) data labels: printed gaps, the last value, row values, column headings; (3) summary lines; (4) the period axis; (5) title and legend. A lower-priority element appears only where everything of higher priority that the card would show without it still shows.
- **Growth rule.** Same data and settings, a larger card never shows less. Data counts (whole rows, row values, printed gap labels, the last value, column headings) and summary lines never fall as a dimension grows: 0, no exception class. The period axis and the title may be absent at a size where they were present one step smaller only at a step where a data count rises at that same step. That is the one exception class, "yields to a data step"; the gate counts it and lists its breakpoints per style. An axis or title fall where no data count rises is a failure.
- Round 10 shipped fixes 1-3: the period axis gives way to data labels (fix 1); gap labels are the longest fitting prefix of one fixed order, largest absolute gap first, ties the later period first (fix 2); a Rows card uses the expanded summary only where the plot it leaves draws every row whole with headings, scale and Miss (fix 3). Fix 4 (title and legend after the plot) was held back and lands in round 11 as R4.
- `GATE-R10-growth-sweep-exception-class-and-geometry`: the round 9 sweep (1 px ladders and the 2D grid; title off/short/long, padding 0/8/16/32, font 8/12/24, 1/7/60 rows) with the axis and Lines gap labels gated, plus geometry on every render (0 touching labels, 0 cut text, 0 scrollbars but the Rows scroller). `R10-fix-breakpoints-fresh-and-live`: each fix's breakpoint and the reviewer's four, fresh and live; a titled card never shows less than untitled. `R10-gap-labels-prefix-of-one-order`, `R10-same-size-same-layout` (fresh, resized up, resized down: same markup), `R10-rows-expanded-summary-only-over-a-complete-plot`.

## Fix Round 11

- `python3 -B tests/fix11.py` is a permanent gate (in `tests/gates.cjs`). `node tests/gates.cjs` now runs every gate (a failure no longer stops the run), prints one `GATE <name>: pass|FAIL ... <total line>` per gate and a final `GATES n/m passed; failed: ...`, and exits 1 if any gate failed. `--skip a,b` and `--only a,b` select gates (the full mutation catalogue is `mutations`).
- **Rulings** (orchestrator, round 11), all under the round 10 priority list and growth rule:
  - **R1, what fits depends on the room only.** Columns and Lines print gap labels in a label band across the top of the plot: one label line plus clearance (`ceil(1.3 font) + 2` px; the data starts 4 px under it). Each label is centred on its period, shifted to stay inside the band's ends. The printed set is the longest prefix of the fixed order (largest absolute gap first, ties the later period first, at most the Label density quota, which is taken from the card's room alone: the plot width with no axis, no tick reserve and no last-value slot) whose labels stand 1 px clear of each other in the band. Lines' last value has one fixed slot right of the line's end (the plot's right edge leaves room for it), at its point's height kept inside the plot. The value axis reserves the widest tick label over every tick count the plot can choose (2 to 8), with units and digits from the finest tick set, so the plot's left edge does not move with the height. Nothing in the label decision depends on where a mark sits at the current scale.
  - **R2, Lines labels do not depend on the axis.** Lines gap labels and the last value are built whether or not the period axis is drawn. The axis is laid out in the room left after the labels. Both axes are priority 4: the plot is first laid out with neither (it is widest, so it prints the most), then the first of "period axis and value ticks", "period axis only", "value ticks only" that prints as many gap labels and the same last value is drawn. The period axis also needs 1.5 lines of plot under it; the value ticks need their widest label within 40% of the plot width. Where the period axis is drawn, no value tick label reaches into the period labels' line (1 px clear), and the period axis is taken only where the last period's label can be drawn, whole or ellipsised, so the axis the plan chose is the axis painted (round 11 found six font-24 cards about 70-86 px wide where even "D…" was wider than the label cap, and a bottom tick label taking the only period label's place on 98 single-period cards). (Round 11 found that the value ticks switching on at a width step moved the plot's left edge 8 -> 49 px at font 24 and cost a label; they now give way like the period axis.)
  - **R3, the expanded summary only over a complete plot.** Columns (the scorecard) and Lines (the Above forecast line) take the expanded summary only where the plot it leaves is complete: `plotComplete` (exported from `renderers.ts`) is `rowsComplete` for Rows, and for Columns and Lines "the label band is drawn and there is room for the period axis".
  - **R4, title and legend give way.** The round 10 fix 4 patch, re-applied on R1-R3 and reviewed line by line. The card is laid out without the title and legend; each returns only where the plot it leaves is complete (Rows: its scale; Columns and Lines: band and axis room) and `plotCounts` (a paint-free count) shows at least what the card shows without it. Arrangements, best first: wrapped title and legend, wrapped title, one-line title (ellipsis, full text in its tooltip) and legend, one-line title, legend alone. The same size gives the same layout on a fresh mount and after a live resize up and back.
  - **R5, bias text is whole or absent.** The header fit measures the content box inside the card: padding taller than the card made the border-box content taller than the card, so a bias line inside that box but below the card's edge was judged whole and the fit never started. Now the fit starts there and the bias is shortened with an ellipsis (full text in the summary tooltip) or shed. Correction to the round 11 brief: of the 342 cut-text renders at a0db1a2, 267 were the bias; 75 were plot text (period labels, bar values) cut at the edge of a plot box narrower than the 60 px a plot is laid out at (width 90, padding 32). The side padding now gives way for the plot as it does for Rows' Miss (`paint` returns the px the plot box lacks).
  - **R6, the limit on what R1 may cost.** On cards 300x200 and larger where every label already printed, the plot rectangle shrinks by at most one label line, and no label, mark or row disappears.
- Checks: `R11-R1-labels-depend-on-room-only` (fixed width: every height with the band prints the same labels and last value; fixed height: a wider card prints every label a narrower one does), `R11-R6-band-is-one-label-line` (the data starts `ceil(1.3 font) + 6` px under the svg top wherever the band is drawn), `R11-R2-lines-labels-without-the-axis`, `R11-R3-summary-expands-only-over-a-complete-plot` (fonts 12 and 24), `R11-R5-bias-whole-or-absent`, `R11-R5-plot-text-inside-the-plot-box`, `R11-R2-axis-chosen-is-axis-painted` (one-period Lines: wherever the svg has room for the axis, its period label is painted), `R11-R2-period-axis-geometry` (the axis gap is 12 px under the plot, and Lines' end labels are centred on the line's ends where the inset is not capped), `R11-R1-last-value-sits-on-its-limit` (a last value at the plot's bottom sits its measured descent above its limit), `R11-R1-caption-out-of-the-band` (the Forecast caption never takes the band's room), `R11-R4-title-and-legend-cost-nothing`, `R11-R4-same-size-same-layout`.
- **R6 result** (a0db1a2 -> round 11, 487 cards 300x200 and larger where every label printed): 0 cards lost a label, mark or row; the largest data-area shrink is 11 px at font 8 (rendered at 9; one label line 12), 14 px at font 12 (line 16) and 24 px at font 24 (line 32).
- **Round 11 sweep at the final head** (149364 renders): 0 data-count falls in Columns and Lines; 0 touching labels, 0 cut text, 0 forbidden scrollbars. Still failing `GATE-R10-growth-sweep-exception-class-and-geometry` (awaiting a ruling): title falls at steps where the summary expands from 2 to 3 lines (Columns, Lines and Rows), and Rows steps where the scale, the column headings or the title appearing costs a row or the Miss values.
- Mutant catchers moved in round 11 (the old check no longer reaches the code after R1): ITEM8-no-inset and ITEM8-axis-gap-back to `R11-R2-period-axis-geometry`; I6D-caption-top-edge-off to `R11-R1-caption-out-of-the-band`; R7F2-last-descent-ignored and R8F3-rounded-descent-back to `R11-R1-last-value-sits-on-its-limit`. R11-lines-summary-over-incomplete-plot is equivalent: the compact threshold (inner height under 190 or width under 240) already leaves a complete Lines plot wherever the expanded summary is used.

## Fix Round 12

- `python3 -B tests/fix12.py` is a permanent gate (in `tests/gates.cjs`). The rulings below (R7-R13) were made by the coordinator under delegation, answering round 11's stop findings (a)-(d); they go to the owner for review. The round 10 priority list stands: (1) marks and rows, (2) data labels, (3) summary lines, (4) axes, (5) title and legend.
- **R10, the data area has a floor.** A Lines or Columns plot keeps at least `DATA_FLOOR` = 48 px between its top and bottom value lines (three label lines at the default font) wherever it can; marks drawn in a sliver are not shown. Where the height is short, things give way in reverse priority until the floor holds: the title and legend (they return only over a complete plot), the period axis (axis room now needs the floor with the axis), the expanded summary (it needs a complete plot), then the label band (drawn only with the floor under it). `ROOM-200x150-data-area` (fix3) is unchanged: 40 px at round 11, 58 px now (the axis gives way, the band stays). `R12-R10-data-area-floor-grid`: W 160..320 x H 110..220 (10 px), Lines and Columns, title on/off, 1/7/60 periods, fonts 8/12/24 (7,344 cards); wherever a0db1a2 met the floor this build does (reference `tests/receipts/fix12/r10-a0db1a2-data-area.json`, chromium 151), and a plot under the floor has given way in full (no axis, title, legend, band; compact summary). Round 11 head: 1518 of 6123 compared cells worse; now 0.
