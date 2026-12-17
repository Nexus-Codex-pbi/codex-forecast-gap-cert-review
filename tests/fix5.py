"""Fix round 5 browser assertions (Codex review 5: findings 1-6, the named-format survivors, the standards-mode page).

Each check is named. A failed `assert` prints FAIL and exits 1. Any other exception prints ERROR and exits 2: a
harness error is never a finding. An empty selection exits 2. Every expected string is written by hand (or by a
few lines of Python that never import production code). English locales only (en-US, en-GB, en-AU).
Usage: python3 -B tests/fix5.py [name-substring ...]
"""
import json
import math
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from harness_page import own_assertion  # noqa: E402
from fix1 import cfg, mount, texts  # noqa: E402
from fix3 import launch, setup, receipts, FIVE  # noqa: E402
from fix4 import fields, marks_aria, tooltip_of, tick_pairs, gap_labels, GLYPHS, SALES18, DENSE48, density_labels  # noqa: E402
from browser import ROWS  # noqa: E402

M = "−"
LOCALES = ("en-US", "en-GB", "en-AU")
STYLES = ("lines", "columns", "rows")
CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


def codex_rows(n):
    """Codex review 5's interaction fixture (finding 1): row i has Actual 50+(i*37)%113, Forecast 80+(i*19)%59."""
    return [dict(category=f"M{i + 1}", actual=50 + (i * 37) % 113, forecast=80 + (i * 19) % 59) for i in range(n)]


def lcg_rows(n, seed):
    """The fix round 6 reviewer's series fixture: Actual and Forecast 400..1299 from a linear congruential sequence."""
    out, x = [], seed
    for i in range(n):
        x = (x * 1103515245 + 12345) % 2**31
        a = 400 + (x % 900)
        x = (x * 1103515245 + 12345) % 2**31
        out.append(dict(category=f"P{i + 1}", actual=a, forecast=400 + (x % 900)))
    return out


def dens(style, size, rows, d, **extra):
    return cfg(style, size, rows=rows, objects={"comparison": {"labelDensity": d}}, **extra)


# ---------------- Item 1: a gap label acts on its own period, over its whole painted box ----------------
LABEL_BOXES = """()=>[...document.querySelectorAll('.fg-gaplabel, .fg-value, .fg-last')].map(e=>{const r=e.getBoundingClientRect();
  return {cls:e.getAttribute('class'), text:e.textContent, row:e.getAttribute('data-row'), l:r.left, t:r.top, r:r.right, b:r.bottom};})"""


def pointer_identity(page, box, want_key):
    """Real mouse at the label's left edge, centre and right edge (2 px inside its client box): hover, click and
    right-click must each reach `want_key`. Returns the list of mismatches."""
    bad = []
    cy = (box["t"] + box["b"]) / 2
    for x in (box["l"] + 2, (box["l"] + box["r"]) / 2, box["r"] - 2):
        page.mouse.move(1, 1)
        before = page.evaluate("(()=>{const r=TBH.instances.host.receipts;return [r.tooltipShows.length,r.selectCalls.length,r.contextMenus.length]})()")
        page.mouse.move(x, cy)
        page.mouse.click(x, cy)
        page.mouse.click(x, cy, button="right")
        page.evaluate("TBH.settle()")
        r = receipts(page)
        tip = r["tooltipShows"][-1]["keys"] if len(r["tooltipShows"]) > before[0] else None
        sel = r["selectCalls"][-1]["keys"] if len(r["selectCalls"]) > before[1] else None
        menu = r["contextMenus"][-1]["keys"] if len(r["contextMenus"]) > before[2] else None
        if tip != [want_key] or sel != [want_key] or menu != [want_key]:
            bad.append((box["text"], round(x, 1), round(cy, 1), want_key, tip, sel, menu))
    return bad


@check("ITEM1-label-pointer-identity")
def item1(page):
    bad, n = [], 0
    fixtures = {"codex4": codex_rows(4), "codex18": codex_rows(18), "codex31": codex_rows(31), "dense48": DENSE48, "sales18": SALES18}
    for style in ("lines", "columns"):
        for name, rows in fixtures.items():
            for size in ((720, 400), (1280, 720), (440, 300)):
                mount(page, dens(style, size, rows, 100))
                for box in page.evaluate(LABEL_BOXES):
                    row = len(rows) - 1 if "fg-last" in box["cls"] else box["row"]
                    if row is None:
                        bad.append((style, name, size, "label without data-row", box["text"]))
                        continue
                    n += 1
                    for b in pointer_identity(page, box, f"cat:{int(row)}"):
                        bad.append((style, name, size) + b)
    print(f"    ITEM1 {n} labels, 3 points each (hover, click, context menu); mismatches {len(bad)}")
    assert n and not bad, f"{len(bad)} wrong: {bad[:6]}"


# ---------------- Item 2: scientific-format ticks state their own value ----------------
def read_sci(text):
    """The value an English tick label states: strips currency, grouping and units, reads U+2212 and E exponents."""
    t = text.replace(M, "-").replace(",", "")
    t = "".join(ch for ch in t if ch in "0123456789.-+eE")
    return float(t)


SCI_FORMATS = ("0E+00", "0.0E+00", "0.00E+00", "Scientific", "0.0e-0")
SCI_ENDS = (2.3e-9, 1.6e-8, 2.6e-7, 37, 135, 1250, 1234567)


