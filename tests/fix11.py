"""Fix round 11 browser assertions (orchestrator rulings R1-R6 on review 9 finding A1; see tests/README.md, Fix Round 11).

R1  what fits depends on the room only: a label band (one label line plus clearance) and one fixed slot for the last value;
    whether a gap label prints is decided by the fixed order and the horizontal room in the band.
R2  Lines gap labels and the last value do not depend on whether the period axis is drawn.
R3  Columns and Lines expand the summary only over a complete plot (plotComplete, the predicate fix 3 used for Rows).
R4  the title and legend are kept only where they cost nothing of higher priority; the same size gives the same layout on
    a fresh mount and after a live resize up and back.
R5  bias text is whole or absent; plot text is never cut at the edge of a plot box narrower than the plot.
R6  where every label already prints, the band costs the plot at most one label line.

Same exit semantics as fix7.py-fix10.py: a failed `assert` in THIS file prints FAIL and exits 1; any other exception, and an
assertion raised inside an imported helper, prints ERROR and exits 2; an empty selection exits 2. Fixtures come from
formulas that import nothing from production. English locale only (en-US, the harness default).
Usage: python3 -B tests/fix11.py [name-substring ...]
"""
import json
import math
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix3 import launch, setup  # noqa: E402
from fix9 import card, depot, LONG_TITLE  # noqa: E402
from fix10 import ladder, HTML, DATA  # noqa: E402
from harness_page import own_assertion  # noqa: E402
from fix1 import cfg, mount  # noqa: E402

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


# The plot's own state: svg size, printed band labels (by period), the last value, the period axis, the highest grid line,
# and whether the summary is compact.
PLOT = r"""() => { const root = document.querySelector('.forecast-gap'), s = root.querySelector('.fg-plot svg');
  const grid = s ? [...s.querySelectorAll('.fg-grid')].map(g => +g.getAttribute('y1')) : [];
  return {svg: s ? [+s.getAttribute('width'), +s.getAttribute('height')] : null,
    labels: s ? [...s.querySelectorAll('.fg-value[data-row], .fg-gaplabel[data-row]')].filter(t => t.textContent.trim()).map(t => +t.getAttribute('data-row')).sort((a, b) => a - b) : [],
    last: s ? s.querySelectorAll('.fg-last').length : 0, axis: s ? s.querySelectorAll('.fg-period').length : 0, ticks: s ? s.querySelectorAll('.fg-tick').length : 0,
    gridTop: grid.length ? Math.min(...grid) : null, plotBottom: s ? Math.max(-1, ...[...s.querySelectorAll('line.fg-grid, line.fg-zero')].map(g => +g.getAttribute('y1'))) : null, compact: !!root.querySelector('.fg-compact'), noplot: !!root.querySelector('.fg-noplot'),
    title: !!root.querySelector('.fg-title'), legend: !!root.querySelector('.fg-legend')}; }"""


def band_geometry(font, svg_h):
    """The R1 band as the README states it: one label line (ceil(1.3 font)) plus 2 px clearance; the data starts 4 px under
    it; the band is drawn where the marks keep at least one font height under it. Axis room: 1.5 lines of plot with it.
    Round 12 (R10): both also keep the data-area floor, 48 px."""
    font = max(9, font)  # the visual bounds Font size to 9..24, so the sweep's "font 8" renders at 9
    line = math.ceil(font * 1.3)
    top = line + 2 + 4
    # Fix round 12, R10: the band and the axis room each keep the data-area floor (48 px) under them.
    band = svg_h - 4 - top >= max(font, 48)
    gap = 6 if svg_h < 120 else 12
    axis_room = svg_h - line - gap - (top if band else math.ceil(font * .5) + 2) >= max(line * 1.5, 48)
    return line, top, band, axis_room


