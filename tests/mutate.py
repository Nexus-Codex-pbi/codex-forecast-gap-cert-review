"""Mutation runner (fix rounds 1-5).

Each mutant: copy the repository (node_modules symlinked) to scratch, apply ONE exact source edit
(the anchor must occur exactly once), rebuild the harness bundle and run only the named check(s)
that must catch it. Run serially; never under `timeout`.

Fix round 3 (Codex review 3, item 3): a mutant is KILLED only when its gate runner exits 1, prints its
completed summary line, and prints at least one `FAIL <name>` line for a selected check. A build failure,
an `ERROR` line (harness exception), exit 2, a missing summary, an empty or unknown selection, or an
unexplained nonzero exit is a HARNESS ERROR: it never counts as a kill and makes the run exit nonzero.
The control (no edit) always runs, even under a name filter, and must survive with its checks passing.
Fix round 4 (item 5): the run exits 2 when any mutant is a harness error, 1 on a survivor, 0 when all are killed.
Fix round 5 (item 8): a mutant of a TypeScript file is type-checked (`tsc --noEmit`) before it is built; a type error
is a HARNESS ERROR (the bundler strips types, so a type-only error used to build and could be scored on behaviour).

    python3 -B tests/mutate.py [name-substring ...]   run mutants (control always included)
    python3 -B tests/mutate.py --anchors              every anchor occurs exactly once (no build)
    python3 -B tests/mutate.py --self-test            injected controls for the runner itself
"""
import json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V, R, M, F, S = "src/visual.ts", "src/renderers.ts", "src/model.ts", "src/format.ts", "style/visual.less"

