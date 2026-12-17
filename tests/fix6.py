"""Fix round 6 browser assertions (independent Claude review 6 of dcaa6e8: items 1, 3, 5-8, 10-12, 14).

Each check is named. A failed `assert` in THIS file prints FAIL and exits 1. Any other exception, and an assertion
raised inside an imported helper (fix round 6, item 13), prints ERROR and exits 2: a harness error is never a finding.
An empty selection exits 2. Every expected string is written by hand (or by a few lines of Python that never import
production code). English locales only (en-US, en-GB, en-AU; plus the region-less "en" for item 5).
Usage: python3 -B tests/fix6.py [name-substring ...]
"""
import re
import sys
from fractions import Fraction
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount  # noqa: E402
from fix3 import launch, setup, receipts  # noqa: E402
from harness_page import own_assertion  # noqa: E402

M = "−"
LOCALES = ("en-US", "en-GB", "en-AU")
CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


# Fixtures, written by hand (REV12, NEG) or by a formula that imports nothing from production (S20, BLANKS).
REV12 = [dict(category=m, actual=a, forecast=f) for m, a, f in zip(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    [1200, 1350, 980, 1610, 1720, 1100, 1890, 2050, 1500, 1460, 2210, 1980],
    [1000, 1400, 1200, 1500, 1500, 1500, 1600, 1700, 1800, 1500, 1900, 2300])]
NEG = [dict(category=f"W{i + 1}", actual=a, forecast=f) for i, (a, f) in enumerate(
    [(-120, -80), (40, -60), (-15, 25), (210, 160), (-300, -310), (75, -20), (0, 90), (-45, -45), (130, 60), (-220, -90)])]


def series(n, seed):
    out, x = [], seed
    for i in range(n):
        x = (x * 1103515245 + 12345) % 2 ** 31
        a = 400 + x % 900
        x = (x * 1103515245 + 12345) % 2 ** 31
        out.append(dict(category=f"P{i + 1}", actual=a, forecast=400 + x % 900))
    return out


S18 = series(18, 11)
S20 = series(20, 3)


def fields(aria):
    out = {}
    for part in (aria or "").split(": ", 1)[-1].split("; "):
        for key in ("Actual", "Forecast", "Gap"):
            if part.startswith(key + " "):
                out[key] = part[len(key) + 1:]
    return out


def aria_of(page):
    return page.evaluate("[...document.querySelectorAll('[role=button][data-i]')].map(e=>e.getAttribute('aria-label'))")


def ticks_of(page):
    return page.evaluate("[...document.querySelectorAll('.fg-tick')].map(t=>[t.getAttribute('data-v'), t.textContent])")


# ---------------- Item 1: .NET standard numeric format strings ----------------
SYM = {"en-US": "$", "en-GB": "£", "en-AU": "$"}
# (format, Actual text for 1234.5, Forecast text for 1000, tick pattern); {s} = the locale's currency symbol.
# Fix round 13, L3: the accessible-name texts are the shared formatter's, which match Power BI's recorded output
# (_shared/tests/numberFormat.sweep.oracle.json.gz): P puts a space before % ("P1" 0.5 -> "50.0 %"); D keeps a fraction
# ("D" 1234.5678 -> "1234.5678"); X prints a fraction in hexadecimal ("X" 1234.5678 -> "4D2.915B573EAB4"). Ticks keep
# this file's patterns (axis ticks stay on format.ts's own digits).
STD = [
    # v1.0.0.10 (Neil 2026-12-16, "no symbol"): a bare C prints as Desktop 2.159 measured 2026-11-24 ("-431.00"),
    # no symbol and no thousands separator (_shared numberFormat.ts c-prints-number). C0 and c2 keep the symbol.
    ("C", "1234.50", "1000.00", r"^−?\d+\.\d\d$"),
    ("C0", "{s}1,235", "{s}1,000", r"^−?{s}[\d,]+$"),
    ("c2", "{s}1,234.50", "{s}1,000.00", r"^−?{s}[\d,]+\.\d\d$"),
    ("N2", "1,234.50", "1,000.00", r"^−?[\d,]+\.\d\d$"),
    ("N0", "1,235", "1,000", r"^−?[\d,]+$"),
    ("P1", "123,450.0 %", "100,000.0 %", r"^−?[\d,]+\.\d%$"),
    ("F2", "1234.50", "1000.00", r"^−?\d+\.\d\d$"),
    ("E3", "1.235E+003", "1.000E+003", r"^−?\d\.\d{3}E[+−]\d{3}$"),
    ("G", "1234.5", "1000", r"^−?\d+(\.\d+)?$"),
    ("D", "1234.5", "1000", r"^−?\d+$"),
    ("X", "4D2.8", "3E8", r"^[0-9A-F]+$"),
]


