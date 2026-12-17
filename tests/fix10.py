"""Fix round 10 browser assertions: the growth rule (review 9, finding A1), with the orchestrator's priority list.

Priority when room is short, highest first: (1) data marks and rows; (2) data labels (printed gaps, last value, row values,
column headings); (3) summary lines; (4) the period axis; (5) title and legend. A lower-priority element appears only
where everything of higher priority that the card would show without it still shows. Data counts and summary lines
never fall as a dimension grows (no exception). The period axis and the title may fall only at a step where a data count
rises at that same step: the one exception class, "yields to a data step", counted and listed per style.

Same exit semantics as fix7.py-fix9.py: a failed `assert` in THIS file prints FAIL and exits 1; any other exception, and
an assertion raised inside an imported helper, prints ERROR and exits 2; an empty selection exits 2. Fixtures come from
formulas that import nothing from production. English locale only (en-US, the harness default).
Usage: python3 -B tests/fix10.py [name-substring ...]
Environment: FG_SWEEP_OUT=<file> writes every fall and every exception the growth gate finds (JSON lines) to that file.
"""
import json
import math
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg  # noqa: E402
from fix3 import launch, setup  # noqa: E402
from fix9 import card, depot, sweep_configs, grid_configs, GRID_W, GRID_H, LONG_TITLE, SHORT_TITLE  # noqa: E402
from harness_page import own_assertion  # noqa: E402

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


