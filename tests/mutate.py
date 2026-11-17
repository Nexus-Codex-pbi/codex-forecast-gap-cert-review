"""Mutation runner (fix rounds 1-4).

Each mutant: copy the repository (node_modules symlinked) to scratch, apply ONE exact source edit
(the anchor must occur exactly once), rebuild the harness bundle and run only the named check(s)
that must catch it. Run serially; never under `timeout`.

Fix round 3 (Codex review 3, item 3): a mutant is KILLED only when its gate runner exits 1, prints its
completed summary line, and prints at least one `FAIL <name>` line for a selected check. A build failure,
an `ERROR` line (harness exception), exit 2, a missing summary, an empty or unknown selection, or an
unexplained nonzero exit is a HARNESS ERROR: it never counts as a kill and makes the run exit nonzero.
The control (no edit) always runs, even under a name filter, and must survive with its checks passing.
Fix round 4 (item 5): the run exits 2 when any mutant is a harness error, 1 on a survivor, 0 when all are killed.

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
    ("keep-report-colours-ignored", V, "const keep = s.codexTheme.keepReportColours.value === true;", "const keep = false;", ["F2-keep-report-colours"]),
    ("labellast-ignored", R, "if (p.labelLast) {", "if (true) {", ["MUT-label-last"]),
    ("ratio-precision-49", M, "n.toString(2).length - 54", "n.toString(2).length - 49", "model"),
    ("crossing-split-off", R, "if (da * db < 0) {", "if (false) {", ["MUT-crossing-split"]),
    # Per-item mutants for this round.
    ("F1-stylesheet-import-gone", V, 'import "./../style/visual.less";', "", ["F1"]),
    ("F2-page-ink-ignored", V, 'contrastRatio(pageFg, pageBg) >= 4.5 ? pageFg : contrastRatio(pageInk, pageBg) >= 4.5 ? pageInk : contrastInk(pageBg, "#000000", "#ffffff")', '"#242433"', ["F2-background-off"]),
    ("F2-sign-text-guard-off", V, "contrastRatio(c, surface) >= 4.5 ? c : ink", "true ? c : ink", ["F2"]),
    ("F2-mark-guard-off", V, "contrastRatio(user, surface) >= 1.3 ? user", "true ? user", ["F2"]),
    ("F3-bias-signed-denominator", M, "100n, aSum < 0n ? -aSum : aSum)", "100n, aSum)", "model"),
    ("F4-numbers-ellipsised", R, "if (s.numeric) return null;", "", ["F4-no-ellipsis"]),
    ("F4-auto-units-off", F, "maxAbs >= 1e9 ? 1e9 : maxAbs >= 1e6 ? 1e6 : maxAbs >= 1e4 ? 1e3 : 1", "1", ["F4-auto-display-units"]),
    ("F6-rows-always-scroll", R, "const scroll = n * rowMin > bodyH + .5;", "const scroll = n > 1;", ["F6-rows-compress"]),
    ("F6-rows-never-compress", R, "const rowH = scroll ? rowMin : Math.max(rowMin, Math.min(rowMax, Math.floor(bodyH / Math.max(1, n))));", "const rowH = rowMax;", ["F6-rows-compress"]),
    ("F6-compact-off", V, "const compact = innerH < 190 || innerW < 240;", "const compact = false;", ["F6-small-sizes"]),
    ("F6-plot-scrolls", S, ".fg-plot { flex: 1 1 0; min-height: 0; min-width: 0; overflow: hidden;", ".fg-plot { flex: 1 1 0; min-height: 0; min-width: 0; overflow: auto;", ["F6-small-sizes"]),
    ("F8-tiny-floor-gone", F, "if (a < floor) return signed ? `${n > 0 ? \"+\" : MINUS}${floorText}` : floorText;", "", ["F8"]),
    ("F9-date-format-ignored", V, "const asDate = dateFn(catFormat, F)", "const asDate = dateFn(null, F)", ["F9"]),
    ("F10-toLocaleString-back", F, "if (!s.mask) return this.F.fixed(Math.max(1, s.intZeros), min, max, s.group).format(v);", "if (!s.mask) return v.toLocaleString(this.F.locale, { minimumFractionDigits: min, maximumFractionDigits: max });", ["F10"]),
    ("LOW-roving-off", V, 'node.setAttribute("tabindex", i === 0 ? "0" : "-1");', 'node.setAttribute("tabindex", "0");', ["LOW-roving"]),
    ("DRAWN-nice-ticks-off", R, "for (const m of [1, 2, 2.5, 5, 10])", "for (const m of [1, 3, 7, 10])", ["DRAWN-nice-ticks"]),
    ("DRAWN-last-dot-ink", R, "r: 4, fill: lastLabel[0]", "r: 4, fill: p.ink", ["DRAWN-A"]),
    ("DRAWN-shading-faint", R, '"fill-opacity": p.hc ? 0 : connect ? .3 :', '"fill-opacity": p.hc ? 0 : connect ? .08 :', ["DRAWN-shading"]),
    # Fix round 2: gate ("fix2", [check substrings]) runs tests/fix2.py; ("unit", None) runs tests/fix2-unit.cjs.
    ("ITEM1-keep-default-true", "src/settings.ts", "        value: false\n    });", "        value: true\n    });", ("fix2", ["ITEM1"])),
    ("ITEM2-avoid-off", R, "if (s.avoid && s.avoid(box)) return null;", "", ("fix2", ["ITEM2"])),
    ("ITEM2-segments-ignored", R, "return segs.some(sg => segmentHitsBox(sg[0], sg[1], sg[2], sg[3], q)) ||", "return false ||", ("fix2", ["ITEM2"])),
    ("ITEM3-none-fallback-restored", V, "const u = chooseUnits(units, maxAbs,", "const u = chooseUnits(units === \"none\" && maxAbs >= 1e6 ? \"auto\" : units, maxAbs,", ("fix2", ["ITEM3"])),
    ("ITEM4-fold-off", V, "if (compact && notices) {", "if (false && notices) {", ("fix2", ["ITEM4"])),
    ("ITEM4-svg-min-60", R, "height = Math.max(24, Math.floor(p.height));", "height = Math.max(60, Math.floor(p.height));", ("fix2", ["ITEM4"])),
    ("ITEM4-period-axis-always", R, "const periodAxis = bottom - top >= lineH * 1.5;", "const periodAxis = true;", ("fix4", ["ITEM5-short-plot"])),
    ("ITEM5-head-never-yields", R, "if (height - headH - footH < rowMin) headH = 0;", "", ("fix2", ["ITEM5"])),
    ("ITEM5-gap-never-yields", R, "const showGap = withGap >= want;", "const showGap = true;", ("fix2", ["ITEM5"])),
    ("ITEM5-foot-baseline-back", R, "footH - Math.ceil(font * .32) - 1,", "footH - 5,", ("fix2", ["ITEM5"])),
    ("ITEM6-full-height-grid", R, "        if (L.twoLine) {\n            let d", "        if (false) {\n            let d", ("fix2", ["ITEM6"])),
    ("ITEM6-band-ignores-text", R, ", trackY - (base + font * .3) - .5));", "));", ("fix2", ["ITEM6"])),
    ("ITEM7-browser-hides-scrollbars", "tests/browser.py", ', ignore_default_args=["--hide-scrollbars"])', ")", ("fix2", ["ITEM7"])),
    ("ITEM7-fix1-hides-scrollbars", "tests/fix1.py", ', ignore_default_args=["--hide-scrollbars"])', ")", ("fix2", ["ITEM7"])),
    ("ITEM8-end-anchors-back", R, 'periodY, { cls: "fg-period", color: p.muted, font, anchor: "middle",', 'periodY, { cls: "fg-period", color: p.muted, font, anchor: i === n - 1 && !columns ? "end" : "middle",', ("fix2", ["ITEM8"])),
    ("ITEM8-no-inset", R, "const chartRight = width - (columns ? 2 : Math.max(6, half(n - 1)));", "const chartRight = width - (columns ? 2 : 6);", ("fix2", ["ITEM8"])),
    ("ITEM8-stub-cap-back", R, "Math.min(Math.max((chartRight - chartLeft) / 3, (width - 4) / 2),", "Math.min((chartRight - chartLeft) / 3,", ("fix2", ["ITEM8"])),
    ("ITEM8-axis-gap-back", R, "bottom = height - lineH - 12 - lane;", "bottom = height - lineH - 8 - lane;", ("fix2", ["ITEM8"])),
    ("ITEM9-unstable-threshold-1pct", M, "* 10n < aAbs;", "* 100n < aAbs;", "model"),
    ("ITEM9-zero-sum-notice-gone", V, "if (model.zeroSum && s.comparison", "if (false && s.comparison", ("fix2", ["ITEM9"])),
    ("ITEM9-unstable-notice-gone", V, "if (model.unstable && s.comparison", "if (false && s.comparison", ("fix2", ["ITEM9"])),
    ("ITEM9-floor-unsigned", F, 'return signed ? `${n > 0 ? "+" : MINUS}${floorText}` : floorText;', "return floorText;", ("fix2", ["ITEM9"])),
    ("ITEM9-gap-unsigned", V, 'u.divisor === 1 ? { signed: true, mode: "less" }', 'u.divisor === 1 ? { signed: false, mode: "less" }', ("fix2", ["ITEM9"])),
    ("ITEM9-hyphen-minus-back", F, "const lead = n < 0 && !useNeg ? MINUS :", 'const lead = n < 0 && !useNeg ? "-" :', ("fix2", ["ITEM9"])),
    ("ITEM9-plural-always", V, 'model.skipped === 1 ? "skippedOne" : "skipped"', '"skipped"', ("fix2", ["ITEM9"])),
    ("ITEM10-bars-never-hollow", R, "const hollow = p.hollowBelow && r.gap < 0;", "const hollow = false;", ("fix2", ["ITEM10"])),
    ("ITEM10-legend-twin-off", V, 'svg => el(svg, "rect", twin ? {', 'svg => el(svg, "rect", false ? {', ("fix2", ["ITEM10"])),
    ("DEV-text-pointer-events-back", S, ".fg-value, .fg-gaplabel, .fg-last, .fg-tick, .fg-zero-caption { pointer-events: none; }", "", ("fix2", ["DEV-labels"])),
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
    ("MUT3-meta-select-gone", V, "this.select(i, e.ctrlKey || e.metaKey);\n        });", "this.select(i, e.ctrlKey);\n        });", ("fix3", ["MUT3-meta"])),
    ("MUT3-blur-tooltip-noop", V, 'on("focusout", () => this.hideTooltip());', 'on("focusout", () => undefined);', ("fix3", ["MUT3-blur"])),
    ("MUT3-menu-coordinate-zero", V, "{ x: event.clientX, y: event.clientY }", "{ x: 0, y: 0 }", ("fix3", ["MUT3-context-menu"])),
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
    ("I4-last-dot-outside-group", R, 'if (lastLabel && i === n - 1) node(group, "circle"', 'if (lastLabel && i === n - 1) node(svg, "circle"', ("fix3", ["ITEM4"])),
    # Item 5: finite percent values never print Infinity.
    ("I5-scaled-percent-overflows", F, 'const [m, e] = a === 0 ? ["0", "0"] : a.toExponential(p).split("e");\n        const exponent = Number(e) + (a === 0 ? 0 : shift);', 'const [m, e] = a === 0 ? ["0", "0"] : (a * Math.pow(10, shift)).toExponential(p).split("e");\n        const exponent = Number(e);', ("unit3", ["U5"])),
    ("I5-single-percent-overflows", F, "if (s.exp || o.forceExp || !(lg < 15))", "if (s.exp || o.forceExp)", ("unit3", ["U5"])),
    ("I5-scaled-percent-overflows-browser", F, 'const [m, e] = a === 0 ? ["0", "0"] : a.toExponential(p).split("e");\n        const exponent = Number(e) + (a === 0 ? 0 : shift);', 'const [m, e] = a === 0 ? ["0", "0"] : (a * Math.pow(10, shift)).toExponential(p).split("e");\n        const exponent = Number(e);', ("fix3", ["ITEM5"])),
    # Item 6: an isolated Forecast value has a point mark in Lines.
    ("I6-forecast-ring-gone", R, 'if (!columns && r.forecast !== null && isolated(i, "forecast"))', "if (false)", ("fix3", ["ITEM6"])),
    ("I6-isolated-means-first-only", R, '(i === 0 || rows[i - 1][key] === null) && (i === n - 1 || rows[i + 1][key] === null)', "n === 1", ("fix3", ["ITEM6"])),
    # Item 7: the Forecast caption is never placed where a bar paints over it, and moves rather than drops.
    ("I7-caption-avoid-off", R, "placer, bounds: [chartLeft, chartRight], avoid })) break;", "placer, bounds: [chartLeft, chartRight] })) break;", ("fix3", ["ITEM7"])),
    ("I7-below-spots-gone", R, "if (below + cf * .3 <= bottom + lane) spots.push(", "if (false) spots.push(", ("fix3", ["ITEM7"])),
    # Item 8: the gap encoding reaches 3:1 (connectors while sparse, a 3:1 default fill when dense).
    ("I8-connectors-off", R, "const connect = !columns && !p.hc && n > 1 && cell >= 4;", "const connect = false;", ("fix3", ["ITEM8"])),
    ("I8-dense-alpha-ignored", R, "connect ? .3 : p.shadeAlpha(row)", "connect ? .3 : .3", ("fix3", ["ITEM8"])),
    ("I8-authored-alpha-adapts", V, "shadeAlpha: r => authored(sign(r)) ? .3 : shade[sign(r)]", "shadeAlpha: r => shade[sign(r)]", ("fix3", ["ITEM8"])),
    ("I8-alpha-target-2", V, "contrastRatio(mix(surface, c, a), surface) >= 3.05", "contrastRatio(mix(surface, c, a), surface) >= 2", ("fix3", ["ITEM8"])),
    ("ROOM-tight-gap-off", R, "const tight = height < 120, gap = tight ? 6 : 12;", "const tight = false, gap = tight ? 6 : 12;", ("fix3", ["ROOM"])),
    ("I2-tiny-tick-exponent-off", F, "    if (d > 20 || huge || !unique(ticks, labels)) {", "    if (false) {", ("fix4", ["ITEM2"])),
    # Fix round 4, item 5: Codex review 4's five survivors, each pinned by a named check in tests/fix4.py.
    ("MUT4-tooltip-coordinates-zero", V, "coordinates: point,", "coordinates: [0, 0],", ("fix4", ["MUT4-tooltip-coordinates"])),
    ("MUT4-keyboard-select-single", V, "e.stopPropagation(); this.select(i, e.ctrlKey || e.metaKey); }", "e.stopPropagation(); this.select(i, false); }", ("fix4", ["MUT4-keyboard"])),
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
    ("I1F-huge-drops-unit", F, "return lead + this.wrap(s, this.expBody(s, a, shift, min, max, o), o);", "return lead + this.expBody(s, a, shift, min, max, o);", ("fix4", ["ITEM1-scaled"])),
    ("I2F-shared-labels-kept", F, 'return labels.map(l => (count.get(l) || 0) > 1 ? "" : l);', "return labels;", ("fix4", ["ITEM1-custom"])),
    ("I3F-blend-off", V, "if (bgOn || hc) return c;", "if (true) return c;", ("fix4", ["ITEM3-default"])),
    ("I3F-paint-opacity-ignored", V, "contrastRatio(mix(pageBg, m, alpha), pageBg) >= target", "contrastRatio(mix(pageBg, m, 1 + alpha * 0), pageBg) >= target", ("fix4", ["ITEM3-default"])),
    ("I3F-ink-fallback-off", V, 'contrastRatio(pageInk, pageBg) >= 4.5 ? pageInk : contrastInk(pageBg, "#000000", "#ffffff")', "pageInk", ("fix4", ["ITEM3-default"])),
    ("I3F-bracket-unblended", V, 'const accent = reach(dark ? "#bea4ed" : "#8056cf", 1.3);', 'const accent = dark ? "#bea4ed" : "#8056cf";', ("fix4", ["ITEM3-default"])),
    ("I3F-fill-on-blended", V, "if (bgOn || hc) return c;", "if (hc) return c;", ("fix4", ["ITEM3-fill-on"])),
    ("I4F-less-form-off", F, '            if (mode === "less") return lead + this.wrap(s, "<" + this.fixed(s, Math.pow(10, -max), max, max), o);\n', "", ("fix4", ["ITEM4"])),
    # Fix round 4, item 6: one mutant per new density / placement / axis guard.
    ("I6D-quota-ignored", R, "        if (placed >= quota) break;\n", "", ("fix4", ["ITEM6-density-monotone"])),
    ("I6D-largest-first-off", R, "const order = candidates.slice().sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap) || b.i - a.i);", "const order = candidates.slice();", ("fix4", ["ITEM6-density-monotone"])),
    ("I6D-setting-unbounded", V, "density: Math.round(bound(s.comparison.labelDensity.value, 50, 0, 100)),", "density: Number(s.comparison.labelDensity.value),", ("fix4", ["ITEM6-density-setting"])),
    ("I6D-line-avoid-off", R, "avoid: (b: Box) => b.t < 0 || avoid(b) });", "avoid: (b: Box) => b.t < 0 });", ("fix4", ["ITEM6-glyph"])),
    ("I6D-gap-placer-off", R, "font, bold: true, numeric: true,\n        placer, bounds: [chartLeft, chartRight],", "font, bold: true, numeric: true,\n        bounds: [chartLeft, chartRight],", ("fix4", ["ITEM6-glyph"])),
    # Retired as equivalent before commit (fix round 4): labelQuota's own density > 0 and <= 100 guards repeated the
    # visual's clamp (I6D-setting-unbounded kills that clamp) and were removed; so was a "below the plot" guard
    # that could not fire (a below spot always ends above the period labels the placer already holds).
    ("I6D-top-edge-off", R, "avoid: (b: Box) => b.t < 0 || avoid(b) });", "avoid: (b: Box) => avoid(b) });", ("fix4", ["ITEM6-glyph"])),
    ("I6D-caption-top-edge-off", R, "            if (cy - cf * .95 < 0) continue;\n", "", ("fix4", ["ITEM6-glyph"])),
    ("I6D-first-period-off", R, "    if (periodAxis && n > 1 && order[order.length - 1] !== 0) order.splice(1, 0, 0);\n", "", ("fix4", ["ITEM6-period"])),
    ("I6D-gaplabel-takes-clicks", S, ".fg-value, .fg-gaplabel, .fg-last,", ".fg-value, .fg-last,", ("fix2", ["DEV-labels"])),
    ("I1-negative-zero-back", F, "            return this.zeroText(zero || pos, o);\n        }\n        return lead +", "            return lead + this.zeroText(zero || pos, o);\n        }\n        return lead +", ("unit3", ["U1"])),
]



def run(cmd, cwd):
    # Fix round 5: FG_OUT never leaks into a mutant copy, so its build and its suites both use the copy's tests/out.
    env = {k: v for k, v in os.environ.items() if k != "FG_OUT"}
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


SUMMARY = {"model": r"^MODEL \d+/(\d+) ", "unit": r"^FIX2-UNIT \d+/(\d+) ", "unit3": r"^FIX3-UNIT \d+/(\d+) ",
           "fix1": r"^FIX1 \d+/(\d+) ", "fix2": r"^FIX2 \d+/(\d+) ", "fix3": r"^FIX3 \d+/(\d+) ",
           "fix4": r"^FIX4 \d+/(\d+) "}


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
    if kind in ("fix2", "fix3", "fix4"):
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
              and classify("fix3", ["A"], fake("FAIL A: boom\nFIX3 0/1 checks passed; 0 harness errors\n", 1))[0] == "killed"
              and classify("fix3", ["A"], fake("FIX3 0/0 checks passed; 0 harness errors\n", 0))[0] == "error")
    # Exit-code controls (fix round 4): a harness error exits 2 even beside survivors; a survivor exits 1.
    exit_ok = (exit_code(True, [], ["x"], 3, 4) == 2 and exit_code(True, ["y"], ["x"], 2, 4) == 2 and exit_code(True, ["y"], [], 3, 4) == 1
               and exit_code(False, [], [], 4, 4) == 1 and exit_code(True, [], [], 4, 4) == 0)
    print(f"SELF-TEST {len(SELF_TEST) - len(wrong)}/{len(SELF_TEST)} injected controls classified as expected; wrong {wrong}; selection controls {'ok' if sel_ok else 'WRONG'}; classification controls {'ok' if cls_ok else 'WRONG'}; exit-code controls {'ok' if exit_ok else 'WRONG'}")
    print(f"LEGACY RULE (any nonzero exit = caught) would have counted {len(legacy_wrong)} harness errors as kills: {legacy_wrong}")
    return 0 if not wrong and sel_ok and cls_ok and exit_ok else 1


if __name__ == "__main__":
    main()