@check("ITEM1-standard-format-strings-every-surface")
def item1(page):
    bad, n = [], 0
    rows = [dict(category="Q1", actual=1234.5, forecast=1000), dict(category="Q2", actual=1500, forecast=1200)]
    for loc in LOCALES:
        for fmt, wa, wf, tick in STD:
            wa, wf, tick = (s.replace("{s}", re.escape(SYM[loc]) if s is tick else SYM[loc]) for s in (wa, wf, tick))
            for style in ("lines", "columns", "rows"):
                mount(page, cfg(style, (720, 400), rows=rows, locale=loc, formats={"actual": fmt, "forecast": fmt},
                                objects={"comparison": {"labelDensity": 100, "displayUnits": "none"}}))
                n += 1
                f = fields(aria_of(page)[0])
                if f.get("Actual") != wa or f.get("Forecast") != wf:
                    bad.append((loc, fmt, style, "aria", f.get("Actual"), f.get("Forecast"), wa, wf))
                for v, t in ticks_of(page):
                    if t and not re.match(tick, t):
                        bad.append((loc, fmt, style, "tick", v, t))
                labels = page.evaluate("[...document.querySelectorAll('.fg-gaplabel,.fg-value,.fg-gap,.fg-last')].map(e=>e.textContent)")
                for t in labels:
                    if re.search(r"(^|[+−])[CcNnPpFfEeGgDdXx]\d*($|[^0-9A-Fa-f])", t) and fmt not in ("X",):
                        bad.append((loc, fmt, style, "label prints the format letter", t))
    print(f"    ITEM1 {n} renders ({len(STD)} standard strings x {len(LOCALES)} locales x 3 styles); wrong {len(bad)}")
    assert not bad, f"{len(bad)} wrong: {bad[:8]}"


# ---------------- Item 3: Rows text never runs under the column heads or the scale ----------------
ROWS_GEOM = r"""() => {
  const plot = document.querySelector('.fg-plot-rows'); if (!plot) return null;
  const P = plot.getBoundingClientRect(), body = plot.querySelector('.fg-rowbody'), B = body.getBoundingClientRect();
  const head = plot.querySelector('.fg-rowhead'), foot = plot.querySelector('.fg-rowfoot');
  const out = { body: [B.top, B.bottom], head: head ? head.getBoundingClientRect().bottom : null, foot: foot ? foot.getBoundingClientRect().top : null,
    plot: [P.top, P.bottom], texts: [] };
  for (const t of plot.querySelectorAll('svg text')) {
    if (!t.textContent) continue;
    const inBody = body.contains(t), m = t.getScreenCTM(), n = t.getNumberOfChars(), boxes = [];
    for (let i = 0; i < n; i++) { const e = t.getExtentOfChar(i); if (e.width <= 0) continue;
      const a = new DOMPoint(e.x, e.y).matrixTransform(m), b = new DOMPoint(e.x + e.width, e.y + e.height).matrixTransform(m);
      boxes.push([a.x, a.y, b.x, b.y]); }
    out.texts.push({ inBody, text: t.textContent, cls: t.getAttribute('class'), boxes });
  }
  return out; }"""


def rows_findings(g, at):
    """Glyph boxes clipped to what is visible (body glyphs to the body box, everything to the plot box): visible glyphs of
    different texts must not overlap; a body glyph cut by the clip is a finding at rest (`at` == 'rest')."""
    bad = []
    pt, pb = g["plot"]
    vis = []
    for t in g["texts"]:
        top, bottom = (max(pt, g["body"][0]), min(pb, g["body"][1])) if t["inBody"] else (pt, pb)
        clipped = []
        for x0, y0, x1, y1 in t["boxes"]:
            a, b = max(y0, top), min(y1, bottom)
            if b - a <= .01:
                continue
            if at == "rest" and t["inBody"] and (a > y0 + .5 or b < y1 - .5):
                bad.append(("cut by the clip at rest", t["text"], round(y0, 1), round(y1, 1), round(top, 1), round(bottom, 1)))
            clipped.append((x0, a, x1, b))
        if clipped:
            vis.append((t, clipped))
    for i in range(len(vis)):
        for j in range(i + 1, len(vis)):
            (ta, ba), (tb, bb) = vis[i], vis[j]
            if ta["inBody"] == tb["inBody"]:
                continue  # body texts are separated by the row grid; this check is body against heads and scale
            if any(min(p[2], q[2]) - max(p[0], q[0]) > 0 and min(p[3], q[3]) - max(p[1], q[1]) > 0 for p in ba for q in bb):
                bad.append(("visible overlap", ta["text"], tb["text"]))
    if g["head"] is not None and g["body"][0] < g["head"] + 2 - .01:
        bad.append(("body starts under the heads", round(g["head"], 1), round(g["body"][0], 1)))
    if g["foot"] is not None and g["body"][1] > g["foot"] - 2 + .01:
        bad.append(("body ends under the scale", round(g["foot"], 1), round(g["body"][1], 1)))
    return bad