# (name, file, anchor, replacement, gate). gate: "model" (model-tests.cjs, all fixtures); a list of fix1.py
# check-name substrings; ("fix2", [...]) / ("fix3", [...]) for those suites; ("unit", None) fix2-unit.cjs;
# ("unit3", [...]) fix3-unit.cjs.
MUTANTS = [
    ("control", M, "export function compute", "export function compute", ["F1", "F2", "F7", "MUT-"]),
    # Reviewer's eleven, re-anchored to the fix-1 source.
    ("polarity-bad-ignored", V, '!== (polarity === "bad")', "!== false", ["MUT-polarity-bad"]),
    ("rowcap-always", V, "if (dv.metadata.segment || category.values.length > count)", "if (true)", ["F7-row-limit"]),
    ("negbias-notice-gone", V, "if (model.negativeSum && s.comparison", "if (false && s.comparison", ["MUT-negative-bias-notice", "F3-notice"]),
    ("bg-show-ignored", V, "const bgOn = s.background.show.value !== false;", "const bgOn = true;", ["F2-background-off"]),
    ("padding-setting-ignored", V, "bound(v.value, 12, 0, 80) + 2", "12 + 2", ["MUT-padding"]),
    ("bracket-clearance-gone", V, "bound(v.value, 12, 0, 80) + 2", "bound(v.value, 12, 0, 80)", ["MUT-padding"]),
    ("showbias-ignored", V, "const showBias = s.comparison.showBias.value !== false;", "const showBias = true;", ["MUT-show-bias"]),
    # Fix round 14, F4: keep-report-colours-ignored retired (Keep report colours removed; R14-F4-* below).
    ("labellast-ignored", R, "const lastText = !columns && p.labelLast && last", "const lastText = !columns && true && last", ['MUT-label-last']),  # fix round 11: re-anchored to plotPlan/paintPlot
    ("ratio-precision-49", M, "n.toString(2).length - 54", "n.toString(2).length - 49", "model"),
    # Desktop fix round 1, fix 3: re-anchored (the shading is cut at the crossing and at the period midpoint).
    ("crossing-split-off", R, "const cross = da * db < 0 ?", "const cross = false ?", ["MUT-crossing-split"]),
    # Per-item mutants for this round.
    ("F1-stylesheet-import-gone", V, 'import "./../style/visual.less";', "", ["F1"]),
    ("F2-page-ink-ignored", V, 'contrastRatio(pageFg, pageBg) >= 4.5 ? pageFg : contrastRatio(pageInk, pageBg) >= 4.5 ? pageInk : contrastInk(pageBg, "#000000", "#ffffff")', '"#242433"', ["F2-background-off"]),
    ("F2-sign-text-guard-off", V, "contrastRatio(c, surface) >= 4.5 ? c : ink", "true ? c : ink", ["F2"]),
    # Fix round 14, F4: F2-mark-guard-off retired (an explicit mark colour is drawn verbatim; there is no mark guard).
    ("F3-bias-signed-denominator", M, "100n, aSum < 0n ? -aSum : aSum)", "100n, aSum)", "model"),
    # Fix round 5 retired F4-numbers-ellipsised as equivalent: item 6 removed the Columns cell-width cap, the last
    # numeric label with a maxWidth, so `if (s.numeric) return null;` is unreachable (grep: no numeric: true spec
    # carries maxWidth). Survived the 9a81296 catalogue run with FIX1 1/1.
    ("F4-auto-units-off", F, "maxAbs >= 1e9 ? 1e9 : maxAbs >= 1e6 ? 1e6 : maxAbs >= 1e4 ? 1e3 : 1", "1", ["F4-auto-display-units"]),
    ("F6-rows-always-scroll", R, "if (Lw.miss === missFull && n * rw <= bodyH + .5) {", "if (n < 2 && Lw.miss === missFull && n * rw <= bodyH + .5) {", ["F6-rows-compress"]),
    ("F6-rows-never-compress", R, "let rowH = scroll ? rowMin : Math.max(rowMin, Math.min(rowMax, Math.floor(bodyH / Math.max(1, n))));", "let rowH = rowMax;", ["F6-rows-compress"]),
    ("F6-compact-off", V, "let compact = innerH < 190 || innerW < 240;", "let compact = false;", ["F6-small-sizes"]),
    ("F6-plot-scrolls", S, ".fg-plot { flex: 1 1 0; min-height: 0; min-width: 0; overflow: hidden;", ".fg-plot { flex: 1 1 0; min-height: 0; min-width: 0; overflow: auto;", ["F6-small-sizes"]),
    ("F8-tiny-floor-gone", F, "if (a < floor) return signed ? `${n > 0 ? \"+\" : MINUS}${floorText}` : floorText;", "", ["F8"]),
    ("F9-date-format-ignored", V, "const asDate = dateFn(catFormat, F)", "const asDate = dateFn(null, F)", ["F9"]),
    ("F10-toLocaleString-back", F, "if (!s.mask) return this.F.fixed(Math.max(1, s.intZeros), min, max, s.group).format(v);", "if (!s.mask) return v.toLocaleString(this.F.locale, { minimumFractionDigits: min, maximumFractionDigits: max });", ["F10"]),
    ("LOW-roving-off", V, 'node.setAttribute("tabindex", i === 0 ? "0" : "-1");', 'node.setAttribute("tabindex", "0");', ["LOW-roving"]),
    ("DRAWN-nice-ticks-off", R, "for (const m of [1, 2, 2.5, 5, 10])", "for (const m of [1, 3, 7, 10])", ["DRAWN-nice-ticks"]),
    ("DRAWN-last-dot-ink", R, "r: 4, fill: lastDot[0]", "r: 4, fill: p.ink", ['DRAWN-A']),  # fix round 11: re-anchored to plotPlan/paintPlot
    ("DRAWN-shading-faint", R, '"fill-opacity": p.hc ? 0 : connect ? .3 :', '"fill-opacity": p.hc ? 0 : connect ? .08 :', ["DRAWN-shading"]),
    # Fix round 2: gate ("fix2", [check substrings]) runs tests/fix2.py; ("unit", None) runs tests/fix2-unit.cjs.
    # Fix round 14, F4: ITEM1-keep-default-true retired (the toggle is removed; fix2 ITEM1-keep-report-colours-removed).
    # Fix round 6, item 4: gap labels take the mark test in the solve (layout() keeps it for every other label).
    # Fix round 11 retired ITEM2-avoid-off with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 11 retired ITEM2-segments-ignored with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    ("ITEM3-none-fallback-restored", V, "const u = chooseUnits(units, maxAbs,", "const u = chooseUnits(units === \"none\" && maxAbs >= 1e6 ? \"auto\" : units, maxAbs,", ("fix2", ["ITEM3"])),
    ("ITEM4-fold-off", V, "if (compact && notices) fold(notices);", "if (false && notices) fold(notices);", ("fix2", ["ITEM4"])),
    # Fix round 5: a short card now sheds its title first, so fix2 ITEM4's cards no longer reach a plot under 60 px;
    # fix5 ITEM5's 216 short renders do.
    ("ITEM4-svg-min-60", R, "Math.max(PLOT_MIN_W, Math.floor(p.width)), height = Math.max(1, Math.floor(p.height));", "Math.max(PLOT_MIN_W, Math.floor(p.width)), height = Math.max(60, Math.floor(p.height));", ("fix5", ["ITEM5"])),  # fix round 11: re-anchored (R5 names the 60 px width floor)
    ("ITEM4-period-axis-always", R, "const axisRoomAll = axisRoom && n > 0 &&", "const axisRoomAll = n > 0 &&", ('fix13', ['R13-L1-axis-only'])),  # fix round 11: re-anchored to plotPlan/paintPlot (R1b arrangement loop); fix round 13: to L1's axis room, and caught by fix13 (it survived fix5 ITEM5 on 35f8566 as well)
    ("ITEM5-head-never-yields", R, "for (const [hh, fh] of [[lineH + 4, lineH + 6], [0, lineH + 6], [0, 0]]) {", "for (const [hh, fh] of [[lineH + 4, lineH + 6], [lineH + 4, 0]]) {", ("fix2", ["ITEM5"])),
    ("ITEM5-gap-never-yields", R, "const showGap = withGap >= want;", "const showGap = true;", ("fix2", ["ITEM5"])),
    # Fix round 6, item 3: fix2's two tiny Rows sizes at fonts 18 and 24 now drop the scale (the 2 px gaps), so the
    # scale's baseline is pinned by fix6's strip check at fonts 9-24 on cards that keep it.
    ("R6I3-head-baseline-fixed", R, "    const headY = headH - Math.ceil(font * .32) - 1;\n", "    const headY = headH - 5;\n", ("fix6", ["ITEM3-rows-heads"])),
    ("ITEM5-foot-baseline-back", R, "footH - Math.ceil(font * .32) - 1,", "footH - 5,", ("fix6", ["ITEM3-rows-heads"])),
    ("ITEM6-full-height-grid", R, "        if (L.twoLine) {\n            let d", "        if (false) {\n            let d", ("fix2", ["ITEM6"])),
    ("ITEM6-band-ignores-text", R, ", trackY - (textY + font * .3) - .5));", "));", ("fix2", ["ITEM6"])),
    ("ITEM7-browser-hides-scrollbars", "tests/browser.py", ', ignore_default_args=["--hide-scrollbars"])', ")", ("fix2", ["ITEM7"])),
    ("ITEM7-fix1-hides-scrollbars", "tests/fix1.py", ', ignore_default_args=["--hide-scrollbars"])', ")", ("fix2", ["ITEM7"])),
    # Format parity 2026-12-03: re-anchored, the period labels now take p.textMuted (Comparison > Secondary text).
    ("ITEM8-end-anchors-back", R, 'periodY, { cls: "fg-period", color: p.textMuted, font, anchor: "middle",', 'periodY, { cls: "fg-period", color: p.textMuted, font, anchor: i === n - 1 && !columns ? "end" : "middle",', ("fix2", ["ITEM8"])),
    ("ITEM8-no-inset", R, "Math.max(6, axis ? half(n - 1) : 0, lastText === null ? 0 : lastW + 7)", "Math.max(6, lastText === null ? 0 : lastW + 7)", ('fix11', ['R11-R2-period-axis-geometry'])),  # fix round 11: re-anchored to plotPlan/paintPlot; fix2 ITEM8 no longer catches it (the label bounds keep an end label inside the svg; ITEM8 never measured the gap), so caught by R11-R2-period-axis-geometry
    ("ITEM8-stub-cap-back", R, "Math.min(Math.max((chartRight - chartLeft) / 3, (width - 4) / 2),", "Math.min((chartRight - chartLeft) / 3,", ("fix2", ["ITEM8"])),
    ("ITEM8-axis-gap-back", R, "gap = tight ? 6 : 12;", "gap = tight ? 6 : 8;", ('fix11', ['R11-R2-period-axis-geometry'])),  # fix round 11: re-anchored to plotPlan/paintPlot; fix2 ITEM8 no longer catches it (the label bounds keep an end label inside the svg; ITEM8 never measured the gap), so caught by R11-R2-period-axis-geometry
    ("ITEM9-unstable-threshold-1pct", M, "* 10n < aAbs;", "* 100n < aAbs;", "model"),
    ("ITEM9-zero-sum-notice-gone", V, "if (model.zeroSum && s.comparison", "if (false && s.comparison", ("fix2", ["ITEM9"])),
    ("ITEM9-unstable-notice-gone", V, "if (model.unstable && s.comparison", "if (false && s.comparison", ("fix2", ["ITEM9"])),
    ("ITEM9-floor-unsigned", F, 'return signed ? `${n > 0 ? "+" : MINUS}${floorText}` : floorText;', "return floorText;", ("fix2", ["ITEM9"])),
    ("ITEM9-gap-unsigned", V, 'u.divisor === 1 ? { signed: true, mode: "less" }', 'u.divisor === 1 ? { signed: false, mode: "less" }', ("fix2", ["ITEM9"])),
    ("ITEM9-hyphen-minus-back", F, "const lead = n < 0 && !useNeg ? MINUS :", 'const lead = n < 0 && !useNeg ? "-" :', ("fix2", ["ITEM9"])),
    ("ITEM9-plural-always", V, 'model.skipped === 1 ? "skippedOne" : "skipped"', '"skipped"', ("fix2", ["ITEM9"])),
    ("ITEM10-bars-never-hollow", R, "const hollow = p.hollowBelow && r.gap < 0;", "const hollow = false;", ("fix2", ["ITEM10"])),
    ("ITEM10-legend-twin-off", V, 'svg => el(svg, "rect", twin ? {', 'svg => el(svg, "rect", false ? {', ("fix2", ["ITEM10"])),
    # Fix round 5 retired DEV-text-pointer-events-back as equivalent: item 1 paints a pointer target over every data
    # label, so restoring text pointer events changes no hit. Probe (scratch fg_fix5_ptr.py): pointer events forced on
    # for every plot text, 3 styles x 6 fixtures x 8 sizes x density 50/100: 4194 texts, 0 topmost over a mark.
    # Reviewer's fix-1 survivors, each now with a non-timing catcher. Retired: none-units-fallback-removed (its
    # edit IS the item-3 fix; ITEM3-none-fallback-restored is the inverse) and minus-zero-strip-gone (the branch
    # was unreachable and is removed; tests/receipts/fix2/minus-zero-equivalence.txt).
    ("bg-click-clear-gone", V, "this.selection.clear().then(() => this.applySelection());\n    };", "};", ("fix2", ["MUT2-background-click"])),
    ("placer-tolerance-12", R, "Math.max(o.l, b.l) > -1 &&", "Math.max(o.l, b.l) > -12 &&", ("unit", None)),
    ("yy-is-yyyy", F, 'case "yy": return pad(d.getFullYear() % 100);', 'case "yy": return pad(d.getFullYear(), 4);', ("fix2", ["MUT2-two-digit-year"])),
    ("exp-threshold-1e30", F, "if (s.exp || o.forceExp || !(lg < 15))", "if (s.exp || o.forceExp || !(lg < 30))", ("fix4", ["ITEM1-scaled"])),
    ("allow-interactions-ignored", V, "if (this.host.hostCapabilities?.allowInteractions === false || !this.marks[i]) return;", "if (!this.marks[i]) return;", ("fix2", ["MUT2-allow-interactions"])),
    ("seps-always", R, "if (L.twoLine && i < n - 1)", "if (i < n - 1)", ("fix2", ["MUT2-row-separators"])),
    # Fix round 3. Codex review 3's five survivors, each pinned by an exact witness in tests/fix3.py.
    ("MUT3-meta-select-gone", V, "=> e.ctrlKey || e.metaKey || e.shiftKey;", "=> e.ctrlKey || e.shiftKey;", ("fix3", ["MUT3-meta"])),  # fix round 14: re-anchored (F5, one multi-select rule)
    ("MUT3-blur-tooltip-noop", V, '        on("focusout", () => this.hideTooltip());\n', '        on("focusout", () => undefined);\n', ("fix3", ["MUT3-blur"])),
    # Desktop fix round 1, fix 2: re-anchored (markAt now also takes the pointer position, so the bare object is not unique).
    ("MUT3-menu-coordinate-zero", V, "this.marks[i].id : {}, { x: event.clientX, y: event.clientY }", "this.marks[i].id : {}, { x: 0, y: 0 }", ("fix3", ["MUT3-context-menu"])),
    ("MUT3-home-to-last", V, 'else if (e.key === "Home") this.moveFocus(0);', 'else if (e.key === "Home") this.moveFocus(this.marks.length - 1);', ("fix3", ["MUT3-home"])),
    ("MUT3-forecast-tooltip-actual", V, "value: forecastText(row.forecast) }", "value: actualText(row.actual) }", ("fix3", ["MUT3-tooltip"])),
    # Item 1: sign and zero decided numerically. Fix round 4 retired I1-currency-ascii-test-back,
    # I1-paren-ascii-test-back, I1-scaled-ascii-test-back (their code was replaced by the token-aware formatter)
    # and I1-rounding-in-locale-digits (English locales only: en-US, en-GB and en-AU share digits, so it is
    # equivalent); tests/receipts/fix4/mutants-retired.txt.
    # Item 2: bounded, finite ticks.
    ("I2-all-guards-gone", R, '    if (!(mag > 0) || !Number.isFinite(mag)) return fallback;\n    let step = 10 * mag;\n    for (const m of [1, 2, 2.5, 5, 10]) { if (span * (end / (m * mag)) <= count + 1e-9) { step = m * mag; break; } }\n    const i0 = Math.floor(lo / step + 1e-9), i1 = Math.ceil(hi / step - 1e-9);\n    if (!(step > 0) || !Number.isFinite(step) || !Number.isFinite(i0) || !Number.isFinite(i1) || i1 - i0 > count + 2) return fallback;\n', '    let step = 10 * mag;\n    for (const m of [1, 2, 2.5, 5, 10]) { if (span * (end / (m * mag)) <= count + 1e-9) { step = m * mag; break; } }\n    const i0 = Math.floor(lo / step + 1e-9), i1 = Math.ceil(hi / step - 1e-9);\n', ("unit3", ["U2"])),
    ("I2-final-check-gone", R, "return ok ? { ticks, step } : fallback;", "return { ticks, step };", ("unit3", ["U2"])),
    # Item 4: the last dot is part of its row's mark.
    ("I4-last-dot-outside-group", R, "if (lastDot && i === n - 1) node(group, \"circle\"", "if (lastDot && i === n - 1) node(svg, \"circle\"", ('fix3', ['ITEM4'])),  # fix round 11: re-anchored to plotPlan/paintPlot
    # Item 5: finite percent values never print Infinity.
    # Fix round 5: re-anchored on expParts, now the one source of mantissa and exponent digits.
    ("I5-scaled-percent-overflows", F, 'const [m, e] = a.toExponential(p).split("e");\n    return [m, Number(e) + shift];', 'const [m, e] = (a * Math.pow(10, shift)).toExponential(p).split("e");\n    return [m, Number(e)];', ("unit3", ["U5"])),
    ("I5-single-percent-overflows", F, "if (s.exp || o.forceExp || !(lg < 15))", "if (s.exp || o.forceExp)", ("unit3", ["U5"])),
    ("I5-scaled-percent-overflows-browser", F, 'const [m, e] = a.toExponential(p).split("e");\n    return [m, Number(e) + shift];', 'const [m, e] = (a * Math.pow(10, shift)).toExponential(p).split("e");\n    return [m, Number(e)];', ("fix3", ["ITEM5"])),
    # Item 6: an isolated Forecast value has a point mark in Lines.
    ("I6-forecast-ring-gone", R, 'if (!columns && r.forecast !== null && isolated(i, "forecast"))', "if (false)", ("fix3", ["ITEM6"])),
    ("I6-isolated-means-first-only", R, '(i === 0 || rows[i - 1][key] === null) && (i === n - 1 || rows[i + 1][key] === null)', "n === 1", ("fix3", ["ITEM6"])),
    # Item 7: the Forecast caption is never placed where a bar paints over it, and moves rather than drops.
    ("I7-caption-avoid-off", R, "placer, bounds: [chartLeft, chartRight], avoid })) break;", "placer, bounds: [chartLeft, chartRight] })) break;", ("fix3", ["ITEM7"])),
    ("I7-below-spots-gone", R, "if (below + cf * .3 <= bottom) spots.push(", "if (false) spots.push(", ('fix3', ['ITEM7'])),  # fix round 11: re-anchored to plotPlan/paintPlot
    # Item 8: the gap encoding reaches 3:1 (connectors while sparse, a 3:1 default fill when dense).
    ("I8-connectors-off", R, "const connect = !columns && !p.hc && n > 1 && cell >= 4;", "const connect = false;", ("fix3", ["ITEM8"])),
    ("I8-dense-alpha-ignored", R, "connect ? .3 : p.shadeAlpha(row)", "connect ? .3 : .3", ("fix3", ["ITEM8"])),
    ("I8-authored-alpha-adapts", V, "shadeAlpha: r => authored(sign(r)) ? .3 : shade[sign(r)]", "shadeAlpha: r => shade[sign(r)]", ("fix3", ["ITEM8"])),
    ("I8-alpha-target-2", V, "contrastRatio(mix(surface, c, a), surface) >= 3.05", "contrastRatio(mix(surface, c, a), surface) >= 2", ("fix3", ["ITEM8"])),
    ("ROOM-tight-gap-off", R, "const tight = height < 120, gap = tight ? 6 : 12;", "const tight = false, gap = tight ? 6 : 12;", ("fix3", ["ROOM"])),
    ("I2-tiny-tick-exponent-off", F, "    if (explicit || d > 20 || huge || !unique(ticks, labels)) {", "    if (explicit) {", ("fix4", ["ITEM2"])),
    # Fix round 4, item 5: Codex review 4's five survivors, each pinned by a named check in tests/fix4.py.
    ("MUT4-tooltip-coordinates-zero", V, "coordinates: point,", "coordinates: [0, 0],", ("fix4", ["MUT4-tooltip-coordinates"])),
    ("MUT4-keyboard-select-single", V, "e.stopPropagation(); this.select(i, multi(e)); }", "e.stopPropagation(); this.select(i, false); }", ("fix4", ["MUT4-keyboard"])),  # fix round 14: re-anchored (F5)
    ("MUT4-root-menu-not-cancelled", V, "    private context = (event: MouseEvent) => {\n        event.preventDefault();\n", "    private context = (event: MouseEvent) => {\n", ("fix4", ["MUT4-root-context-menu"])),
    ("MUT4-gap-tooltip-shows-actual", V, '{ displayName: this.t("gap"), value: gapText(row.gap) }', '{ displayName: this.t("gap"), value: actualText(row.actual) }', ("fix4", ["MUT4-tooltip-rows"])),
    ("MUT4-idle-escape-swallowed", V, "        else return;\n        event.preventDefault(); event.stopPropagation();\n    };", "        event.preventDefault(); event.stopPropagation();\n    };", ("fix4", ["MUT4-idle-escape"])),
    # Fix round 4, items 1-4: one mutant per new formatter and contrast guard.
    ("I1F-percent-unscaled", F, 'else if (c === "%") out.push({ k: "lit", v: c, shift: 2 });', 'else if (c === "%") out.push({ k: "lit", v: c, shift: 0 });', ("fix4", ["ITEM1-custom"])),
    ("I1F-quoted-percent-scales", F, "out.push({ k: \"lit\", v: format.slice(i + 1, stop) }); i = stop;", "out.push({ k: \"lit\", v: format.slice(i + 1, stop), shift: format.slice(i + 1, stop).includes(\"%\") ? 2 : 0 }); i = stop;", ("fix4", ["ITEM1-custom"])),
    ("I1F-scaling-comma-ignored", F, ") - 3 * scaling,", "),", ("fix4", ["ITEM1-scaled"])),
    ("I1F-negative-section-ignored", F, "const useNeg = n < 0 && !!negative && !negative.empty;", "const useNeg = false;", ("fix4", ["ITEM1-custom"])),
    ("I1F-currency-tag-dropped", F, 'if (symbol) out.push({ k: "lit", v: symbol });', "", ("fix4", ["ITEM1-custom"])),
    ("I1F-fraction-form-accepted", F, 'else if (c === "?" || c === "/" || c === "@") throw new Unsupported(c);', 'else if (c === "@") throw new Unsupported(c);', ("fix4", ["ITEM1-scaled"])),
    ("I1F-huge-drops-unit", F, 'return lead + this.wrap(s, this.expBody(s, a, s.shift, min, max, o), { ...o, unit: "" });', "return lead + this.expBody(s, a, s.shift, min, max, o);", ("fix4", ["ITEM1-scaled"])),
    # Fix round 5: literal-only ticks are now blank before this line, so fix4's Confidential case no longer reaches it;
    # a sign-less negative section does.
    ("I2F-shared-labels-kept", F, 'return labels.map(l => l && (count.get(l) || 0) > 1 ? "" : l);', "return labels;", ("fix5", ["ITEM8-signless"])),
    ("I5R8-exponent-search-last-try-kept", F, "        if (!found) labels = !explicit && d <= 20 && !huge ? fixed : exact ?? labels;\n", "", ("fix5", ["ITEM8-signless"])),
    ("I3F-blend-off", V, "if (bgOn || hc) return c;", "if (true) return c;", ("fix4", ["ITEM3-default"])),
    ("I3F-paint-opacity-ignored", V, "contrastRatio(mix(pageBg, m, alpha), pageBg) >= target", "contrastRatio(mix(pageBg, m, 1 + alpha * 0), pageBg) >= target", ("fix4", ["ITEM3-default"])),
    ("I3F-ink-fallback-off", V, 'contrastRatio(pageInk, pageBg) >= 4.5 ? pageInk : contrastInk(pageBg, "#000000", "#ffffff")', "pageInk", ("fix4", ["ITEM3-default"])),
    ("I3F-bracket-unblended", V, 'const accent = reach(dark ? "#bea4ed" : "#8056cf", 1.3);', 'const accent = dark ? "#bea4ed" : "#8056cf";', ("fix4", ["ITEM3-default"])),
    ("I3F-fill-on-blended", V, "if (bgOn || hc) return c;", "if (hc) return c;", ("fix4", ["ITEM3-fill-on"])),
    ("I4F-less-form-off", F, '            if (mode === "less") return lead + this.wrap(s, "<" + this.fixed(s, Math.pow(10, -max), max, max), o);\n', "", ("fix4", ["ITEM4"])),
    # Fix round 4, item 6: one mutant per new density / placement / axis guard.
    # Fix round 5: density now draws the largest `quota` of one arrangement, so ignoring the quota keeps every count
    # monotone; "0 shows none" (fix5 ITEM8-density-ends) is the contract that kills it.
    ("I6D-quota-ignored", R, "                if (picked.length >= q) break;\n", "", ('fix5', ['ITEM8-density-ends'])),  # fix round 11: re-anchored to plotPlan/paintPlot
    ("I6D-largest-first-off", R, "const order = cands.sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap) || b.i - a.i);", "const order = cands;", ('fix4', ['ITEM6-density-monotone'])),  # fix round 11: re-anchored to plotPlan/paintPlot
    ("I6D-setting-unbounded", V, "const density = Math.round(bound(s.comparison.labelDensity.value, 50, 0, 100));", "const density = Number(s.comparison.labelDensity.value);", ("fix4", ["ITEM6-density-setting"])),
    # Fix round 11 retired I6D-line-avoid-off with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 5 retired I6D-gap-placer-off as equivalent: gap labels are arranged against a copy of the shared
    # placer passed to placeGapLabels, not the placer in their spec. I4P-arrangement-ignores-labels replaces it.
    # Retired as equivalent before commit (fix round 4): labelQuota's own density > 0 and <= 100 guards repeated the
    # visual's clamp (I6D-setting-unbounded kills that clamp) and were removed; so was a "below the plot" guard
    # that could not fire (a below spot always ends above the period labels the placer already holds).
    # Fix round 11 retired I6D-top-edge-off with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    ("I6D-caption-top-edge-off", R, "            if (cy - cf * .95 < q.bandBottom) continue;\n", "", ('fix11', ['R11-R1-caption-out-of-the-band'])),  # fix round 11: re-anchored to plotPlan/paintPlot; fix4 ITEM6-glyph no longer reaches the band (round 11), so caught by R11-R1-caption-out-of-the-band
    ("I6D-first-period-off", R, "    if (periodAxis && n > 1 && order[order.length - 1] !== 0) order.splice(1, 0, 0);\n", "", ("fix4", ["ITEM6-period"])),
    # Fix round 5 retired I6D-gaplabel-takes-clicks as equivalent, for the same reason as DEV-text-pointer-events-back:
    # a gap label lies under its own item 1 pointer target, so its own pointer events reach nothing.
    # Fix round 5. Item 1: a data label acts on its own period.
    ("I5R1-label-target-ignored", V, '        const proxy = (target as Element | null)?.closest?.("[data-hit-row]");\n', '        const proxy = null as Element | null;\n', ("fix5", ["ITEM1"])),
    ("I5R1-no-label-targets", R, "        labelTarget(svg, el, b.i, p.surface);\n", "", ('fix5', ['ITEM1'])),  # fix round 11: re-anchored to plotPlan/paintPlot
    # Item 2: scientific ticks state their own value.
    ("I5R2-mask-digits-win", F, "o.mantissa !== undefined ? Math.max(0, Math.min(20, Math.floor(o.mantissa))) : spec ? max :", "spec ? max : o.mantissa !== undefined ? Math.max(0, Math.min(20, Math.floor(o.mantissa))) :", ("fix5", ["ITEM2"])),
    ("I5R2-explicit-fixed-point", F, "    const explicit = nf.sections.some(s => !!s.exp);\n", "    const explicit = false;\n", ("fix5", ["ITEM2"])),
    # Item 3: named formats (Codex review 5's two named-format survivors, now killed by the hand-written table).
    ("own-named-scientific-fixed", F, '"scientific": "0.00E+00"', '"scientific": "0.00"', ("fix5", ["ITEM3-named"])),
    ("own-named-fixed-three-digits", F, '"fixed": "0.00"', '"fixed": "0.000"', ("fix5", ["ITEM3-named"])),
    # Fix round 13, L3: GENERAL is now "0.###" too, so the old replacement was the same text; the grouped form is written out.
    ("I5R3-general-number-grouped", F, '"general number": "0.###"', '"general number": "#,0.###"', ("fix5", ["ITEM3-named"])),
    ("I5R3-currency-general", F, 'if (key === "currency") { named = currencyFormat(F.locale);', 'if (key === "currency") { named = null;', ("fix5", ["ITEM3-named"])),
    # Fix round 13, L3: a negative value in a literal-only format now prints "-" before the literal, as Power BI does; the
    # mutant (was I5R3-literal-sign-back) drops that sign again.
    ("I5R3-literal-sign-dropped", F, "        const [s0] = this.sectionFor(n);\n", "        const [s0] = this.sectionFor(n);\n        if (!s0.digits && s0.pre) return s0.pre;\n", ("fix5", ["ITEM3-named"])),
    ("I5R3-literal-ticks-kept", F, '    labels = labels.map((l, i) => nf.statesNumber(ticks[i]) ? l : "");\n', "", ("fix5", ["ITEM8-literal-section"])),
    ("I5R3-unknown-currency-silent", V, 'if (!actualFormat.currencyKnown || !forecastFormat.currencyKnown) notice("currencyUnknown");', "", ("fix5", ["ITEM3-currency"])),
    # Item 4: a larger card never shows fewer labels.
    # Fix round 11 retired I5R4-fixed-side-offset with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 11 retired I5R4-fixed-lift with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 6: arrangements compare the labels they show (capped at the quota), not the labels they stand.
    # Fix round 10 retired R6I9-no-position-arrangement with its code: fix 2 removed the by-position arrangement (gap labels are the
    # longest fitting prefix of one fixed order), so its anchor no longer exists.
    # Fix round 11 retired R6I4-ceiling-follows-density with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 10 retired R6I9-ties-go-to-position with its code: fix 2 removed the by-position arrangement (gap labels are the
    # longest fitting prefix of one fixed order), so its anchor no longer exists.
    # Fix round 11 retired I4P-arrangement-ignores-labels with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Item 5: short cards shed the title, then the axis labels, then the plot.
    # Retired before the catalogue run (measured survivors, disclosed in the fix round 5 report): "svg at least 24 px"
    # is equivalent at the default 12 px font (plotNeeds().any is 24 px, so no painted plot is shorter), and "re-arrange
    # per quota" changes which labels stand without breaking any stated contract.
    ("I5R5-title-never-shed", V, "const pick = chromeOrder ? tries.find(([t, l]) => holds(t, l)) : undefined;", "const pick = tries.find(() => true);", ("fix5", ["ITEM5"])),  # fix round 11: re-anchored to the R4 arrangement
    ("I5R5-plot-always-drawn", V, "            if (plot.clientHeight < needs.any) {\n", "            if (false) {\n", ("fix5", ["ITEM5"])),
    ("I5R5-shed-title-not-named", V, "const titled = (text: string) => shedTitle ? `${shedTitle}. ${text}` : text;", "const titled = (text: string) => text;", ("fix5", ["ITEM5"])),
    ("I5R5-shed-title-not-in-tooltip", V, "                ...(shedTitle ? [{ displayName: this.t(\"titleShed\"), value: shedTitle }] : []),\n                { displayName: category.source.displayName, value: row.label },", "                { displayName: category.source.displayName, value: row.label },", ("fix5", ["ITEM5"])),
    # Item 6: Rows hides Label density; small Columns cards label their largest gaps.
    ("I5R6-density-shown-in-rows", V, '            s.comparison.labelDensity.visible = style !== "rows";\n', "", ("fix5", ["ITEM6-rows"])),
    # Fix round 11 retired I5R6-columns-cell-width-cap with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 11 retired I5R6-columns-bars-ignored with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 11 retired I5R6-columns-beyond-only with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Codex review 5's other two survivors, each now pinned by a named contract check in tests/fix5.py (item 8).
    ("own-density-rounds-down", R, "Math.ceil(candidates * density / 100)", "Math.floor(candidates * density / 100)", ("fix5", ["ITEM8-density-ends"])),  # fix round 14: re-anchored (F1, the quota is a share of the candidates)
    ("own-microtick-six-digits", F, "const d = Math.max(decimalsFor(step * scale), minDigits);", "const d = Math.min(6, Math.max(decimalsFor(step * scale), minDigits));", ("fix5", ["ITEM8-micro-ticks"])),
    # Fix round 6 (independent Claude review 6 of dcaa6e8). Item 1: .NET standard format strings.
    ("R6I1-standard-formats-ignored", F, "const standard = named === undefined && /^[a-z]\\d{0,2}$/i.test(format || \"\") ? standardFormat(format || \"\", F.locale) : null;", "const standard = null as StandardFormat | null;", ("fix6", ["ITEM1"])),  # fix round 13: re-anchored (L3 reads a standard letter as the shared formatter does)
    ("R6I1-N-ungrouped", F, 'case "N": return { format: `#,0${frac(given ? n : 2)}` };', 'case "N": return { format: `0${frac(given ? n : 2)}` };', ("unit", [])),
    ("R6I1-P-unscaled", F, 'case "P": return { format: `#,0${frac(given ? n : 2)}%` };', 'case "P": return { format: `#,0${frac(given ? n : 2)}"%"` };', ("unit", [])),
    ("R6I1-precision-ignored", F, 'case "C": return { format: currencyFormat(locale, given ? n : 2), currency: true };', 'case "C": return { format: currencyFormat(locale, 2), currency: true };', ("fix6", ["ITEM1"])),
    # Fix round 13, L3: hex values and hex ticks print through the shared formatter, which reads "X" / "x" itself, so the
    # hex.upper flag no longer reaches any text (the old mutant survived); re-anchored to the hex axis's labels.
    ("R6I1-hex-lowercase-only", F, 'Number.isInteger(t) ? nf.text(t) : ""', 'Number.isInteger(t) ? nf.text(t).toLowerCase() : ""', ("fix6", ["ITEM1"])),
    # Item 2: the last-actual label shares the gap labels' solve.
    # Fix round 11 retired R6I2-last-label-first-free-spot with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 11 retired R6I2-no-lower-connector-spots with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Item 3: Rows body below the heads, whole rows, two-line height after the scrollbar.
    ("R6I3-no-row-gap", R, "    const ROW_GAP = 2;\n", "    const ROW_GAP = 0;\n", ("fix6", ["ITEM3"])),
    ("R6I3-partial-rows", R, "body.style.height = `${scroll ? Math.max(rowH, Math.floor(bodyH / rowH) * rowH) : Math.min(bodyH, n * rowH)}px`;", "body.style.height = `${scroll ? bodyH : Math.min(bodyH, n * rowH)}px`;", ("fix6", ["ITEM3"])),
    ("R6I3-scrollbar-relayout-height-kept", R, "        if (rowMinOf(L.twoLine, L.miss) !== was) {\n", "        if (false) {\n", ("fix6", ["ITEM3"])),
    # Item 5: the currency is the host locale's stated region.
    ("R6I5-region-inferred", F, "try { region = locale ? new Intl.Locale(locale).region : undefined; }", "try { region = locale ? new Intl.Locale(locale).maximize().region : undefined; }", ("fix6", ["ITEM5"])),
    # Item 6: few rows grow, then centre.
    ("R6I6-old-row-cap", R, "const rowMax = L.twoLine ? Math.ceil(lineH * 3) : Math.max(28, Math.ceil(lineH * 3));", "const rowMax = L.twoLine ? Math.ceil(lineH * 2.2) : Math.max(28, Math.ceil(lineH * 1.9));", ("fix6", ["ITEM6"])),
    ("OWNER-row-scroller-cuts-a-row", R, "body.style.height = `${scroll ? Math.max(rowH, Math.floor(bodyH / rowH) * rowH) : Math.min(bodyH, n * rowH)}px`;",
     "body.style.height = `${scroll ? bodyH : Math.min(bodyH, n * rowH)}px`;", ("fix6", ["OWNER"])),
    ("OWNER-content-box-overflows", S, ".fg-content {\n        box-sizing: border-box;", ".fg-content {\n        box-sizing: content-box;", ("fix6", ["OWNER"])),
    ("R6I6-not-centred", "style/visual.less", "justify-content: center;", "justify-content: flex-start;", ("fix6", ["ITEM6"])),
    # Item 7: labels take their mark's opacity.
    ("R6I7-labels-not-dimmed", V, '            el.style.opacity = dim[k] ? ".35" : "";\n', "", ("fix6", ["ITEM7"])),
    # Item 8: one notation per axis, zero "0", the stated switch, uppercase E.
    ("R6I8-absolute-step-tolerance", F, "if (r >= 1 && Math.abs(x - r) < 1e-9 * x) return d;", "if (r >= 1 && Math.abs(x - r) < 1e-9) return d;", ("unit", None)),
    ("R6I8-zero-in-exponent", F, "        if (labels !== fixed && !explicit) labels = labels.map((l, i) => ticks[i] === 0 && nf.statesNumber(0) ? nf.zeroPlain() : l);\n", "", ("fix6", ["ITEM8"])),
    ("R6I8-lowercase-e", F, "        if (!spec) return `${mantissa}E${exponent < 0 ? MINUS : \"+\"}${Math.abs(exponent)}`;", "        if (!spec) return `${mantissa}e${exponent < 0 ? MINUS : \"+\"}${Math.abs(exponent)}`;", ("fix6", ["ITEM8"])),
    # Item 10: engineering masks; exponents carry no display unit.
    # Fix round 13, L3: engineering notation is gone (Power BI prints one significant integer digit); the mutant now puts it back.
    ("R6I10-engineering-restored", F, "const k = spec ? Math.max(1, s.intZeros) : 1;", "const k = spec && s.intPlaces > 1 ? s.intPlaces : 1;", ("fix6", ["ITEM10"])),
    ("R6I10-exponent-keeps-unit", F, 'return lead + this.wrap(s, this.expBody(s, a, s.shift, min, max, o), { ...o, unit: "" });', "return lead + this.wrap(s, this.expBody(s, a, s.shift, min, max, o), o);", ("fix6", ["ITEM10"])),
    # Item 11: a label beside its bar has a leader and stays on the bar end.
    # Fix round 11 retired R6I11-no-attached-fallback with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 11 retired R6I11-no-leader with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Fix round 11 retired R6I11-beside-off-the-end with its code: R1 removed the spot/leader placement (SpotSpec, spotPlace,
    # placeGapLabels, leaders); gap labels sit in the label band (the R11 band mutants cover the replacement).
    # Item 12: the period labels' em box is in the fit.
    ("R6I12-period-em-box-ignored", R, "const periodY = height - Math.max(tight ? 4 : 6, Math.ceil(font * .3))", "const periodY = height - (tight ? 4 : 6)", ("fix14", ["F6-period"])),  # fix round 14, F6: caught by its witness (it survived fix6 ITEM12)
    # Item 14: the reviewer's R4-R8 as permanent mutants (R6, the give-up pass, is gone with the pass: item 9).
    ("R6R4-gb-pays-dollars", F, 'GB: "GBP"', 'GB: "USD"', ("fix5", ["ITEM3-named"])),
    ("R6R5-shed-title-late", V, "return got.complete && got.counts.length", "return got.counts.length", ("fix5", ["ITEM5"])),  # fix round 11: re-anchored to the R4 arrangement
    ("R6R7-no-last-label-target", R, "            labelTarget(svg, el, n - 1, p.surface);\n", "", ('fix5', ['ITEM1'])),  # fix round 11: re-anchored to plotPlan/paintPlot
    ("R6R8-noplot-no-title", V, 'plot.setAttribute("aria-label", titled(this.t("plotHidden"', 'plot.setAttribute("aria-label", ((x: string) => x)(this.t("plotHidden"', ("fix6", ["ITEM14"])),
    ("I1-negative-zero-back", F, "            return this.zeroText(zero || pos, o);\n        }\n        return lead +", "            return lead + this.zeroText(zero || pos, o);\n        }\n        return lead +", ("unit3", ["U1"])),
    # Fix round 7 (Codex review 7). Finding 1: the header fits whole or sheds; finding 2: the last label keeps its descent.
    ("R7F1-fit-off", V, "const fitted = this.headerOverflow(content, [0, 0, 0, 0]);", "const fitted = false;", ("fix7", ["F1-reviewer"])),  # fix round 11: re-anchored
    ("R7F1-no-one-line", V, 'content.classList.add("fg-fit-line");', "", ("fix7", ["F1-reviewer", "F1-fit-order"])),
    ("R7F1-ellipsis-no-tooltip", V, 'else if (!el.title && !el.closest("[title]")) el.title = el.textContent || "";', 'else if (false) el.title = "";', ("fix7", ["F1-fit-order"])),
    ("R7F1-no-smaller-step", V, '() => { content.classList.add("fg-fit-small"); return true; },', "() => true,", ("fix7", ["F1-fit-order"])),
    ("R7F1-padding-never-yields", V, "() => this.yieldPadding(content, pads),", "() => false,", ("fix7", ["F1-reviewer", "F1-fit-order"])),
    # Retired with its code: "padding uncapped" survived F1-fit-order (FIX7 1/1, 592 s) because the fit's padding yield
    # already caps saved padding at the box (a padding the box cannot hold leaves the header no room, so it gives way).
    ("R7F1-marker-not-beside-bias", V, 'if (sub && notices?.classList.contains("fg-notices-folded")) sub.appendChild(notices);', "", ("fix7", ["F1-marker"])),
    ("R7F1-shed-marker-loses-notes", V, "const tip = [...unseen, ...(shedNotices ? noticeTexts : [])];", "const tip = [...unseen];", ("fix7", ["F1-fit-order"])),
    ("R7F1-bias-tooltip-lacks-text", V, 'if (el.classList.contains("fg-bias")) el.title = `${el.textContent}\\n${biasDef}`;', 'if (el.classList.contains("fg-bias")) el.title = biasDef;', ("fix7", ["F1-fit-order"])),
    ("R7F2-last-descent-ignored", R, "lastLimit(periodAxis) - lastVm.descent);", "lastLimit(periodAxis));", ('fix11', ['R11-R1-last-value-sits-on-its-limit'])),  # fix round 11: re-anchored to plotPlan/paintPlot; after R1 the last value sits at its point and fix7 F2's fixture never meets the limit, so caught by R11-R1-last-value-sits-on-its-limit
    # Fix round 8 (Codex review 8). Finding 1: Rows Miss is whole beside, on its own line, or absent; padding gives way
    # first. Finding 3: the last label's measured extent decides its spot.
    ("R8F1-category-stub-ignored", R, "if (beside >= catMin) return", "if (beside >= 0) return", ("fix8", ["F8-1"])),
    ("R8F1-padding-never-yields", V, "k < 4 && need > 0 && (pads[1] > 2 || pads[3] > 2)", "k < 4 && need < 0", ("fix8", ["F8-1"])),
    ("R8F1-no-own-line", R, 'missW <= w - 4 && rowMinOf(true, "own") <= room ? "own" : "none"', '"none"', ("fix8", ["F8-1"])),
    ("R8F1-own-line-same-baseline", R, 'const missY = L.miss === "own" ? base + lineH : base', "const missY = base", ("fix8", ["F8-1"])),
    ("R8F1-miss-always-beside", R, "const need = Math.ceil(catMin + 10 + missW + 2 - w);", "return { twoLine, showGap, missR, gapR, labelW: Math.max(20, beside), x0: 8, x1: w - 8, miss: \"same\" as MissAt, need: 0 };\n        const need = 0;", ("fix8", ["F8-1"])),
    ("R8F3-rounded-descent-back", R, "lastLimit(periodAxis) - lastVm.descent);", "lastLimit(periodAxis) - Math.ceil(font * .3));", ('fix11', ['R11-R1-last-value-sits-on-its-limit'])),  # fix round 11: re-anchored to plotPlan/paintPlot; after R1 fix8 F8-3's fixture never meets the limit, so caught by R11-R1-last-value-sits-on-its-limit
    # Fix round 9 (touched code only).
    ("R9A2-count-dropped-from-tooltip", V, "const tip = [...unseen, ...(shedNotices ? noticeTexts : [])];", "const tip = [...shedLines, ...(shedNotices ? noticeTexts : [])];", ("fix9", ["GATE-A2"])),
    ("R9A2-count-dropped-from-accessible-text", V, 'if (unseen.length) span(summary, "fg-sr", unseen.join(". "));', 'if (shedLines.length) span(summary, "fg-sr", shedLines.join(". "));', ("fix9", ["GATE-A2"])),
    ("R9A3-sign-from-rounded-value", M, "model.bias = fSum > aSum ? Number.MIN_VALUE : -Number.MIN_VALUE;", "model.bias = model.bias > 0 ? Number.MIN_VALUE : model.bias < 0 ? -Number.MIN_VALUE : 0;", ("fix9", ["A3-"])),
    ("R9B1-call-site-passes-nothing", V, "autoBgIsUnset: backgroundColorIsUnset(dv?.metadata.objects) });", "autoBgIsUnset: undefined });", ("fix9", ["B1-"])),
    ("R9B1-call-site-always-true", V, "autoBgIsUnset: backgroundColorIsUnset(dv?.metadata.objects) });", "autoBgIsUnset: true || backgroundColorIsUnset(dv?.metadata.objects) });", ("fix9", ["B1-"])),
    # Fix round 11 (touched code only): each caught by a named fix11 check that passes on the unmutated head.
    ("R11-label-fit-from-scaled-mark", R, "                // The first label that cannot stand ends the prefix.\n", "                if (Math.abs(c.gap) / Math.max(1e-9, hi - lo) * (height - bandTop) < font * 2) break;\n                // The first label that cannot stand ends the prefix.\n", ("fix11", ["R11-R1-labels-depend-on-room-only"])),
    ("R11-band-height-from-plot-height", R, "const bandBottom0 = lineH + 2, bandTop", "const bandBottom0 = Math.max(lineH + 2, Math.round(height * .1)), bandTop", ("fix11", ["R11-R6-band-is-one-label-line"])),
    ("R11-lines-labels-need-the-axis", R, "if (r.gap === null || (!columns && (r.actual === null || r.forecast === null))) return;", "if (r.gap === null || (!columns && (!axisRoom || r.actual === null || r.forecast === null))) return;", ("fix11", ["R11-R2-lines-labels-without-the-axis"])),
    ("R11-columns-summary-over-incomplete-plot", R, "    const q = plotPlan(rows, { ...o, style });\n    return q.band && q.axisRoom;", "    const q = plotPlan(rows, { ...o, style });\n    return style === \"columns\" || (q.band && q.axisRoom);", ("fix11", ["R11-R3-summary-expands-only-over-a-complete-plot"])),
    ("R11-lines-summary-over-incomplete-plot", R, "    const q = plotPlan(rows, { ...o, style });\n    return q.band && q.axisRoom;", "    const q = plotPlan(rows, { ...o, style });\n    return style === \"lines\" || (q.band && q.axisRoom);", ("fix11", ["R11-R3-summary-expands-only-over-a-complete-plot"])),
    ("R11-title-kept-where-it-costs-a-label", V, "got.counts.every((v, i) => v >= base[i])", "true", ("fix11", ["R11-R4-title-and-legend-cost-nothing"])),
    # Desktop fix round 1, fix 1 retired R11-value-ticks-cost-a-label with its code: the value ticks no longer wait for gap
    # labels (Desktop 760x400 under K units drew no tick labels), so the bare geometry it mutated is gone.
    ("R11-bias-clipped-not-ellipsised", V, "return { left: Math.max(c.left, R.left), top: Math.max(c.top, R.top), right: Math.min(c.right, R.right), bottom: Math.min(c.bottom, R.bottom) };", "return { left: c.left, top: c.top, right: c.right, bottom: c.bottom };", ("fix11", ["R11-R5-bias-whole-or-absent"])),
    ("R11-plot-clipped-by-a-narrow-box", R, "    return plotShort(p.width);\n}", "    return 0;\n}", ("fix11", ["R11-R5-plot-text-inside-the-plot-box"])),
    ("R11-tick-label-takes-the-period-line", R, "tickFloor = periodAxis ? periodY - font * .95 - 1 : height;", "tickFloor = height;", ("fix11", ["R11-R2-axis-chosen-is-axis-painted"])),
    ("R11-axis-taken-where-no-period-label-fits", R, "return measure(lbl, font) <= cap || !!fit(lbl, cap, font);", "return measure(lbl, font) <= cap || !!fit(lbl, cap, font) || cap >= 0;", ("fix11", ["R11-R2-axis-chosen-is-axis-painted"])),
    ("R11-quota-from-the-arranged-plot", R, "                if (picked.length >= q) break;\n", "                if (picked.length >= Math.min(order.length, Math.ceil(Math.max(1, Math.floor((chartRight - chartLeft) / (Math.max(0, ...order.map(c => c.w)) + 8))) * p.density / 100))) break;\n", ["DRAWN-nice-ticks"]),  # fix round 14: the width formula inlined (F1 removed it from labelQuota)
    ("R11-layout-depends-on-previous-size", V, "const pick = chromeOrder ? tries.find(([t, l]) => holds(t, l)) : undefined;", "const pick = (this as unknown as { prevPick?: [\"wrap\" | \"line\" | null, boolean] }).prevPick ??= tries.find(([t, l]) => holds(t, l));", ("fix11", ["R11-R4-same-size-same-layout"])),
    ("R12-data-area-floor-removed", R, "export const DATA_FLOOR = 48;", "export const DATA_FLOOR = 0;", ("fix12", ["R12-R10-data-area-floor-grid"])),
    ("R12-R11-tick-cap-all-or-nothing", R, "const fits = allowed.length > 0;", "const fits = allowed.length === 7;", ("fix4", ["ITEM2"])),
    ("R12-label-last-may-cost-2", R, "const bl = ticksOn ? chartLeft - 2 : 1, br = width - 1;", "const bl = ticksOn ? chartLeft - 2 : 1, br = columns ? width - 1 : chartRight + 3;", ("fix4", ["ITEM6R6"])),
    ("R12-R13-band-starts-at-ticks-column", R, "const bl = ticksOn ? chartLeft - 2 : 1, br = width - 1;", "const bl = chartLeft - 2, br = width - 1;", ("fix5", ["ITEM9"])),
    ("R12-R7-3-row-minimum-removed", R, "const minView = Math.min(3, n);", "const minView = Math.min(1, n);", ("fix12", ["R12-R7-rows-states-by-room-no-chrome-blink"])),
    # ("R12-R7-3-row-minimum-removed-chrome": equivalent, measured survived in round 12: the visual's 3-rows test only
    # runs where the heads and scale are drawn without chrome and must stay drawn with it, and rowsPlan draws them over a
    # scrolling list only with 3 whole rows in view; the rowsPlan mutant above is the one that bites.)
    ("R12-R7-chrome-out-of-priority-order", V, "const chromeOrder = !scrolling || (base[1] > 0 && base[3] > 0);", "const chromeOrder = true;", ("fix12", ["R12-R7-rows-states-by-room-no-chrome-blink"])),
    ("R12-R7-scrolling-list-sheds-title-legend", V, "const pick = chromeOrder ? tries.find(([t, l]) => holds(t, l)) : undefined;", "const pick = chromeOrder && !scrolling ? tries.find(([t, l]) => holds(t, l)) : undefined;", ("fix12", ["R12-R7-rows-scrolling-list-draws-chrome"])),
    # Fix round 13 (README, Fix Round 13): L1 the round 12 arrangement order restored (axis and ticks, axis only, ticks only:
    # the first that prints as much); L2 the legend returns (Rows: tested without the expanded summary's height; Lines and
    # Columns: drawn beside a one-line title or alone again); L3 one format class (percent) routed back to the old path.
    ("R13-L1-old-arrangement-order", R, "let periodAxis = axisRoomAll, ticksOn = ticksRoom;\n    let g = geometry(periodAxis, ticksOn);",
     "void ticksRoom; void axisRoomAll; const bare = geometry(false, false); let g = bare, periodAxis = false, ticksOn = false;\n    for (const [axis, t] of [[true, true], [true, false], [false, true]] as const) { if ((axis && !(axisRoom && n > 0)) || (t && !fits)) continue; const gi = geometry(axis, t); if (axis && n > 0 && !capOk(gi)) continue; if (gi.labels.length >= bare.labels.length && (lastFits(axis) || !bareLast)) { g = gi; periodAxis = axis; ticksOn = t; break; } }",
     ("fix13", ["R13-L1"])),
    ("R13-L2-rows-legend-returns", V, "if (legendProto && compact && !scrolling) {", "if (legendProto && compact && !scrolling && false) {", ("fix13", ["R13-L2"])),
    ("R13-L2-lines-legend-returns", V, 'if (legendProto) tries.push(["wrap", true]);\n                    tries.push(["wrap", false], ["line", false]);',
     'for (const t of ["wrap", "line"] as const) for (const l of legendProto ? [true, false] : [false]) tries.push([t, l]);\n                    if (legendProto) tries.push([null, true]);', ("fix14", ["F6-the-legend"])),  # fix round 14, F6: caught by its witness (it survived fix13 R13-L2)
    ("R13-L3-percent-on-the-old-path", F, 'mode !== "tick" &&\n', 'mode !== "tick" && !/%/.test(this.raw || "") &&\n', ("unit3", ["U6"])),
    # Fix round 14, F3: R13-L3-locale-tag-to-shared retired (layer g removed; its reverse is R14-F3-layer-g-returns).
    # Fix round 14 (coordinator rulings F1-F6 under delegation; tests/README.md, Fix Round 14).
    # F1: the Label density quota computed from the width again (round 13's formula: the share of the labels that could
    # stand side by side across the plot).
    ("R14-F1-quota-from-width", R, "const quota = band ? labelQuota(p.density, order.length) : 0;",
     "const quota = band ? Math.min(order.length, Math.ceil(Math.max(1, Math.floor((width - 8 - (columns ? 2 : 6)) / Math.max(1, Math.max(0, ...order.map(c => c.w)) + 8))) * p.density / 100)) : 0;",
     ("fix14", ["F1"])),
    # Fix round 14, F2: the kept formatters keyed by nothing (the first format string serves every later one).
    ("R14-F2-format-cache-ignores-the-format", V, 'const key = `${typeof format}:${format ?? ""}`;', 'const key = "one";',
     ("fix14", ["F2"])),
    # Fix round 14, F2: the finished-text memo shared between signed and unsigned text.
    ("R14-F2-finished-memo-ignores-the-sign", F, "const kept = this.finished[signed ? 1 : 0];", "const kept = this.finished[0];",
     ("fix14", ["F2"])),
    # F3: layer g returns (a locale tag or a fraction keeps format.ts's own reading).
    ("R14-F3-layer-g-returns", F, "if (this.hex || o.digits === undefined", "if (this.hex || !/\\[\\$|\\?/.test((this.raw || \"\").replace(/\"[^\"]*\"?|\\\\./g, \"\")) && o.digits === undefined", ("fix4", ["ITEM1-custom"])),
    # F4: the forced-mode replacement of a low-contrast explicit colour returns (marks, then gap text).
    ("R14-F4-forced-guard-returns", V, "const mark = (key: ColorKey) => hc ? ink : set(key) ? s.comparison[key].value.value : defaults[key];",
     "const mark = (key: ColorKey) => hc ? ink : set(key) && (theme.mode === \"auto\" || contrastRatio(s.comparison[key].value.value, surface) >= 1.3) ? s.comparison[key].value.value : defaults[key];",
     ("fix14", ["F4"])),
    ("R14-F4-explicit-text-guard-returns", V, "hc || set(key) || contrastRatio(c, surface) >= 4.5 ? c : ink", "hc || contrastRatio(c, surface) >= 4.5 ? c : ink", ("fix14", ["F4"])),
    # F5: shift no longer adds to the selection.
    ("R14-F5-shift-not-multi", V, "=> e.ctrlKey || e.metaKey || e.shiftKey;", "=> e.ctrlKey || e.metaKey;", ("fix14", ["F5"])),
]



