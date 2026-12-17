"""Fix round 3 browser assertions (Codex review 3, items 1-8, and the review's five surviving mutants).

Each check is named. A failed `assert` prints FAIL and exits 1. Any other exception (a Playwright error,
a script error in a probe, a harness bug) prints ERROR and exits 2: a harness error is never a finding.
An empty selection exits 2. Chromium runs with scrollbars shown.
Usage: python3 -B tests/fix3.py [name-substring ...]
"""
import io
import json
import os
import subprocess
import sys
from pathlib import Path
CHROME = os.environ.get("FG_CHROME") or None  # fix round 4: the browser executable under test
from playwright.sync_api import sync_playwright
from harness_page import page_html, assert_mode, bundle_path  # noqa: E402
from harness_page import own_assertion  # noqa: E402
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests/out"
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount, texts, parse_rgb, hex_rgb, ratio  # noqa: E402
from browser import ROWS  # noqa: E402

MIN = 5e-324
FIVE = [dict(category=f"Month {i+1}", actual=a, forecast=f) for i, (a, f) in enumerate([(50, 70), (105, 70), (80, 110), (40, 40), (120, 90)])]
WIT = [dict(category=f"P{i}", actual=10 + i, forecast=20 + i) for i in range(5)]
STYLES = ("lines", "columns", "rows")
THEMES = {
    "light": dict(mode="light", page="#ffffff"),
    "dark": dict(mode="dark", page="#15151e"),
    "hc": dict(highContrast=True, page="#000000"),
    "bare-dark": dict(mode="auto", page="#101020", pageForeground="#ececf4", objects={"background": {"show": False}}),
    "bare-light": dict(mode="auto", page="#e8f0e0", pageForeground="#1d1d29", objects={"background": {"show": False}}),
}
CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


def themed(style, size, theme, rows=None, objects=None, **extra):
    t = dict(THEMES[theme])
    obj = {**t.pop("objects", {})}
    for k, v in (objects or {}).items():
        obj[k] = {**obj.get(k, {}), **v}
    mode = t.pop("mode", "light")
    page = t.pop("page")
    return cfg(style, size, rows=rows, objects=obj, mode=mode, page=page, **t, **extra)


def receipts(page):
    return page.evaluate("JSON.parse(JSON.stringify({...TBH.instances.host.receipts, licence: null}))")


# ---------------- Item 1: non-Latin digits keep sign and value ----------------
READER = """loc => { const d=[...new Intl.NumberFormat(loc,{useGrouping:false}).format(9876543210)];
 const dec=new Intl.NumberFormat(loc,{minimumFractionDigits:1}).formatToParts(1.5).find(p=>p.type==='decimal').value;
 return {digits:d, dec}; }"""


def reader(page, locale):
    r = page.evaluate(READER, locale)
    m = {ch: str(9 - i) for i, ch in enumerate(r["digits"])}

    def read(text):
        out, seen = "", False
        for ch in text:
            if ch in m:
                out += m[ch]
                seen = True
            elif ch == r["dec"] or (ch == "." and r["dec"] != ","):
                out += "."
        return (float(out) if seen else None), any(c in text for c in "-−(")
    return read


def fields(aria):
    """'P: Actual X; Forecast Y; Gap Z; Absolute percentage error W' -> {Actual: X, ...}."""
    body = aria.split(": ", 1)[1]
    out = {}
    for part in body.split("; "):
        k, _, v = part.rpartition(" ")
        out[k] = v
    return out