ROW_SIZES = ((200, 110), (200, 120), (200, 150), (240, 130), (300, 130), (300, 200), (440, 300), (720, 400), (1280, 720))


@check("ITEM3-rows-text-never-under-heads-or-scale")
def item3(page):
    bad, n, scrolled = [], 0, 0
    for name, rows in (("rev12", REV12), ("s20", S20), ("neg", NEG)):
        for pad in (0, 16, 32):
            for size in ROW_SIZES:
                mount(page, cfg("rows", size, rows=rows, objects={"contentPadding": {"top": pad, "right": pad, "bottom": pad, "left": pad}}))
                g = page.evaluate(ROWS_GEOM)
                if g is None:
                    continue  # a compact summary in place of the plot (fix round 5, item 5)
                n += 1
                bad += [(name, pad, size, "rest") + f for f in rows_findings(g, "rest")]
                # Scrolled to the end, and to an arbitrary offset: still no visible overlap (cuts are expected mid-scroll).
                for where in ("end", "odd"):
                    moved = page.evaluate("""w=>{const b=document.querySelector('.fg-rowbody'); const max=b.scrollHeight-b.clientHeight;
                        if (max<=0) return false; b.scrollTop = w==='end' ? max : Math.min(max, 7.5); return true;}""", where)
                    if moved:
                        scrolled += 1
                        bad += [(name, pad, size, where) + f for f in rows_findings(page.evaluate(ROWS_GEOM), "scrolled") if f[0] != "cut by the clip at rest"]
                        if where == "end":
                            bad += [(name, pad, size, "end") + f for f in rows_findings(page.evaluate(ROWS_GEOM), "rest")]
    print(f"    ITEM3 {n} row cards (3 fixtures x padding 0/16/32 x {len(ROW_SIZES)} sizes), {scrolled} scrolled views; findings {len(bad)}")
    assert n and scrolled and not bad, f"{len(bad)} findings: {bad[:8]}"


CHROME_EXTENT = r"""() => { const out = []; for (const sel of ['.fg-rowhead', '.fg-rowfoot']) { const s = document.querySelector(sel); if (!s) continue;
   const h = +s.getAttribute('height');
   for (const t of s.querySelectorAll('text')) { let top = 1e9, bottom = -1e9; const m = t.getCTM();
     for (let i = 0; i < t.getNumberOfChars(); i++) { const e = t.getExtentOfChar(i); top = Math.min(top, e.y); bottom = Math.max(bottom, e.y + e.height); }
     if (t.textContent) out.push([sel, t.textContent, top, bottom, h]); } } return out; }"""


@check("ITEM3-rows-heads-and-scale-inside-their-strips")
def item3_strips(page):
    """The column heads and the scale keep their glyphs' em boxes 1 px inside their own strips at every font (the body
    now starts and ends 2 px clear of them, so a glyph past its strip would run into the gap or the rows; the 1 px is
    the margin every other label keeps inside its svg)."""
    bad, n, seen = [], 0, set()
    for font in (9, 12, 16, 20, 24):
        for size in ((300, 260), (440, 300), (720, 400), (1280, 720)):
            mount(page, cfg("rows", size, rows=REV12, objects={"comparison": {"fontSize": font}}))
            for sel, text, top, bottom, h in page.evaluate(CHROME_EXTENT):
                n += 1
                seen.add(sel)
                if top < 1 - .01 or bottom > h - 1 + .01:
                    bad.append((font, size, sel, text, round(top, 2), round(bottom, 2), h))
    print(f"    ITEM3 {n} head and scale labels over fonts 9-24; strips seen {sorted(seen)}; outside the 1 px margin {len(bad)}")
    assert len(seen) == 2 and not bad, f"{len(bad)} outside: {bad[:8]}"


# ---------------- Item 5: the currency is the host locale's own region ----------------
@check("ITEM5-currency-from-the-host-locale-region")
def item5(page):
    bad = []
    rows = [dict(category="Q1", actual=12.5, forecast=10)]
    # (locale, Actual text, currency-unknown notice expected); "en" names no region, so no currency is guessed for it.
    for loc, want, unknown in (("en-US", "$12.50", False), ("en-GB", "£12.50", False), ("en-AU", "$12.50", False), ("en", "12.5", True)):
        for fmt in ("Currency", "C"):
            mount(page, cfg("lines", (720, 400), rows=rows, locale=loc, formats={"actual": fmt, "forecast": fmt}))
            got = fields(aria_of(page)[0]).get("Actual")
            notice = page.evaluate("document.querySelector('.forecast-gap').innerText.includes('currency')")
            # v1.0.0.10 (Neil 2026-12-16, "no symbol"): a bare C names no currency, so it prints "12.50" in every locale
            # (Desktop 2.159 measurement, _shared numberFormat.ts c-prints-number) and raises no currency notice.
            w, u = ("12.50", False) if fmt == "C" else (want, unknown)
            if got != w or notice != u:
                bad.append((loc, fmt, got, w, "notice", notice, u))
    readme = (ROOT / "README.md").read_text()
    if "host locale" not in readme or "Currency" not in readme:
        bad.append(("README does not state the currency rule",))
    assert not bad, bad


