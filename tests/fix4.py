"""Fix round 4 browser assertions (Codex review 4: items 1-4, the review's five surviving mutants, density).

Each check is named. A failed `assert` prints FAIL and exits 1. Any other exception prints ERROR and exits 2: a
harness error is never a finding. An empty selection exits 2. Every expected string below is written by hand
(or by a few lines of Python that do not import production code); nothing is read back from the visual's own
formatter. English locales only (en-US, en-GB, en-AU).
Usage: python3 -B tests/fix4.py [name-substring ...]
"""
import json
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount, texts, parse_rgb, hex_rgb, ratio, PAINT  # noqa: E402
from fix3 import launch, setup, receipts, row_centre, centre, WIT, FIVE  # noqa: E402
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


KEYS = ("Actual", "Forecast", "Gap", "Absolute percentage error")


def fields(aria):
    """'P: Actual X; Forecast Y; Gap Z; Absolute percentage error W' -> {Actual: X, ...}; values may contain spaces."""
    out = {}
    for part in aria.split(": ", 1)[1].split("; "):
        for k in KEYS:
            if part.startswith(k + " "):
                out[k] = part[len(k) + 1:]
                break
    return out


def marks_aria(page):
    return page.evaluate("[...document.querySelectorAll('[role=button][data-i]')].map(e=>e.getAttribute('aria-label'))")


def tooltip_of(page, i):
    return page.evaluate("""i=>{const e=document.querySelector(`[role=button][data-i="${i}"]`);e.dispatchEvent(new FocusEvent('focusin',{bubbles:true}));
        const t=TBH.instances.host.receipts.tooltipShows.at(-1); return {items:t.items, coordinates:t.coordinates};}""", i)


def tick_pairs(page):
    """[(value, text)] for every drawn tick label; the value comes from the tick's data-v attribute."""
    return page.evaluate("[...document.querySelectorAll('.fg-tick')].map(t=>[t.getAttribute('data-v'), t.textContent])")


# ---------------- Item 1: custom formats print the right value and keep their unit, everywhere ----------------
# Rows: North 42.5 / 30 (gap 12.5), South -42.5 / -30 (gap -12.5), Zero 0 / 0 (gap 0).
FMT_ROWS = [dict(category="North", actual=42.5, forecast=30), dict(category="South", actual=-42.5, forecast=-30),
            dict(category="Zero", actual=0, forecast=0)]


def plain(v, d, group=False):
    return f"{abs(v):,.{d}f}" if group else f"{abs(v):.{d}f}"


def neg(v):
    return M if v < 0 else ""