@check("ITEM1-non-latin-negative-sign-browser")
def item1(page):
    bad, n = [], 0
    neg = [dict(category="P1", actual=-40, forecast=-30), dict(category="P2", actual=-45, forecast=-30)]
    # Fix round 4: the visuals are offered in English only (owner, 2026-11-17); the check name is kept for history.
    for locale in ("en-US", "en-GB", "en-AU"):
        read = reader(page, locale)
        for fmt in ("$0.0", "0.0;(0.0)"):
            for style in STYLES:
                mount(page, cfg(style, (640, 360), rows=neg, locale=locale, formats={"actual": fmt, "forecast": fmt}))
                arias = page.evaluate("[...document.querySelectorAll('[role=button][data-i]')].map(e=>e.getAttribute('aria-label'))")
                assert len(arias) == 2, arias
                for aria, (a, f) in zip(arias, ((-40, -30), (-45, -30))):
                    fl = fields(aria)
                    for key, want in (("Actual", a), ("Forecast", f), ("Gap", a - f)):
                        n += 1
                        v, negative = read(fl[key])
                        if v != abs(want) or negative != (want < 0):
                            bad.append((locale, fmt, style, key, fl[key], want))
                ticks = texts(page, ".fg-tick")
                assert ticks, (locale, fmt, style, "no ticks")
                for t in ticks:
                    n += 1
                    v, negative = read(t)
                    if v is None or (v != 0) != negative:
                        bad.append((locale, fmt, style, "tick", t))
                for t in texts(page, ".fg-last"):
                    n += 1
                    v, negative = read(t)
                    if v != 45 or not negative:
                        bad.append((locale, fmt, style, "last", t))
                tips = page.evaluate("""()=>{const e=document.querySelector('[role=button][data-i="0"]');e.dispatchEvent(new FocusEvent('focusin',{bubbles:true}));
                    return TBH.instances.host.receipts.tooltipShows.at(-1).items}""")
                for name, val in tips:
                    if name in ("Actual", "Forecast"):
                        n += 1
                        v, negative = read(val)
                        if v != {"Actual": 40, "Forecast": 30}[name] or not negative:
                            bad.append((locale, fmt, style, "tooltip", name, val))
    print(f"    ITEM1 {n} texts read; wrong {len(bad)}")
    assert not bad, f"{len(bad)} wrong: {bad[:6]}"


# ---------------- Item 2: subnormal domains finish with finite geometry ----------------
SUBNORMAL = {
    "min-vs-zero": [dict(category="P1", actual=MIN, forecast=0)],
    "opposite-min": [dict(category="P1", actual=-MIN, forecast=MIN)],
    "adjacent-negative": [dict(category="P1", actual=-MIN, forecast=-2 * MIN)],
    "opposite-gaps": [dict(category="P1", actual=MIN, forecast=0), dict(category="P2", actual=0, forecast=MIN)],
    "mixed": [dict(category="P1", actual=-3 * MIN, forecast=7 * MIN), dict(category="P2", actual=1e-310, forecast=0)],
}
GEOM = """() => { const bad=[]; let marks=0;
 for (const el of document.querySelectorAll('.forecast-gap svg *')) {
  for (const a of el.attributes) if (/NaN|Infinity|undefined/.test(a.value)) bad.push(el.tagName+'.'+a.name+'='+a.value.slice(0,40));
  if (el.matches('rect.fg-bar, circle, path.fg-actual-line, path.fg-forecast-line, line[stroke-width="3"]')) marks++;
 }
 return {bad, marks, ticks:[...document.querySelectorAll('.fg-tick')].map(t=>t.textContent)}; }"""


def b2_probe():
    """Child process: renders every subnormal case and prints one JSON line per case."""
    with sync_playwright() as pw:
        browser = launch(pw)
        page = setup(browser)
        for name, rows in SUBNORMAL.items():
            for style in STYLES:
                # No assertion here: a failed render is reported in the JSON line and judged by the parent.
                page.evaluate("c=>{if(window.TBH?.instances.host)TBH.instances.host.visual.destroy();document.body.replaceChildren();TBH.mountVisual(c);}", cfg(style, (640, 360), rows=rows))
                page.evaluate("TBH.settle()")
                r = page.evaluate(GEOM)
                rc = receipts(page)
                print(json.dumps(dict(name=name, style=style, bad=r["bad"], marks=r["marks"], ticks=r["ticks"], started=rc["started"], finished=rc["finished"], failed=rc["failed"])), flush=True)
        browser.close()