@check("ITEM2-scientific-ticks-exact-and-distinct")
def item2(page):
    bad, n = [], 0
    for fmt in SCI_FORMATS:
        for end in SCI_ENDS:
            for style in STYLES:
                mount(page, cfg(style, (720, 400), rows=[dict(category="Only", actual=end, forecast=-end / 3)], formats={"actual": fmt, "forecast": fmt},
                                objects={"comparison": {"displayUnits": "none"}}))
                pairs = [(float(v), t) for v, t in tick_pairs(page) if t]
                if not pairs:
                    bad.append((fmt, end, style, "no tick labels"))
                    continue
                shown = [t for _, t in pairs]
                if len(set(shown)) != len(shown):
                    bad.append((fmt, end, style, "distinct ticks share a label", shown))
                for v, t in pairs:
                    n += 1
                    if not re.search("[Ee]", t) and v != 0:
                        bad.append((fmt, end, style, "lost the exponent notation", v, t))
                    got = read_sci(t)
                    if abs(got - v) > max(abs(v) * 1e-9, 1e-320):
                        bad.append((fmt, end, style, "states another value", v, t))
    # The review's exact witnesses: 135 / -45 at 0E+00 drew tick 25 as 3E+01, 75 as 8E+01 and 150 as 2E+02.
    mount(page, cfg("lines", (720, 400), rows=[dict(category="Only", actual=135, forecast=-45)], formats={"actual": "0E+00", "forecast": "0E+00"},
                    objects={"comparison": {"displayUnits": "none"}}))
    witness = {float(v): t for v, t in tick_pairs(page) if t}
    for v, wrong in ((25, "3E+01"), (75, "8E+01"), (150, "2E+02")):
        if v in witness and witness[v] == wrong:
            bad.append(("witness", v, witness[v]))
    print(f"    ITEM2 {n} tick labels over {len(SCI_FORMATS)} formats x {len(SCI_ENDS)} domains x 3 styles; wrong {len(bad)}; witness {witness}")
    assert n and not bad, f"{len(bad)} wrong: {bad[:8]}"


# ---------------- Item 3: named formats, by hand ----------------
# Rows (Codex review 5): First 63.25 / 11.5, Second -63.25 / -11.5, Third 0 / 0, Fourth 1234.5 / 1000.
NAMED_ROWS = [dict(category="First", actual=63.25, forecast=11.5), dict(category="Second", actual=-63.25, forecast=-11.5),
              dict(category="Third", actual=0, forecast=0), dict(category="Fourth", actual=1234.5, forecast=1000)]


def cur(sym):
    return dict(a=(f"{sym}63.25", f"{M}{sym}63.25", f"{sym}0.00", f"{sym}1,234.50"),
                f=(f"{sym}11.50", f"{M}{sym}11.50", f"{sym}0.00", f"{sym}1,000.00"),
                g=(f"{sym}51.75", f"{M}{sym}51.75", f"{sym}0.00", f"{sym}234.50"),
                gl=(f"+{sym}51.75", f"{M}{sym}51.75", f"{sym}0.00", f"+{sym}234.50"))


# a/f/g: tooltip and accessible name (Actual, Forecast, Gap); gl: the signed gap label. Written by hand.
NAMED = {
    "Currency": {"en-US": cur("$"), "en-GB": cur("£"), "en-AU": cur("$")},
    "Percent": dict(a=("6325.00%", M + "6325.00%", "0.00%", "123450.00%"), f=("1150.00%", M + "1150.00%", "0.00%", "100000.00%"),
                    g=("5175.00%", M + "5175.00%", "0.00%", "23450.00%"), gl=("+5175.00%", M + "5175.00%", "0.00%", "+23450.00%")),
    "Standard": dict(a=("63.25", M + "63.25", "0.00", "1,234.50"), f=("11.50", M + "11.50", "0.00", "1,000.00"),
                     g=("51.75", M + "51.75", "0.00", "234.50"), gl=("+51.75", M + "51.75", "0.00", "+234.50")),
    "General Number": dict(a=("63.25", M + "63.25", "0", "1234.5"), f=("11.5", M + "11.5", "0", "1000"),
                           g=("51.75", M + "51.75", "0", "234.5"), gl=("+51.75", M + "51.75", "0", "+234.5")),
    "Fixed": dict(a=("63.25", M + "63.25", "0.00", "1234.50"), f=("11.50", M + "11.50", "0.00", "1000.00"),
                  g=("51.75", M + "51.75", "0.00", "234.50"), gl=("+51.75", M + "51.75", "0.00", "+234.50")),
    "Scientific": dict(a=("6.33E+01", M + "6.33E+01", "0.00E+00", "1.23E+03"), f=("1.15E+01", M + "1.15E+01", "0.00E+00", "1.00E+03"),
                       g=("5.18E+01", M + "5.18E+01", "0.00E+00", "2.35E+02"), gl=("+5.18E+01", M + "5.18E+01", "0.00E+00", "+2.35E+02")),
    # Codex review 5 ruling: a literal-only format prints its literal and draws no axis labels. Fix round 13, L3 (the owner
    # rule: number formats match what Power BI prints): a negative value takes a minus sign before the literal, as Power BI
    # prints it (shared oracle: '"<literal>"' at -1 prints "-<literal>", at -1e-20 the literal alone), U+2212 here (item 9);
    # no "+" on the signed label (the section states no digits).
    '"Confidential"': dict(a=("Confidential", M + "Confidential", "Confidential", "Confidential"),
                           f=("Confidential", M + "Confidential", "Confidential", "Confidential"),
                           g=("Confidential", M + "Confidential", "Confidential", "Confidential"),
                           gl=("Confidential", M + "Confidential", "Confidential", "Confidential")),
}
# Axis: how a tick label must read (prefix symbol / suffix) and the factor between the tick and the printed number.
AXIS = {"Currency": dict(scale=1), "Percent": dict(scale=100, suffix="%"), "Standard": dict(scale=1), "General Number": dict(scale=1, nogroup=True),
        "Fixed": dict(scale=1, nogroup=True), "Scientific": dict(scale=1, exp=True)}


