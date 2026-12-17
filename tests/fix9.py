"""Fix round 9 browser assertions (independent Codex review 9 of d69ff39: A1 growth rule, A2 shed summary figures, A3
underflowing bias sign; B1 Automatic on a dark report page, B2 corner accent on small cards).

Same exit semantics as fix7.py/fix8.py: a failed `assert` in THIS file prints FAIL and exits 1; any other exception,
and an assertion raised inside an imported helper, prints ERROR and exits 2; an empty selection exits 2. Fixtures come
from formulas that import nothing from production. English locale only (en-US, the harness default).
Usage: python3 -B tests/fix9.py [name-substring ...]
Environment: FG_SWEEP_OUT=<file> writes every fall the monotonicity gate finds (JSON lines) to that file.
"""
import json
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount, hex_rgb, lum  # noqa: E402
from fix3 import launch, setup  # noqa: E402
from harness_page import own_assertion  # noqa: E402

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


LONG_TITLE = "Regional weekly throughput against forecast"
SHORT_TITLE = "Throughput"


def depot(n):
    """The reviewer's review-9 fixture: 'Depot throughput week i+1', Actual 16 + 17i, Forecast 5 + 23i (zero-based i)."""
    return [dict(category=f"Depot throughput week {i + 1}", actual=16 + 17 * i, forecast=5 + 23 * i) for i in range(n)]


def card(style, size, n=7, pad=8, font=12, title=LONG_TITLE, **extra):
    objects = {"comparison": {"fontSize": font, "labelDensity": 100},
               "contentPadding": dict.fromkeys(("top", "right", "bottom", "left"), pad),
               "titleSettings": {"showTitle": bool(title), "titleText": title or ""}}
    for k, v in extra.pop("objects", {}).items():
        objects[k] = {**objects.get(k, {}), **v}
    return cfg(style, size, rows=depot(n), objects=objects, **extra)


# What the growth rule counts on one render. rows: Rows periods drawn whole inside the row body's visible box at rest;
# gaps: printed gap labels (Columns bar values, Lines gap labels); last: the Lines last-value label; heads: Rows column
# headings; summary: summary pieces drawn (MAPE, bias, count; or the three scorecard metrics); title: 0 absent,
# 1 shortened (one line with an ellipsis), 2 whole. `titleLines` is informational: a whole title rewraps to fewer lines
# as the card widens, which loses nothing.
METRICS = r"""() => {
 const root = document.querySelector('.forecast-gap'), R = root.getBoundingClientRect();
 const m = {rows: 0, gaps: 0, last: 0, heads: 0, summary: 0, title: 0, titleLines: 0, plot: root.querySelector('.fg-plot svg') ? 1 : 0};
 const body = root.querySelector('.fg-rowbody');
 if (body) { const B = body.getBoundingClientRect(), top = B.top + body.clientTop, bot = Math.min(top + body.clientHeight, R.bottom);
   for (const g of body.querySelectorAll('svg > g')) { const r = g.getBoundingClientRect(); if (r.height > 0 && r.top >= top - .5 && r.bottom <= bot + .5) m.rows++; } }
 const drawn = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.bottom <= R.bottom + .5 && r.right <= R.right + .5; };
 m.gaps = [...root.querySelectorAll('.fg-value, .fg-gaplabel')].filter(t => t.textContent.trim()).length;
 m.last = root.querySelectorAll('.fg-last').length;
 m.heads = root.querySelectorAll('.fg-colhead').length;
 const s = root.querySelector('.fg-summary');
 if (s) m.summary = [...s.querySelectorAll(s.classList.contains('fg-scorecard') ? '.fg-metric' : '.fg-lead-value, .fg-bias, .fg-above')].filter(drawn).length;
 m.legend = root.querySelector('.fg-legend') ? 1 : 0;
 const t = root.querySelector('.fg-title');
 if (t && drawn(t)) { m.title = t.scrollWidth > t.clientWidth + .5 || t.scrollHeight > t.clientHeight + .5 ? 1 : 2;
   const lh = parseFloat(getComputedStyle(t).lineHeight) || parseFloat(getComputedStyle(t).fontSize) * 1.2; m.titleLines = Math.round(t.clientHeight / lh); }
 return m;
}"""
DATA = ("rows", "gaps", "last", "heads", "summary")
GATED = {"rows": DATA + ("title",), "columns": ("gaps", "heads", "summary", "title"), "lines": ("last", "summary", "title")}