def run(cmd, cwd):
    # Fix round 5: FG_OUT never leaks into a mutant copy, so its build and its suites both use the copy's tests/out.
    env = {k: v for k, v in os.environ.items() if k != "FG_OUT"}
    # Fix round 13: fix3-unit U6 reads the shared oracle; a copy is not beside _shared, so the folder is named.
    env.setdefault("FG_SHARED", str(ROOT.parent / "_shared"))
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


SUMMARY = {"model": r"^MODEL \d+/(\d+) ", "unit": r"^FIX2-UNIT \d+/(\d+) ", "unit3": r"^FIX3-UNIT \d+/(\d+) ",
           "fix1": r"^FIX1 \d+/(\d+) ", "fix2": r"^FIX2 \d+/(\d+) ", "fix3": r"^FIX3 \d+/(\d+) ",
           "fix4": r"^FIX4 \d+/(\d+) ", "fix5": r"^FIX5 \d+/(\d+) ", "fix6": r"^FIX6 \d+/(\d+) ", "fix7": r"^FIX7 \d+/(\d+) ",
           "fix8": r"^FIX8 \d+/(\d+) ", "fix9": r"^FIX9 \d+/(\d+) ", "fix10": r"^FIX10 \d+/(\d+) ", "fix11": r"^FIX11 \d+/(\d+) ", "fix12": r"^FIX12 \d+/(\d+) ", "fix13": r"^FIX13 \d+/(\d+) ",
           "fix14": r"^FIX14 \d+/(\d+) "}