# Counts per render. rows: Rows periods drawn whole inside the row body's visible box at rest; vals: Miss/Gap values in
# those whole rows; gaps: printed gap labels (Columns values, Lines gap labels); last: the Lines last-value label; heads:
# Rows column headings; summary: summary pieces drawn; axis: the period axis drawn (Columns, Lines); title: 0 absent,
# 1 one line shortened, 2 whole; legend: informational. Geometry: svg texts touching (same svg or row), text cut (outside
# its svg, the card or the row body's visible box; header text cut without an ellipsis), forbidden scrollbars (anything
# but a Rows body whose rows exceed it; any scrolling ancestor).
METRICS = r"""() => {
 const root = document.querySelector('.forecast-gap'), R = root.getBoundingClientRect();
 const m = {rows: 0, vals: 0, gaps: 0, last: 0, heads: 0, summary: 0, axis: 0, title: 0, legend: 0, touch: 0, cut: 0, scroll: 0, why: ''};
 const body = root.querySelector('.fg-rowbody');
 const whole = new Set();
 let top = 0, bot = 0;
 if (body) { const B = body.getBoundingClientRect(); top = B.top + body.clientTop; bot = Math.min(top + body.clientHeight, R.bottom);
   for (const g of body.querySelectorAll('svg > g')) { const r = g.getBoundingClientRect(); if (r.height > 0 && r.top >= top - .5 && r.bottom <= bot + .5) { m.rows++; whole.add(g); } } }
 for (const g of whole) m.vals += g.querySelectorAll('.fg-miss, .fg-gap').length;
 const drawn = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.bottom <= R.bottom + .5 && r.right <= R.right + .5; };
 m.gaps = [...root.querySelectorAll('.fg-value, .fg-gaplabel')].filter(t => t.textContent.trim()).length;
 m.last = root.querySelectorAll('.fg-last').length;
 m.heads = root.querySelectorAll('.fg-colhead').length;
 m.axis = root.querySelector('.fg-period') ? 1 : 0;
 const s = root.querySelector('.fg-summary');
 if (s) m.summary = [...s.querySelectorAll(s.classList.contains('fg-scorecard') ? '.fg-metric' : '.fg-lead-value, .fg-bias, .fg-above')].filter(drawn).length;
 m.legend = root.querySelector('.fg-legend') ? 1 : 0;
 const t = root.querySelector('.fg-title');
 if (t && drawn(t)) m.title = t.scrollWidth > t.clientWidth + .5 || t.scrollHeight > t.clientHeight + .5 ? 1 : 2;
 const inside = (r, o, e = .5) => r.left >= o.left - e && r.top >= o.top - e && r.right <= o.right + e && r.bottom <= o.bottom + e;
 const hit = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > .5 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > .5;
 for (const svg of root.querySelectorAll('svg')) {
   if (svg.closest('.codex-card-signature') || svg.closest('.fg-legend')) continue;
   const S = svg.getBoundingClientRect(), texts = [];
   for (const el of svg.querySelectorAll('text')) {
     if (!el.textContent.trim()) continue;
     const r = el.getBoundingClientRect();
     if (!r.width) continue;
     const g = el.closest('.fg-rowbody svg > g');
     if (g && !whole.has(g)) continue;
     if (!inside(r, S) || !inside(r, R) || (g && (r.top < top - .5 || r.bottom > bot + .5))) { m.cut++; if (!m.why) m.why = 'cut ' + el.getAttribute('class') + ' ' + el.textContent; }
     texts.push([el, r, g]);
   }
   for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++) {
     if (texts[i][2] !== texts[j][2]) continue;
     if (hit(texts[i][1], texts[j][1])) { m.touch++; if (!m.why) m.why = 'touch ' + texts[i][0].textContent + ' / ' + texts[j][0].textContent; }
   }
 }
 for (const el of root.querySelectorAll('.fg-title, .fg-notice, .fg-notice-marker, .fg-lead-value, .fg-bias, .fg-above, .fg-metric-label, .fg-metric-value, .fg-key-text')) {
   const r = el.getBoundingClientRect(); if (!r.width && !r.height) continue;
   if (!inside(r, R) || (el.scrollWidth > el.clientWidth + .5 && getComputedStyle(el).textOverflow !== 'ellipsis')) { m.cut++; if (!m.why) m.why = 'cut html ' + el.className; }
 }
 for (const el of [root, ...root.querySelectorAll('*')]) {
   if (!(el instanceof HTMLElement)) continue;
   const cs = getComputedStyle(el), bx = parseFloat(cs.borderLeftWidth) + parseFloat(cs.borderRightWidth), by = parseFloat(cs.borderTopWidth) + parseFloat(cs.borderBottomWidth);
   const bar = el.offsetWidth - el.clientWidth - bx > .5 || el.offsetHeight - el.clientHeight - by > .5;
   const scrolls = (cs.overflowY === 'auto' || cs.overflowY === 'scroll') && el.scrollHeight > el.clientHeight + .5 || (cs.overflowX === 'auto' || cs.overflowX === 'scroll') && el.scrollWidth > el.clientWidth + .5;
   if ((bar || scrolls) && !(el.classList.contains('fg-rowbody') && el.scrollHeight > el.clientHeight + .5)) { m.scroll++; if (!m.why) m.why = 'scroll ' + el.className; }
 }
 for (let e = root.parentElement; e; e = e.parentElement) if (e.scrollHeight > e.clientHeight + .5 && e !== document.documentElement && e !== document.body) { m.scroll++; if (!m.why) m.why = 'ancestor scroll'; }
 // Fix round 12: value tick labels, the label band (the data starts under it: the first hit cell's y), the Rows state
 // (the body scrolls; the scale strip), the plot box height and the Rows row height (what an arriving item covers).
 m.ticks = root.querySelectorAll('.fg-tick').length;
 const hr = root.querySelector('.fg-plot > svg .fg-hit');
 m.top = hr ? +hr.getAttribute('y') : -1;
 m.scrolls = body && body.scrollHeight > body.clientHeight + .5 ? 1 : 0;
 m.foot = root.querySelector('.fg-rowfoot') ? 1 : 0;
 const pe = root.querySelector('.fg-plot'); m.ph = pe ? pe.clientHeight : 0;
 const rg = root.querySelector('.fg-rowbody svg > g .fg-hit'); m.rh = rg ? +rg.getAttribute('height') : 0;
 return m;
}"""