def read_axis(text, sym):
    t = text.replace(M, "-")
    if sym:
        t = t.replace(sym, "", 1)
    t = t.replace(",", "").replace("%", "")
    return float(t)


@check("ITEM3-named-formats-every-surface")
def item3(page):
    bad, n = [], 0
    for locale in LOCALES:
        for fmt, table in NAMED.items():
            want = table.get(locale, table) if fmt == "Currency" else table
            sym = {"en-GB": "£"}.get(locale, "$") if fmt == "Currency" else ""
            for style in STYLES:
                mount(page, cfg(style, (720, 400), rows=NAMED_ROWS, locale=locale, formats={"actual": fmt, "forecast": fmt},
                                objects={"comparison": {"displayUnits": "none", "labelDensity": 100}}))
                for i, aria in enumerate(marks_aria(page)):
                    fl = fields(aria)
                    items = dict(tooltip_of(page, i)["items"])
                    for key, col in (("Actual", "a"), ("Forecast", "f"), ("Gap", "g")):
                        n += 2
                        if fl.get(key) != want[col][i]:
                            bad.append((locale, fmt, style, "aria", i, key, fl.get(key), want[col][i]))
                        if items.get(key) != want[col][i]:
                            bad.append((locale, fmt, style, "tooltip", i, key, items.get(key), want[col][i]))
                labels = gap_labels(page, style)
                if style != "lines" and not labels:
                    bad.append((locale, fmt, style, "no gap labels"))
                for i, text in labels.items():
                    n += 1
                    if text != want["gl"][int(i)]:
                        bad.append((locale, fmt, style, "gap label", i, text, want["gl"][int(i)]))
                for text in texts(page, ".fg-last"):
                    n += 1
                    if text != want["a"][3]:
                        bad.append((locale, fmt, style, "last label", text, want["a"][3]))
                pairs = [(float(v), t) for v, t in tick_pairs(page)]
                drawn = [p for p in pairs if p[1]]
                if fmt not in AXIS:
                    n += 1
                    if drawn:
                        bad.append((locale, fmt, style, "literal-only format drew tick labels", [t for _, t in drawn][:4]))
                    continue
                ax = AXIS[fmt]
                if not drawn:
                    bad.append((locale, fmt, style, "no tick labels"))
                if len({t for _, t in drawn}) != len(drawn):
                    bad.append((locale, fmt, style, "shared tick labels", [t for _, t in drawn]))
                for v, t in drawn:
                    n += 1
                    if fmt.lower() in t.lower():
                        bad.append((locale, fmt, style, "tick prints the format name", t))
                        continue
                    body = t.replace(M, "")
                    if sym and not body.startswith(sym):
                        bad.append((locale, fmt, style, "tick lost the currency", v, t))
                    if ax.get("suffix") and not t.endswith(ax["suffix"]):
                        bad.append((locale, fmt, style, "tick lost its suffix", v, t))
                    if ax.get("exp") and v != 0 and "E" not in t:
                        bad.append((locale, fmt, style, "tick lost the exponent", v, t))
                    if ax.get("nogroup") and "," in t:
                        bad.append((locale, fmt, style, "ungrouped format grouped a tick", v, t))
                    try:
                        got = read_sci(t) if ax.get("exp") else read_axis(t, sym)
                    except ValueError:
                        bad.append((locale, fmt, style, "unreadable tick", v, t))
                        continue
                    if abs(got - v * ax["scale"]) > max(abs(v * ax["scale"]) * 1e-9, 1e-12):
                        bad.append((locale, fmt, style, "tick states another value", v, t))
    print(f"    ITEM3 {n} strings over {len(LOCALES)} locales x {len(NAMED)} formats x 3 styles; wrong {len(bad)}")
    assert not bad, f"{len(bad)} wrong: {bad[:8]}"


@check("ITEM3-currency-unknown-culture-says-so")
def item3_unknown(page):
    """en-001 (world English) names no country, so no currency: the general number form and a notice, never a guess."""
    bad = []
    for style in STYLES:
        mount(page, cfg(style, (720, 400), rows=NAMED_ROWS, locale="en-001", formats={"actual": "Currency", "forecast": "Currency"}))
        fl = fields(marks_aria(page)[3])
        # Fix round 13, L3: the general number form has no thousands separator, as Power BI prints it (shared oracle: no
        # format, en-US, 1234.56789 prints "1234.56789", 2024 prints "2024").
        if (fl.get("Actual"), fl.get("Forecast")) != ("1234.5", "1000"):
            bad.append((style, "values", fl))
        notes = page.evaluate("[...document.querySelectorAll('.fg-notice, .fg-notices')].map(e=>e.textContent+' '+(e.title||'')).join(' ')")
        if "cannot tell which currency" not in notes:
            bad.append((style, "no notice", notes[:120]))
    # A known culture draws no such notice.
    mount(page, cfg("lines", (720, 400), rows=NAMED_ROWS, locale="en-GB", formats={"actual": "Currency", "forecast": "Currency"}))
    if page.evaluate("document.body.textContent.includes('cannot tell which currency')"):
        bad.append(("en-GB", "notice drawn for a known currency"))
    assert not bad, bad


# ---------------- Item 4: a larger card never shows fewer gap labels ----------------
LADDERS = {"4:3": ((400, 300), (480, 360), (560, 420), (640, 480), (800, 600), (960, 720), (1120, 840)),
           "16:9": ((320, 180), (480, 270), (640, 360), (800, 450), (960, 540), (1280, 720))}
LADDER_FIXTURES = {"codex31": codex_rows(31), "codex18": codex_rows(18), "sales18": SALES18, "dense48": DENSE48, "sample": ROWS, "five": FIVE}
# Pairs (style, fixture, ladder, density, smaller, larger) proven at run time to be unable to hold the smaller's labels.
PROVEN = {}