def gate_command(gate):
    """(kind, needs_build, command, selectors); selectors None means every FAIL line counts."""
    if gate == "model":
        return "model", False, ["node", "tests/model-tests.cjs"], None
    if isinstance(gate, list):
        return "fix1", True, ["python3", "-B", "tests/fix1.py", *gate], gate
    kind, names = gate
    if kind == "unit":
        return "unit", False, ["node", "tests/fix2-unit.cjs"], None
    if kind == "unit3":
        return "unit3", False, ["node", "tests/fix3-unit.cjs", *names], names
    if kind in ("fix2", "fix3", "fix4", "fix5", "fix6", "fix7", "fix8", "fix9", "fix10", "fix11", "fix12", "fix13", "fix14"):
        return kind, True, ["python3", "-B", f"tests/{kind}.py", *names], names
    raise ValueError(f"unknown gate {gate!r}")


def classify(kind, selectors, g):
    """'killed' | 'survived' | 'error', with the reason. Pure function of the runner's output."""
    lines = (g.stdout + g.stderr).splitlines()
    summary = [l for l in lines if re.match(SUMMARY[kind], l)]
    errors = [l for l in lines if l.startswith("ERROR")]
    fails = [l for l in lines if l.startswith("FAIL ")]
    named = [l for l in fails if selectors is None or any(l[5:].startswith(w) or w in l[5:].split(":")[0] for w in selectors)]
    if errors or g.returncode == 2:
        return "error", (errors or lines[-1:])[:3]
    if not summary:
        return "error", ["no completed summary line"] + lines[-2:]
    total = int(re.match(SUMMARY[kind], summary[-1]).group(1))
    if total == 0:
        return "error", ["zero checks selected"]
    if g.returncode == 0:
        return ("survived", summary[-1:]) if not fails else ("error", ["exit 0 with FAIL lines"] + fails[:2])
    # Fix round 6, item 13: a Python suite prints an ORIGIN line before each FAIL; a kill needs the assertion raised in
    # the suite's own file (an assertion inside an imported helper is a harness error, and the runner says ERROR).
    if kind not in ("model", "unit", "unit3") and named:
        origins = [l for l in lines if l.startswith("ORIGIN ")]
        if not origins or any(not o.startswith("ORIGIN own") for o in origins):
            return "error", ["FAIL without an own-frame ORIGIN"] + (origins or named)[:2]
    if g.returncode == 1 and named:
        return "killed", named[:3]
    return "error", [f"exit {g.returncode} without a FAIL for a selected check"] + (fails or lines)[-2:]