LADDER = """async ([c, sizes, metrics]) => {
  if (window.TBH?.instances.host) TBH.instances.host.visual.destroy();
  document.body.replaceChildren();
  TBH.mountVisual(c); await TBH.settle();
  const f = eval(metrics), out = [];
  for (const [w, h] of sizes) { TBH.updateVisual('host', {width: w, height: h}); out.push(f()); }
  if (TBH.instances.host.receipts.failed.length) throw new Error('render failed ' + JSON.stringify(TBH.instances.host.receipts.failed[0]));
  return out;
}"""

# The whole card's markup at each size: what "the same layout" compares.
HTML = "() => document.querySelector('.forecast-gap').innerHTML"

DATA = ("rows", "vals", "gaps", "last", "heads")
GATED = {"rows": ("rows", "vals", "heads", "summary", "title"),
         "columns": ("gaps", "summary", "axis", "title"),
         "lines": ("gaps", "last", "summary", "axis", "title")}
CHROME = ("axis", "title")


def ladder(page, c, sizes, metrics=METRICS):
    return page.evaluate(LADDER, [c, sizes, metrics])


# ---- Fix round 12: the growth rule with its named classes (R7, R8, R9) and the flicker bar (R9) ----
GROWTH = {"rows": ("rows", "vals", "heads", "summary", "foot", "title", "legend"),
          "columns": ("gaps", "summary", "axis", "ticks", "title", "legend"),
          "lines": ("gaps", "last", "summary", "axis", "ticks", "title", "legend")}
# Priority (round 10 list): 1 marks and rows, 2 data labels (gaps, last value, row values, heads), 3 summary, 4 axes (period
# axis, value ticks, the Rows scale), 5 title and legend.
RANK = {"rows": 1, "vals": 2, "heads": 2, "gaps": 2, "last": 2, "summary": 3, "axis": 4, "ticks": 4, "foot": 4, "title": 5, "legend": 5}
# Inside priority 5 the arrangement order breaks the tie: Columns and Lines try the title before the legend (round 11, R4),
# so there a legend yields to an arriving title; in Rows the title is drawn only with the legend (round 12, R7).
RANK5 = {"columns": {"title": 5, "legend": 5.5}, "lines": {"title": 5, "legend": 5.5}, "rows": {"legend": 5, "title": 5.5}}
AXES = ("axis", "ticks", "foot", "title", "legend")
FLICK = ("title", "legend", "axis", "ticks", "sum3", "band")


def level(m, k):
    """The value a growth step compares: counts as counted (the title 0 absent, 1 shortened, 2 whole); value ticks as
    present/absent (their count follows the height by design)."""
    return (1 if m[k] > 0 else 0) if k == "ticks" else m[k]


def flags(m, font):
    line = math.ceil(min(24, max(9, font)) * 1.3)
    return {"title": int(m["title"] > 0), "legend": m["legend"], "axis": m["axis"], "ticks": int(m["ticks"] > 0),
            "sum3": int(m["summary"] >= 3), "band": int(m["top"] >= 0 and abs(m["top"] - (line + 6)) < .05)}