@check("R11-R1-labels-depend-on-room-only")
def labels_room_only(page):
    """Columns and Lines, 7 and 60 rows, font 8/12/24: at a fixed width, every height with the band prints the same gap
    labels and the same last value (no dependence on where a mark sits at that scale); at a fixed height, a wider card
    prints every label a narrower one prints. Not vacuous: some card prints a strict, non-empty subset."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, strict, cards = [], 0, 0
    for style in ("columns", "lines"):
        for n in (7, 60):
            for font in (8, 12, 24):
                for w in (180, 300, 640):
                    sizes = [(w, h) for h in range(60, 401, 4)]
                    got = ladder(page, card(style, sizes[0], n=n, font=font, title=None), sizes, PLOT)
                    ref, prev_h, used_h = None, None, set()
                    for size, st in zip(sizes, got):
                        if not st["svg"] or not band_geometry(font, st["svg"][1])[2]:
                            continue
                        cards += 1
                        key = (st["labels"], st["last"])
                        # Desktop fix round 1: R10's R9 class 'axis-arrives' on the height ladder too (see the width
                        # ladder below): the period axis or the ticks arrive and only gap labels fall, once per element.
                        arrived = {x for x in ("ticks", "axis") if prev_h and prev_h[x] == 0 and st[x] > 0} - used_h
                        prev_h = st
                        if ref is not None and key != ref[1] and arrived and set(key[0]) < set(ref[1][0]) and key[1] == ref[1][1]:
                            used_h |= arrived
                            ref = (size, key)
                        if ref is None:
                            ref = (size, key)
                        elif key != ref[1]:
                            bad.append((style, n, font, "height", ref[0], size, ref[1], key))
                            break
                        if 0 < len(st["labels"]) < n:
                            strict += 1
                for h in (200, 400):
                    sizes = [(w, h) for w in range(90, 641, 5)]
                    got = ladder(page, card(style, sizes[0], n=n, font=font, title=None), sizes, PLOT)
                    prev, used = None, set()
                    for size, st in zip(sizes, got):
                        if not st["svg"]:
                            continue
                        cards += 1
                        # Desktop fix round 1: the value ticks no longer wait for every gap label (owner: the value axis
                        # prints numbers), so R10's R9 class 'axis-arrives' applies here too: the ticks or the period axis
                        # arrive and only gap labels fall, once per element per ladder.
                        arrived = {x for x in ("ticks", "axis") if prev and prev[1][x] == 0 and st[x] > 0} - used
                        if prev and arrived and not set(prev[1]["labels"]) <= set(st["labels"]) and prev[1]["last"] <= st["last"]:
                            used |= arrived
                            prev = (size, st)
                            continue
                        if prev and not set(prev[1]["labels"]) <= set(st["labels"]):
                            bad.append((style, n, font, "width", prev[0], size, prev[1]["labels"], st["labels"]))
                            break
                        if prev and prev[1]["last"] > st["last"]:
                            bad.append((style, n, font, "width last", prev[0], size))
                            break
                        prev = (size, st)
    print(f"    R11 R1: {cards} plot renders; strict subsets {strict}; failures {len(bad)}")
    assert not bad, bad[:4]
    assert strict > 0, "no card prints a strict subset: the check would be vacuous"


@check("R11-R6-band-is-one-label-line")
def band_one_line(page):
    """Columns and Lines, font 8/12/24, cards 300x200 and larger: wherever the band is drawn the data starts exactly one
    label line plus clearance under the svg top (ceil(1.3 font) + 6 px), whatever the card height, so the band costs the
    plot one label line at most; the px are printed per font."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, seen = [], {}
    for style in ("columns", "lines"):
        for font in (8, 12, 24):
            sizes = [(w, h) for w in (300, 440, 640) for h in range(200, 401, 10)]
            for size, st in zip(sizes, ladder(page, card(style, sizes[0], font=font, title=None), sizes, PLOT)):
                if not st["svg"] or st["gridTop"] is None:
                    continue
                line, top, band, _ = band_geometry(font, st["svg"][1])
                if not band:
                    continue
                seen[(style, font)] = (top, line)
                if abs(st["gridTop"] - top) > .01:
                    bad.append((style, font, size, st["gridTop"], top))
    print("    R11 R6 data top under the band (px, one label line): " + ", ".join(f"{s} f{f} {t} ({ln})" for (s, f), (t, ln) in sorted(seen.items())))
    assert len(seen) == 6, f"band not drawn for every style and font: {sorted(seen)}"
    assert not bad, bad[:4]