# Each entry: a = Actual (N, S, Z), f = Forecast, g = Gap in tooltip/aria (unsigned convention), gl = gap LABEL
# (always signed), tick(v, d) = the axis label for tick value v at d fraction digits (None = no tick labels drawn),
# fd = the format's own fraction digits (the floor of the tick precision), k = scale applied before ticks.
TABLE = {
    '0.0"%"': dict(a=("42.5%", M + "42.5%", "0.0%"), f=("30.0%", M + "30.0%", "0.0%"), g=("12.5%", M + "12.5%", "0.0%"),
                   gl=("+12.5%", M + "12.5%", "0.0%"), tick=lambda v, d: neg(v) + plain(v, d) + "%", fd=1, k=1),
    '0.0\\%': dict(a=("42.5%", M + "42.5%", "0.0%"), f=("30.0%", M + "30.0%", "0.0%"), g=("12.5%", M + "12.5%", "0.0%"),
                   gl=("+12.5%", M + "12.5%", "0.0%"), tick=lambda v, d: neg(v) + plain(v, d) + "%", fd=1, k=1),
    '0.0%': dict(a=("4250.0%", M + "4250.0%", "0.0%"), f=("3000.0%", M + "3000.0%", "0.0%"), g=("1250.0%", M + "1250.0%", "0.0%"),
                 gl=("+1250.0%", M + "1250.0%", "0.0%"), tick=lambda v, d: neg(v) + plain(v * 100, d) + "%", fd=1, k=100),
    '0.0‰': dict(a=("42500.0‰", M + "42500.0‰", "0.0‰"), f=("30000.0‰", M + "30000.0‰", "0.0‰"),
                      g=("12500.0‰", M + "12500.0‰", "0.0‰"), gl=("+12500.0‰", M + "12500.0‰", "0.0‰"),
                      tick=lambda v, d: neg(v) + plain(v * 1000, d) + "‰", fd=1, k=1000),
    '[$€-407]0.00': dict(a=("€42.50", M + "€42.50", "€0.00"), f=("€30.00", M + "€30.00", "€0.00"),
                              g=("€12.50", M + "€12.50", "€0.00"), gl=("+€12.50", M + "€12.50", "€0.00"),
                              tick=lambda v, d: neg(v) + "€" + plain(v, d), fd=2, k=1),
    '0.0" kg"': dict(a=("42.5 kg", M + "42.5 kg", "0.0 kg"), f=("30.0 kg", M + "30.0 kg", "0.0 kg"), g=("12.5 kg", M + "12.5 kg", "0.0 kg"),
                     gl=("+12.5 kg", M + "12.5 kg", "0.0 kg"), tick=lambda v, d: neg(v) + plain(v, d) + " kg", fd=1, k=1),
    '0.0\\k\\g': dict(a=("42.5kg", M + "42.5kg", "0.0kg"), f=("30.0kg", M + "30.0kg", "0.0kg"), g=("12.5kg", M + "12.5kg", "0.0kg"),
                      gl=("+12.5kg", M + "12.5kg", "0.0kg"), tick=lambda v, d: neg(v) + plain(v, d) + "kg", fd=1, k=1),
    '"USD "0.00': dict(a=("USD 42.50", M + "USD 42.50", "USD 0.00"), f=("USD 30.00", M + "USD 30.00", "USD 0.00"),
                       g=("USD 12.50", M + "USD 12.50", "USD 0.00"), gl=("+USD 12.50", M + "USD 12.50", "USD 0.00"),
                       tick=lambda v, d: neg(v) + "USD " + plain(v, d), fd=2, k=1),
    '0.0;(0.0);"No activity"': dict(a=("42.5", "(42.5)", "No activity"), f=("30.0", "(30.0)", "No activity"), g=("12.5", "(12.5)", "No activity"),
                                    gl=("+12.5", "(12.5)", "No activity"),
                                    tick=lambda v, d: "No activity" if v == 0 else (f"({plain(v, d)})" if v < 0 else plain(v, d)), fd=1, k=1),
    '0.0;"loss "0.0;"zero"': dict(a=("42.5", "loss 42.5", "zero"), f=("30.0", "loss 30.0", "zero"), g=("12.5", "loss 12.5", "zero"),
                                  gl=("+12.5", "loss 12.5", "zero"),
                                  tick=lambda v, d: "zero" if v == 0 else ("loss " + plain(v, d) if v < 0 else plain(v, d)), fd=1, k=1),
    '"Confidential"': dict(a=("Confidential", M + "Confidential", "Confidential"), f=("Confidential", M + "Confidential", "Confidential"),
                           g=("Confidential", M + "Confidential", "Confidential"), gl=("+Confidential", M + "Confidential", "Confidential"),
                           tick=None, fd=0, k=1),
    '00000': dict(a=("00043", M + "00043", "00000"), f=("00030", M + "00030", "00000"), g=("00013", M + "00013", "00000"),
                  gl=("+00013", M + "00013", "00000"), tick=lambda v, d: neg(v) + f"{abs(v):0{6 + d if d else 5}.{d}f}", fd=0, k=1),
    '000.00': dict(a=("042.50", M + "042.50", "000.00"), f=("030.00", M + "030.00", "000.00"), g=("012.50", M + "012.50", "000.00"),
                   gl=("+012.50", M + "012.50", "000.00"), tick=lambda v, d: neg(v) + f"{abs(v):0{4 + d}.{d}f}", fd=2, k=1),
    '$#,0.00;($#,0.00)': dict(a=("$42.50", "($42.50)", "$0.00"), f=("$30.00", "($30.00)", "$0.00"), g=("$12.50", "($12.50)", "$0.00"),
                              gl=("+$12.50", "($12.50)", "$0.00"),
                              tick=lambda v, d: f"(${plain(v, d, True)})" if v < 0 else f"${plain(v, d, True)}", fd=2, k=1),
}
# Columns rounds 12.5 half away from zero with 0 digits ("00013"); the hand values above follow that rule.