def falls12(style, font, sizes, ms):
    """One monotone ladder, round 12 rule. Each step where a tracked count falls as the card grows: (kind, from, to, fell,
    rose, a, b). Kinds:
      'chrome-arrives' (R7, Rows, scrolling list at both sizes): the scale, the heads, the legend or the title arrives and the
        rows in view fall by no more than the rows its height covers (row values fall with them, never per row); once per
        item per ladder; at least 3 whole rows stay in view.
      'list-fits' (R7, Rows): the step where the list first fits whole; only the title and/or the legend leave; once per
        ladder; an item that left there and returned never leaves again.
      'axis-arrives' (R9, Columns/Lines): the period axis or the value ticks arrive and only the gap-label count falls; once
        per axis per ladder.
      'yields' (R8): only axes, title or legend fall, each with an item of higher priority rising at that same step.
      'fall': anything else (the gate allows none)."""
    out, used, fit_done, left_at_fit, back = [], set(), False, set(), set()
    line = math.ceil(min(24, max(9, font)) * 1.3)
    for k in range(1, len(sizes)):
        (w0, h0), (w1, h1) = sizes[k - 1], sizes[k]
        if w1 < w0 or h1 < h0:
            continue
        a, b = ms[k - 1], ms[k]
        for x in list(left_at_fit):
            if level(b, x) > level(a, x):
                back.add(x)
        keys = GROWTH[style]
        down = [x for x in keys if level(b, x) < level(a, x)]
        if not down:
            continue
        rose = [x for x in keys if level(b, x) > level(a, x)]
        chrome = [x for x in down if x in AXES]
        data = [x for x in down if x not in AXES]
        rk = {**RANK, **RANK5[style]}
        r8 = bool(chrome) and all(any(rk[r] < rk[x] for r in rose) for x in chrome)
        kind = "fall"
        if style == "rows" and a["scrolls"] and not b["scrolls"] and b["rh"] > 0:
            if not data and set(down) <= {"title", "legend"} and not fit_done and not set(down) & back:
                kind, fit_done = "list-fits", True
                left_at_fit |= set(down)
        elif style == "rows" and a["scrolls"] and b["scrolls"] and b["rh"] > 0 and set(data) <= {"rows", "vals"} and not chrome:
            arrived = [x for x in ("foot", "heads", "legend", "title") if level(b, x) > level(a, x)]
            px = (a["ph"] + (h1 - h0) - b["ph"]) + (line + 6 if "heads" in arrived else 0) + (line + 8 if "foot" in arrived else 0)
            cover = math.ceil(max(0, px) / b["rh"])
            # Row values fall with the rows, never per row (a value column arriving with a wider card may raise them).
            per_row = a["rows"] and b["rows"] and b["vals"] * a["rows"] >= a["vals"] * b["rows"]
            if arrived and not set(arrived) & used and a["rows"] - b["rows"] <= cover and b["rows"] >= 3 and per_row:
                kind = "chrome-arrives"
                used |= set(arrived)
        elif style != "rows":
            arrived = [x for x in ("axis", "ticks") if level(b, x) > level(a, x)]
            if down == ["gaps"] and arrived and not set(arrived) & used:
                kind = "axis-arrives"
                used |= set(arrived)
        if kind == "fall" and not data and r8:
            kind = "yields"
        out.append((kind, sizes[k - 1], sizes[k], down, rose, {x: a[x] for x in keys}, {x: b[x] for x in keys}))
    return out


def flicker(font, sizes, ms):
    """R9: per element, the sizes at which it goes from drawn to not drawn along this ladder."""
    fl = [flags(m, font) for m in ms]
    return {el: [sizes[k] for k in range(1, len(ms)) if fl[k - 1][el] and not fl[k][el]] for el in FLICK}


def grid_ladders(ms):
    """The 2D grid as monotone ladders: every fixed-width column (height grows) and every fixed-height row (width grows)."""
    at, k = {}, 0
    for w in GRID_W:
        for h in GRID_H:
            at[(w, h)] = ms[k]
            k += 1
    for w in GRID_W:
        yield f"col w{w}", [(w, h) for h in GRID_H], [at[(w, h)] for h in GRID_H]
    for h in GRID_H:
        yield f"row h{h}", [(w, h) for w in GRID_W], [at[(w, h)] for w in GRID_W]