def ladder_counts(page, style, rows, ladder, d):
    out = []
    for size in LADDERS[ladder]:
        mount(page, dens(style, size, rows, d))
        # Rows has no density labels: its gap column (.fg-gap, drawn when shown) is counted so the table covers all styles.
        out.append(len(density_labels(page)) if style != "rows" else page.evaluate("()=>[...document.querySelectorAll('.fg-gap')].filter(e=>e.textContent).length"))
    return out


@check("ITEM4-larger-card-never-fewer-labels")
def item4(page):
    bad, report = [], []
    for style in STYLES:
        for name, rows in LADDER_FIXTURES.items():
            for ladder in LADDERS:
                for d in (0, 10, 50, 100):
                    counts = ladder_counts(page, style, rows, ladder, d)
                    report.append((style, name, ladder, d, counts))
                    for a in range(len(counts)):
                        for b in range(a + 1, len(counts)):
                            if counts[b] < counts[a] and (style, name, ladder, d, a, b) not in PROVEN:
                                bad.append((style, name, ladder, d, LADDERS[ladder][a], counts[a], LADDERS[ladder][b], counts[b]))
    # Fix round 6, item 2: the guard also runs across the two ladders, over every pair of sizes where both the width
    # and the height grow (e.g. 480x270 against 560x420), not only along one aspect ratio.
    by = {}
    for style, name, ladder, d, counts in report:
        for size, c in zip(LADDERS[ladder], counts):
            by.setdefault((style, name, d), {})[size] = c
    cross = 0
    for (style, name, d), sizes in by.items():
        for s1, c1 in sizes.items():
            for s2, c2 in sizes.items():
                if s1 != s2 and s2[0] >= s1[0] and s2[1] >= s1[1]:
                    cross += 1
                    if c2 < c1:
                        bad.append((style, name, "both grow", d, s1, c1, s2, c2))
    for r in report:
        print(f"    ITEM4 {r[0]:7s} {r[1]:8s} {r[2]:4s} d{r[3]:<3d} {r[4]}")
    print(f"    ITEM4 {len(report)} ladders; {cross} grow-both pairs; decreasing pairs {len(bad)}")
    assert not bad, f"{len(bad)} decreasing: {bad[:6]}"


# ---------------- Item 5: short cards never half-draw ----------------
LONG_TITLE = "A long forecast title with many words"
SHORT = """() => {
  const pr = document.querySelector('.fg-plot')?.getBoundingClientRect();
  const root = document.querySelector('.forecast-gap').getBoundingClientRect();
  const out = {plot: pr ? [pr.top, pr.bottom, pr.left, pr.right] : null, svgs: [], outside: [], title: !!document.querySelector('.fg-title'),
    periods: document.querySelectorAll('.fg-period').length, ticks: [...document.querySelectorAll('.fg-tick')].filter(t=>t.textContent).length,
    heads: document.querySelectorAll('.fg-colhead').length, compact: !!document.querySelector('.fg-noplot'), marks: document.querySelectorAll('[role=button][data-i]').length,
    gaps: [...document.querySelectorAll('.fg-value, .fg-gaplabel')].filter(t => t.textContent.trim()).length,
    scrolls: [...document.querySelectorAll('.fg-rowbody')].some(b => b.scrollHeight > b.clientHeight + .5),
    summary: (() => { const s = document.querySelector('.fg-summary'); if (!s) return 0;
      return [...s.querySelectorAll(s.classList.contains('fg-scorecard') ? '.fg-metric' : '.fg-lead-value, .fg-bias, .fg-above')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }).length; })()};
  if (!pr) return out;
  // A scrolling row list's svg is taller than its body by design (the body clips and scrolls); its body must fit instead.
  for (const s of document.querySelectorAll('.fg-plot svg')) {
    const body = s.closest('.fg-rowbody'), box = (body && body.style.overflowY === 'auto' ? body : s).getBoundingClientRect();
    out.svgs.push([box.top, box.bottom]);
  }
  // every drawn glyph and mark must lie inside the plot's clip rectangle (and inside any scrolling row body it sits in)
  const within = (r, c) => r.width === 0 && r.height === 0 || (r.top >= c.top - .5 && r.bottom <= c.bottom + .5 && r.left >= c.left - .5 && r.right <= c.right + .5);
  for (const e of document.querySelectorAll('.fg-plot svg text, .fg-plot svg rect.fg-bar, .fg-plot svg polygon, .fg-plot svg path, .fg-plot svg circle, .fg-plot svg line')) {
    if (!e.textContent && e.tagName === 'text') continue;
    const body = e.closest('.fg-rowbody');
    if (body && body.style.overflowY === 'auto') continue; // a scrolling list clips by design; checked by the row suite
    const r = e.getBoundingClientRect();
    if (!within(r, pr)) out.outside.push([e.tagName, e.getAttribute('class'), e.textContent || '', Math.round(r.top * 10) / 10, Math.round(r.bottom * 10) / 10]);
  }
  return out;
}"""