LADDER = """async ([c, sizes, metrics]) => {
  if (window.TBH?.instances.host) TBH.instances.host.visual.destroy();
  document.body.replaceChildren();
  TBH.mountVisual(c); await TBH.settle();
  const f = eval(metrics), out = [];
  for (const [w, h] of sizes) { TBH.updateVisual('host', {width: w, height: h}); out.push(f()); }
  if (TBH.instances.host.receipts.failed.length) throw new Error('render failed ' + JSON.stringify(TBH.instances.host.receipts.failed[0]));
  return out;
}"""


def ladder(page, c, sizes):
    return page.evaluate(LADDER, [c, sizes, METRICS])


def falls(style, sizes, ms, gated=None):
    """Steps along a ladder where a gated count falls as the card grows. Each fall is (kind, from, to, metric, a, b);
    kind 'title-yields' when only the title fell and a data count rose at the same step (the stated exception class)."""
    out = []
    keys = gated or GATED[style]
    for k in range(1, len(sizes)):
        (w0, h0), (w1, h1) = sizes[k - 1], sizes[k]
        if w1 < w0 or h1 < h0:
            continue
        a, b = ms[k - 1], ms[k]
        down = [x for x in keys if b[x] < a[x]]
        if not down:
            continue
        rose = [x for x in DATA if b[x] > a[x]]
        kind = "title-yields" if down == ["title"] and rose else "fall"
        out.append((kind, sizes[k - 1], sizes[k], down, {x: a[x] for x in keys}, {x: b[x] for x in keys}))
    return out


def sweep_configs():
    """1 px ladders: (label, style, card kwargs, sizes). Height ladders 60..400 at widths 127/180/300 and width ladders
    90..640 at heights 163/177/200 cover the reviewer's four breakpoints and every title/compact/heading/summary
    breakpoint in between, for the reviewer's settings and for each varied setting."""
    variants = [dict(), dict(title=SHORT_TITLE), dict(title=None), dict(font=8), dict(font=24), dict(pad=0), dict(pad=32),
                dict(n=1), dict(n=60)]
    out = []
    for style in ("rows", "columns", "lines"):
        for v in variants:
            for w in (127, 180, 300):
                out.append((f"{style} h-ladder w{w} {v}", style, v, [(w, h) for h in range(60, 401)]))
            for h in (163, 177, 200):
                out.append((f"{style} w-ladder h{h} {v}", style, v, [(w, h) for w in range(90, 641)]))
    return out


GRID_W = (90, 110, 127, 128, 150, 180, 200, 240, 260, 300, 360, 440, 520, 640)
GRID_H = (60, 80, 100, 120, 140, 163, 164, 177, 178, 190, 200, 220, 240, 260, 300, 340, 400)


def grid_configs():
    out = []
    for style in ("rows", "columns", "lines"):
        for title in (None, SHORT_TITLE, LONG_TITLE):
            for pad in (0, 8, 16, 32):
                for font in (8, 12, 24):
                    for n in (1, 7, 60):
                        out.append((style, dict(title=title, pad=pad, font=font, n=n)))
    return out


def grid_falls(style, ms):
    """Coarse 2D grid: each size against its right and lower neighbours."""
    at = {}
    k = 0
    for w in GRID_W:
        for h in GRID_H:
            at[(w, h)] = ms[k]
            k += 1
    out = []
    for i, w in enumerate(GRID_W):
        for j, h in enumerate(GRID_H):
            for nb in ([(GRID_W[i + 1], h)] if i + 1 < len(GRID_W) else []) + ([(w, GRID_H[j + 1])] if j + 1 < len(GRID_H) else []):
                out += falls(style, [(w, h), nb], [at[(w, h)], at[nb]])
    return out


def r12(page, style, c, sizes, font):
    """Fix round 12: the A1 checks are routed under the round 12 growth rule. The ladder is measured with fix10's metrics
    and each falling step classified by fix10.falls12 (chrome-arrives, list-fits, axis-arrives, yields; 'fall' is anything
    else). Returns (steps, metrics)."""
    import fix10  # noqa: E402 (imported here: fix10 imports this module)
    ms = fix10.ladder(page, c, sizes)
    return fix10.falls12(style, font, sizes, ms), ms