@check("GATE-R10-growth-sweep-exception-class-and-geometry")
def gate_growth(page):
    """The round 9 sweep (1 px width and height ladders across every breakpoint, the coarse 2D grid 90x60..640x400; title
    off/short/long, padding 0/8/16/32, font 8/12/24, 1/7/60 rows). Round 12 rule (falls12): a tracked count (rows, row
    values, heads, gap labels, the last value, summary lines; the axes, the Rows scale, title and legend) falls as the card
    grows only inside a named class (chrome-arrives, list-fits, axis-arrives, yields); 0 falls outside them. R9 flicker bar:
    outside Rows no element (title, legend, period axis, value ticks, summary third line, label band) goes from drawn to not
    drawn more than once per ladder; in Rows the title and legend at most once (list-fits or yields). On every render 0
    touching labels, 0 cut text, 0 scrollbars but the Rows scroller. FG_SWEEP_OUT writes every classified step."""
    page.set_viewport_size({"width": 1400, "height": 800})
    found, renders, ladders_n = [], 0, 0
    geo, examples = {"touch": 0, "cut": 0, "scroll": 0}, []
    blink = {}

    def note(label, style, font, sizes, ms):
        nonlocal ladders_n
        ladders_n += 1
        for x in falls12(style, font, sizes, ms):
            found.append((label, *x))
        for el, offs in flicker(font, sizes, ms).items():
            blink.setdefault((style, el), []).append((len(offs), label, offs[:4]))
    for label, style, v, sizes in sweep_configs():
        ms = ladder(page, card(style, sizes[0], **v), sizes)
        renders += len(ms)
        for size, m in zip(sizes, ms):
            for k in geo:
                if m[k]:
                    geo[k] += 1
                    if len(examples) < 8:
                        examples.append((label, size, k, m["why"]))
        note(label, style, v.get("font", 12), sizes, ms)
    gsizes = [(w, h) for w in GRID_W for h in GRID_H]
    for style, v in grid_configs():
        label = f"{style} grid {v}"
        ms = ladder(page, card(style, gsizes[0], **v), gsizes)
        renders += len(ms)
        for size, m in zip(gsizes, ms):
            for k in geo:
                if m[k]:
                    geo[k] += 1
                    if len(examples) < 8:
                        examples.append((label, size, k, m["why"]))
        for name, sizes, lms in grid_ladders(ms):
            note(f"{label} {name}", style, v["font"], sizes, lms)
    if os.environ.get("FG_SWEEP_OUT"):
        with open(os.environ["FG_SWEEP_OUT"], "w") as fh:
            for f in found:
                fh.write(json.dumps(f) + "\n")
    kinds = {}
    for f in found:
        kinds[(f[0].split()[0], f[1])] = kinds.get((f[0].split()[0], f[1]), 0) + 1
    hard = [f for f in found if f[1] == "fall"]
    print(f"    GROWTH ladders {ladders_n}; renders {renders}; steps that fall {len(found)}; outside the named classes {len(hard)}")
    for style in ("rows", "columns", "lines"):
        print(f"    GROWTH {style}: " + ", ".join(f"{c} {kinds.get((style, c), 0)}" for c in ("chrome-arrives", "list-fits", "axis-arrives", "yields", "fall")))
        for c in ("chrome-arrives", "list-fits", "axis-arrives", "yields"):
            ex = [f for f in found if f[0].split()[0] == style and f[1] == c][:2]
            for f in ex:
                print(f"    CLASS {c} {f[0]} {f[2]}->{f[3]} fell {f[4]} rose {f[5]} {f[6]} -> {f[7]}")
    over = []
    for (style, el), xs in sorted(blink.items()):
        mx = max(xs, key=lambda x: x[0])
        two = sum(1 for x in xs if x[0] >= 2)
        print(f"    FLICKER {style} {el}: ladders {len(xs)}, max {mx[0]}, ladders with 2+ {two}; worst {mx[1]} offs {mx[2]}")
        if el in ("title", "legend", "axis", "ticks", "sum3", "band") and mx[0] > 1:
            over.append((style, el, mx))
    print(f"    GEOMETRY renders with touching labels {geo['touch']}, cut text {geo['cut']}, forbidden scrollbars {geo['scroll']}")
    for e in examples:
        print(f"    GEO {e}")
    for f in hard[:8]:
        print(f"    FALL {f}")
    assert not hard, f"{len(hard)} falls outside the named classes: {hard[:3]}"
    assert not over, f"flicker over the bar: {over[:4]}"
    assert not any(geo.values()), f"geometry {geo}: {examples[:3]}"