def gap_labels(page, style):
    """{row index: gap label text} for the labels each style draws (Columns value labels carry data-i)."""
    if style == "rows":
        return page.evaluate("""()=>Object.fromEntries([...document.querySelectorAll('[role=button][data-i]')].map(g=>[g.getAttribute('data-i'), g.querySelector('.fg-gap')?.textContent]).filter(p=>p[1]!==undefined))""")
    return page.evaluate("""()=>Object.fromEntries([...document.querySelectorAll('.fg-value, .fg-gaplabel')].map(t=>[t.getAttribute('data-row'), t.textContent]))""")


def decimals(x):
    for d in range(0, 21):
        if abs(x * 10 ** d - round(x * 10 ** d)) < 1e-9 * max(1, abs(x * 10 ** d)):
            return d
    return 21


@check("ITEM1-custom-formats-every-surface")
def item1(page):
    bad, n = [], 0
    for locale in LOCALES:
        for fmt, want in TABLE.items():
            for style in STYLES:
                mount(page, cfg(style, (720, 400), rows=FMT_ROWS, locale=locale, formats={"actual": fmt, "forecast": fmt}))
                # Accessible names: Actual, Forecast and Gap of every row.
                for i, aria in enumerate(marks_aria(page)):
                    fl = fields(aria)
                    for key, col in (("Actual", "a"), ("Forecast", "f"), ("Gap", "g")):
                        n += 1
                        if fl.get(key) != want[col][i]:
                            bad.append((locale, fmt, style, "aria", i, key, fl.get(key), want[col][i]))
                    # Tooltip rows of the same mark.
                    items = dict(tooltip_of(page, i)["items"])
                    for key, col in (("Actual", "a"), ("Forecast", "f"), ("Gap", "g")):
                        n += 1
                        if items.get(key) != want[col][i]:
                            bad.append((locale, fmt, style, "tooltip", i, key, items.get(key), want[col][i]))
                # Gap labels: each drawn label is the signed form of its own row's gap.
                labels = gap_labels(page, style)
                if style != "lines" and not labels:
                    bad.append((locale, fmt, style, "no gap labels drawn"))
                for i, text in labels.items():
                    n += 1
                    if i is None or i == "null":
                        bad.append((locale, fmt, style, "gap label without data-row", text))
                        continue
                    if text != want["gl"][int(i)]:
                        bad.append((locale, fmt, style, "gap label", i, text, want["gl"][int(i)]))
                # Last Actual label (Lines) is the Zero row's Actual.
                for text in texts(page, ".fg-last"):
                    n += 1
                    if text != want["a"][2]:
                        bad.append((locale, fmt, style, "last label", text, want["a"][2]))
                # Axis: every tick label states its own tick value in the format's convention.
                pairs = tick_pairs(page)
                if want["tick"] is None:
                    n += 1
                    if any(t for _, t in pairs):
                        bad.append((locale, fmt, style, "text-only format drew tick labels", [t for _, t in pairs][:4]))
                    continue
                if not pairs:
                    bad.append((locale, fmt, style, "no tick labels"))
                    continue
                if any(v is None for v, _ in pairs):
                    bad.append((locale, fmt, style, "tick without data-v", pairs[:3]))
                    continue
                vals = sorted({float(v) for v, _ in pairs})
                step = min(b - a for a, b in zip(vals, vals[1:])) if len(vals) > 1 else 1
                d = max(decimals(step * want["k"]), want["fd"])
                for v, text in pairs:
                    n += 1
                    exp = want["tick"](float(v), d)
                    if text != exp:
                        bad.append((locale, fmt, style, "tick", v, text, exp))
    print(f"    ITEM1 {n} strings compared over {len(LOCALES)} locales x {len(TABLE)} formats x 3 styles; wrong {len(bad)}")
    assert not bad, f"{len(bad)} wrong: {bad[:8]}"