@check("ITEM2-subnormal-finite-geometry")
def item2(page):
    try:
        p = subprocess.run([sys.executable, "-B", __file__, "--b2-probe"], capture_output=True, text=True, timeout=240)
    except subprocess.TimeoutExpired:
        raise AssertionError("subnormal renders did not finish within 240 s (render loop did not terminate)")
    lines = [json.loads(line) for line in p.stdout.splitlines() if line.startswith("{")]
    if p.returncode != 0 and len(lines) < len(SUBNORMAL) * 3:
        raise RuntimeError(f"probe process failed: {p.stderr[-600:]}")
    assert len(lines) == len(SUBNORMAL) * 3, (len(lines), p.stderr[-400:])
    # Tick labels at different positions must differ: two "0" labels on one axis would read as a flat scale.
    bad = [(r["name"], r["style"], r["bad"][:3], r["marks"], r["ticks"]) for r in lines
           if r["bad"] or r["marks"] < 1 or r["failed"] or r["finished"] < r["started"] or len(set(r["ticks"])) != len(r["ticks"])]
    print(f"    ITEM2 {len(lines)} renders; bad {len(bad)}")
    assert not bad, f"{len(bad)} bad: {bad[:6]}"


# ---------------- Item 4: the highlighted last dot is its row's mark ----------------
def centre(page, sel):
    b = page.evaluate(f"(()=>{{const r=document.querySelector({json.dumps(sel)}).getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]}})()")
    return b[0], b[1]


@check("ITEM4-last-dot-selects-its-row")
def item4(page):
    mount(page, cfg("lines", (720, 400), rows=FIVE))
    x, y = centre(page, ".fg-last-dot")
    top = page.evaluate(f"document.elementFromPoint({x},{y}).getAttribute('class')")
    assert top == "fg-last-dot", ("the visible dot is not the hit target", top)
    page.mouse.click(x, y)
    page.evaluate("TBH.settle()")
    r = receipts(page)
    assert r["selectCalls"] and r["selectCalls"][-1]["keys"] == ["cat:4"] and r["clearCalls"] == 0, ("click", r["selectCalls"], r["clearCalls"])
    page.mouse.click(x, y, button="right")
    r = receipts(page)
    menu = r["contextMenus"][-1]
    assert menu["keys"] == ["cat:4"] and not menu["empty"], ("menu", menu)
    assert abs(menu["position"]["x"] - x) < 1 and abs(menu["position"]["y"] - y) < 1, ("menu position", menu, x, y)
    # Multiselect: a plain click on period 1's dot, then Ctrl on the last dot keeps both.
    mount(page, cfg("lines", (720, 400), rows=FIVE))
    x1, y1 = centre(page, '[data-i="1"] circle')
    page.mouse.click(x1, y1)
    page.keyboard.down("Control")
    page.mouse.click(x, y)
    page.keyboard.up("Control")
    page.evaluate("TBH.settle()")
    r = receipts(page)
    assert r["selectCalls"][-1] == {"keys": ["cat:4"], "isArray": False, "multi": True}, r["selectCalls"]
    pressed = page.evaluate("[...document.querySelectorAll('[data-i]')].map(e=>e.getAttribute('aria-pressed'))")
    assert pressed == ["false", "true", "false", "false", "true"], pressed
    # Tooltip identity on hover.
    page.mouse.move(5, 5)
    page.mouse.move(x, y)
    r = receipts(page)
    assert r["tooltipShows"][-1]["keys"] == ["cat:4"], r["tooltipShows"][-1]