@check("ITEM5-short-cards-shed-in-order-never-half-draw")
def item5(page):
    bad, n, seen = [], 0, {"title": 0, "notitle-axis": 0, "noaxis": 0, "noplot": 0}
    ladders = {}
    for style in STYLES:
        for title in (LONG_TITLE, None):
            for w in (200, 260):
                for h in range(90, 270, 10):
                    obj = {"titleSettings": {"showTitle": True, "titleText": title}} if title else {}
                    mount(page, cfg(style, (w, h), rows=FIVE, objects=obj))
                    r = page.evaluate(SHORT)
                    n += 1
                    key = (style, bool(title), (w, h))
                    if r["plot"] is None and not r["compact"]:
                        bad.append(key + ("no plot and no compact summary",))
                        continue
                    for top, bottom in r["svgs"]:
                        if bottom > r["plot"][1] + .5 or top < r["plot"][0] - .5:
                            bad.append(key + ("svg outside plot", round(top, 1), round(bottom, 1), r["plot"][:2]))
                    if r["outside"]:
                        bad.append(key + ("half-drawn", r["outside"][:3]))
                    axis = (r["periods"] > 0 or r["ticks"] > 0 or r["heads"] > 0)
                    # Order: the title goes first, then the axis labels, then the plot (a compact summary instead).
                    if title and r["title"] and not axis:
                        bad.append(key + ("axis labels shed while the title stayed",))
                    if r["compact"] and (r["title"] or r["marks"]):
                        bad.append(key + ("compact summary kept the title or marks", r["title"], r["marks"]))
                    if title and not r["title"]:
                        # Shed text stays reachable: in the accessible name of the marks (or the compact summary) and the tooltip.
                        names = page.evaluate("[...document.querySelectorAll('[role=button][data-i], .fg-noplot')].map(e=>e.getAttribute('aria-label')||'')")
                        if not names or not all(title in a for a in names):
                            bad.append(key + ("shed title missing from accessible names", names[:1]))
                        if r["marks"]:
                            items = tooltip_of(page, 0)["items"]
                        else:
                            page.evaluate("document.querySelector('.fg-noplot').dispatchEvent(new FocusEvent('focusin',{bubbles:true}))")
                            shows = receipts(page)["tooltipShows"]
                            items = shows[-1]["items"] if shows else []
                        if not any(title in str(v) for pair in items for v in pair):
                            bad.append(key + ("shed title missing from the tooltip", items[:2]))
                    # Fix round 5, item 8: the shed order per ladder (0 all shown, 1 title shed, 2 axis labels shed, 3 summary).
                    ladders.setdefault((style, bool(title), w), []).append((h, 3 if r["compact"] else 2 if not axis else 1 if title and not r["title"] else 0, r["scrolls"], r["summary"], r["gaps"]))
                    if r["compact"]:
                        seen["noplot"] += 1
                    elif not axis:
                        seen["noaxis"] += 1
                    elif title and not r["title"]:
                        seen["notitle-axis"] += 1
                    elif r["title"]:
                        seen["title"] += 1
    # A taller card never sheds more than a shorter one, and the ladder reaches every step of the order, the compact
    # summary included (item 8: the summary step is a contract, not only "never half-draw").
    # Fix round 12, R7: Rows has three states by room alone. One step per ladder may shed the title ('list-fits'): where the
    # list stops scrolling and becomes whole, the title (chrome ranked below every row) may leave, and once it returns it
    # never leaves again. R8: the title may also leave at a step where a summary line arrives (a summary line outranks
    # the title). Every other step that sheds more is a failure.
    # Fix round 13, L1: R8 for the axes too (Lines and Columns): the axis labels may leave at a step where gap labels arrive
    # (the band's labels, priority 2, outrank both axes, priority 4); listed. 35f8566 lists none.
    fits, r8, r8axes = [], [], []
    for key, steps in ladders.items():
        steps = sorted(steps)
        used, back = False, False
        for (h0, a, s0, m0, g0), (h1, b, s1, m1, g1) in zip(steps, steps[1:]):
            if key[0] != "rows" and a < 2 and b == 2 and g1 > g0:
                r8axes.append((key, h0, h1, g0, g1))
                continue
            if used and b < a:
                back = True
            if b <= a:
                continue
            if key[0] == "rows" and (a, b) == (0, 1) and s0 and not s1 and not used and not back:
                used = True
                fits.append((key, h0, h1))
                continue
            if (a, b) == (0, 1) and m1 > m0:
                r8.append((key, h0, h1, m0, m1))
                continue
            bad.append(key + ("a taller card shed more", (h0, a, s0, m0), (h1, b, s1, m1), [x[:2] for x in steps]))
    print(f"    ITEM5 list-fits steps (Rows: the title leaves where the list becomes whole) {fits}")
    print(f"    ITEM5 R8 steps (the title leaves where a summary line arrives) {r8}")
    print(f"    ITEM5 R8 axis steps (the axis labels leave where gap labels arrive) {r8axes}")
    missing = [s for s, c in seen.items() if not c]
    if missing:
        bad.append(("ladder never reached", missing))
    print(f"    ITEM5 {n} short renders; states seen {seen}; failing {len(bad)}")
    assert not bad, f"{len(bad)} failing: {bad[:6]}"


# ---------------- Item 6: Rows hides the density control; small Columns cards label their largest gaps ----------------
DENSITY_SLICE = """()=>{ const out=[]; const seen=new Set();
  const walk=v=>{ if(!v||typeof v!=='object'||seen.has(v))return; seen.add(v);
    if(v.control&&v.control.properties&&v.control.properties.descriptor&&v.control.properties.descriptor.propertyName==='labelDensity')out.push(v.description||'');
    Object.values(v).forEach(walk); };
  walk(TBH.instances.host.visual.getFormattingModel()); return out; }"""


@check("ITEM6-rows-hides-density-control")
def item6_rows(page):
    bad = []
    for style, shown in (("lines", True), ("columns", True), ("rows", False)):
        mount(page, cfg(style))
        found = page.evaluate(DENSITY_SLICE)
        if bool(found) != shown:
            bad.append((style, "density control shown" if found else "density control hidden", found))
        if found and not ("Lines" in found[0] and "Columns" in found[0]):
            bad.append((style, "description does not say it applies to Lines and Columns", found[0]))
    # Rows keeps its complete Gap column at any density.
    for d in (0, 100):
        mount(page, dens("rows", (720, 400), FIVE, d))
        got = list(gap_labels(page, "rows").values())
        if len(got) != len(FIVE) or not all(got):
            bad.append(("rows", d, "gap column not complete", got))
    assert not bad, bad


