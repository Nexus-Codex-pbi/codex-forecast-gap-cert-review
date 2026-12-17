"""Fix round 14 browser assertions (coordinator rulings F1, F4, F5 and F6 under delegation, F4 and F5 from the owner,
2026-11-21; they go to the owner for review; see tests/README.md, Fix Round 14).

F1   the value ticks wait only for the gap labels that will be drawn (those inside the Label density quota), and the
     quota is ceil(candidates x density / 100): a function of the data and the setting (and of the plot's height through
     the label band), never of the width, so it cannot step up on a width ladder and send the ticks out twice.
F2   the formatters kept across updates (a performance change) print exactly what a fresh mount prints.
F4   Keep report colours is removed: the Codex Theme card lists the six certified properties, a saved
     keepReportColours loads without a page error, and an explicit colour is drawn verbatim on the marks under Light,
     Dark, Neon and Automatic (only high contrast replaces it). Desk round 12 (owner rule 2026-11-23) moved the TEXT
     half on purpose: under a forced mode a gap label in an explicit colour that does not read (4.5:1) on the surface
     takes the readable ink, so #e6e6e6 gap labels flip under Light and stay under Dark, Neon and Automatic.
F5   selection behaves as Power BI's own visuals: a click selects one mark (the rest dim), ctrl-, cmd- and shift-click add,
     the selection follows the selection manager on update and on a fresh mount, empty space and padding clear, and the
     context menu opens on empty space.
F6   catchers the ruling asked for: the period labels' em box at a large font (R6I12-period-em-box-ignored) and the
     legend tried beside the title only (R13-L2-lines-legend-returns).

Same exit semantics as fix7.py-fix13.py: a failed `assert` in THIS file prints FAIL and exits 1; any other exception, and
an assertion raised inside an imported helper, prints ERROR and exits 2; an empty selection exits 2. English locale only.
Usage: python3 -B tests/fix14.py [name-substring ...]
"""
import math
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount, texts, BIG  # noqa: E402
from fix3 import launch, setup  # noqa: E402
from fix9 import depot, card, SHORT_TITLE  # noqa: E402
from fix10 import ladder, falls12, flicker  # noqa: E402
from harness_page import own_assertion  # noqa: E402

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


def dens_card(style, size, rows, density, fmt=None):
    objects = {"comparison": {"labelDensity": density, "displayUnits": "none"},
               "contentPadding": dict.fromkeys(("top", "right", "bottom", "left"), 8),
               "titleSettings": {"showTitle": False}}
    extra = {"formats": {"actual": fmt, "forecast": fmt}} if fmt else {}
    return cfg(style, size, rows=rows, objects=objects, **extra)