# ---------------- Item 5: finite percent values never print Infinity ----------------
TEXT_ALL = """() => { const root=document.querySelector('.forecast-gap'); const out=[];
 const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT); let n; while(n=w.nextNode()) if(n.textContent.trim()) out.push(n.textContent);
 root.querySelectorAll('[aria-label],[title]').forEach(e=>{ if(e.getAttribute('aria-label')) out.push(e.getAttribute('aria-label')); if(e.getAttribute('title')) out.push(e.getAttribute('title')); });
 return out; }"""


@check("ITEM5-percent-extreme-no-infinity")
def item5(page):
    bad, n = [], 0
    rows = [dict(category="P1", actual=1e308, forecast=5e307), dict(category="P2", actual=8e307, forecast=1e308)]
    for style in STYLES:
        for size in ((300, 200), (640, 360)):
            mount(page, cfg(style, size, rows=rows, formats={"actual": "0.0%", "forecast": "0.0%"}))
            all_text = page.evaluate(TEXT_ALL)
            n += len(all_text)
            bad += [(style, size, t[:60]) for t in all_text if any(s in t for s in ("Infinity", "∞", "NaN"))]
            if style != "rows":
                assert texts(page, ".fg-tick"), (style, size, "ticks dropped")
    print(f"    ITEM5 {n} texts; with Infinity/NaN {len(bad)}")
    assert not bad, bad[:6]


# ---------------- Item 6: a singleton Forecast is visible in Lines ----------------
def colour_hits(page, x, y, rgb, half=6, tol=70, invert=False):
    """Pixels within `tol` of rgb in a 12x12 box at (x, y); invert=True counts pixels farther than tol."""
    png = page.screenshot(clip=dict(x=x - half, y=y - half, width=2 * half, height=2 * half))
    img = Image.open(io.BytesIO(png)).convert("RGB")
    raw = img.tobytes()
    px = [raw[i:i + 3] for i in range(0, len(raw), 3)]
    return sum(1 for p in px if (sum(abs(p[i] - rgb[i]) for i in range(3)) < tol) != invert)


POINTS = """() => { const svg=document.querySelector('.fg-plot svg'), m=svg.getScreenCTM();
 const pts=k=>{const d=svg.querySelector('path.fg-'+k+'-line').getAttribute('d'); return [...d.matchAll(/[ML]([-\\d.e]+),([-\\d.e]+)/g)].map(a=>[m.e+ +a[1], m.f+ +a[2]]);};
 return {forecast: pts('forecast'), actual: pts('actual'),
  fc: svg.querySelector('path.fg-forecast-line').getAttribute('stroke'), ac: svg.querySelector('path.fg-actual-line').getAttribute('stroke')}; }"""


@check("ITEM6-singleton-forecast-mark-lines")
def item6(page):
    bad, n = [], 0
    cases = {
        "only": [dict(category="Only", actual=10, forecast=100)],
        "isolated": [dict(category="P1", actual=10, forecast=100), dict(category="P2", actual=20, forecast=None), dict(category="P3", actual=30, forecast=50)],
    }
    for name, rows in cases.items():
        for theme in ("light", "dark"):
            for size in ((200, 150), (300, 200), (640, 360)):
                mount(page, themed("lines", size, theme, rows=rows))
                p = page.evaluate(POINTS)
                bg = behind(page.evaluate(SHADES))
                for key, colour in (("forecast", p["fc"]), ("actual", p["ac"])):
                    rgb = hex_rgb(colour) if colour.startswith("#") else parse_rgb(colour)[:3]
                    for (x, y) in p[key]:
                        n += 1
                        # Forecast: pixels in the Forecast colour. Actual: any mark pixels (the last Actual is
                        # drawn as the sign-coloured highlight dot, not in the Actual line colour).
                        hits = colour_hits(page, x, y, rgb) if key == "forecast" else colour_hits(page, x, y, bg, invert=True)
                        if hits < 6:
                            bad.append((name, theme, size, key, round(x), round(y), hits))
    print(f"    ITEM6 {n} points sampled; invisible {len(bad)}")
    assert not bad, bad[:6]