@check("GATE-A1-monotonic-sweep-a-larger-card-never-shows-less")
def gate_monotonic(page):
    """Fix round 12: falls are classified by the round 12 rule (r12 / fix10.falls12); 0 outside the named classes. The flicker
    bar and geometry on the same sweep are fix10 GATE-R10's."""
    import fix10  # noqa: E402
    page.set_viewport_size({"width": 1400, "height": 800})
    steps, found = 0, []
    for label, style, v, sizes in sweep_configs():
        fs, _ = r12(page, style, card(style, sizes[0], **v), sizes, v.get("font", 12))
        steps += len(sizes) - 1
        found += [(label, *f) for f in fs]
    grid_steps = 0
    gsizes = [(w, h) for w in GRID_W for h in GRID_H]
    for style, v in grid_configs():
        ms = fix10.ladder(page, card(style, gsizes[0], **v), gsizes)
        grid_steps += (len(GRID_W) - 1) * len(GRID_H) + len(GRID_W) * (len(GRID_H) - 1)
        for name, lsizes, lms in fix10.grid_ladders(ms):
            found += [(f"{style} grid {v} {name}", *f) for f in fix10.falls12(style, v["font"], lsizes, lms)]
    hard = [f for f in found if f[1] == "fall"]
    soft = [f for f in found if f[1] != "fall"]
    by = {}
    for f in hard:
        key = f"{f[0].split()[0]}:{'+'.join(f[4])}"
        by[key] = by.get(key, 0) + 1
    if os.environ.get("FG_SWEEP_OUT"):
        with open(os.environ["FG_SWEEP_OUT"], "w") as fh:
            for f in found:
                fh.write(json.dumps(f) + "\n")
    print(f"    SWEEP 1px steps {steps}; grid steps {grid_steps} ({len(grid_configs())} configs x {len(gsizes)} sizes); "
          f"falls outside the round 12 classes {len(hard)} {by}; inside the classes {len(soft)}")
    for f in hard[:10]:
        print(f"    SWEEP fall {f}")
    for f in soft[:5]:
        print(f"    SWEEP {f[1]} {f}")
    assert not hard, f"{len(hard)} falls: {hard[:4]}"


def fresh(page, c):
    page.set_viewport_size({"width": 1400, "height": 800})
    mount(page, c)
    return page.evaluate(METRICS)


REVIEW9 = [("rows", (127, 200), (128, 200)), ("columns", (180, 163), (180, 164)), ("lines", (180, 163), (180, 164)),
           ("rows", (180, 177), (180, 178))]


@check("A1-reviewer-breakpoints-fresh-mount-and-live-resize")
def a1_reviewer(page):
    """Rule: the title is drawn only where the card, with it, still shows every whole row, printed gap, heading, last
    value, axis and summary line it shows without it; a one-line title (ellipsis, full text in its tooltip) is tried
    first, then the wrapped title. The reviewer's four one-pixel steps, on fresh mounts and on one live instance resized
    up and back."""
    import fix10  # noqa: E402
    bad = []
    for style, small, large in REVIEW9:
        page.set_viewport_size({"width": 1400, "height": 800})
        mount(page, card(style, small))
        a = page.evaluate(fix10.METRICS)
        mount(page, card(style, large))
        b = page.evaluate(fix10.METRICS)
        # Fix round 12: a step that falls is allowed only inside a round 12 class (fix10.falls12).
        out = [f for f in fix10.falls12(style, 12, [small, large], [a, b]) if f[0] == "fall"]
        if out:
            bad.append((style, small, large, "fresh", out))
        live = fix10.ladder(page, card(style, small), [small, large, small])
        if live != [a, b, a]:
            bad.append((style, small, large, "live differs from fresh", live, a, b))
        print(f"    A1 {style} {small}->{large}: {json.dumps({k: (a[k], b[k]) for k in fix10.GROWTH[style]})}")
    assert not bad, bad


