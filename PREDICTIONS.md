# Predictions Recorded Before Execution

- Pure numeric suite: 20 named fixtures, independently evaluated using Python Fraction and production TypeScript; all metric and per-row outputs compared.
- Mutations: 8 intentional defects, each must cause a named assertion failure; harness errors must fail the runner, not count as detected mutations.
- Browser layout: 120 combinations (3 styles, 4 themes, 5 viewports, 2 label fixtures); no intersecting text glyph lines outside the intentional plot labels and no page errors.
- Captures: 24 individual renders and 3 contact sheets, one sheet per style.
- Package: one .pbiviz, fresh GUID, three style identifiers, licence gate, resources, no test sentinel.
- Tool gates: typecheck, ESLint, audit, capability schema, canonical-vendor equality and certification invariant preflight pass.
- Timing: 1,000 received rows render without unbounded coordinate values or hanging. Duration is not predicted; measure with machine load and report it.
- Root interactions, lifecycle, licence blocking, setup states, blank/zero/negative values, fx colours and identity selection must be independently exercised.

Results and falsifications belong in REPORT.md; do not rewrite these predictions.

## Fix Round 1 Predictions (written 2026-11-17 before the full gate run)

- fix1.py: 34/34 named checks pass (red at 3db38d2 was 4/34).
- Model: 68/68 fixtures (26 named + 42 seeded random) within 2 ulps of Python Fraction; worst distance exactly 2 ulps; model mutations 11/11 caught.
- Mutation runner (tests/mutate.py): control passes; 29/29 source mutants caught (the reviewer's 11 re-anchored, plus per-item F1-F10, LOW and drawn-look mutants); 0 anchor errors.
- Package: content keys include `css`; css length > 1,000; package-check OK. Capabilities diff vs 3db38d2 is additive only (comparison.displayUnits).
- Browser: 345 layout cases with 0 overlap findings, 0 page errors, 60 captures plus 3 contact sheets (5 theme rows incl. Background off on a dark page x narrow/wide/big/1,000 rows).
- Timing: rows x1,000 median under 300 ms at load average near 25-30 (was 799 ms at 3db38d2); lines/columns under 200 ms.
- Tool gates: typecheck, ESLint, audit (0 vulnerabilities), schema, preflight unchanged from the phase-one result.