# ---------------- Item 7: the Forecast caption is never painted over by a bar ----------------
CAPTION = """() => { const c=document.querySelector('.fg-zero-caption'); if(!c) return null;
 const glyphs=[]; const m=c.getScreenCTM();
 for(let i=0;i<c.getNumberOfChars();i++){const e=c.getExtentOfChar(i); glyphs.push([m.e+e.x, m.f+e.y, e.width, e.height]);}
 const bars=[...document.querySelectorAll('rect.fg-bar')].map(r=>{const b=r.getBoundingClientRect();return [b.left,b.top,b.width,b.height]});
 const b=c.getBoundingClientRect(); return {glyphs, bars, box:[b.left,b.top,b.width,b.height], text:c.textContent}; }"""


def glyph_hits(info):
    hits = []
    for gi, (gx, gy, gw, gh) in enumerate(info["glyphs"]):
        for bi, (bx, by, bw, bh) in enumerate(info["bars"]):
            w = min(gx + gw, bx + bw) - max(gx, bx)
            h = min(gy + gh, by + bh) - max(gy, by)
            if w > 0.25 and h > 0.25:
                hits.append((info["text"][gi], bi, round(w, 2), round(h, 2)))
    return hits


def repaint_differs(page, box):
    """Pixels of the caption box as painted, versus with the caption moved to the top of the paint order."""
    clip = dict(x=max(0, box[0] - 1), y=max(0, box[1] - 1), width=box[2] + 2, height=box[3] + 2)
    a = page.screenshot(clip=clip)
    page.evaluate("()=>{const c=document.querySelector('.fg-zero-caption'); c.parentNode.appendChild(c);}")
    b = page.screenshot(clip=clip)
    return a != b


@check("ITEM7-forecast-caption-clear-of-bars")
def item7(page):
    bad, shown, n = [], [], 0
    for theme in ("light", "dark", "hc", "bare-dark"):
        for size in ((200, 150), (300, 200), (640, 360), (1280, 720)):
            for name, rows in (("five", FIVE), ("business", ROWS)):
                mount(page, themed("columns", size, theme, rows=rows))
                n += 1
                info = page.evaluate(CAPTION)
                if info is None:
                    continue
                shown.append((theme, size, name))
                hits = glyph_hits(info)
                if hits or repaint_differs(page, info["box"]):
                    bad.append((theme, size, name, hits[:3] or "repaint differs"))
    big = [s for s in shown if s[1][0] >= 640]
    print(f"    ITEM7 {n} renders; caption shown in {len(shown)} (at >= 640 wide: {len(big)} of 16); overpainted {len(bad)}")
    assert not bad, bad[:6]
    assert len(big) == 16, ("caption missing at a large size", sorted(set(shown)))
    # For these fixtures a free spot exists at every size (moving below the zero line at 200x150), so the
    # caption must be moved there, not dropped.
    assert len(shown) == n, ("caption dropped although a free spot exists", n - len(shown), sorted(set((t, sz, f) for t in ("light", "dark", "hc", "bare-dark") for sz in ((200, 150), (300, 200), (640, 360), (1280, 720)) for f in ("five", "business")) - set(shown))[:4])


# ---------------- Item 8: the gap encoding reaches 3:1 against what is behind it ----------------
# The shaded fill counts when its composited colour reaches 3:1; otherwise the polygon's colour must be carried
# by full-opacity gap connectors (one per complete, nonzero period) that reach 3:1. Composited from the
# rendered attributes and the computed backgrounds, never from the source token.
SHADES = """() => { const root=document.querySelector('.forecast-gap');
 return {root:getComputedStyle(root).backgroundColor, page:getComputedStyle(document.body).backgroundColor,
  shades:[...root.querySelectorAll('polygon.fg-shade')].map(p=>[p.getAttribute('fill'), +p.getAttribute('fill-opacity')]),
  ticks:[...root.querySelectorAll('line.fg-gap-tick')].map(l=>[l.getAttribute('stroke'), +(l.getAttribute('stroke-opacity')||1), +l.getAttribute('stroke-width')])}; }"""