@check("A1-legend-never-costs-a-row")
def a1_legend(page):
    """The legend is chrome on the title's terms: in Rows it never costs a whole row, and it still shows where it fits."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, shown = [], 0
    for w in (127, 180, 300):
        for title in (None, LONG_TITLE):
            sizes = [(w, h) for h in range(200, 361)]
            # Fix round 12: a row fall is allowed only inside a round 12 class (chrome-arrives over a scrolling list).
            fs, ms = r12(page, "rows", card("rows", sizes[0], title=title), sizes, 12)
            shown += sum(m["legend"] for m in ms)
            bad += [(w, bool(title), *f[1:4]) for f in fs if f[0] == "fall" and "rows" in f[3]]
    print(f"    LEGEND rows ladders: legend shown on {shown} sizes; row falls {len(bad)}")
    assert shown > 0, "the legend never showed: the check would be vacuous"
    assert not bad, bad[:6]


@check("A1-lines-last-value-survives-growth")
def a1_lines_last(page):
    """Lines: once the last value is labelled, a taller card keeps it (fix round 9 measured falls at 180x300/301 and 353/354
    with the title on, at d69ff39)."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, seen = [], 0
    for title in (None, LONG_TITLE):
        sizes = [(180, h) for h in range(140, 400)]
        # Fix round 12: the last value never falls outside a round 12 class (it is priority 2; no class lets it fall).
        fs, ms = r12(page, "lines", card("lines", sizes[0], title=title), sizes, 12)
        seen += sum(m["last"] for m in ms)
        bad += [(bool(title), *f[1:4]) for f in fs if "last" in f[3]]
    print(f"    LAST lines 180x140..399: last shown on {seen} sizes; falls {len(bad)}")
    assert seen > 0
    assert not bad, bad[:6]


TITLE_SIZES = [(w, h) for w in (110, 127, 128, 180, 240, 300, 440, 640) for h in (100, 140, 163, 164, 177, 178, 200, 230, 260, 320, 400)]


@check("A1-a-title-never-costs-chart-detail")
def a1_title_costs_nothing(page):
    """Every size, every style, long and short title, padding 0/8/32, 7 and 60 rows: what the gated counts show with the
    title on is never less than with it off; where a title is drawn shortened, its full text is its tooltip; somewhere a
    shortened one-line title is drawn (the one-line step exists) and somewhere a whole title is drawn."""
    import fix10  # noqa: E402
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, levels = [], {0: 0, 1: 0, 2: 0}
    for style in ("rows", "columns", "lines"):
        for pad in (0, 8, 32):
            for n in (7, 60):
                off = fix10.ladder(page, card(style, TITLE_SIZES[0], n=n, pad=pad, title=None), TITLE_SIZES)
                for title in (LONG_TITLE, SHORT_TITLE):
                    on = fix10.ladder(page, card(style, TITLE_SIZES[0], n=n, pad=pad, title=title), TITLE_SIZES)
                    for size, a, b in zip(TITLE_SIZES, off, on):
                        levels[b["title"]] += 1
                        down = [k for k in DATA + ("vals",) if b[k] < a[k]]
                        # Fix round 12, R7 (as fix11 R4): over a scrolling list the title and legend may cost rows in view,
                        # never row values per row, while at least 3 whole rows stay in view.
                        if style == "rows" and a["scrolls"] and b["scrolls"] and set(down) <= {"rows", "vals"} and \
                                b["rows"] >= min(3, n) and b["vals"] * a["rows"] >= a["vals"] * b["rows"]:
                            continue
                        if down:
                            bad.append((style, pad, n, title[:10], size, down, a, b))
    tips = page.evaluate("""async c => { if (window.TBH?.instances.host) TBH.instances.host.visual.destroy(); document.body.replaceChildren();
      TBH.mountVisual(c); await TBH.settle(); const out = [];
      for (let h = 100; h <= 400; h++) { TBH.updateVisual('host', {width: 180, height: h}); const t = document.querySelector('.fg-title');
        if (t && t.scrollWidth > t.clientWidth + .5) out.push([h, t.title]); }
      return out; }""", card("columns", (180, 100)))
    wrong = [t for t in tips if t[1] != LONG_TITLE]
    print(f"    A1 title levels over {sum(levels.values())} titled cards: absent {levels[0]}, one line shortened {levels[1]}, whole {levels[2]}; "
          f"cards where the title cost detail {len(bad)}; Columns 180 wide, 100..400 tall: shortened titles {len(tips)}, wrong tooltip {len(wrong)}")
    for b in bad[:6]:
        print(f"    A1 cost {b}")
    assert not bad, f"{len(bad)} titled cards show less than the same card untitled: {bad[:3]}"
    assert levels[1] > 0 and tips, "no shortened one-line title is ever drawn (the one-line step is missing)"
    assert levels[2] > 0, "no whole title is ever drawn"
    assert not wrong, f"a shortened title's tooltip is not its full text: {wrong[:3]}"