# ---------------- Item 6: a few rows fill a large card ----------------
@check("ITEM6-rows-grow-then-centre")
def item6(page):
    bad = []
    for name, rows in (("rev12", REV12), ("five", REV12[:5])):
        for size in ((1280, 720), (720, 600), (440, 400)):
            mount(page, cfg("rows", size, rows=rows))
            g = page.evaluate("""()=>{const p=document.querySelector('.fg-plot-rows').getBoundingClientRect();
                const kids=[...document.querySelector('.fg-plot-rows').children].map(e=>e.getBoundingClientRect());
                const svg=document.querySelector('.fg-rowbody svg'); const font=12;
                return {top:kids[0].top-p.top, bottom:p.bottom-kids[kids.length-1].bottom, rowH:+svg.getAttribute('height')/%d, plotH:p.height};}""" % len(rows))
            lineH = 16  # ceil(12 * 1.3)
            unused = g["top"] + g["bottom"]
            if abs(g["top"] - g["bottom"]) > 1.5:
                bad.append((name, size, "not centred", round(g["top"], 1), round(g["bottom"], 1)))
            if unused > 0.2 * g["plotH"] and g["rowH"] < 3 * lineH:
                bad.append((name, size, "rows stop short of their cap while space is left", round(unused, 1), g["rowH"]))
    assert not bad, bad


# ---------------- Item 7: selection dims labels with their marks ----------------
@check("ITEM7-selection-dims-labels-with-their-marks")
def item7(page):
    bad, n = [], 0
    for style, rows in (("lines", REV12), ("columns", REV12), ("columns", NEG)):
        mount(page, cfg(style, (720, 400), rows=rows, objects={"comparison": {"labelDensity": 100}}))
        labelled = page.evaluate("[...document.querySelectorAll('.fg-plot text[data-row]')].map(e=>+e.getAttribute('data-row'))")
        if len(labelled) < 2:
            bad.append((style, "fewer than 2 labels to test", labelled))
            continue
        pick = labelled[0]
        page.evaluate("k=>document.querySelector(`[role=button][data-i='${k}']`).dispatchEvent(new MouseEvent('click',{bubbles:true}))", pick)
        page.evaluate("TBH.settle()")
        got = page.evaluate("""()=>[...document.querySelectorAll('.fg-plot [data-row]')].map(e=>[+e.getAttribute('data-row'), e.tagName,
            +getComputedStyle(e).opacity, +getComputedStyle(document.querySelector(`[role=button][data-i='${e.getAttribute('data-row')}']`)).opacity])""")
        for row, tag, op, mark_op in got:
            n += 1
            want = 1 if row == pick else 0.35
            if abs(op - want) > 1e-6 or abs(op - mark_op) > 1e-6:
                bad.append((style, row, tag, "label opacity", op, "mark", mark_op, "want", want))
    print(f"    ITEM7 {n} labels after a selection; wrong {len(bad)}")
    assert n and not bad, f"{len(bad)} wrong: {bad[:8]}"


# ---------------- Item 8: one notation per axis; the switch is the stated one ----------------
def decimals_needed(step):
    """Independent of production: decimals that state `step` (its binary64 value read as an exact fraction) to 1e-9
    relative, or 21 when more than 20 are needed."""
    s = Fraction(step)
    for d in range(21):
        x = s * 10 ** d
        r = round(x)
        if r >= 1 and abs(x - r) < Fraction(1, 10 ** 9) * x:
            return d
    return 21


def read_value(t):
    return float(t.replace(M, "-").replace(",", ""))