DENSE = [dict(category=f"D{i}", actual=100 + (i * 37) % 50, forecast=110 + (i * 23) % 40) for i in range(300)]


def over(fg, alpha, bg):
    return tuple(fg[i] * alpha + bg[i] * (1 - alpha) for i in range(3))


def behind(s):
    page = parse_rgb(s["page"])
    root = parse_rgb(s["root"])
    return over(root[:3], root[3], page[:3]) if root else page[:3]


@check("ITEM8-default-gap-encoding-3-to-1")
def item8(page):
    bad, worst, n, via = [], 99.0, 0, {"fill": 0, "connector": 0}
    for theme in ("light", "dark", "bare-dark", "bare-light"):
        for polarity in ("good", "bad", "neutral"):
            for name, rows, size in (("five", FIVE, (640, 360)), ("dense", DENSE, (300, 200))):
                mount(page, themed("lines", size, theme, rows=rows, objects={"comparison": {"polarity": polarity}}))
                s = page.evaluate(SHADES)
                bg = behind(s)
                assert s["shades"], (theme, name, "no shaded polygons")
                if name == "five":
                    assert len(s["ticks"]) == 4, ("five periods with a nonzero gap need 4 connectors", s["ticks"])
                tick_ok = {c for c, o, w in s["ticks"] if o == 1 and w >= 1 and ratio(hex_rgb(c), bg) >= 3.0}
                for fill, alpha in s["shades"]:
                    n += 1
                    r = ratio(over(hex_rgb(fill), alpha, bg), bg)
                    if r >= 3.0:
                        via["fill"] += 1
                    elif fill in tick_ok:
                        via["connector"] += 1
                    else:
                        bad.append((theme, polarity, name, fill, alpha, round(r, 3)))
                    worst = min(worst, r if r >= 3.0 or fill not in tick_ok else 99)
    print(f"    ITEM8 {n} default shaded areas; 3:1 by fill {via['fill']}, by connector {via['connector']}; failing {len(bad)}")
    assert not bad, bad[:6]
    assert via["fill"] and via["connector"], via
    # Author-set colours stay verbatim: colour and the original translucency, connectors in the same colours.
    for name, rows, size in (("five", FIVE, (640, 360)), ("dense", DENSE, (300, 200))):
        mount(page, themed("lines", size, "light", rows=rows, objects={"comparison": {"positiveColor": {"solid": {"color": "#88ccee"}}, "negativeColor": {"solid": {"color": "#eeaa88"}}}}))
        s = page.evaluate(SHADES)
        fills = {tuple(x) for x in s["shades"]}
        assert fills <= {("#88ccee", 0.3), ("#eeaa88", 0.3)} and fills, (name, fills)
        assert {t[0] for t in s["ticks"]} <= {"#88ccee", "#eeaa88"}, (name, s["ticks"][:3])


# ---------------- Axis room at 200x150: the plot keeps its data area (measured, fix round 3) ----------------
@check("ROOM-200x150-data-area")
def room(page):
    got = []
    for st in ("lines", "columns"):
        mount(page, themed(st, (200, 150), "light", rows=FIVE))
        m = page.evaluate("""()=>{const ls=[...document.querySelectorAll('.fg-plot svg line.fg-grid, .fg-plot svg line.fg-zero, .fg-plot svg path.fg-grid')];
          const ys=ls.flatMap(e=>{const q=e.getBoundingClientRect();return [q.top,q.bottom];}); const last=[...document.querySelectorAll('.fg-period')].map(t=>t.getBoundingClientRect().bottom);
          return {span:Math.max(...ys)-Math.min(...ys), periodBottom:Math.max(...last), h:document.querySelector('.forecast-gap').getBoundingClientRect().bottom};}""")
        got.append((st, round(m["span"], 1), round(m["h"] - m["periodBottom"], 1)))
    print(f"    ROOM gridline span / period-label clearance at 200x150: {got}")
    assert all(span >= 53 and clear >= 0 for _, span, clear in got), got