# Scaled formats (trailing commas), zero-padded masks, exponent, unsupported forms and the compact exponent path.
SINGLE = [
    # (format, actual, forecast, Actual text, Forecast text)
    # Scaling commas sit immediately left of the decimal separator, explicit or implicit (Learn, "Thousands
    # separators"); commas after the fraction are not scaling there, so `0.00,` prints the unscaled value.
    ('0,,.0"M"', 1250000, 1000000, "1.3M", "1.0M"),
    ('#,0,,"M"', 2500000, 1000000, "3M", "1M"),
    ('0,.00', 1250000, 1000000, "1250.00", "1000.00"),
    ('0.00,', 1250000, 1000000, "1250000.00", "1000000.00"),
    ('#,0,', 1250000, 1000000, "1,250", "1,000"),
    ('(000) 000-0000', 5551234567, 5550000000, "(555) 123-4567", "(555) 000-0000"),
    ('0.00E+00', 42.5, 30, "4.25E+01", "3.00E+01"),
    ('# ?/?', 42.5, 30, "42.5", "30"),
    # `$0.0` has no thousands separator, so no grouping (my first table wrote "$10,000,000,000,000.0": wrong).
    ('$0.0', 1e13, 5e12, "$10000000000000.0", "$5000000000000.0"),
    ('$#,0.0', 1e13, 5e12, "$10,000,000,000,000.0", "$5,000,000,000,000.0"),
    ('$0.0', 1e16, 5e15, "$1.000e+16", "$5.000e+15"),
    ('0.0" kg"', 1e16, 5e15, "1.000e+16 kg", "5.000e+15 kg"),
]


@check("ITEM1-scaled-masked-exponent-fallback")
def item1b(page):
    bad = []
    for fmt, a, f, ta, tf in SINGLE:
        for style in STYLES:
            mount(page, cfg(style, (720, 400), rows=[dict(category="P1", actual=a, forecast=f)], formats={"actual": fmt, "forecast": fmt}))
            fl = fields(marks_aria(page)[0])
            items = dict(tooltip_of(page, 0)["items"])
            for where, got in (("aria", fl), ("tooltip", items)):
                if got.get("Actual") != ta or got.get("Forecast") != tf:
                    bad.append((fmt, style, where, got.get("Actual"), got.get("Forecast"), ta, tf))
            # No surface may lose the unit or change the magnitude: every tick keeps the literal suffix.
            if fmt.endswith('" kg"'):
                ticks = [t for _, t in tick_pairs(page) if t]
                if not ticks or not all(t.endswith(" kg") for t in ticks):
                    bad.append((fmt, style, "ticks", ticks[:4]))
    print(f"    ITEM1b {len(SINGLE) * 3} renders; wrong {len(bad)}")
    assert not bad, f"{len(bad)} wrong: {bad[:8]}"


# ---------------- Item 2: small-domain ticks are distinct and state their own value ----------------
def read_number(text):
    """Value stated by an en-US tick label: strips currency, units and grouping; reads U+2212 and exponents."""
    t = text.replace("−", "-").replace(",", "")
    t = "".join(ch for ch in t if ch in "0123456789.-+eE")
    t = t.strip("+") if t.count("e") == 0 and t.count("E") == 0 else t
    return float(t)


MICRO = {
    "micro": ([dict(category="Micro", actual=0.000001, forecast=0.0000005)], "$0.0"),
    "micro-neg": ([dict(category="A", actual=-0.000003, forecast=0.0000007), dict(category="B", actual=0.0000021, forecast=0.000001)], "0.00"),
    "subnormal": ([dict(category="P1", actual=-3 * 5e-324, forecast=7 * 5e-324), dict(category="P2", actual=1e-310, forecast=0)], "0.0"),
    "narrow-high": ([dict(category="A", actual=1000000.01, forecast=1000000.02), dict(category="B", actual=1000000.03, forecast=1000000.0)], "0.0"),
}


@check("ITEM2-small-domain-ticks-distinct-and-exact")
def item2(page):
    bad, n = [], 0
    for name, (rows, fmt) in MICRO.items():
        for style in STYLES:
            for size in ((720, 400), (300, 200)):
                mount(page, cfg(style, size, rows=rows, formats={"actual": fmt, "forecast": fmt}, objects={"comparison": {"displayUnits": "none"}}))
                raw = tick_pairs(page)
                if any(v is None for v, _ in raw):
                    bad.append((name, style, size, "tick without data-v", raw[:3]))
                    continue
                pairs = [(float(v), t) for v, t in raw if t]
                if not pairs:
                    bad.append((name, style, size, "no tick labels"))
                    continue
                n += len(pairs)
                shown = [t for _, t in pairs]
                if len(set(shown)) != len(shown):
                    bad.append((name, style, size, "repeated labels", shown))
                for v, t in pairs:
                    got = read_number(t)
                    if got != v and abs(got - v) > abs(v) * 1e-12:
                        bad.append((name, style, size, "label states another value", v, t))
    print(f"    ITEM2 {n} tick labels over {len(MICRO)} fixtures; wrong {len(bad)}")
    assert not bad, f"{len(bad)} wrong: {bad[:8]}"


