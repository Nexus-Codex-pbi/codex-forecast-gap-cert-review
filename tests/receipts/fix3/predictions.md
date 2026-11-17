# Fix round 3: predictions (written before the red run, not rebased)

Head before fixes: e520f53 (f598ceb plus the build syntax check). Baseline at e520f53 in a scratch copy:
FIX1 34/34, FIX2 16/16, FIX2-UNIT 12/12, model 11/11 mutants (15:48-15:50, load 33-35).

Build probe (done, falsified the assumption that webpack rejects broken source): `const q = 1 2;` built with
exit 0 at f598ceb; exit 1 after e520f53. An unclosed brace already failed (exit 1) through webpack.

Red run of the new suites at e520f53, predicted:

| Check | Predicted at e520f53 | Reason |
| --- | --- | --- |
| U1 non-Latin sign/zero (ar-EG, fa-IR, bn-BD) | FAIL | format.ts tests ASCII [1-9] |
| U2 subnormal ticks bounded + finite | FAIL (timeout on -MIN..MIN, empty ticks on 0..MIN) | step underflows |
| U5 percent extreme finite text | FAIL ("Infinity%" / "∞%") | n * 100 overflows |
| B1 ar-EG accessible names, ticks, last label carry sign | FAIL | same as U1 |
| B2 MIN_VALUE rows: no NaN attribute in any style | FAIL (Lines 7, Columns 6, Rows 4 NaN attrs per Codex) | empty ticks |
| B4 last-dot click selects its row, menu carries its id | FAIL (select [], clear 1) | dot outside bound group |
| B5 1e308/5e307 at 0.0%: no "Infinity" text | FAIL | as U5 |
| B6 singleton Forecast mark in Lines | FAIL (no mark near y(100)) | path is a bare M |
| B7 Columns HC 200x150 caption glyphs vs bars | FAIL (row 1 bar crosses the caption) | no mark avoidance |
| B8 default gap fill composite >= 3:1 (light, dark, bare dark) | FAIL (1.53-2.07) | opacity .3 |
| B8 user-set fill colour stays verbatim | PASS (control) | |
| MUT3 survivors (meta, blur, menu xy, Home, forecast tooltip) | PASS at head (they pin existing behaviour) | |

Runner (item 3) self-test at e520f53: predicted FAIL: build failure and harness exception counted as caught,
unknown selector exits 0.

Control after all fixes (must not move): FIX1 34/34, FIX2 16/16, FIX2-UNIT 12/12, model 11/11,
package-check ALL OK with css + licence call, schema OK. Predicted suite deltas: FIX1/FIX2 counts unchanged;
new FIX3 and FIX3-UNIT suites all green; mutate.py control passes, every mutant killed by a named assertion,
0 harness errors.