def run_one(name, rel, anchor, repl, gate, scratch):
    d = scratch / name
    shutil.copytree(ROOT, d, ignore=shutil.ignore_patterns("node_modules", ".git", "out", ".tmp", "dist", "webpack.statistics*"))
    os.symlink(ROOT / "node_modules", d / "node_modules")
    t0 = time.time()
    try:
        p = d / rel
        text = p.read_text()
        count = text.count(anchor)
        if count != 1:
            return dict(name=name, status="error", why=[f"anchor count {count}"], secs=0)
        p.write_text(text.replace(anchor, repl))
        try:
            kind, needs_build, cmd, selectors = gate_command(gate)
        except ValueError as e:
            return dict(name=name, status="error", why=[str(e)], secs=0)
        if rel.endswith(".ts"):
            # Fix round 5, item 8: a type error is a harness error, never a behaviour to score (the bundler strips types).
            tc = run(["node", "node_modules/typescript/bin/tsc", "--noEmit", "-p", "tsconfig.json"], d)
            if tc.returncode != 0:
                tail = [l for l in (tc.stdout + tc.stderr).splitlines() if l.strip()][:2]
                return dict(name=name, status="error", why=["type check failed"] + [l[:200] for l in tail], secs=round(time.time() - t0), legacy="caught")
        if needs_build:
            b = run(["node", "tests/build.cjs"], d)
            if b.returncode != 0:
                tail = [l for l in (b.stdout + b.stderr).splitlines() if l.strip()][:2]
                return dict(name=name, status="error", why=["build failed"] + [l[:200] for l in tail], secs=round(time.time() - t0), legacy="caught")
        g = run(cmd, d)
        status, why = classify(kind, selectors, g)
        # legacy: the pre-fix-3 rule (any nonzero exit, or a failed build, counted as caught), kept for the self-test.
        return dict(name=name, gate=gate, status=status, why=[w[:220] for w in why], secs=round(time.time() - t0),
                    legacy="caught" if g.returncode != 0 else "survived")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def select(wanted):
    """The control plus every mutant whose name contains a filter; an unmatched filter is an error."""
    chosen = [m for m in MUTANTS if m[0] != "control" and (not wanted or any(w in m[0] for w in wanted))]
    unmatched = [w for w in wanted if not any(w in m[0] for m in MUTANTS if m[0] != "control")]
    return [m for m in MUTANTS if m[0] == "control"] + chosen, unmatched