@check("R11-R2-lines-labels-without-the-axis")
def lines_without_axis(page):
    """Lines: wherever the band is drawn but there is no room for the period axis, the gap labels and the last value still
    print (the largest gap first); and at every size with the band, the printed labels equal those of the same width with
    room for the axis (the axis never decides a label)."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, without = [], 0
    for font in (8, 12, 24):
        for w in (180, 300, 640):
            sizes = [(w, h) for h in range(40, 401, 2)]
            got = ladder(page, card("lines", sizes[0], font=font, title=None), sizes, PLOT)
            for size, st in zip(sizes, got):
                if not st["svg"]:
                    continue
                _, _, band, room = band_geometry(font, st["svg"][1])
                if band and not room:
                    without += 1
                    if not st["labels"] or not st["last"]:
                        bad.append((font, size, st["labels"], st["last"]))
    print(f"    R11 R2: Lines renders with the band and no axis room {without}; without labels or last value {len(bad)}")
    assert without > 0, "no render with the band and no axis room: the check would be vacuous"
    assert not bad, bad[:4]


AXIS_GEOM = r"""() => { const s = document.querySelector('.fg-plot svg'); if (!s) return null;
  const z = s.querySelector('line.fg-zero'), lines = [...s.querySelectorAll('line.fg-grid, line.fg-zero')].map(g => +g.getAttribute('y1'));
  const ps = [...s.querySelectorAll('.fg-period')], xs = ps.map(t => +t.getAttribute('x')), ws = ps.map(t => t.getComputedTextLength());
  return {w: +s.getAttribute('width'), ws, cut: ps.some(t => t.textContent.includes('\u2026')), h: +s.getAttribute('height'), bottom: Math.max(...lines), left: +z.getAttribute('x1'), right: +z.getAttribute('x2'), xs}; }"""


@check("R11-R2-period-axis-geometry")
def axis_geometry(page):
    """Lines and Columns, 7 rows, font 12/24, cards 300x240 to 1200x700: wherever the period axis is drawn on a plot 120 px
    or taller, the plot's bottom is one label line plus 12 px above the svg's bottom (the axis gap); on Lines the first and
    last period labels are centred on the line's ends where no label is wider than a third of the svg (the plot is inset
    by half of each, so neither is shifted). Not
    vacuous: the axis is drawn on some of these cards."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, seen, ends = [], 0, 0
    for style in ("lines", "columns"):
        for font in (12, 24):
            for size in ((300, 240), (440, 300), (720, 400), (1200, 700)):
                ladder(page, card(style, size, n=7, font=font, title=None), [size], PLOT)
                g = page.evaluate(AXIS_GEOM)
                if not g or not g["xs"] or g["h"] < 120:
                    continue
                seen += 1
                want = g["h"] - math.ceil(font * 1.3) - 12
                if abs(g["bottom"] - want) > .5:
                    bad.append((style, font, size, "bottom", g["bottom"], want))
                # The inset is half of each end label, capped at a third of the svg: compared where neither is capped.
                if style == "lines" and len(g["xs"]) > 1 and not g["cut"] and max(g["ws"]) <= g["w"] / 3:
                    ends += 1
                if style == "lines" and len(g["xs"]) > 1 and not g["cut"] and max(g["ws"]) <= g["w"] / 3 and (abs(min(g["xs"]) - g["left"]) > .5 or abs(max(g["xs"]) - g["right"]) > .5):
                    bad.append((style, font, size, "ends", min(g["xs"]), g["left"], max(g["xs"]), g["right"]))
    print(f"    R11 R2: plots with the period axis {seen}; ends compared {ends}; geometry off {len(bad)}")
    assert seen > 0 and ends > 0
    assert not bad, bad[:6]


LAST_LOW = [dict(category=f"Week {i + 1}", actual=a, forecast=f) for i, (a, f) in enumerate(zip((90, 80, 70, 60, 50, 40, 0), (85, 82, 75, 58, 52, 35, 6)))]
LAST_GEOM = r"""() => { const s = document.querySelector('.fg-plot svg'), t = s && s.querySelector('.fg-last'); if (!t) return null;
  const font = +t.getAttribute('font-size'), c = document.createElement('canvas').getContext('2d');
  c.font = `700 ${font}px "Segoe UI", sans-serif`; const m = c.measureText(t.textContent);
  return {h: +s.getAttribute('height'), y: +t.getAttribute('y'), font, axis: s.querySelectorAll('.fg-period').length > 0,
    d: Math.max(m.fontBoundingBoxDescent || 0, m.actualBoundingBoxDescent || 0)}; }"""