# ---------------- Codex review 3 surviving mutants: each pinned by an exact witness ----------------
def row_centre(page, i):
    return centre(page, f'[role=button][data-i="{i}"] .fg-hit')


@check("MUT3-meta-click-multiselects")
def mut_meta(page):
    mount(page, cfg("rows", (720, 400), rows=WIT))
    page.mouse.click(*row_centre(page, 0))
    page.keyboard.down("Meta")
    page.mouse.click(*row_centre(page, 2))
    page.keyboard.up("Meta")
    page.evaluate("TBH.settle()")
    r = receipts(page)
    assert r["selectCalls"][-1] == {"keys": ["cat:2"], "isArray": False, "multi": True}, r["selectCalls"]
    pressed = page.evaluate("[...document.querySelectorAll('[data-i]')].map(e=>e.getAttribute('aria-pressed'))")
    assert pressed == ["true", "false", "true", "false", "false"], pressed


@check("MUT3-blur-hides-tooltip")
def mut_blur(page):
    mount(page, cfg("rows", (720, 400), rows=WIT))
    page.focus('[data-i="1"]')
    before = receipts(page)["tooltipHides"]
    shown = receipts(page)["tooltipShows"][-1]["keys"]
    assert shown == ["cat:1"], shown
    page.evaluate("document.activeElement.blur()")
    assert receipts(page)["tooltipHides"] - before == 1, (before, receipts(page)["tooltipHides"])


@check("MUT3-context-menu-coordinates")
def mut_menu(page):
    mount(page, cfg("rows", (720, 400), rows=WIT))
    x, y = row_centre(page, 3)
    page.mouse.click(x, y, button="right")
    menu = receipts(page)["contextMenus"][-1]
    assert menu["keys"] == ["cat:3"], menu
    assert menu["position"] == {"x": round(x), "y": round(y)} or (abs(menu["position"]["x"] - x) < 1 and abs(menu["position"]["y"] - y) < 1), (menu, x, y)


@check("MUT3-home-end-keys")
def mut_home(page):
    mount(page, cfg("rows", (720, 400), rows=WIT))
    page.focus('[data-i="2"]')
    page.keyboard.press("Home")
    at = page.evaluate("document.activeElement.getAttribute('data-i')")
    assert at == "0", ("Home from row 2 focused", at)
    page.keyboard.press("End")
    at = page.evaluate("document.activeElement.getAttribute('data-i')")
    assert at == "4", ("End focused", at)
    tip = receipts(page)["tooltipShows"][-1]["keys"]
    assert tip == ["cat:4"], tip


@check("MUT3-tooltip-fields")
def mut_tip(page):
    mount(page, cfg("rows", (720, 400), rows=WIT))
    page.mouse.move(*row_centre(page, 0))
    items = dict(receipts(page)["tooltipShows"][-1]["items"])
    assert items.get("Actual") == "10" and items.get("Forecast") == "20" and items.get("Period") == "P0", items


def launch(pw):
    b = pw.chromium.launch(headless=True, executable_path=CHROME, ignore_default_args=["--hide-scrollbars"])
    print(f"BROWSER {b.version} {os.environ.get('FG_CHROME') or 'playwright default'}", flush=True)
    return b


def setup(browser):
    page = browser.new_page(viewport={"width": 1400, "height": 800}, device_scale_factor=1)
    page.set_content(page_html())
    print(f"DOCUMENT {assert_mode(page)}", flush=True)
    page.add_script_tag(path=bundle_path())
    page.add_script_tag(path=str(ROOT / "tests/host.js"))
    return page


def main():
    if "--b2-probe" in sys.argv:
        b2_probe()
        return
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
                    print(f"FAIL {name}: {str(e)[:900]}", flush=True)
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
    print(f"FIX3 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