def anchors():
    bad = [(m[0], m[1], (ROOT / m[1]).read_text().count(m[2])) for m in MUTANTS if (ROOT / m[1]).read_text().count(m[2]) != 1]
    print(f"ANCHORS {len(MUTANTS) - len(bad)}/{len(MUTANTS)} unique; stale {bad}")
    return 1 if bad else 0


def main():
    args = sys.argv[1:]
    if args == ["--anchors"]:
        raise SystemExit(anchors())
    if args == ["--self-test"]:
        raise SystemExit(self_test())
    todo, unmatched = select(args)
    if unmatched or len(todo) < 2:
        print(f"MUTATIONS ERROR: selection {args} matched no mutant {unmatched}")
        raise SystemExit(2)
    scratch = Path(tempfile.mkdtemp(prefix="fg-mut-"))
    results = []
    try:
        for m in todo:
            r = run_one(*m, scratch)
            print(json.dumps(r), flush=True)
            results.append(r)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    control = [r for r in results if r["name"] == "control"]
    muts = [r for r in results if r["name"] != "control"]
    killed = [r["name"] for r in muts if r["status"] == "killed"]
    survived = [r["name"] for r in muts if r["status"] == "survived"]
    errors = [r["name"] for r in results if r["status"] == "error"]
    ok_control = len(control) == 1 and control[0]["status"] == "survived"
    print(f"MUTATIONS {len(killed)}/{len(muts)} killed; survived {survived}; harness errors {len(errors)} {errors}; control {'passed' if ok_control else 'FAILED'}")
    raise SystemExit(exit_code(ok_control, survived, errors, len(killed), len(muts)))