# ---------------- A2: shed summary figures ----------------
def figures(rows):
    """MAPE, bias and the Above forecast count, computed here (not by production) and printed as the visual prints them."""
    paired = [(r["actual"], r["forecast"]) for r in rows]
    apes = [abs(a - f) / abs(a) * 100 for a, f in paired if a]
    mape = sum(apes) / len(apes)
    sa, sf = sum(a for a, _ in paired), sum(f for _, f in paired)
    bias = (sf - sa) / abs(sa) * 100
    above = sum(1 for a, f in paired if a > f)
    # Card #1184 (G2, Neil 2026-12-10): the bias is printed in words, "Forecast ran low by 8.8%" ("Ran low by" compact).
    return {"mape": f"{mape:.1f}%", "bias": f"ran {'high' if bias > 0 else 'low'} by {abs(bias):.1f}%", "count": f"{above} of {len(paired)}"}


SUMMARY_TEXT = r"""() => {
 const root = document.querySelector('.forecast-gap'), R = root.getBoundingClientRect(), s = root.querySelector('.fg-summary');
 const vis = [], tips = [], acc = [];
 if (s) {
   for (const el of s.querySelectorAll('.fg-lead-value, .fg-bias, .fg-above, .fg-metric')) {
     const r = el.getBoundingClientRect();
     const whole = r.width > 0 && r.height > 0 && r.bottom <= R.bottom + .5 && r.right <= R.right + .5 &&
       [el, ...el.querySelectorAll('*')].every(e => e.scrollWidth <= e.clientWidth + .5);
     if (whole) vis.push(el.textContent);
   }
   if (s.title) tips.push(s.title);
   for (const el of s.querySelectorAll('[title]')) tips.push(el.title);
   acc.push(s.textContent);
 }
 const np = root.querySelector('.fg-noplot');
 if (np) acc.push(np.getAttribute('aria-label') || '');
 return {vis, tips, acc, noplot: !!np, compact: !!root.querySelector('.fg-compact')};
}"""
A2_SIZES = [(w, h) for w in (90, 120, 160, 200, 239, 240, 260, 300, 400, 640) for h in (40, 50, 60, 80, 100, 120, 150, 180, 199, 200, 201, 210, 240, 300, 400)]


def a2_failures(page, style, rows, sizes, pad=8, font=12):
    want = figures(rows)
    out, kinds = [], {"compact": 0, "expanded": 0, "noplot": 0}
    for size in sizes:
        show_c = card(style, size, pad=pad, font=font, title=None)
        show_c["rows"] = rows
        page.set_viewport_size({"width": 1400, "height": 800})
        mount(page, show_c)
        t = page.evaluate(SUMMARY_TEXT)
        kinds["noplot" if t["noplot"] else "compact" if t["compact"] else "expanded"] += 1
        if t["noplot"]:
            page.focus(".fg-noplot")
            host = page.evaluate("TBH.instances.host.receipts.tooltipShows.at(-1)?.items || []")
            t["tips"] += [f"{k} {v}" for k, v in host]
        for name, text in want.items():
            if any(text in v.lower() for v in t["vis"]):
                continue
            if any(text in v.lower() for v in t["tips"]) and any(text in v.lower() for v in t["acc"]):
                continue
            out.append((style, size, name, text))
    return out, kinds


@check("GATE-A2-every-summary-figure-visible-or-in-tooltip-and-accessible-text")
def gate_a2(page):
    rows = depot(7)
    bad, seen = [], {}
    for style in ("lines", "columns", "rows"):
        b, kinds = a2_failures(page, style, rows, A2_SIZES)
        bad += b
        seen[style] = kinds
    print(f"    A2 {3 * len(A2_SIZES)} cards {seen}; figures {figures(rows)}; failing (card, figure) pairs {len(bad)}; "
          f"300x200 failing styles {sorted({b[0] for b in bad if b[1] == (300, 200)})}")
    for b in bad[:8]:
        print(f"    A2 {b}")
    assert not bad, f"{len(bad)} figures neither visible nor in tooltip and accessible text: {bad[:4]}"