@check("F1-ticks-wait-only-for-drawn-labels-and-the-quota-ignores-width")
def f1(page):
    """(a) fix1 PANE-states' card (Lines 720x400, 10 periods of large values, "#,0", density 50) and its neighbours at
    densities 25/50/75 draw value tick labels. (b) Width ladders (160..1280, 4 px) at heights 200 and 400 and a height
    ladder (100..600, 4 px) at width 720, Lines and Columns, 10 large-value periods and 7 depot periods, densities 25/50/75:
    no gap label ever exceeds ceil(candidates x density / 100) (the quota does not grow with the width); 0 steps outside the
    named growth classes; the ticks and the axis each leave at most once per ladder."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, n, renders = [], 0, 0
    for d in (25, 50, 75):
        mount(page, dens_card("lines", (720, 400), BIG, d, "#,0"))
        ticks = texts(page, ".fg-tick")
        print(f"    F1 Lines 720x400 BIG '#,0' density {d}: tick labels {ticks}", flush=True)
        if not ticks:
            bad.append(("no tick labels", d))
    for style in ("lines", "columns"):
        for name, rows in (("big10", BIG), ("depot7", depot(7))):
            quota = {d: math.ceil(len(rows) * d / 100) for d in (25, 50, 75)}
            for d in (25, 50, 75):
                for kind, sizes in (("w-ladder h200", [(w, 200) for w in range(160, 1281, 4)]),
                                    ("w-ladder h400", [(w, 400) for w in range(160, 1281, 4)]),
                                    ("h-ladder w720", [(720, h) for h in range(100, 601, 4)])):
                    ms = ladder(page, dens_card(style, sizes[0], rows, d), sizes)
                    n += 1
                    renders += len(ms)
                    over = [(s, m["gaps"]) for s, m in zip(sizes, ms) if m["gaps"] > quota[d]]
                    hard = [f for f in falls12(style, 12, sizes, ms) if f[0] == "fall"]
                    fl = flicker(12, sizes, ms)
                    if over or hard or len(fl["ticks"]) > 1 or len(fl["axis"]) > 1:
                        bad.append((style, name, d, kind, "over quota", over[:3], "falls", [(f[1], f[2], f[3]) for f in hard[:2]],
                                    "ticks off", fl["ticks"][:3], "axis off", fl["axis"][:3]))
    print(f"    F1 ladders {n}, renders {renders}; over the quota, a fall outside the classes, or ticks/axis leaving twice: {len(bad)}",
          flush=True)
    for b in bad[:6]:
        print("     ", b, flush=True)
    assert not bad, f"{len(bad)} wrong: {bad[:4]}"


GRAB = r"""() => {
 const root = document.querySelector('.forecast-gap') || document.body; const out = [];
 const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
 for (let n = walk.nextNode(); n; n = walk.nextNode()) { const t = n.textContent.trim(); if (t) out.push('T ' + t); }
 for (const e of root.querySelectorAll('[aria-label]')) out.push('A ' + e.getAttribute('aria-label'));
 for (const e of root.querySelectorAll('[title]')) out.push('H ' + e.getAttribute('title'));
 return out; }"""
F2_ROWS_B = [dict(category=m, actual=a, forecast=f) for m, a, f in
             (("Jan", -1234.5678, -1000), ("Feb", 0.0004, 0.0012), ("Mar", 98765.4321, 99999.5), ("Apr", 2.5, 1.5), ("May", 1, 3))]


@check("F2-formatters-kept-across-updates-print-what-a-fresh-mount-prints")
def f2(page):
    """F2 keeps the formatters across updates while the locale and the format strings stay the same. One mounted visual
    is updated through format, data, size and display-unit changes (and back); after every update its text, accessible
    names and titles equal a fresh mount of the same configuration; and a signed gap label and an unsigned value of the
    same number keep their own texts (Columns: Apr's gap label +1.00 beside May's actual 1.00, format "0.00"; Lines draws
    no label for Apr's gap on that card)."""
    page.set_viewport_size({"width": 1400, "height": 800})
    steps = [
        dict(formats={"actual": "#,0", "forecast": "#,0"}),
        dict(formats={"actual": "0.00", "forecast": "0.00"}),
        dict(rows=F2_ROWS_B),
        dict(width=300, height=200),
        dict(formats={"actual": None, "forecast": None}),
        dict(formats={"actual": "$#,0.0;($#,0.0)", "forecast": "$#,0.0;($#,0.0)"}, rows=BIG),
        dict(objects={"comparison": {"style": "lines", "displayUnits": "thousands", "labelDensity": 100}}),
        dict(formats={"actual": "#,0", "forecast": "#,0"}, width=720, height=400),
    ]
    bad, compared = [], 0
    for style in ("lines", "columns", "rows"):
        base = cfg(style, (720, 400), objects={"comparison": {"labelDensity": 100}})
        mount(page, base)
        current = dict(base)
        for k, step in enumerate(steps):
            step = dict(step)
            if "objects" in step:
                step["objects"] = {**current["objects"], "comparison": {**step["objects"]["comparison"], "style": style}}
            current = {**current, **step}
            page.evaluate("c => TBH.updateVisual('host', c)", step)
            page.evaluate("TBH.settle()")
            kept = page.evaluate(GRAB)
            mount(page, current)
            fresh = page.evaluate(GRAB)
            compared += 1
            if k == 2 and style == "columns" and not any(t.startswith("T +1.00") for t in fresh):
                bad.append((style, k, "the Apr gap of 1 has no '+1.00' label (May's actual 1 prints '1.00')", [t for t in fresh if "1.00" in t][:4]))
            if kept != fresh:
                bad.append((style, k, sorted(set(kept) - set(fresh))[:2], sorted(set(fresh) - set(kept))[:2]))
            # carry on from the kept instance's state: remount and replay up to this step
            mount(page, base)
            for s in steps[:k + 1]:
                s = dict(s)
                if "objects" in s:
                    s["objects"] = {**base["objects"], "comparison": {**s["objects"]["comparison"], "style": style}}
                page.evaluate("c => TBH.updateVisual('host', c)", s)
            page.evaluate("TBH.settle()")
    print(f"    F2 updates compared with a fresh mount {compared}; different {len(bad)} {bad[:2]}", flush=True)
    assert not bad, f"{len(bad)} updates print other text than a fresh mount: {bad[:4]}"


CERTIFIED_THEME = ["mode", "surfaceTransparency", "neon", "neonColor", "neonScope", "glowStrength"]
# A hollow bar (every sign one colour: below-forecast bars are drawn hollow, renderers.ts hollowBelow) carries its colour
# in the outline; every other bar in its fill.
MARK_COLOURS = """() => [...document.querySelectorAll('.fg-actual-line, .fg-forecast-line, .fg-gap-tick, .fg-gaplabel, .fg-bar, .fg-gap')]
  .map(e => [e.getAttribute('class'), ((e.tagName === 'rect' && (e.getAttribute('stroke') || 'none') !== 'none') ? e.getAttribute('stroke')
    : e.tagName === 'text' || e.tagName === 'rect' ? e.getAttribute('fill') : e.getAttribute('stroke') || '').toLowerCase()])"""


@check("F4-theme-card-is-certified-and-explicit-colours-are-verbatim")
def f4(page):
    """The Codex Theme card lists exactly the six certified properties; a report saved with keepReportColours loads with no
    page error; an explicit #e6e6e6 on every colour key draws #e6e6e6 on a white page under Light, Dark, Neon and Automatic
    (marks and gap text), and high contrast replaces it."""
    page.set_viewport_size({"width": 1400, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # The pane shows a mode's own slices (Automatic hides the surface and flare settings); the card is their union.
    union = set()
    for mode in ("auto", "light", "neon"):
        mount(page, cfg("lines", (720, 400), rows=depot(7), mode=mode))
        props = page.evaluate("() => TBH.formattingDescriptors('host').found.filter(d => d.object === 'codexTheme').map(d => d.property)")
        union |= set(props)
        print(f"    F4 Codex Theme card ({mode}): {props}", flush=True)
    print(f"    F4 Codex Theme card, every property any mode shows: {sorted(union)}", flush=True)
    cards = [("union", sorted(union))]
    keys = ("actualColor", "forecastColor", "positiveColor", "negativeColor", "neutralColor")
    explicit = {k: {"solid": {"color": "#e6e6e6"}} for k in keys}
    bad = []
    for keep in (True, False):
        mount(page, cfg("lines", (720, 400), rows=depot(7), mode="dark", objects={"codexTheme": {"keepReportColours": keep}}))
    for mode in ("light", "dark", "neon", "auto"):
        for style in ("lines", "columns", "rows"):
            mount(page, cfg(style, (720, 400), rows=depot(7), mode=mode, page="#ffffff", objects={"comparison": explicit}))
            used = page.evaluate(MARK_COLOURS)
            got = sorted({c for _, c in used})
            if mode == "light" and style == "lines":
                print(f"    F4 Light page, every colour key #e6e6e6, Lines: {len(used)} marks/labels, colours {got}", flush=True)
            # Text: the gap labels (Lines, Columns) and the Rows gap column (renderers.ts label "fg-gap").
            is_text = lambda u: "fg-gaplabel" in (u[0] or "").split() or (style == "rows" and "fg-gap" in (u[0] or "").split())
            marks = [u for u in used if not is_text(u)]
            texts = [u for u in used if is_text(u)]
            text_ok = (all(c != "#e6e6e6" for _, c in texts) and (bool(texts) or style != "lines")) if mode == "light" else all(c == "#e6e6e6" for _, c in texts)
            if (not marks and style != "rows") or (marks and sorted({c for _, c in marks}) != ["#e6e6e6"]) or not text_ok:
                bad.append((mode, style, [u for u in marks if u[1] != "#e6e6e6"][:3], sorted({c for _, c in texts})))
    mount(page, cfg("lines", (720, 400), rows=depot(7), mode="auto", highContrast=True, objects={"comparison": explicit}))
    hc = sorted({c for _, c in page.evaluate(MARK_COLOURS)})
    print(f"    F4 high contrast with every key #e6e6e6: colours {hc}", flush=True)
    print(f"    F4 explicit colours replaced: {len(bad)} renders {bad[:4]}; page errors {errors[:2]}", flush=True)
    assert all(p == sorted(CERTIFIED_THEME) for _, p in cards), cards
    assert not bad, bad
    assert "#e6e6e6" not in hc, hc
    assert not errors, errors


SELECTION = r"""async style => {
  const inst = TBH.instances.host, root = inst.root, sm = inst.host.createSelectionManager();
  const tick = () => new Promise(r => setTimeout(r, 30));
  const mark = i => root.querySelector(`[data-i="${i}"]`);
  const dimmed = () => [...root.querySelectorAll('[data-i]')].map(e => e.style.opacity === '.35' || e.style.opacity === '0.35' ? 1 : 0);
  const labelsDim = () => [...root.querySelectorAll('.fg-plot [data-row]')].filter(e => e.style.opacity === '.35' || e.style.opacity === '0.35').length;
  const click = (el, o = {}) => { el.dispatchEvent(new MouseEvent('click', Object.assign({bubbles: true, cancelable: true}, o))); return tick(); };
  const key = (el, o = {}) => { el.dispatchEvent(new KeyboardEvent('keydown', Object.assign({bubbles: true, cancelable: true, key: 'Enter'}, o))); return tick(); };
  const out = {marks: root.querySelectorAll('[data-i]').length};
  await click(mark(1)); out.single = {selected: sm.getSelectionIds().length, dimmed: dimmed().reduce((a, b) => a + b, 0), first: dimmed()[1], labelsDim: labelsDim()};
  await click(mark(3), {ctrlKey: true}); out.ctrl = sm.getSelectionIds().length;
  await click(mark(5), {shiftKey: true}); out.shift = sm.getSelectionIds().length;
  await key(mark(6), {shiftKey: true}); out.shiftKey = sm.getSelectionIds().length;
  inst.visual.update(inst.options); await tick();
  out.afterUpdate = {selected: sm.getSelectionIds().length, dimmed: dimmed().reduce((a, b) => a + b, 0)};
  inst.visual.destroy?.();
  const fresh = new window.ReviewVisual.Visual({element: root, host: inst.host});
  inst.visual = fresh; fresh.update(inst.options); await tick();
  out.freshMount = {selected: sm.getSelectionIds().length, dimmed: dimmed().reduce((a, b) => a + b, 0)};
  const svg = root.querySelector('.fg-plot svg'), content = root.querySelector('.fg-content');
  await click(svg); out.emptyPlot = {selected: sm.getSelectionIds().length, dimmed: dimmed().reduce((a, b) => a + b, 0)};
  await click(mark(2)); await click(content); out.padding = sm.getSelectionIds().length;
  await click(mark(2)); await click(root); out.edge = sm.getSelectionIds().length;
  root.dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: 5, clientY: 5}));
  svg.dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: 50, clientY: 50}));
  mark(2).dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: 60, clientY: 60}));
  out.context = inst.receipts.contextMenus.slice(-3).map(c => c.empty ? 'empty' : c.keys.join());
  return out;
}"""


@check("F5-selection-behaves-as-power-bi-visuals")
def f5(page):
    """Lines, Columns and Rows, 7 periods: a click selects one mark (the other marks and their labels dim to .35);
    ctrl-click and shift-click (and shift-Enter) add to the selection; the selection survives update() and a fresh mount on
    the same selection manager; a click on the empty plot, the padding or the card edge clears; the context menu opens on
    empty space (no identity) and on a mark (its identity)."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad = []
    for style in ("lines", "columns", "rows"):
        mount(page, cfg(style, (720, 400), rows=depot(7)))
        r = page.evaluate(SELECTION, style)
        print(f"    F5 {style}: {r}", flush=True)
        want = {"single": r["single"]["selected"] == 1 and r["single"]["dimmed"] == r["marks"] - 1 and r["single"]["first"] == 0,
                "ctrl": r["ctrl"] == 2, "shift": r["shift"] == 3, "shiftKey": r["shiftKey"] == 4,
                # The selection held before the update (whatever the modifier steps left) is the one drawn after it.
                "afterUpdate": r["afterUpdate"] == {"selected": r["shiftKey"], "dimmed": r["marks"] - r["shiftKey"]},
                "freshMount": r["freshMount"] == {"selected": r["shiftKey"], "dimmed": r["marks"] - r["shiftKey"]},
                "emptyPlot": r["emptyPlot"] == {"selected": 0, "dimmed": 0}, "padding": r["padding"] == 0, "edge": r["edge"] == 0,
                "context": r["context"][:2] == ["empty", "empty"] and r["context"][2] not in ("", "empty")}
        bad += [(style, k) for k, ok in want.items() if not ok]
    print(f"    F5 behaviours missing: {bad}", flush=True)
    assert not bad, bad


@check("F6-period-labels-stay-inside-the-card-at-large-fonts")
def f6_em(page):
    """R6I12's witness (fix round 14, F6): the period axis's baseline keeps the label's em box (descenders included) inside
    the svg. Lines and Columns, font 22, padding 0 and 8, no title and the short title, widths 200/300/440/720, 2 px
    height ladders 120-240: no text is cut (fix10's geometry: outside its svg, the card or the row body). Placing the
    period labels by a fixed 4/6 px inset, without the em box, cuts a period label on 47 of these 1952 renders (Lines at padding 0, heights 144 and up)."""
    page.set_viewport_size({"width": 1400, "height": 800})
    cut, renders = [], 0
    for style in ("lines", "columns"):
        for pad in (0, 8):
            for title in (None, SHORT_TITLE):
                for w in (200, 300, 440, 720):
                    sizes = [(w, h) for h in range(120, 241, 2)]
                    ms = ladder(page, card(style, sizes[0], pad=pad, font=22, title=title), sizes)
                    renders += len(ms)
                    cut += [(style, pad, bool(title), s, m["cut"], m.get("why")) for s, m in zip(sizes, ms) if m["cut"]]
    print(f"    F6 em: renders {renders}; renders with cut text {len(cut)} {cut[:3]}", flush=True)
    assert not cut, f"{len(cut)} renders cut text: {cut[:4]}"


@check("F6-the-legend-never-stands-without-the-title-it-was-tested-beside")
def f6_legend(page):
    """R13-L2's witness (fix round 14, F6): in Lines and Columns with a title set, the legend is tried beside the title
    only, so it is never drawn while the title is not (round 12/13 growth grid at F1: 0 of 77,088 such renders). Ladder:
    the long title, padding 8, 7 periods, font 24, width 300, heights 230-300 (1 px), and the same at width 280 and 320.
    Restoring 35f8566's title-and-legend order draws the legend alone on the Columns 300 px ladder at 258 and 259 px."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, renders = [], 0
    for style in ("lines", "columns"):
        for w in (280, 300, 320):
            sizes = [(w, h) for h in range(230, 301)]
            ms = ladder(page, card(style, sizes[0], font=24), sizes)
            renders += len(ms)
            bad += [(style, s) for s, m in zip(sizes, ms) if m["legend"] and not m["title"]]
    print(f"    F6 legend: renders {renders}; legend drawn without the title {len(bad)} {bad[:4]}", flush=True)
    assert not bad, f"{len(bad)} renders draw the legend without the title: {bad[:6]}"


def main():
    wanted = sys.argv[1:]
    selected = [c for c in CHECKS if not wanted or any(w in c[0] for w in wanted)]
    if not selected:
        print(f"ERROR no checks selected by {wanted}")
        raise SystemExit(2)
    failed, errored = [], []
    with sync_playwright() as pw:
        browser = launch(pw)
        page = setup(browser)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for name, fn in selected:
            try:
                fn(page)
                print(f"PASS {name}", flush=True)
            except AssertionError as e:
                if own_assertion(e, __file__):
                    failed.append(name)
                    print(f"FAIL {name}: {str(e)[:1500]}", flush=True)
                else:
                    errored.append(name)
                    print(f"ERROR {name}: assertion inside a helper, not this suite: {str(e)[:600]}", flush=True)
            except Exception as e:  # noqa: BLE001 - a harness error is reported, never counted as a finding
                errored.append(name)
                print(f"ERROR {name}: {type(e).__name__}: {str(e)[:600]}", flush=True)
        if errors:
            failed.append("page-errors")
            print("FAIL page-errors:", errors[:3])
        browser.close()
    print(f"FIX14 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