# Each fix's own before-breakpoint at 001594f, and the reviewer's four (review 9).
BREAKPOINTS = [
    ("fix 1 columns axis", "columns", (180, 111), (180, 112), dict(title=None)),
    ("fix 1 lines axis", "lines", (180, 111), (180, 112), dict(title=None)),
    ("fix 2 columns prefix", "columns", (180, 107), (180, 108), dict(title=None)),
    ("fix 3 rows summary", "rows", (300, 209), (300, 210), dict()),
    ("review 9 rows", "rows", (127, 200), (128, 200), dict()),
    ("review 9 columns", "columns", (180, 163), (180, 164), dict()),
    ("review 9 lines", "lines", (180, 163), (180, 164), dict()),
    ("review 9 rows 177", "rows", (180, 177), (180, 178), dict()),
]
# Where the title is tested against the same card without it (priority 5 under 1-4).
TITLE_SIZES = [(w, h) for w in (127, 180, 240, 300, 440) for h in (100, 140, 163, 164, 177, 178, 200, 230, 260, 320)]


@check("R10-fix-breakpoints-fresh-and-live")
def fix_breakpoints(page):
    """Each breakpoint: no gated count falls on fresh mounts; one live instance resized small -> large -> small shows
    exactly what the fresh mounts show; and over TITLE_SIZES a titled card never shows fewer data labels, rows, values,
    headings, summary lines or axis than the same card untitled."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad = []
    for label, style, small, large, v in BREAKPOINTS:
        a = ladder(page, card(style, small, **v), [small])[0]
        b = ladder(page, card(style, large, **v), [large])[0]
        down = [k for k in GATED[style] if b[k] < a[k]]
        if down and not (all(k in CHROME for k in down) and any(b[k] > a[k] for k in DATA)):
            bad.append((label, "fresh", down, a, b))
        live = ladder(page, card(style, small, **v), [small, large, small])
        if live != [a, b, a]:
            bad.append((label, "live differs from fresh", live, a, b))
        print(f"    R10 {label} {small}->{large}: " + json.dumps({k: (a[k], b[k]) for k in GATED[style]}))
    cost = []
    for style in ("rows", "columns", "lines"):
        for n in (7, 60):
            off = ladder(page, card(style, TITLE_SIZES[0], n=n, title=None), TITLE_SIZES)
            on = ladder(page, card(style, TITLE_SIZES[0], n=n, title=LONG_TITLE), TITLE_SIZES)
            for size, x, y in zip(TITLE_SIZES, off, on):
                down = [k for k in DATA + ("summary", "axis") if y[k] < x[k]]
                # Fix round 12, R7: over a scrolling list (every row reachable by scrolling) the title may cost rows in
                # view, never row values per row, while at least 3 whole rows stay in view.
                if style == "rows" and x["scrolls"] and y["scrolls"] and set(down) <= {"rows", "vals"} and \
                        y["rows"] >= min(3, n) and y["vals"] * x["rows"] >= x["vals"] * y["rows"]:
                    continue
                if down:
                    cost.append((style, n, size, down))
    print(f"    R10 titled cards that show less than untitled: {len(cost)} of {3 * 2 * len(TITLE_SIZES)}")
    assert not bad, bad[:3]
    assert not cost, cost[:6]


def order_of(gaps):
    """The fixed order (fix 2): largest absolute gap first; ties, the later period first."""
    return sorted(range(len(gaps)), key=lambda i: (-abs(gaps[i]), -i))


PRINTED = "() => [...document.querySelectorAll('.fg-value[data-row], .fg-gaplabel[data-row]')].filter(t => t.textContent.trim()).map(t => +t.getAttribute('data-row'))"
TIES = [dict(category=f"P{i + 1}", actual=a, forecast=f) for i, (a, f) in enumerate([(30, 25), (20, 25), (40, 37), (10, 13), (50, 45), (22, 21), (35, 30)])]


@check("R10-gap-labels-prefix-of-one-order")
def gap_prefix(page):
    """Columns and Lines: the printed gap labels are always the first k of the fixed order (largest absolute gap first,
    ties the later period first), for the reviewer's fixture and a fixture with tied gaps, at widths 90..640 and heights
    80..400; and somewhere a strict prefix (not every label) is printed, so the check is not vacuous."""
    page.set_viewport_size({"width": 1400, "height": 800})
    sizes = [(w, h) for w in range(90, 641, 25) for h in (80, 111, 140, 200, 300, 400)]
    bad, strict, cards = [], 0, 0
    for style in ("columns", "lines"):
        for name, rows in (("depot", depot(7)), ("ties", TIES)):
            gaps = [r["actual"] - r["forecast"] for r in rows]
            order = order_of(gaps)
            c = cfg(style, sizes[0], rows=rows, objects={"comparison": {"labelDensity": 100}, "titleSettings": {"showTitle": False}})
            got = ladder(page, c, sizes, PRINTED)
            for size, printed in zip(sizes, got):
                cards += 1
                if sorted(printed) != sorted(order[:len(printed)]):
                    bad.append((style, name, size, printed, order))
                elif 0 < len(printed) < len(rows):
                    strict += 1
    print(f"    R10 prefix: {cards} cards; strict prefixes {strict}; not a prefix {len(bad)}")
    assert not bad, bad[:4]
    assert strict > 0, "no card prints a strict prefix: the check would be vacuous"


SAME_SIZES = [(127, 200), (180, 111), (180, 164), (240, 230), (300, 210), (440, 320)]


@check("R10-same-size-same-layout")
def same_layout(page):
    """The card at a size is the same markup whether mounted there, resized up to it from 90x60, or down to it from
    640x400 (no dependence on the previous size), per style, long title and no title, 7 and 60 rows."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, n = [], 0
    for style in ("rows", "columns", "lines"):
        for title in (LONG_TITLE, None):
            for rows in (7, 60):
                for size in SAME_SIZES:
                    c = card(style, size, n=rows, title=title)
                    fresh = ladder(page, c, [size], HTML)[0]
                    up = ladder(page, card(style, (90, 60), n=rows, title=title), [(90, 60), size], HTML)[1]
                    down = ladder(page, card(style, (640, 400), n=rows, title=title), [(640, 400), size], HTML)[1]
                    n += 1
                    if not (fresh == up == down):
                        bad.append((style, bool(title), rows, size, fresh == up, fresh == down))
    print(f"    R10 same size, same layout: {n} cards; differ {len(bad)}")
    assert not bad, bad[:6]