# ---------------- A3: an underflowing bias keeps its sign ----------------
@check("A3-underflowing-bias-keeps-its-direction")
def a3(page):
    # Card #1184 (G2): the direction is in the words, the figure unsigned.
    cases = [([(1e200, 1e200), (0, 1e-200)], "<0.1%", "Forecast ran high by <0.1%"),
             ([(1e200, 1e200), (1e-200, 0)], "<0.1%", "Forecast ran low by <0.1%"),
             ([(-1e200, -1e200), (0, 1e-200)], "<0.1%", "Forecast ran high by <0.1%"),
             ([(5, 5), (3, 3)], "0%", "Forecast on target")]
    bad, seen = [], []
    for pairs, pct, phrase in cases:
        rows = [dict(category=f"P{i + 1}", actual=a, forecast=f) for i, (a, f) in enumerate(pairs)]
        for style in ("lines", "columns", "rows"):
            c = card(style, (640, 400), title=None)
            c["rows"] = rows
            fresh(page, c)
            text = page.evaluate("document.querySelector('.fg-summary').innerText")
            flat = " ".join(text.split())
            seen.append((style, pairs[1], flat[:80]))
            if pct not in flat or phrase not in flat:
                bad.append((style, pairs, pct, phrase, flat))
    for s in seen[::3]:
        print(f"    A3 {s}")
    assert not bad, bad


# ---------------- B1: Automatic on a dark report page ----------------
DARK_PAGE = "#15151e"
PAINTS = r"""() => {
 const root = document.querySelector('.forecast-gap'), texts = [], marks = [];
 const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n;
 while (n = walker.nextNode()) { const el = n.parentElement; if (!n.textContent.trim() || el.closest('title') || el.closest('.fg-sr')) continue;
   const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
   texts.push([n.textContent.trim().slice(0, 24), el instanceof SVGElement ? cs.fill : cs.color]); }
 for (const el of root.querySelectorAll('.fg-bar, .fg-actual-line, .fg-forecast-line, .fg-plot-rows circle, .fg-plot-rows line[stroke-width="3"]')) {
   const cs = getComputedStyle(el), stroke = el.matches('path, line');
   // A filled shape (bar, dot, ring) reads by its fill or, where the fill is the surface (a hollow bar, a ring), its stroke.
   marks.push([el.getAttribute('class') || el.tagName, stroke ? cs.stroke : cs.fill, +(stroke ? cs.strokeOpacity : cs.fillOpacity),
     stroke || cs.stroke === 'none' ? null : cs.stroke, +cs.strokeOpacity]); }
 return {bg: getComputedStyle(root).backgroundColor, texts, marks};
}"""


def rgb_of(css):
    import re
    m = re.match(r"rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)", css or "")
    return (float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4)) if m.group(4) else 1.0) if m else None


def over(top, alpha, under):
    return tuple(top[i] * alpha + under[i] * (1 - alpha) for i in range(3))


def contrast(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + .05) / (min(la, lb) + .05)