# ---------------- Item 3: default contrast with the background off ----------------
SURFACES = {"light": "#ffffff", "dark": "#15151e", "grey": "#777777", "grey80": "#808080", "grey60": "#606060"}
MARKS = """() => { const root=document.querySelector('.forecast-gap'); const out=[];
 const col=(e,prop)=>{const v=getComputedStyle(e)[prop]; return v&&v!=='none'?v:null;};
 const op=(e,k)=>{const v=e.getAttribute(k); return v===null?1:+v;};
 const sel='.fg-plot svg .fg-bar, .fg-plot svg .fg-actual-line, .fg-plot svg .fg-forecast-line, .fg-plot svg .fg-gap-tick, .fg-plot svg circle, .fg-plot svg line[stroke-width="3"], .fg-legend svg *';
 for (const e of root.querySelectorAll(sel)) {
   const f=col(e,'fill'), s=col(e,'stroke'), surf=e.getAttribute('fill');
   const fillIsSurface = surf && surf===getComputedStyle(root).getPropertyValue('--fg-surface').trim();
   const paintsFill = e.tagName!=='line' && e.getAttribute('fill')!==null && e.getAttribute('fill')!=='none';
   if (f && paintsFill && !fillIsSurface && op(e,'fill-opacity')>0) out.push({k:e.getAttribute('class')||e.tagName, c:f, a:op(e,'fill-opacity')*op(e,'opacity')});
   const strokeIsSurface = e.getAttribute('stroke')===getComputedStyle(root).getPropertyValue('--fg-surface').trim();
   if (s && !strokeIsSurface && op(e,'stroke-opacity')>0 && (+(e.getAttribute('stroke-width')||0))>0) out.push({k:(e.getAttribute('class')||e.tagName)+':stroke', c:s, a:op(e,'stroke-opacity')});
 }
 return out; }"""


def composite(css, alpha, bg):
    rgb = parse_rgb(css)
    a = rgb[3] * alpha
    return tuple(rgb[i] * a + bg[i] * (1 - a) for i in range(3))


@check("ITEM3-default-contrast-background-off")
def item3(page):
    worst = {"mark": 99.0, "text": 99.0, "chrome": 99.0}
    bad, n = [], 0
    for sname, bg in SURFACES.items():
        for mode, keep, fg in (("auto", False, "theme"), ("auto", True, "theme"), ("auto", False, "host-default"), ("light", False, "theme"),
                               ("light", True, "theme"), ("dark", False, "theme")):
            for style in STYLES:
                for size in ((720, 400), (300, 200)):
                    obj = {"background": {"show": False}, "codexTheme": {"mode": mode, "keepReportColours": keep}}
                    # "theme": the page's own foreground (black on light/grey, white on dark); "host-default": the mock
                    # host's #14141f foreground, which itself misses 4.5:1 on a mid-grey page.
                    extra = {} if fg == "host-default" else {"pageForeground": "#000000" if sname != "dark" else "#ffffff"}
                    mount(page, cfg(style, size, rows=FIVE, objects=obj, mode=mode, page=bg, **extra))
                    page_rgb = hex_rgb(bg)
                    for m in page.evaluate(MARKS):
                        n += 1
                        r = ratio(composite(m["c"], m["a"], page_rgb), page_rgb)
                        worst["mark"] = min(worst["mark"], r)
                        if r < 3.0:
                            bad.append((f"{sname}/{mode}/{fg}", keep, style, size, "mark", m["k"], m["c"], round(r, 3)))
                    p = page.evaluate(PAINT)
                    for t in p["text"]:
                        n += 1
                        r = ratio(parse_rgb(t["c"])[:3], page_rgb)
                        worst["text"] = min(worst["text"], r)
                        if r < 4.5:
                            bad.append((f"{sname}/{mode}/{fg}", keep, style, size, "text", t["t"], t["c"], round(r, 3)))
                    for c in p["chrome"]:
                        n += 1
                        r = ratio(parse_rgb(c["c"])[:3], page_rgb)
                        worst["chrome"] = min(worst["chrome"], r)
                        if r < 1.3:
                            bad.append((f"{sname}/{mode}/{fg}", keep, style, size, "chrome", c["t"], c["c"], round(r, 3)))
    groups = {}
    for b in bad:
        groups[(b[0], b[4], b[5], b[6])] = min(groups.get((b[0], b[4], b[5], b[6]), 99), b[7])
    for g, r in sorted(groups.items()):
        print(f"      failing {g} worst {r}")
    print(f"    ITEM3 {n} painted items on {len(SURFACES)} bare pages; worst mark {worst['mark']:.3f}, text {worst['text']:.3f}, chrome {worst['chrome']:.3f}; failing {len(bad)}")
    assert not bad, f"{len(bad)} failing: {bad[:8]}"