@check("ITEM8-tiny-domains-one-notation-per-axis")
def item8(page):
    bad, n, exp_axes, fixed_axes = [], 0, 0, 0
    for end in (1.6e-8, 3e-9, 4e-10, 2e-12, 5e-19, 3e-21, 3e-25):
        for style in ("lines", "columns", "rows"):
            mount(page, cfg(style, (720, 400), rows=[dict(category="A", actual=end, forecast=end / 4), dict(category="B", actual=end * .6, forecast=end * .9)],
                            formats={"actual": "0.00", "forecast": "0.00"}, objects={"comparison": {"displayUnits": "none"}}))
            pairs = [(float(v), t) for v, t in ticks_of(page) if t]
            if len(pairs) < 3:
                bad.append((end, style, "fewer than 3 tick labels", pairs))
                continue
            n += len(pairs)
            values = sorted(v for v, _ in pairs)
            step = min(b - a for a, b in zip(values, values[1:]))
            expo = [("E" in t) for v, t in pairs if v != 0]
            if any("e" in t for _, t in pairs):
                bad.append((end, style, "lowercase e", [t for _, t in pairs]))
            if any(expo) and not all(expo):
                bad.append((end, style, "mixed notation", [t for _, t in pairs]))
            if all(expo):
                exp_axes += 1
                if any(t != "0" for v, t in pairs if v == 0):
                    bad.append((end, style, "zero on an exponent axis is not '0'", [t for _, t in pairs]))
            else:
                fixed_axes += 1
            want_exp = decimals_needed(step) > 20
            if all(expo) != want_exp:
                bad.append((end, style, "switch disagrees with the stated threshold (more than 20 decimals)", step, decimals_needed(step), [t for _, t in pairs]))
            for v, t in pairs:
                if abs(read_value(t) - v) > max(abs(v) * 1e-9, 1e-320):
                    bad.append((end, style, "states another value", v, t))
    print(f"    ITEM8 {n} tick labels; exponent axes {exp_axes}, fixed axes {fixed_axes}; wrong {len(bad)}")
    assert n and exp_axes and fixed_axes and not bad, f"{len(bad)} wrong: {bad[:8]}"


# ---------------- Item 10: engineering masks; an exponent carries no display units ----------------
@check("ITEM10-engineering-masks-and-unitless-exponents")
def item10(page):
    bad = []
    # Fix round 13, L3: Power BI does not print engineering notation for these masks: one significant integer digit,
    # padded to the mask's integer zeros (oracle: "##0.0E+0" 1234567 -> "1.2E+6", "00.0E+0" 99.5 -> "01.0E+2"). The
    # expected texts below are the shared formatter's (oracle-checked) with this visual's U+2212 for the exponent sign.
    for fmt, a, f, wa, wf in (("##0.0E+0", 12345, 12000, "1.2E+4", "1.2E+4"), ("##0.0E+0", 0.0137, 0.002, "1.4E" + M + "2", "2.0E" + M + "3"),
                              ("##0.00E+00", 1234567, 98765, "1.23E+06", "9.88E+04")):
        for style in ("lines", "columns", "rows"):
            mount(page, cfg(style, (720, 400), rows=[dict(category="A", actual=a, forecast=f), dict(category="B", actual=a * .5, forecast=f * 1.5)],
                            formats={"actual": fmt, "forecast": fmt}))
            got = fields(aria_of(page)[0])
            if got.get("Actual") != wa or got.get("Forecast") != wf:
                bad.append((fmt, style, got.get("Actual"), got.get("Forecast"), wa, wf))
            for v, t in ticks_of(page):
                m = re.match(r"^−?(\d+)\.\d+E([+−])(\d+)$", t or "")
                if t and t != "0" and not t.startswith("0.0") and (not m or len(m.group(1)) != 1 or m.group(1) == "0"):
                    bad.append((fmt, style, "tick not one significant integer digit", v, t))
                elif m and abs(read_value(t) - float(v)) > abs(float(v)) * .051:
                    bad.append((fmt, style, "tick states another value", v, t))
    for fmt, units, a, f in (("0.0E+0", "thousands", 88000, 1370), ("Currency", "billions", 8e299, 1e299), ("0.0", "billions", 3e25, 1e25)):
        for style in ("lines", "columns", "rows"):
            mount(page, cfg(style, (720, 400), rows=[dict(category="A", actual=a, forecast=f), dict(category="B", actual=a * .5, forecast=f * .4)],
                            formats={"actual": fmt, "forecast": fmt}, objects={"comparison": {"displayUnits": units, "labelDensity": 100}}))
            texts = page.evaluate("[...document.querySelectorAll('.fg-plot svg text')].map(t=>t.textContent)")
            for t in texts:
                if re.search(r"E[+−]?\d+\s*(K|M|bn)$", t):
                    bad.append((fmt, units, style, "exponent with a unit suffix", t))
    assert not bad, f"{len(bad)} wrong: {bad[:8]}"