@check("B1-automatic-follows-a-dark-report-page-only-where-no-background-colour-is-saved")
def b1(page):
    arms = [  # (name, mode objects, background objects, page, high contrast, expected root background or None = unchanged rule)
        ("dark page, unset, 0%", {}, {}, DARK_PAGE, False, (13, 13, 36, 1.0)),
        ("dark page, unset, 40%", {}, {"transparency": 40}, DARK_PAGE, False, (13, 13, 36, 0.6)),
        ("dark page, white saved", {}, {"backgroundColor": {"solid": {"color": "#ffffff"}}}, DARK_PAGE, False, (255, 255, 255, 1.0)),
        ("dark page, colour saved", {}, {"backgroundColor": {"solid": {"color": "#e8f0e0"}}}, DARK_PAGE, False, (232, 240, 224, 1.0)),
        ("light page, unset", {}, {}, "#ffffff", False, (255, 255, 255, 1.0)),
        ("dark page, forced Light", {"mode": "light"}, {}, DARK_PAGE, False, None),
        ("dark page, forced Dark", {"mode": "dark"}, {}, DARK_PAGE, False, None),
        ("dark page, Show Background off", {}, {"show": False}, DARK_PAGE, False, (0, 0, 0, 0.0)),
        ("high contrast", {}, {}, "#000000", True, (0, 0, 0, 1.0)),
    ]
    bad, lines = [], []
    for name, mode, bg, pg, hc, want in arms:
        for style in ("lines", "columns", "rows"):
            c = card(style, (440, 300), title=SHORT_TITLE, objects={"background": bg})
            c["objects"]["codexTheme"] = dict(mode)
            c["pageBackground"] = pg
            c["highContrast"] = hc
            fresh(page, c)
            p = page.evaluate(PAINTS)
            got = rgb_of(p["bg"])
            if want is not None and (got is None or any(abs(got[i] - want[i]) > (.02 if i == 3 else 1) for i in range(4))):
                bad.append((name, style, "background", p["bg"], want))
            page_rgb = tuple(int(pg.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
            surface = over(got[:3], got[3], page_rgb) if got else page_rgb
            tmin = min(contrast(rgb_of(col)[:3], surface) for _, col in p["texts"])
            def mark_c(col, op):
                c = rgb_of(col)
                return contrast(over(c[:3], c[3] * op, surface), surface) if c else 0
            mmin = min((max(mark_c(col, op), mark_c(sc, so) if sc else 0) for _, col, op, sc, so in p["marks"]), default=99)
            if tmin < 4.5:
                bad.append((name, style, "text contrast", round(tmin, 2), min(p["texts"], key=lambda t: contrast(rgb_of(t[1])[:3], surface))))
            if mmin < 3:
                bad.append((name, style, "mark contrast", round(mmin, 2)))
            lines.append(f"{name} {style}: bg {p['bg']} text min {tmin:.2f}:1 marks min {mmin:.2f}:1")
    for ln in lines[::3]:
        print(f"    B1 {ln}")
    assert not bad, bad


# ---------------- B2: the corner accent arm is uniform (Neil 2026-12-05) ----------------
# Was: the arm followed min(20, max(12, min(w,h)//3)). Now every card draws the suite's
# fixed 52 px arm ("length is uniform for all"); small cards are still protected by the
# shared cap (max-width/height) and no-room hide, so it must stay inside with no scrollbar.
B2_SIZES = [(12, 12), (20, 20), (30, 30), (36, 36), (40, 120), (45, 45), (50, 60), (59, 200), (60, 60), (61, 61), (75, 400), (90, 60),
            (120, 80), (155, 400), (156, 156), (200, 150), (440, 300)]
ACCENT = r"""() => {
 const root = document.querySelector('.forecast-gap'), R = root.getBoundingClientRect(), out = [];
 for (const el of root.querySelectorAll('.codex-card-signature')) { const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
   if (cs.display === 'none') { out.push(null); continue; }
   out.push({w: parseFloat(el.style.width), h: parseFloat(el.style.height), inside: r.left >= R.left - .01 && r.top >= R.top - .01 && r.right <= R.right + .01 && r.bottom <= R.bottom + .01}); }
 let scroll = false;
 for (let e = root; e; e = e.parentElement) if (e.scrollWidth > e.clientWidth + .5 || e.scrollHeight > e.clientHeight + .5) scroll = true;
 return {accents: out, scroll};
}"""


@check("B2-corner-accent-arm-is-uniform-52-and-stays-inside")
def b2(page):
    bad, seen = [], []
    for style in ("lines", "columns", "rows"):
        for w, h in B2_SIZES:
            fresh(page, card(style, (w, h), title=None))
            a = page.evaluate(ACCENT)
            arm = 52
            shown = [x for x in a["accents"] if x]
            if len(a["accents"]) != 2:
                bad.append((style, (w, h), "accent count", len(a["accents"])))
            for x in shown:
                if x["w"] != arm or x["h"] != arm or not x["inside"]:
                    bad.append((style, (w, h), "arm", x, arm))
            if a["scroll"]:
                bad.append((style, (w, h), "scrollbar"))
            if style == "lines":
                seen.append(f"{w}x{h}: arm {[x['w'] if x else 'hidden' for x in a['accents']]} want {arm}")
    print(f"    B2 {'; '.join(seen)}")
    assert not bad, bad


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
    print(f"FIX9 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