# Fix round 5 (item 8 follow-up): 200x110 and 200x130 added after the contact sheet showed a 200x110 card labelling
# +18 and +28 but not +141; the brief's sheet ladder starts at 200x110.
SMALL_COLUMNS = ((200, 110), (200, 130), (200, 150), (300, 200), (360, 240), (440, 300))
# Independent exhaustive check (not the renderer's spots): can the text `s` of bar `row` sit anywhere next to its bar?
# A box the label's measured size, at 0.5 px steps, either just beyond the bar's end (within 4 px, overlapping the bar's
# x range widened by 4 px) or beside the end (box spans the end, within 4 px of the bar's side); inside the svg; at
# least 1 px clear of every bar, every drawn non-gap text (ticks, periods, caption) and the svg's edges.
FITS = """([row, s, positive]) => {
  const svg = document.querySelector('.fg-plot svg'), o = svg.getBoundingClientRect(), W = +svg.getAttribute('width'), H = +svg.getAttribute('height');
  const rel = e => { const r = e.getBoundingClientRect(); return {l: r.left - o.left, t: r.top - o.top, r: r.right - o.left, b: r.bottom - o.top}; };
  const bars = [...svg.querySelectorAll('g[data-i]')].map(g => [+g.dataset.i, g.querySelector('rect.fg-bar')]).filter(x => x[1]).map(([i, e]) => [i, rel(e)]);
  const own = bars.find(x => x[0] === row); if (!own) return {fits: false, why: 'no bar'};
  const texts = [...svg.querySelectorAll('text')].filter(e => e.textContent && !e.matches('.fg-value, .fg-gaplabel')).map(rel);
  const probe = document.createElementNS('http://www.w3.org/2000/svg', 'text');
  probe.setAttribute('font-size', getComputedStyle(svg.querySelector('text') || svg).fontSize || '12px');
  const any = svg.querySelector('.fg-value, .fg-tick'); if (any) probe.setAttribute('font-size', any.getAttribute('font-size'));
  probe.setAttribute('font-weight', '700'); probe.textContent = s; svg.appendChild(probe);
  const bb = probe.getBBox(); probe.remove();
  const w = bb.width, h = bb.height;
  const b = own[1];
  const clear = q => q.l >= 1 && q.t >= 1 && q.r <= W - 1 && q.b <= H - 1 &&
     !bars.some(([, r]) => Math.min(r.r, q.r + 1) - Math.max(r.l, q.l - 1) > 0 && Math.min(r.b, q.b + 1) - Math.max(r.t, q.t - 1) > 0) &&
     !texts.some(r => Math.min(r.r, q.r) - Math.max(r.l, q.l) > -1 && Math.min(r.b, q.b) - Math.max(r.t, q.t) > -1);
  // Fix round 5: a value label belongs at the bar's value end (top of a positive bar, bottom of a negative one), not
  // at its base on the zero line, where a negative value would read as standing above zero.
  const ends = [positive ? b.t : b.b];
  for (const end of ends) for (let y0 = end - h - 4; y0 <= end + 4; y0 += .5) for (let x0 = b.l - 4 - w; x0 <= b.r + 4; x0 += .5) {
    const q = {l: x0, t: y0, r: x0 + w, b: y0 + h};
    const beyond = (q.b <= b.t && b.t - q.b <= 4 || q.t >= b.b && q.t - b.b <= 4) && q.r >= b.l - 4 && q.l <= b.r + 4;
    const beside = q.t <= end && q.b >= end && (q.l >= b.r && q.l - b.r <= 4 || q.r <= b.l && b.l - q.r <= 4);
    if ((beyond || beside) && clear(q)) return {fits: true, at: [Math.round(q.l), Math.round(q.t)], w, h};
  }
  return {fits: false, w, h};
}"""