@check("ITEM3-author-colours-verbatim-on-grey")
def item3b(page):
    bad = []
    user = {"positiveColor": "#7a7a7a", "negativeColor": "#767676", "neutralColor": "#797979", "forecastColor": "#787878", "actualColor": "#777777"}
    for keep in (False, True):
        obj = {"background": {"show": False}, "codexTheme": {"mode": "auto", "keepReportColours": keep},
               "comparison": {k: {"solid": {"color": v}} for k, v in user.items()}}
        for style in ("lines", "columns"):
            mount(page, cfg(style, (720, 400), rows=FIVE, objects=obj, mode="auto", page="#777777", pageForeground="#000000"))
            used = page.evaluate("""()=>[...document.querySelectorAll('.fg-plot svg .fg-bar, .fg-plot svg .fg-actual-line, .fg-plot svg .fg-forecast-line, .fg-plot svg .fg-gap-tick')].map(e=>e.getAttribute('class').includes('line')||e.getAttribute('class').includes('tick')?e.getAttribute('stroke'):e.getAttribute('fill'))""")
            if not used or not set(used) <= set(user.values()):
                bad.append((keep, style, sorted(set(used))[:6]))
    assert not bad, bad


# ---------------- Item 4: a tiny nonzero gap never reads as zero ----------------
@check("ITEM4-tiny-gap-not-zero")
def item4(page):
    bad = []
    cases = [([dict(category="P1", actual=0.000001, forecast=0.0000005)], "$0.0", "+$<0.1", "$0.0000005"),
             ([dict(category="P1", actual=0.0000005, forecast=0.000001)], "$0.0", M + "$<0.1", M + "$0.0000005"),
             ([dict(category="P1", actual=5e-324, forecast=0)], "0.0", "+<0.1", "4.941e" + M + "324"),
             ([dict(category="P1", actual=0.004, forecast=0)], "0.0;(0.0)", "+<0.1", "0.004"),
             ([dict(category="P1", actual=0, forecast=0.004)], "0.0;(0.0)", "(<0.1)", "(0.004)")]
    for rows, fmt, label, tip in cases:
        for style in ("columns", "rows"):
            mount(page, cfg(style, (720, 400), rows=rows, formats={"actual": fmt, "forecast": fmt}))
            got = list(gap_labels(page, style).values())
            gap = dict(tooltip_of(page, 0)["items"]).get("Gap")
            if got != [label] or gap != tip:
                bad.append((fmt, rows[0]["actual"], rows[0]["forecast"], style, got, label, gap, tip))
    assert not bad, bad


# ---------------- Codex review 4's five surviving mutants ----------------
@check("MUT4-tooltip-coordinates")
def mut4_coords(page):
    mount(page, cfg("rows", (720, 400), rows=WIT))
    x, y = row_centre(page, 2)
    page.mouse.move(5, 5)
    page.mouse.move(x, y)
    t = receipts(page)["tooltipShows"][-1]
    assert t["keys"] == ["cat:2"] and abs(t["coordinates"][0] - x) < 1 and abs(t["coordinates"][1] - y) < 1, ("pointer", t, x, y)
    # Keyboard focus anchors the tooltip at the centre of the focused mark.
    page.focus('[data-i="3"]')
    t = receipts(page)["tooltipShows"][-1]
    box = page.evaluate("(()=>{const r=document.querySelector('[data-i=\"3\"]').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()")
    assert t["keys"] == ["cat:3"] and abs(t["coordinates"][0] - box[0]) < 1 and abs(t["coordinates"][1] - box[1]) < 1, ("focus", t, box)