# ---------------- Item 11 (fix round 12, R13 replaces it): Columns gap labels sit in the band over their period ----------------
BANDLABELS = r"""() => { const out = []; const svg = document.querySelector('.fg-plot svg'); if (!svg) return out;
  const W = +svg.getAttribute('width'), hit = svg.querySelector('.fg-hit'), top = hit ? +hit.getAttribute('y') : 0;
  const groups = [...svg.querySelectorAll('[role=button][data-i]')], n = groups.length;
  for (const t of svg.querySelectorAll('.fg-gaplabel[data-row], .fg-value[data-row]')) {
    if (!t.textContent.trim()) continue;
    const row = +t.getAttribute('data-row'), g = groups.find(e => +e.getAttribute('data-i') === row), bar = g && g.querySelector('.fg-bar');
    const tb = t.getBBox(), bb = bar ? bar.getBBox() : null, h = g && g.querySelector('.fg-hit');
    out.push({ row, n, text: t.textContent, l: tb.x, r: tb.x + tb.width, t: tb.y, b: tb.y + tb.height, W, top,
      bx: bb ? bb.x + bb.width / 2 : null, cell: h ? +h.getAttribute('width') : null });
  } return out; }"""


@check("ITEM11-columns-labels-in-the-band-over-their-period")
def item11(page):
    """Fix round 12, R13 (replaces 'beside labels have leaders', which described the pre-band layout): every Columns gap
    label sits in the label band (above the data area, inside the svg's width), centred on its period unless shifted to
    stay inside the band, and never more than half a period from its bar's centre except for the first or last period."""
    bad, n, shifted = [], 0, 0
    for name, rows in (("s18", S18), ("rev12", REV12), ("neg", NEG), ("s20", S20)):
        for size in ((200, 150), (240, 180), (300, 200), (440, 300), (720, 400)):
            mount(page, cfg("columns", size, rows=rows, objects={"comparison": {"labelDensity": 100}}))
            for lab in page.evaluate(BANDLABELS):
                n += 1
                if lab["bx"] is None or lab["cell"] is None:
                    bad.append((name, size, "label without a bar", lab["text"]))
                    continue
                if lab["b"] > lab["top"] + .5 or lab["l"] < -.5 or lab["r"] > lab["W"] + .5:
                    bad.append((name, size, "label outside the band", lab["text"], round(lab["b"], 1), lab["top"]))
                off = abs((lab["l"] + lab["r"]) / 2 - lab["bx"])
                # Desktop fix round 1, fix 4: neighbouring labels slide apart (up to half their own width) before one is
                # dropped, so a label may sit off-centre without reaching a band end; its box still spans its bar's centre.
                # Expected before: centred unless at a band end, and within half a period of its bar.
                if off > .51:
                    shifted += 1
                    edge = lab["l"] < 1.5 or lab["r"] > lab["W"] - 1.5
                    if not edge and not (lab["l"] - .5 <= lab["bx"] <= lab["r"] + .5):
                        bad.append((name, size, "label box off its period without reaching a band end", lab["text"], round(off, 1)))
    print(f"    ITEM11 labels {n}, shifted to stay inside the band {shifted}; wrong {len(bad)}")
    assert n and not bad, f"{len(bad)} wrong: {bad[:8]}"


# ---------------- Item 12: the period labels' em box stays inside the svg at every font ----------------
PERIOD_EXTENT = r"""() => { const out = []; for (const t of document.querySelectorAll('.fg-period')) {
   const svg = t.ownerSVGElement, h = +svg.getAttribute('height'); let bottom = -1;
   for (let i = 0; i < t.getNumberOfChars(); i++) { const e = t.getExtentOfChar(i); bottom = Math.max(bottom, e.y + e.height); }
   out.push([t.textContent, bottom, h]); } return out; }"""


@check("ITEM12-period-em-box-inside-the-svg")
def item12(page):
    bad, n = [], 0
    for font in (9, 12, 16, 20, 24):
        for style in ("lines", "columns"):
            for size in ((200, 150), (200, 167), (320, 149), (300, 200), (440, 300), (720, 400)):
                mount(page, cfg(style, size, rows=REV12, objects={"comparison": {"fontSize": font}}))
                for text, bottom, h in page.evaluate(PERIOD_EXTENT):
                    n += 1
                    if bottom > h + .01:
                        bad.append((font, style, size, text, round(bottom - h, 2)))
    print(f"    ITEM12 {n} period labels over fonts 9-24; past the svg edge {len(bad)}")
    assert n and not bad, f"{len(bad)} past the edge: {bad[:8]}"


# ---------------- Item 14: the reviewer's R8 (a compact summary that does not name the shed title) ----------------
@check("ITEM14-compact-summary-names-the-shed-title")
def item14(page):
    bad = []
    for style in ("lines", "columns", "rows"):
        mount(page, cfg(style, (160, 70), rows=REV12, objects={"titleSettings": {"showTitle": True, "titleText": "Revenue vs plan"}}))
        name = page.evaluate("document.querySelector('.fg-noplot')?.getAttribute('aria-label')")
        if name is None:
            bad.append((style, "no compact summary at 160x70"))
        elif not name.startswith("Revenue vs plan. "):
            bad.append((style, "compact summary name lacks the shed title", name))
    assert not bad, bad


