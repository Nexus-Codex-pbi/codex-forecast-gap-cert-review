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