@check("MUT4-keyboard-ctrl-enter-multiselects")
def mut4_keys(page):
    mount(page, cfg("rows", (720, 400), rows=WIT))
    page.focus('[data-i="0"]')
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Control+Enter")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Meta+Enter")
    page.evaluate("TBH.settle()")
    calls = receipts(page)["selectCalls"]
    assert calls[-3:] == [{"keys": ["cat:0"], "isArray": False, "multi": False}, {"keys": ["cat:1"], "isArray": False, "multi": True},
                          {"keys": ["cat:2"], "isArray": False, "multi": True}], calls


@check("MUT4-root-context-menu-cancelled")
def mut4_menu(page):
    mount(page, cfg("rows", (720, 400), rows=WIT))
    r = page.evaluate("""()=>{const out={};
      const root=document.querySelector('.forecast-gap');
      const ev=new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:3,clientY:3}); root.dispatchEvent(ev); out.root=ev.defaultPrevented;
      const mark=document.querySelector('[data-i="1"] .fg-hit'); const ev2=new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:50,clientY:60});
      mark.dispatchEvent(ev2); out.mark=ev2.defaultPrevented; return out;}""")
    menus = receipts(page)["contextMenus"]
    assert r == {"root": True, "mark": True}, ("native menu not cancelled", r)
    assert [m["keys"] for m in menus[-2:]] == [[], ["cat:1"]] and menus[-2]["empty"], menus[-2:]


@check("MUT4-tooltip-rows-arithmetic")
def mut4_tip(page):
    rows = [dict(category="P1", actual=12.5, forecast=40), dict(category="P2", actual=81, forecast=27)]
    bad = []
    for style in STYLES:
        mount(page, cfg(style, (720, 400), rows=rows, formats={"actual": "0.0", "forecast": "0.0"}))
        for i, r in enumerate(rows):
            items = dict(tooltip_of(page, i)["items"])
            gap = r["actual"] - r["forecast"]
            ape = abs(gap) / abs(r["actual"]) * 100
            want = {"Period": r["category"], "Actual": f"{r['actual']:.1f}", "Forecast": f"{r['forecast']:.1f}",
                    "Gap": (M if gap < 0 else "") + f"{abs(gap):.1f}", "Absolute percentage error": f"{ape:.2f}".rstrip("0").rstrip(".") + "%"}
            if items != want:
                bad.append((style, i, items, want))
    assert not bad, bad


@check("MUT4-idle-escape-reaches-host")
def mut4_escape(page):
    mount(page, cfg("rows", (720, 400), rows=WIT))
    page.focus('[data-i="1"]')
    page.keyboard.press("Enter")
    page.evaluate("TBH.settle()")
    r = page.evaluate("""()=>{const seen=[]; const listen=e=>seen.push(e.key); document.addEventListener('keydown', listen);
      const el=document.querySelector('[data-i="1"]'); const out=[];
      for (let k=0;k<3;k++){ const ev=new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}); el.dispatchEvent(ev); out.push(ev.defaultPrevented); }
      document.removeEventListener('keydown', listen); return {prevented: out, reachedDocument: seen.length};}""")
    page.evaluate("TBH.settle()")
    # Escape 1 hides the tooltip, Escape 2 clears the selection (both handled), Escape 3 belongs to the host.
    assert r["prevented"] == [True, True, False] and r["reachedDocument"] == 1, r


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
                failed.append(name)
                print(f"FAIL {name}: {str(e)[:1500]}", flush=True)
            except Exception as e:  # noqa: BLE001 - a harness error is reported, never counted as a finding
                errored.append(name)
                print(f"ERROR {name}: {type(e).__name__}: {str(e)[:600]}", flush=True)
        if errors:
            failed.append("page-errors")
            print("FAIL page-errors:", errors[:3])
        browser.close()
    print(f"FIX4 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