ROWS_STATE = r"""() => { const root = document.querySelector('.forecast-gap'), above = root.querySelector('.fg-above'), body = root.querySelector('.fg-rowbody');
  return {above: !!above && above.getBoundingClientRect().width > 0, scroll: !!body && body.scrollHeight > body.clientHeight + .5,
    head: !!root.querySelector('.fg-rowhead'), foot: !!root.querySelector('.fg-rowfoot')}; }"""


@check("R10-rows-expanded-summary-only-over-a-complete-plot")
def rows_expanded(page):
    """Rows: wherever the expanded summary's Above forecast line is drawn, every row is whole with no scroller and both
    the heading and scale strips are drawn; the expanded summary shows somewhere (not vacuous)."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, shown = [], 0
    for n in (1, 7, 60):
        for w in (240, 300, 440):
            sizes = [(w, h) for h in range(190, 401, 3)]
            for size, st in zip(sizes, ladder(page, card("rows", sizes[0], n=n), sizes, ROWS_STATE)):
                if st["above"]:
                    shown += 1
                    if st["scroll"] or not st["head"] or not st["foot"]:
                        bad.append((n, size, st))
    print(f"    R10 rows expanded summary drawn on {shown} cards; over an incomplete plot {len(bad)}")
    assert shown > 0
    assert not bad, bad[:4]


def main():
    wanted = sys.argv[1:]
    selected = [(n, f) for n, f in CHECKS if not wanted or any(w in n for w in wanted)]
    if not selected:
        print(f"ERROR no checks selected by {wanted}")
        raise SystemExit(2)
    failed, errored = [], []
    import hashlib
    from harness_page import bundle_path
    bp = Path(bundle_path())
    print(f"BUNDLE {bp} sha256 {hashlib.sha256(bp.read_bytes()).hexdigest()[:16]} identity {' '.join((bp.parent / 'identity.json').read_text().split())}", flush=True)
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
    print(f"FIX10 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