@check("ITEM6-columns-small-cards-label-largest-gaps")
def item6_columns(page):
    bad, report, proven, empty_proven, r10_floor = [], [], [], [], []
    fixtures = {"sales18": SALES18, "codex18": codex_rows(18), "codex24": codex_rows(24), "codex31": codex_rows(31), "sample": ROWS}
    # Fix round 6, item 11: cards where the largest gap's label stands only flush against its bar end (no room for a
    # leader beside a neighbouring bar): a differential render found the label lost there without that fallback.
    # A tie between the two arrangements keeps largest first: the same render found "huge" at 160x120 labelling
    # +1.5bn in place of +2.2bn when a tie went to the left-to-right arrangement.
    huge = [dict(category=f"Y{2015 + i}", actual=a * 1e9, forecast=f * 1e9)
            for i, (a, f) in enumerate([(3.2, 2.9), (4.1, 4.4), (5.5, 4.0), (6.0, 6.7), (7.3, 5.1), (8.8, 9.9), (9.1, 7.0)])]
    extra = {"lcg20": (lcg_rows(20, 3), ((160, 120), (200, 150))), "lcg31": (lcg_rows(31, 5), ((360, 270), (440, 300))),
             "huge": (huge, ((160, 120), (200, 150)))}
    for name, rows in list(fixtures.items()) + [(k, v[0]) for k, v in extra.items()]:
        gaps = {i: r["actual"] - r["forecast"] for i, r in enumerate(rows)}
        # The label strings, read where they are drawn at the largest size; a row never drawn there is proven with the
        # narrowest drawn string (a lower bound, so a "cannot fit" proof stays sound).
        mount(page, dens("columns", (720, 400), rows, 100))
        strings = dict(density_labels(page))
        if not strings:
            # Every fixture labels some gap at 720x400; none at all is a finding, not a harness error.
            bad.append((name, (720, 400), 100, "no gap label drawn at the largest size"))
            continue
        narrow = min(strings.values(), key=len)
        for size in (extra[name][1] if name in extra else SMALL_COLUMNS):
            counts = []
            for d in (0, 50, 100):
                mount(page, dens("columns", size, rows, d))
                got = [i for i, _ in density_labels(page)]
                counts.append(len(got))
                g = page.evaluate(GLYPHS)
                for kind in ("overlap", "hit", "half", "zero"):
                    if g[kind]:
                        bad.append((name, size, d, kind, g[kind][:3]))
                if d != 100:
                    continue
                order = sorted(gaps, key=lambda i: (-abs(gaps[i]), -i))
                # The largest gap whose label can stand by its bar (the independent check above) must be labelled; a
                # larger gap is excused only when that check finds no position for it.
                first_fit = None
                for i in order:
                    if i in got:
                        break
                    f = page.evaluate(FITS, [i, strings.get(i, narrow), gaps[i] >= 0])
                    if f["fits"]:
                        first_fit = (i, f)
                        break
                    proven.append((name, size, i))
                # Fix round 12, R10: the label band is drawn only with the 48 px data floor under it, so a card whose plot,
                # less one band line, leaves under 48 px prints no gap label by ruling (counted, not a failure).
                if first_fit and not got:
                    ph = page.evaluate("() => { const s = document.querySelector('.fg-plot > svg'); return s ? s.getBoundingClientRect().height : 0; }")
                    if ph - 4 - (first_fit[1]["h"] + 2) < 48:
                        r10_floor.append((name, size, round(ph, 1)))
                        first_fit = None
                if first_fit:
                    bad.append((name, size, d, "a label fits by a larger unlabelled gap", first_fit[0], first_fit[1], got[:6]))
                if not got and not first_fit and (name, size) not in [(a, b) for a, b, _ in r10_floor]:
                    empty_proven.append((name, size))  # every bar was scanned and none can hold its label
            report.append((name, size, counts))
    for r in report:
        print(f"    ITEM6 columns {r[0]:8s} {r[1][0]}x{r[1][1]}: density 0/50/100 -> {r[2]}")
    sizes_proven = sorted({(a, b) for a, b, _ in proven})
    print(f"    ITEM6 columns: larger gaps proven unable to hold a label (independent scan): {len(proven)} over {sizes_proven}")
    print(f"    ITEM6 columns: cards with no label, proven (no bar can hold one): {empty_proven}")
    print(f"    ITEM6 columns: cards with no band by R10 (plot less one band line under the 48 px floor): {r10_floor}")
    assert not bad, bad[:6]


# Fix round 6 follow-up: Lines, largest first when every label fits. Oracle independent of the solver: at 780x585 the
# reviewer's s20 series is drawn with all 20 gap labels at density 100 and no glyph overlap, which proves every label
# can stand at once; any subset of a clash-free set is clash-free, so at a density that draws k labels the k largest
# |gaps| (computed here from the fixture data) can all stand, and they are what largest first must draw. A differential
# render found the largest-first-only arrangement drawing +463 in place of +571 (row 0, the left edge) on this card.
@check("ITEM9-lines-largest-gaps-when-every-label-fits")
def item9_lines_largest(page):
    rows, size, bad = lcg_rows(20, 3), (780, 585), []
    gaps = {i: r["actual"] - r["forecast"] for i, r in enumerate(rows)}
    order = sorted(gaps, key=lambda i: -abs(gaps[i]))
    assert len({abs(g) for g in gaps.values()}) == len(gaps), "fixture gaps must be distinct in size"
    mount(page, dens("lines", size, rows, 100))
    witness = sorted(i for i, _ in density_labels(page))
    g = page.evaluate(GLYPHS)
    clean = not any(g[k] for k in ("overlap", "hit", "half", "zero"))
    if witness != sorted(gaps) or not clean:
        bad.append((size, 100, "no witness that every label fits", len(witness), {k: g[k][:2] for k in ("overlap", "hit", "half", "zero") if g[k]}))
    for d in (25, 50, 75):
        mount(page, dens("lines", size, rows, d))
        got = sorted(i for i, _ in density_labels(page))
        want = sorted(order[:len(got)])
        print(f"    ITEM9 lines s20 780x585 d{d}: {len(got)} labels; missing from the largest {len(got)}: "
              f"{[gaps[i] for i in want if i not in got]}; drawn instead: {[gaps[i] for i in got if i not in want]}")
        if got != want:
            bad.append((size, d, "a smaller gap labelled over a larger one", [gaps[i] for i in want if i not in got], [gaps[i] for i in got if i not in want]))
    print(f"    ITEM9 witness at d100: {len(witness)}/{len(gaps)} labels, glyph-clean {clean}")
    assert not bad, bad


# ---------------- Item 8: contracts behind Codex review 5's two non-format survivors ----------------
# Codex review 5 ran "density ceil becomes floor" and "tick precision capped at six digits" and both survived; it ruled
# neither is automatically a defect. Each check below states the contract the visual already documents, so the
# mutants are killed by a rule a customer would notice, not by an assertion written to kill them.


@check("ITEM8-density-ends")
def item8_density(page):
    """Label density's description: 0 is none, 100 as many as fit. So 0 shows no gap label, any setting above 0 shows
    at least one whenever 100 shows one (renderers.ts labelQuota rounds up for exactly this), and 1 shows fewer than
    100 whenever 100 shows two or more (the setting is not ignored)."""
    bad, n = [], 0
    for style in ("lines", "columns"):
        for name, rows in (("codex18", codex_rows(18)), ("sales18", SALES18), ("codex31", codex_rows(31))):
            for size in ((440, 300), (720, 400), (1280, 720)):
                counts = {}
                for d in (0, 1, 100):
                    mount(page, dens(style, size, rows, d))
                    counts[d] = page.evaluate("document.querySelectorAll('.fg-gaplabel, .fg-value').length")
                n += 1
                # ... and the setting does something: 1 shows fewer than 100 whenever 100 shows two or more.
                if counts[0] or (counts[100] and not counts[1]) or (counts[100] >= 2 and counts[1] >= counts[100]):
                    bad.append((style, name, size, counts))
    print(f"    ITEM8 density 0 / 1 / 100 over {n} cards; 0 showing labels, 1 showing none while 100 shows some, or 1 not fewer than 100: {len(bad)}")
    assert n and not bad, f"{len(bad)} wrong: {bad[:6]}"