def exit_code(ok_control, survived, errors, killed, total):
    """Fix round 4, item 5: any harness error (build failure, checker exception, dead anchor, unknown gate) exits 2;
    otherwise a survivor or a failed control exits 1; 0 only when every mutant is killed."""
    if errors:
        return 2
    return 0 if ok_control and not survived and killed == total else 1


# Injected controls for the runner itself: each must be classified exactly as stated.
NOOP = ("src/format.ts", "export type NumberFn = (n: number) => string;", "export type NumberFn = (n: number) => string; ")
SELF_TEST = [
    ("st-build-failure", F, NOOP[1], 'import "./no-such-module-fix4";\n' + NOOP[1], ("fix3", ["MUT3-tooltip-fields"]), "error"),
    ("st-fix4-harness-exception", "tests/fix4.py", "def item4(page):\n", "def item4(page):\n    raise RuntimeError('SELF-TEST HARNESS FAILURE')\n", ("fix4", ["ITEM4"]), "error"),
    ("st-fix4-real-kill", F, 'if (symbol) out.push({ k: "lit", v: symbol });', "", ("fix4", ["ITEM1-custom"]), "killed"),
    ("st-syntax-error", F, NOOP[1], NOOP[1] + "\nconst q = 1 2;", ("fix3", ["MUT3-tooltip-fields"]), "error"),
    ("st-browser-harness-exception", "tests/fix3.py", "def mut_tip(page):\n", "def mut_tip(page):\n    raise RuntimeError('SELF-TEST HARNESS FAILURE')\n", ("fix3", ["MUT3-tooltip-fields"]), "error"),
    ("st-fix2-harness-exception", "tests/fix2.py", "def item1(page):\n", "def item1(page):\n    raise RuntimeError('SELF-TEST HARNESS FAILURE')\n", ("fix2", ["ITEM1"]), "error"),
    ("st-unit-harness-exception", "tests/fix3-unit.cjs", 'check("U5-percent-extreme-finite-text", () => {', 'check("U5-percent-extreme-finite-text", () => { null.boom;', ("unit3", ["U5"]), "error"),
    ("st-model-harness-exception", M, "export function compute", 'throw new Error("SELF-TEST");\nexport function compute', "model", "error"),
    ("st-unknown-case", *NOOP, ("fix3", ["NO-SUCH-CHECK"]), "error"),
    ("st-unknown-gate", *NOOP, ("fix9", ["X"]), "error"),
    ("st-missing-anchor", F, "this anchor does not exist", "x", ("fix3", ["MUT3-tooltip-fields"]), "error"),
    ("st-real-kill", V, "value: forecastText(row.forecast) }", "value: actualText(row.actual) }", ("fix3", ["MUT3-tooltip-fields"]), "killed"),
    ("st-model-real-kill", M, "if (a > f)", "if (a < f)", "model", "killed"),
    ("st-equivalent-survives", *NOOP, ("fix3", ["MUT3-tooltip-fields"]), "survived"),
    # Fix round 5, item 8 (Codex review 5's honesty probes): a type-only error, a checker exception inside a sub-tool
    # the suites import, and a dead anchor are each a harness error; plus the fix5 runner's own controls.
    ("st-type-only-error", F, NOOP[1], NOOP[1] + '\nexport const codexType: number = "42";', ("fix5", ["ITEM2"]), "error"),
    ("st-codex-ts-only", F, NOOP[1], NOOP[1] + "\nconst codexType: = 42;", ("fix4", ["ITEM4"]), "error"),
    ("st-subtool-exception", "tests/harness_page.py", "def assert_mode(page):\n", "def assert_mode(page):\n    raise RuntimeError('SELF-TEST SUB-TOOL FAILURE')\n", ("fix5", ["ITEM2"]), "error"),
    ("st-fix5-harness-exception", "tests/fix5.py", "def item2(page):\n", "def item2(page):\n    raise RuntimeError('SELF-TEST HARNESS FAILURE')\n", ("fix5", ["ITEM2"]), "error"),
    ("st-dead-anchor-fix5", F, "this is not an anchor either", "", ("fix5", ["ITEM2"]), "error"),
    ("st-fix5-real-kill", F, '"fixed": "0.00"', '"fixed": "0.000"', ("fix5", ["ITEM3-named"]), "killed"),
    # Fix round 6, item 13: the independent Claude review 6 honesty controls H1-H6, verbatim, now permanent. H4 (an
    # assertion inside a fix4 helper that fix5 imports) used to be scored a kill; it is a harness error.
    ("H1-type-only-error", R, "export function plotNeeds(", 'const rvType: number = "x" as unknown as string; void rvType;\nexport function plotNeeds(', ("fix5", ["ITEM6-rows"]), "error"),
    ("H2-dead-anchor", R, "this text is not in renderers", "", ("fix5", ["ITEM6-rows"]), "error"),
    ("H3-crash-after-assert", "tests/fix5.py", "            bad.append((\"rows\", d, \"gap column not complete\", got))\n    assert not bad, bad\n", "            bad.append((\"rows\", d, \"gap column not complete\", got))\n    assert not bad, bad\n    raise RuntimeError('reviewer: checker crashed after its assertion')\n", ("fix5", ["ITEM6-rows"]), "error"),
    ("H4-subtool-assert", "tests/fix4.py", "def gap_labels(page", "def gap_labels(page, *a, **k):\n    assert False, 'reviewer: sub-tool helper broke'\ndef _orig_gap_labels(page", ("fix5", ["ITEM6-rows"]), "error"),
    ("H5-subtool-keyerror", "tests/fix4.py", "def gap_labels(page", "def gap_labels(page, *a, **k):\n    return {}['reviewer: sub-tool crash']\ndef _orig_gap_labels(page", ("fix5", ["ITEM6-rows"]), "error"),
    ("H6-control-real-kill", V, '            s.comparison.labelDensity.visible = style !== "rows";\n', "", ("fix5", ["ITEM6-rows"]), "killed"),
]