# ---------------- Owner addition: no overflow scrollbar on the visual or any ancestor, with real scrollbars ----------------
# Power BI Desktop draws classic scrollbars; this suite's Chrome runs WITHOUT --hide-scrollbars (fix3.launch), so a
# box that overflows shows a real scrollbar here too. On the visual root and every ancestor up to body (and the
# document element): scrollWidth <= clientWidth and scrollHeight <= clientHeight. As in Power BI, where the visual
# fills an iframe of the card's size, the page's viewport is set to the card's size for every card.
OVERFLOW = """() => { const out = []; let e = document.querySelector('.forecast-gap');
  while (e) { out.push([e === document.documentElement ? 'html' : e === document.body ? 'body' : (e.className || e.tagName),
      e.scrollWidth, e.clientWidth, e.scrollHeight, e.clientHeight]); e = e.parentElement; }
  const rb = document.querySelector('.fg-rowbody');
  return {chain: out, rowbar: rb ? rb.offsetWidth - rb.clientWidth : -1}; }"""
SCROLL_SIZES = ((120, 80), (140, 90), (160, 100), (160, 120), (200, 110), (200, 150), (240, 160), (280, 180), (300, 200),
                (320, 240), (360, 240), (400, 300), (440, 300), (480, 320), (560, 360), (640, 400), (720, 400), (800, 500),
                (960, 540), (1024, 600), (1120, 640), (1280, 720))
SCROLL_MODES = {"auto": {}, "light": {"mode": "light"}, "dark": {"mode": "dark"}, "neon": {"mode": "dark", "neon": True}, "high contrast": None}


# Owner decision: the Rows list keeps its own scroller. Where it shows (a real scrollbar), it must (1) scroll only
# because the rows exceed it, (2) end on a whole row at rest and scrolled to the end (no row or row text half drawn at
# either edge), and (3) paint inside the card (the scroller's box, scrollbar included, inside the visual root and the
# viewport). Every Rows card is read: a scrollbar on a list that fits breaks rule 1 just as much.
ROWSCROLL = """() => { const root = document.querySelector('.forecast-gap'), b = document.querySelector('.fg-rowbody');
  if (!b) return null; const out = [], R = root.getBoundingClientRect();
  const bar = b.offsetWidth - b.clientWidth, svg = b.querySelector('svg'), rowsH = svg ? svg.getBoundingClientRect().height : 0;
  const hits = [...b.querySelectorAll('rect.fg-hit')];
  const rowH = hits.length ? hits[0].getBoundingClientRect().height : 0;
  if (bar > 0 && !(rowsH > b.clientHeight + .5)) out.push(['scrollbar on a list that fits', rowsH, b.clientHeight]);
  if (bar <= 0 && b.scrollHeight > b.clientHeight + .5 && getComputedStyle(b).overflowY !== 'hidden') out.push(['rows exceed with no scrollbar', b.scrollHeight, b.clientHeight]);
  const B = b.getBoundingClientRect();
  if (B.left < R.left - .5 || B.right > R.right + .5 || B.top < R.top - .5 || B.bottom > R.bottom + .5 ||
      B.right > innerWidth + .5 || B.bottom > innerHeight + .5 || B.left < -.5 || B.top < -.5)
    out.push(['scroller paints outside the card', [B.left, B.top, B.right, B.bottom].map(Math.round), [R.left, R.top, R.right, R.bottom].map(Math.round)]);
  const edges = where => { const C = b.getBoundingClientRect(), top = C.top + b.clientTop, bot = top + b.clientHeight;
    for (const h of hits) { const r = h.getBoundingClientRect();
      const cut = (r.top < top - .5 && r.bottom > top + .5) || (r.top < bot - .5 && r.bottom > bot + .5);
      if (cut) { out.push(['row half drawn at the edge', where, Math.round(r.top - top), Math.round(r.bottom - top), b.clientHeight, rowH]); return; } }
    for (const t of b.querySelectorAll('text')) { const r = t.getBoundingClientRect(); if (!r.height) continue;
      if ((r.top < top - .5 && r.bottom > top + .5) || (r.top < bot - .5 && r.bottom > bot + .5)) {
        out.push(['row text half drawn at the edge', where, t.textContent, Math.round(r.top - top), Math.round(r.bottom - top), b.clientHeight]); return; } } };
  if (bar > 0) { edges('at rest'); b.scrollTop = b.scrollHeight; edges('at the end');
    if (Math.abs(b.scrollTop - (b.scrollHeight - b.clientHeight)) > .5) out.push(['did not scroll to the end', b.scrollTop, b.scrollHeight - b.clientHeight]);
    b.scrollTop = 0; }
  return {bar, rowH, out}; }"""