# Domains whose tick step is at least 1e-8 and that draw three or more ticks: 2.6e-7 (step 5e-8, 8 decimals) on every
# style, 1.6e-8 (step 2e-9 / 5e-9, 9 decimals) on Lines and Rows. Outside it (measured at this head, not changed by
# this round): steps under 1e-9 read as 0 decimals in decimalsFor (absolute 1e-9 tolerance) and take the exponent
# fallback, and the two-tick Columns 1.6e-8 domain prints 1.2e-8 as an exponent; both still state their ticks exactly.
MICRO_CASES = [(end, style) for end in (2.6e-7,) for style in STYLES] + [(1.6e-8, "lines"), (1.6e-8, "rows")]
MICRO_FORMATS = ("0.00", "#,0.00", "0")


@check("ITEM8-micro-ticks-keep-the-mask-notation")
def item8_micro(page):
    """format.ts tickTexts (item 2, fix round 4): a fixed-point mask keeps fixed point, at the step's own decimals,
    whenever 20 decimals or fewer state every tick; only past 20 does the axis switch to an exponent. So a fixed-point
    mask on micro values must print fixed-point ticks that read back as their own value."""
    bad, n = [], 0
    for fmt in MICRO_FORMATS:
        for end, style in MICRO_CASES:
            mount(page, cfg(style, (720, 400), rows=[dict(category="Only", actual=end, forecast=end / 4)], formats={"actual": fmt, "forecast": fmt},
                            objects={"comparison": {"displayUnits": "none"}}))
            pairs = [(float(v), t) for v, t in tick_pairs(page) if t]
            if len(pairs) < 3:
                bad.append((fmt, end, style, "fewer than 3 tick labels", pairs))
                continue
            for v, t in pairs:
                n += 1
                if re.search("[Ee]", t):
                    bad.append((fmt, end, style, "switched to an exponent", v, t))
                elif abs(read_sci(t) - v) > max(abs(v) * 1e-9, 1e-300):
                    bad.append((fmt, end, style, "states another value", v, t))
    print(f"    ITEM8 {n} micro tick labels over {len(MICRO_FORMATS)} masks x {len(MICRO_CASES)} domain/style cases; wrong {len(bad)}")
    assert n and not bad, f"{len(bad)} wrong: {bad[:8]}"


SIGNLESS = ("0;0", "#,0;#,0", "0.0;0.0")


@check("ITEM8-signless-sections-never-share-a-label")
def item8_signless(page):
    """A negative section without a sign ("0;0") prints 50 and -50 alike. format.ts tickTexts: distinct ticks never
    share a label (a shared label is dropped), and a fixed-point mask keeps fixed point when it states every tick, so
    every label left reads back as its tick's magnitude, in the mask's notation."""
    bad, n = [], 0
    rows = [dict(category="A", actual=135, forecast=-120), dict(category="B", actual=-90, forecast=60)]
    for fmt in SIGNLESS:
        for style in STYLES:
            mount(page, cfg(style, (720, 400), rows=rows, formats={"actual": fmt, "forecast": fmt}, objects={"comparison": {"displayUnits": "none"}}))
            pairs = [(float(v), t) for v, t in tick_pairs(page) if t]
            shown = [t for _, t in pairs]
            if len(set(shown)) != len(shown):
                bad.append((fmt, style, "distinct ticks share a label", pairs))
            for v, t in pairs:
                n += 1
                if re.search("[Ee]", t):
                    bad.append((fmt, style, "switched to an exponent", v, t))
                elif abs(read_sci(t) - abs(v)) > 1e-9 * max(1, abs(v)):
                    bad.append((fmt, style, "states another value", v, t))
    print(f"    ITEM8 {n} tick labels over {len(SIGNLESS)} sign-less masks x 3 styles; wrong {len(bad)}")
    assert n and not bad, f"{len(bad)} wrong: {bad[:8]}"


@check("ITEM8-literal-section-ticks-have-no-label")
def item8_literal(page):
    """format.ts tickTexts (item 3): a tick whose section prints only literal text has no label, even when it is the
    only such tick (a mixed mask '0;"Confidential"' with one negative tick); numeric ticks keep theirs."""
    bad, n = [], 0
    for fmt in ('0;"Confidential"', '#,0.00;"Withheld"'):
        for style in STYLES:
            mount(page, cfg(style, (720, 400), rows=[dict(category="A", actual=135, forecast=-30)], formats={"actual": fmt, "forecast": fmt},
                            objects={"comparison": {"displayUnits": "none"}}))
            pairs = [(float(v), t) for v, t in tick_pairs(page)]
            if not any(t for v, t in pairs if v > 0):
                bad.append((fmt, style, "no numeric tick labels", pairs))
            for v, t in pairs:
                n += 1
                if v < 0 and t:
                    bad.append((fmt, style, "literal-only tick labelled", v, t))
    print(f"    ITEM8 {n} ticks over 2 mixed literal masks x 3 styles; wrong {len(bad)}")
    assert n and not bad, f"{len(bad)} wrong: {bad[:8]}"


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
                if own_assertion(e, __file__):  # fix round 6, item 13: only this file's own assertions are findings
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
    print(f"FIX5 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