def self_test():
    scratch = Path(tempfile.mkdtemp(prefix="fg-mut-self-"))
    wrong, legacy_wrong = [], []
    try:
        for name, rel, anchor, repl, gate, want in SELF_TEST:
            r = run_one(name, rel, anchor, repl, gate, scratch)
            ok = r["status"] == want
            print(json.dumps({**r, "expected": want, "ok": ok}), flush=True)
            if not ok:
                wrong.append(name)
            if "legacy" in r and want == "error" and r["legacy"] == "caught":
                legacy_wrong.append(name)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    # Selection controls: an unknown filter is an error; the control is always selected.
    todo, unmatched = select(["no-such-mutant-fix3"])
    sel_ok = unmatched == ["no-such-mutant-fix3"] and [m[0] for m in todo] == ["control"]
    todo2, _ = select(["ITEM1"])
    sel_ok = sel_ok and todo2[0][0] == "control" and len(todo2) > 1
    # Classification controls without a build: exit 0 with no summary, FAIL page-errors only, exit 1 with no FAIL.
    fake = lambda out, code: subprocess.CompletedProcess([], code, out, "")
    cls_ok = (classify("fix3", ["A"], fake("PASS A\n", 0))[0] == "error"
              and classify("fix3", ["A"], fake("PASS A\nFAIL page-errors: x\nFIX3 1/1 checks passed; 0 harness errors\n", 1))[0] == "error"
              and classify("fix3", ["A"], fake("Traceback\n", 1))[0] == "error"
              and classify("fix3", ["A"], fake("FAIL A: boom\nFIX3 0/1 checks passed; 0 harness errors\n", 1))[0] == "error"
              and classify("fix3", ["A"], fake("FIX3 0/0 checks passed; 0 harness errors\n", 0))[0] == "error"
              and classify("fix3", ["A"], fake("ORIGIN foreign fix4.py:9\nFAIL A: boom\nFIX3 0/1 checks passed; 0 harness errors\n", 1))[0] == "error"
              and classify("fix3", ["A"], fake("ORIGIN own fix3.py:9\nFAIL A: boom\nFIX3 0/1 checks passed; 0 harness errors\n", 1))[0] == "killed")
    # Exit-code controls (fix round 4): a harness error exits 2 even beside survivors; a survivor exits 1.
    exit_ok = (exit_code(True, [], ["x"], 3, 4) == 2 and exit_code(True, ["y"], ["x"], 2, 4) == 2 and exit_code(True, ["y"], [], 3, 4) == 1
               and exit_code(False, [], [], 4, 4) == 1 and exit_code(True, [], [], 4, 4) == 0)
    print(f"SELF-TEST {len(SELF_TEST) - len(wrong)}/{len(SELF_TEST)} injected controls classified as expected; wrong {wrong}; selection controls {'ok' if sel_ok else 'WRONG'}; classification controls {'ok' if cls_ok else 'WRONG'}; exit-code controls {'ok' if exit_ok else 'WRONG'}")
    print(f"LEGACY RULE (any nonzero exit = caught) would have counted {len(legacy_wrong)} harness errors as kills: {legacy_wrong}")
    return 0 if not wrong and sel_ok and cls_ok and exit_ok else 1


if __name__ == "__main__":
    main()