@check("R11-R1-last-value-sits-on-its-limit")
def last_on_limit(page):
    """Lines whose last actual is the plot's lowest value (0), font 12/24: where its point is low enough for the last value
    to meet its limit (no axis: 1 px above the svg's bottom; with the axis at font 24: 2 px above the period labels' box),
    the label's baseline sits exactly its measured descent above that limit (not past it, not a rounded 0.3 font higher).
    Not vacuous: the limit is met on some of these cards."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, met = [], 0
    for font in (12, 24):
        for size in ((300, 110), (300, 140), (300, 200), (440, 300), (720, 400)):
            mount(page, cfg("lines", size, rows=LAST_LOW, objects={"comparison": {"fontSize": font, "labelDensity": 100},
                  "titleSettings": {"showTitle": False, "titleText": ""}}))
            g = page.evaluate(LAST_GEOM)
            if not g or (g["axis"] and font < 24):
                continue
            tight = g["h"] < 120
            limit = g["h"] - max(4 if tight else 6, math.ceil(font * .3)) - font * .95 - 2 if g["axis"] else g["h"] - 1
            met += 1
            if abs(g["y"] - (limit - g["d"])) > .25:
                bad.append((font, size, g, round(limit - g["d"], 2)))
    print(f"    R11 R1: last values on their limit {met}; off {len(bad)}")
    assert met > 0
    assert not bad, bad[:6]


ALL_BELOW = [dict(category=f"Week {i + 1}", actual=a, forecast=f) for i, (a, f) in enumerate(zip((40, 52, 31, 60, 45, 38, 50), (70, 80, 66, 90, 75, 72, 84)))]
CAPTION = r"""() => { const s = document.querySelector('.fg-plot svg'), t = s && s.querySelector('.fg-zero-caption'); if (!t) return null;
  return {h: +s.getAttribute('height'), top: +t.getAttribute('y') - +t.getAttribute('font-size') * .95}; }"""


@check("R11-R1-caption-out-of-the-band")
def caption_out_of_band(page):
    """Columns whose gaps are all negative (the zero line, and the Forecast caption above it, at the plot's top) and the
    review-9 depot rows (mixed signs), font 12/24,
    Label density 0 and 100: wherever the label band is drawn, the caption's box starts below the band (it never takes the
    band's room, even where no gap label is printed there). Not vacuous: the caption is drawn on some of these cards."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, drawn = [], 0
    for rows in (ALL_BELOW, depot(7)):
        for font in (12, 24):
            for density in (0, 100):
                for size in ((300, 200), (440, 300), (720, 400)):
                    mount(page, cfg("columns", size, rows=rows, objects={"comparison": {"fontSize": font, "labelDensity": density},
                          "titleSettings": {"showTitle": False, "titleText": ""}}))
                    g = page.evaluate(CAPTION)
                    if not g:
                        continue
                    drawn += 1
                    line, _, band, _ = band_geometry(font, g["h"])
                    if band and g["top"] < line + 2 - .5:
                        bad.append((font, density, size, g, line + 2))
    print(f"    R11 R1: forecast captions drawn {drawn}; in the band {len(bad)}")
    assert drawn > 0
    assert not bad, bad[:6]


# The width of a period label's text as the card draws it (its font family), at a font size.
STUB = r"""({text, font}) => { const root = document.querySelector('.forecast-gap');
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), t = document.createElementNS('http://www.w3.org/2000/svg', 'text');
  t.setAttribute('class', 'fg-period'); t.setAttribute('font-size', font); t.textContent = text; svg.appendChild(t); root.appendChild(svg);
  const w = t.getComputedTextLength(); svg.remove(); return w; }"""


@check("R11-R2-axis-chosen-is-axis-painted")
def axis_painted(page):
    """Lines with one period (no period-label inset, so the axis can never cost a gap label), font 8/12/24, widths 90..140,
    heights 120..240: wherever the svg has room for the period axis, the period label is painted (a value tick label never
    takes its line). Not vacuous: the axis has room on some of these cards."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, roomy, narrow = [], 0, 0
    stub = None
    for font in (8, 12, 24):
        for h in range(120, 241, 20):
            sizes = [(w, h) for w in range(90, 141)]
            got = ladder(page, card("lines", sizes[0], n=1, font=font, title=None), sizes, PLOT)
            if stub is None:
                stub = {f: page.evaluate(STUB, {"text": "D\u2026", "font": f}) for f in (9, 12, 24)}
            for size, st in zip(sizes, got):
                if not st["svg"] or not band_geometry(font, st["svg"][1])[3]:
                    continue
                # The label cap is at most max(30, (svg width - 4) / 2); where even the shortest ellipsised label (its
                # first character and "…") is wider, the axis cannot be drawn and the plan must not take it.
                if max(30, (st["svg"][0] - 4) / 2) < stub[max(9, font)]:
                    narrow += 1
                    # No period label can be drawn, so the plot runs to 4 px from the svg's bottom (not shortened for an
                    # axis that is not painted).
                    if st["axis"] or st["plotBottom"] < st["svg"][1] - 4 - .5:
                        bad.append((font, size, st["svg"], "narrow", st["plotBottom"]))
                    continue
                roomy += 1
                if st["axis"] < 1:
                    bad.append((font, size, st["svg"]))
    print(f"    R11 R2: one-period Lines renders with axis room {roomy} (narrower than the shortest label {narrow}); failures {len(bad)}")
    assert roomy > 0 and narrow > 0
    assert not bad, bad[:6]


@check("R11-R3-summary-expands-only-over-a-complete-plot")
def summary_complete(page):
    """Columns and Lines, 7 and 60 rows, font 12 and 24, title on and off: wherever the expanded summary is drawn, the plot
    has its band and room for its period axis; the expanded summary shows somewhere for each style (not vacuous). Font 24
    is where the rule bites: at font 12 a card tall enough for the expanded summary always leaves a complete plot."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, shown = [], {"columns": 0, "lines": 0}
    for style in ("columns", "lines"):
        for n in (7, 60):
            for font in (12, 24):
                for title in (None, LONG_TITLE):
                    for w in (240, 300, 440, 640):
                        sizes = [(w, h) for h in range(120, 401, 3)]
                        for size, st in zip(sizes, ladder(page, card(style, sizes[0], n=n, font=font, title=title), sizes, PLOT)):
                            if st["compact"] or st["noplot"] or not st["svg"]:
                                continue
                            shown[style] += 1
                            _, _, band, room = band_geometry(font, st["svg"][1])
                            if not (band and room):
                                bad.append((style, n, font, bool(title), size, st["svg"]))
    print(f"    R11 R3: expanded summary drawn {json.dumps(shown)}; over an incomplete plot {len(bad)}")
    assert all(shown.values()), shown
    assert not bad, bad[:4]


# Where the round 10 sweep found bias text cut (the R5 class): tall padding on small cards, each style.
BIAS_CASES = [(style, w, pad) for style in ("rows", "columns", "lines") for w in (127, 180, 300) for pad in (16, 32)]
BIAS = r"""() => { const root = document.querySelector('.forecast-gap'), R = root.getBoundingClientRect(), out = [];
  for (const el of root.querySelectorAll('.fg-bias')) { const r = el.getBoundingClientRect(); if (!r.width && !r.height) continue;
    const inside = r.left >= R.left - .5 && r.top >= R.top - .5 && r.right <= R.right + .5 && r.bottom <= R.bottom + .5;
    const cut = el.scrollWidth > el.clientWidth + .5 && getComputedStyle(el).textOverflow !== 'ellipsis';
    out.push({inside, cut, clipped: (() => { for (let p = el.parentElement; p && p !== root; p = p.parentElement) { const q = p.getBoundingClientRect();
      if (getComputedStyle(p).overflow !== 'visible' && (r.bottom > q.bottom + .5 || r.right > q.right + .5)) return true; } return false; })()}); }
  return out; }"""


@check("R11-R5-bias-whole-or-absent")
def bias_whole(page):
    """Every style, widths 127/180/300, padding 16/32, heights 40..240: a drawn bias text lies inside the card, is not cut
    without an ellipsis, and is not clipped by any box it sits in. Not vacuous: the bias is drawn on some of these cards."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, drawn = [], 0
    for style, w, pad in BIAS_CASES:
        sizes = [(w, h) for h in range(40, 241, 1)]
        for size, items in zip(sizes, ladder(page, card(style, sizes[0], pad=pad), sizes, BIAS)):
            for it in items:
                drawn += 1
                if not it["inside"] or it["cut"] or it["clipped"]:
                    bad.append((style, pad, size, it))
    print(f"    R11 R5: bias drawn {drawn}; cut or clipped {len(bad)}")
    assert drawn > 0
    assert not bad, bad[:6]


# Round 11 correction to the brief: of the 342 cut-text renders at a0db1a2, 267 were the bias and 75 were plot text (a
# period label or a bar value) cut at the edge of a plot box narrower than the 60 px the plot is laid out at (width 90,
# padding 32). R1's last-value slot moved that class onto the last value. The side padding now gives way for the plot.
PLOT_TEXT = r"""() => { const root = document.querySelector('.forecast-gap'), R = root.getBoundingClientRect(), box = root.querySelector('.fg-plot'), out = [];
  if (!box) return out; const B = box.getBoundingClientRect();
  for (const el of box.querySelectorAll('svg text')) { const r = el.getBoundingClientRect(); if (!el.textContent.trim() || (!r.width && !r.height)) continue;
    out.push({cls: el.getAttribute('class'), text: el.textContent, inside: r.left >= Math.max(R.left, B.left) - .5 && r.right <= Math.min(R.right, B.right) + .5 && r.top >= Math.max(R.top, B.top) - .5 && r.bottom <= Math.min(R.bottom, B.bottom) + .5}); }
  return out; }"""


@check("R11-R5-plot-text-inside-the-plot-box")
def plot_text_inside(page):
    """Columns and Lines, 7 and 60 rows, font 8/12/24, padding 32, widths 90..100, heights 180..280: every drawn svg text
    lies inside the plot box and the card. Not vacuous: plot text is drawn on some of these cards."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, drawn = [], 0
    for style in ("columns", "lines"):
        for n in (7, 60):
            for font in (8, 12, 24):
                for h in (180, 200, 220, 240, 260, 280):
                    sizes = [(w, h) for w in range(90, 101)]
                    for size, items in zip(sizes, ladder(page, card(style, sizes[0], n=n, font=font, pad=32), sizes, PLOT_TEXT)):
                        for it in items:
                            drawn += 1
                            if not it["inside"]:
                                bad.append((style, n, font, size, it["cls"], it["text"]))
    print(f"    R11 R5: plot texts drawn {drawn}; outside the plot box {len(bad)}")
    assert drawn > 0
    assert not bad, bad[:6]


TITLE_SIZES = [(w, h) for w in (127, 160, 180, 220, 240, 300, 360, 440, 640) for h in range(90, 401, 10)]


@check("R11-R4-title-and-legend-cost-nothing")
def title_costs_nothing(page):
    """Every style, 1/7/60 rows: a titled card never shows fewer data labels, rows, values, headings, summary lines or axis
    than the same card untitled, at the same size. Not vacuous: the title shows on some cards and not on others."""
    page.set_viewport_size({"width": 1400, "height": 800})
    cost, with_title, without = [], 0, 0
    for style in ("rows", "columns", "lines"):
        for n in (1, 7, 60):
            off = ladder(page, card(style, TITLE_SIZES[0], n=n, title=None), TITLE_SIZES)
            on = ladder(page, card(style, TITLE_SIZES[0], n=n, title=LONG_TITLE), TITLE_SIZES)
            for size, x, y in zip(TITLE_SIZES, off, on):
                if y["title"]:
                    with_title += 1
                else:
                    without += 1
                down = [k for k in DATA + ("summary", "axis") if y[k] < x[k]]
                # Fix round 12, R7: over a scrolling list (every row reachable by scrolling) the title and legend may cost
                # rows in view, never row values per row, while at least 3 whole rows stay in view.
                if style == "rows" and x["scrolls"] and y["scrolls"] and set(down) <= {"rows", "vals"} and \
                        y["rows"] >= min(3, n) and y["vals"] * x["rows"] >= x["vals"] * y["rows"]:
                    continue
                if down:
                    cost.append((style, n, size, down))
    print(f"    R11 R4: titled cards {with_title + without}; title drawn {with_title}; shed {without}; titled showing less {len(cost)}")
    assert with_title and without
    assert not cost, cost[:6]


SAME_SIZES = [(127, 200), (160, 140), (180, 111), (180, 164), (240, 230), (300, 200), (300, 210), (440, 320), (640, 400)]


@check("R11-R4-same-size-same-layout")
def same_layout(page):
    """The card at a size is the same markup whether mounted there, resized up to it from 90x60, resized down to it from
    640x400, or resized away and back (up then down, down then up), per style, long title and none, 7 and 60 rows."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, n = [], 0
    for style in ("rows", "columns", "lines"):
        for title in (LONG_TITLE, None):
            for rows in (7, 60):
                for size in SAME_SIZES:
                    fresh = ladder(page, card(style, size, n=rows, title=title), [size], HTML)[0]
                    up = ladder(page, card(style, (90, 60), n=rows, title=title), [(90, 60), size], HTML)[1]
                    down = ladder(page, card(style, (640, 400), n=rows, title=title), [(640, 400), size], HTML)[1]
                    back = ladder(page, card(style, size, n=rows, title=title), [size, (640, 400), size, (90, 60), size], HTML)
                    n += 1
                    if not (fresh == up == down == back[2] == back[4]):
                        bad.append((style, bool(title), rows, size, fresh == up, fresh == down, fresh == back[2], fresh == back[4]))
    print(f"    R11 same size, same layout: {n} cards; differ {len(bad)}")
    assert not bad, bad[:6]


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
    print(f"FIX11 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
