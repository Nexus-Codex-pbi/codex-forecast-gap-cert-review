"""Fix round 1 mutation runner.

Each mutant: copy the repository (node_modules symlinked) to scratch, apply ONE exact source edit
(the anchor must occur exactly once), rebuild the harness bundle and run only the named check(s)
that must catch it. The control applies no edit and must pass. Run serially; never under `timeout`.

    python3 -B tests/mutate.py [name-substring ...]
"""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V, R, M, F, S = "src/visual.ts", "src/renderers.ts", "src/model.ts", "src/format.ts", "style/visual.less"

# (name, file, anchor, replacement, gate) ; gate = "model" or a list of fix1.py check-name substrings.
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
    ("F2-page-ink-ignored", V, 'contrastRatio(pageFg, pageBg) >= 4.5 ? pageFg : contrastInk(pageBg, "#242433", "#f2f2f7")', '"#242433"', ["F2-background-off"]),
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
    ("F10-toLocaleString-back", F, "    return n => nf.format(n);\n}", "    return n => n.toLocaleString(F.locale, { minimumFractionDigits: min, maximumFractionDigits: Math.max(min, max) });\n}", ["F10"]),
    ("LOW-roving-off", V, 'node.setAttribute("tabindex", i === 0 ? "0" : "-1");', 'node.setAttribute("tabindex", "0");', ["LOW-roving"]),
    ("DRAWN-nice-ticks-off", R, "for (const m of [1, 2, 2.5, 5, 10])", "for (const m of [1, 3, 7, 10])", ["DRAWN-nice-ticks"]),
    ("DRAWN-last-dot-ink", R, "r: 4, fill: lastLabel[0]", "r: 4, fill: p.ink", ["DRAWN-A"]),
    ("DRAWN-shading-faint", R, '"fill-opacity": p.hc ? 0 : .3', '"fill-opacity": p.hc ? 0 : .08', ["DRAWN-shading"]),
    # Fix round 2: gate ("fix2", [check substrings]) runs tests/fix2.py; ("unit", None) runs tests/fix2-unit.cjs.
    ("ITEM1-keep-default-true", "src/settings.ts", "        value: false\n    });", "        value: true\n    });", ("fix2", ["ITEM1"])),
    ("ITEM2-avoid-off", R, "if (s.avoid && s.avoid(box)) return null;", "", ("fix2", ["ITEM2"])),
    ("ITEM2-segments-ignored", R, "return segs.some(sg => segmentHitsBox(sg[0], sg[1], sg[2], sg[3], q)) ||", "return false ||", ("fix2", ["ITEM2"])),
    ("ITEM3-none-fallback-restored", V, "const u = chooseUnits(units, maxAbs,", "const u = chooseUnits(units === \"none\" && maxAbs >= 1e6 ? \"auto\" : units, maxAbs,", ("fix2", ["ITEM3"])),
    ("ITEM4-fold-off", V, "if (compact && notices) {", "if (false && notices) {", ("fix2", ["ITEM4"])),
    ("ITEM4-svg-min-60", R, "height = Math.max(24, Math.floor(p.height));", "height = Math.max(60, Math.floor(p.height));", ("fix2", ["ITEM4"])),
    ("ITEM4-period-axis-always", R, "const periodAxis = bottom - top >= lineH * 1.5;", "const periodAxis = true;", ("fix2", ["ITEM4"])),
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
    ("ITEM9-gap-unsigned", V, "scaledNumber(fmt, F, u, fmtDigits, fmtDigits, true)", "scaledNumber(fmt, F, u, fmtDigits, fmtDigits)", ("fix2", ["ITEM9"])),
    ("ITEM9-hyphen-minus-back", F, 'const sign = (body: string) => !/[1-9]/.test(body) ? "" : n < 0 ? MINUS :', 'const sign = (body: string) => !/[1-9]/.test(body) ? "" : n < 0 ? "-" :', ("fix2", ["ITEM9"])),
    ("ITEM9-plural-always", V, 'model.skipped === 1 ? "skippedOne" : "skipped"', '"skipped"', ("fix2", ["ITEM9"])),
    ("ITEM10-bars-never-hollow", R, "const hollow = p.hollowBelow && r.gap < 0;", "const hollow = false;", ("fix2", ["ITEM10"])),
    ("ITEM10-legend-twin-off", V, 'svg => el(svg, "rect", twin ? {', 'svg => el(svg, "rect", false ? {', ("fix2", ["ITEM10"])),
    ("DEV-text-pointer-events-back", S, ".fg-value, .fg-last, .fg-tick, .fg-zero-caption { pointer-events: none; }", "", ("fix2", ["DEV-labels"])),
    # Reviewer's fix-1 survivors, each now with a non-timing catcher. Retired: none-units-fallback-removed (its
    # edit IS the item-3 fix; ITEM3-none-fallback-restored is the inverse) and minus-zero-strip-gone (the branch
    # was unreachable and is removed; tests/receipts/fix2/minus-zero-equivalence.txt).
    ("bg-click-clear-gone", V, "this.selection.clear().then(() => this.applySelection());\n    };", "};", ("fix2", ["MUT2-background-click"])),
    ("placer-tolerance-12", R, "Math.max(o.l, b.l) > -1 &&", "Math.max(o.l, b.l) > -12 &&", ("unit", None)),
    ("yy-is-yyyy", F, 'case "yy": return pad(d.getFullYear() % 100);', 'case "yy": return pad(d.getFullYear(), 4);', ("fix2", ["MUT2-two-digit-year"])),
    ("exp-threshold-1e30", F, "if (Math.abs(v) >= 1e15)", "if (Math.abs(v) >= 1e30)", ("fix2", ["MUT2-exponent"])),
    ("allow-interactions-ignored", V, "if (this.host.hostCapabilities?.allowInteractions === false || !this.marks[i]) return;", "if (!this.marks[i]) return;", ("fix2", ["MUT2-allow-interactions"])),
    ("seps-always", R, "if (L.twoLine && i < n - 1)", "if (i < n - 1)", ("fix2", ["MUT2-row-separators"])),
]


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def main():
    wanted = sys.argv[1:]
    scratch = Path(tempfile.mkdtemp(prefix="fg-mut-"))
    results = []
    try:
        for name, rel, anchor, repl, gate in MUTANTS:
            if wanted and not any(w in name for w in wanted):
                continue
            d = scratch / name
            shutil.copytree(ROOT, d, ignore=shutil.ignore_patterns("node_modules", ".git", "out", ".tmp", "dist", "webpack.statistics*"))
            os.symlink(ROOT / "node_modules", d / "node_modules")
            p = d / rel
            text = p.read_text()
            count = text.count(anchor)
            if count != 1:
                r = dict(name=name, error=f"anchor count {count}")
                print(json.dumps(r), flush=True); results.append(r); continue
            p.write_text(text.replace(anchor, repl))
            t0 = time.time()
            if gate == "model":
                g = run(["node", "tests/model-tests.cjs"], d)
                build = 0
            elif isinstance(gate, tuple) and gate[0] == "unit":
                g = run(["node", "tests/fix2-unit.cjs"], d)
                build = 0
            elif isinstance(gate, tuple):
                b = run(["node", "tests/build.cjs"], d)
                build = b.returncode
                g = run(["python3", "-B", "tests/fix2.py", *gate[1]], d) if build == 0 else b
            else:
                b = run(["node", "tests/build.cjs"], d)
                build = b.returncode
                g = run(["python3", "-B", "tests/fix1.py", *gate], d) if build == 0 else b
            lines = (g.stdout + g.stderr).strip().splitlines()
            why = [l[:220] for l in lines if l.startswith("FAIL") or "!=" in l or "Error" in l][:3] or lines[-1:]
            caught = g.returncode != 0
            r = dict(name=name, gate=gate, build=build, caught=caught, why=why if caught else lines[-1:], secs=round(time.time() - t0))
            print(json.dumps(r), flush=True); results.append(r)
            shutil.rmtree(d)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    control = [r for r in results if r["name"] == "control"]
    muts = [r for r in results if r["name"] != "control"]
    errors = [r["name"] for r in results if "error" in r]
    survived = [r["name"] for r in muts if "error" not in r and not r["caught"]]
    ok_control = all("error" not in r and not r["caught"] for r in control)
    print(f"MUTATIONS {len(muts) - len(survived) - len([e for e in errors if e != 'control'])}/{len(muts)} caught; survived {survived}; anchor errors {errors}; control {'passed' if ok_control else 'FAILED'}")
    if survived or errors or not ok_control:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