def overflow_findings(page):
    g = page.evaluate(OVERFLOW)
    return [c for c in g["chain"] if c[1] > c[2] or c[3] > c[4]], g["rowbar"], len(g["chain"])


@check("OWNER-no-overflow-scrollbar-real-scrollbars")
def owner_scrollbars(page):
    bar = page.evaluate("""()=>{const d=document.createElement('div');d.style.cssText='width:100px;height:50px;overflow:scroll';
      document.body.appendChild(d);const w=d.offsetWidth-d.clientWidth;d.remove();return w;}""")
    assert bar > 0, f"this run hides scrollbars (scrollbar width {bar})"
    bad, n, chain, rowbars, row_bad, scrolled = [], 0, set(), 0, [], 0
    for style in ("lines", "columns", "rows"):
        for mode, theme in SCROLL_MODES.items():
            for title in (False, True):
                for pad in (0, 16, 32):
                    for size in SCROLL_SIZES:
                        objects = {"contentPadding": {"top": pad, "right": pad, "bottom": pad, "left": pad},
                                   "titleSettings": {"showTitle": title, "titleText": "Revenue vs plan by region, quarterly forecast accuracy review"}}
                        extra = {"highContrast": True, "hcForeground": "#ffff00", "hcBackground": "#000000"} if theme is None else {}
                        c = cfg(style, size, rows=REV12, objects=objects, **extra)
                        if theme is not None:
                            c["objects"]["codexTheme"] = dict(theme)
                        page.set_viewport_size({"width": size[0], "height": size[1]})
                        mount(page, c)
                        n += 1
                        found, rb, depth = overflow_findings(page)
                        chain.add(depth)
                        rowbars += rb > 0
                        bad += [(style, mode, title, pad, size) + tuple(f) for f in found]
                        if style == "rows":
                            s = page.evaluate(ROWSCROLL)
                            if s is None:
                                continue
                            scrolled += s["bar"] > 0
                            row_bad += [(mode, title, pad, size) + tuple(f) for f in s["out"]]
    # Controls in the same run: a planted overflow inside the root and a root taller than its host box are caught.
    page.set_viewport_size({"width": 300, "height": 200})
    mount(page, cfg("lines", (300, 200), rows=REV12))
    page.evaluate("()=>{const d=document.createElement('div');d.style.cssText='width:400px;height:4px';document.querySelector('.forecast-gap').appendChild(d);}")
    planted_child = overflow_findings(page)[0]
    mount(page, cfg("lines", (300, 200), rows=REV12))
    page.evaluate("()=>{document.querySelector('.forecast-gap').style.height='240px';}")
    planted_root = overflow_findings(page)[0]
    # Row-scroller controls, each planted on a card that scrolls (or, for rule 1, one that fits) and each must be caught.
    planted = {}
    for name, size, js in (
            ("half row", (300, 200), "b.style.height=(b.clientHeight+7)+'px'"),
            ("bar on a list that fits", (1280, 720), "b.style.overflowY='scroll'"),
            ("paints outside", (300, 200),
             "b.style.marginLeft=(document.querySelector('.forecast-gap').getBoundingClientRect().left-b.getBoundingClientRect().left-6)+'px'")):
        page.set_viewport_size({"width": size[0], "height": size[1]})
        mount(page, cfg("rows", size, rows=REV12))
        page.evaluate("()=>{const b=document.querySelector('.fg-rowbody');" + js + ";}")
        planted[name] = [f[0] for f in page.evaluate(ROWSCROLL)["out"]]
    page.set_viewport_size({"width": 1400, "height": 800})
    print(f"    OWNER row scroller: Rows cards read {n // 3}; with a scrollbar {scrolled}; rule breaks {len(row_bad)}; "
          f"planted {planted}")
    print(f"    OWNER scrollbars: {n} cards (3 styles x {len(SCROLL_MODES)} modes x title off/on x padding 0/16/32 x "
          f"{len(SCROLL_SIZES)} sizes 120x80..1280x720); ancestor chain lengths {sorted(chain)}; overflowing boxes {len(bad)}; "
          f"Rows cards whose row list scrolls inside the plot {rowbars}; planted child caught {len(planted_child)}, planted root caught {len(planted_root)}")
    assert planted_child and planted_root, f"the planted overflows were not caught: {planted_child} {planted_root}"
    assert not bad, f"{len(bad)} overflowing: {bad[:8]}"
    assert all(planted.values()), f"a planted row-scroller break was not caught: {planted}"
    assert not row_bad, f"{len(row_bad)} row-scroller breaks: {row_bad[:8]}"


def main():
    wanted = sys.argv[1:]
    selected = [(n, f) for n, f in CHECKS if not wanted or any(w in n for w in wanted)]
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
    print(f"FIX6 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
