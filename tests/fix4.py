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
from harness_page import own_assertion  # noqa: E402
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
    # Fix round 14, F3 (class layer-g-follows-shared): the value text is the shared formatter's, which reads the tag's 0
    # as a digit place as Microsoft's FormattingUtils 6.1.2 does (42.5 -> "[$€-447]2.50"); Desktop settles what Power BI
    # prints, in the shared file for the whole suite. Axis ticks stay on format.ts's own path (layer e), which reads the tag.
    # Desktop fix round 1, Step S (shared numberFormat.ts fcb35c4f, owner rule 2026-11-22 "locale-tag currency prints its
    # symbol"): the shared formatter now prints the tag's symbol, 42.5 -> "€42.50"; this row expected "[$€-447]2.50".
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
    # Fix round 5, item 3 (Codex review 5 ruling): a literal-only format prints its literal with no invented sign; this
    # row used to expect "−Confidential" for the negative row and "+Confidential" for the positive gap label.
    # Fix round 13, L3 (number formats match what Power BI prints): the negative row takes a minus before the literal, as
    # Power BI prints it (shared oracle: '"<literal>"' at -1 prints "-<literal>"), U+2212 here; still no "+".
    '"Confidential"': dict(a=("Confidential", M + "Confidential", "Confidential"), f=("Confidential", M + "Confidential", "Confidential"),
                           g=("Confidential", M + "Confidential", "Confidential"), gl=("Confidential", M + "Confidential", "Confidential"),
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
    # Fix round 13, L3: commas before a literal do not scale and a trailing comma prints as text, as Power BI prints them
    # (shared oracle: '0,," u"' at 9876543.21 prints "9876543 u"; '0.00,' at 1.5 prints "1.50,").
    ('#,0,,"M"', 2500000, 1000000, "2,500,000M", "1,000,000M"),
    ('0,.00', 1250000, 1000000, "1250.00", "1000.00"),
    ('0.00,', 1250000, 1000000, "1250000.00,", "1000000.00,"),
    ('#,0,', 1250000, 1000000, "1,250", "1,000"),
    ('(000) 000-0000', 5551234567, 5550000000, "(555) 123-4567", "(555) 000-0000"),
    ('0.00E+00', 42.5, 30, "4.25E+01", "3.00E+01"),
    # Fix round 14, F3 (class layer-g-follows-shared): the shared formatter's text, as FormattingUtils 6.1.2 prints it.
    ('# ?/?', 42.5, 30, "43 ?/?", "30 ?/?"),
    # `$0.0` has no thousands separator, so no grouping (my first table wrote "$10,000,000,000,000.0": wrong).
    ('$0.0', 1e13, 5e12, "$10000000000000.0", "$5000000000000.0"),
    ('$#,0.0', 1e13, 5e12, "$10,000,000,000,000.0", "$5,000,000,000,000.0"),
    # Fix round 6, item 8: the exponent letter is the uppercase E Scientific prints (was "e").
    # Fix round 13, L3: Power BI prints every digit of a huge value in a fixed format (shared oracle: '$0.0;-$0.0' at 1e15
    # prints "$1000000000000000.0", at 1e21 every digit); tick labels stay on format.ts's own path (layer e).
    ('$0.0', 1e16, 5e15, "$10000000000000000.0", "$5000000000000000.0"),
    ('0.0" kg"', 1e16, 5e15, "10000000000000000.0 kg", "5000000000000000.0 kg"),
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
# "green": a saturated page that reads dark by luma (0.44) yet is bright by WCAG luminance (0.377), so the lavender
# accent meets it at 1.12:1; on neutral greys the light/dark switch always picks an accent above 1.3:1, and the
# bracket guard was never exercised (found when its mutant survived).
SURFACES = {"light": "#ffffff", "dark": "#15151e", "grey": "#777777", "grey80": "#808080", "grey60": "#606060", "green": "#00c000"}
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
                    if p["zero"]:
                        bad.append((f"{sname}/{mode}/{fg}", keep, style, size, "text", "drawn at zero size", str(p["zero"][:3]), 0))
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
@check("ITEM3-fill-on-defaults-unchanged")
def item3c(page):
    """With the background fill on, the default mark colours are the theme's own, whatever the page behind."""
    bad = []
    for mode, page_bg, forecast, positive in (("dark", "#ffffff", "#bea4ed", "#a3dd55"), ("light", "#15151e", "#8056cf", "#217a40"),
                                              ("light", "#777777", "#8056cf", "#217a40"), ("dark", "#777777", "#bea4ed", "#a3dd55")):
        mount(page, cfg("lines", (720, 400), rows=FIVE, mode=mode, page=page_bg))
        got = page.evaluate("""()=>[document.querySelector('.fg-forecast-line').getAttribute('stroke'),
          [...document.querySelectorAll('.fg-gap-tick')].map(e=>e.getAttribute('stroke'))]""")
        if got[0] != forecast or positive not in got[1]:
            bad.append((mode, page_bg, got))
    assert not bad, bad


@check("ITEM4-tiny-gap-not-zero")
def item4(page):
    bad = []
    cases = [([dict(category="P1", actual=0.000001, forecast=0.0000005)], "$0.0", "+$<0.1", "$0.0000005"),
             ([dict(category="P1", actual=0.0000005, forecast=0.000001)], "$0.0", M + "$<0.1", M + "$0.0000005"),
             ([dict(category="P1", actual=5e-324, forecast=0)], "0.0", "+<0.1", "4.941E" + M + "324"),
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


# ---------------- Item 6: Label density, placement and axis thinning ----------------
SALES18 = [dict(category=f"P{i + 1:02d}", actual=812000 + i * 3100 + (i % 5) * 9000, forecast=805000 + i * 3000) for i in range(18)]
DENSE48 = [dict(category=f"W{i + 1:02d}", actual=500 + (i * 37) % 97 - (i % 7) * 11, forecast=480 + (i * 13) % 41) for i in range(48)]
SAMPLES = {"sample": ROWS, "sales18": SALES18, "dense48": DENSE48}
# Forecast on the top tick (a dash line with no dots), Actual just below: the lines block both side spots, so
# "above" is the first free candidate and must be refused (it would draw above the plot). With Actual on top its
# dots blocked "above" and the guard never decided anything (a survivor found by running the mutant).
PLATEAU = [dict(category=f"Q{i + 1}", actual=97 + i % 3, forecast=100) for i in range(8)]
DSIZES = ((200, 150), (300, 200), (440, 300), (720, 400), (1280, 720))
GAPLAB = ".fg-gaplabel, .fg-value"

def density_labels(page):
    return page.evaluate(f"""()=>[...document.querySelectorAll('{GAPLAB}')].map(e=>[+e.getAttribute('data-row'), e.textContent])""")


def dens(style, size, rows, d, mode="light", page_bg="#ffffff"):
    return cfg(style, size, rows=rows, mode=mode, page=page_bg, objects={"comparison": {"labelDensity": d}})


@check("ITEM6-density-setting-declared-clamped-and-defaulted")
def item6_setting(page):
    caps = json.loads((ROOT / "capabilities.json").read_text())
    prop = caps["objects"]["comparison"]["properties"].get("labelDensity")
    assert prop and prop.get("type") == {"numeric": True} and prop.get("description"), prop
    mount(page, cfg("columns"))
    found = page.evaluate("""()=>{ const out=[]; const seen=new Set();
      const walk=v=>{ if(!v||typeof v!=='object'||seen.has(v))return; seen.add(v);
        if(v.displayName&&v.control&&v.control.properties&&v.control.properties.descriptor&&v.control.properties.descriptor.propertyName==='labelDensity')out.push({name:v.displayName,desc:v.description,value:v.control.properties.value});
        Object.values(v).forEach(walk); };
      walk(TBH.instances.host.visual.getFormattingModel()); return out; }""")
    assert found and found[0]["name"] == "Label density" and "0 (none) to 100" in (found[0]["desc"] or "") and found[0]["value"] == 50, found
    bad = []
    for style, size, rows in (("columns", (720, 400), SALES18), ("lines", (1280, 720), SALES18)):
        def count(d):
            mount(page, dens(style, size, rows, d))
            return len(density_labels(page))
        mount(page, cfg(style, size, rows=rows))
        default = len(density_labels(page))
        want = {-5: count(0), 250: count(100), "abc": default, None: default, 42.6: count(43)}
        for raw, expect in want.items():
            got = count(raw)
            if got != expect:
                bad.append((style, raw, got, expect))
        if count(50) != default:
            bad.append((style, "default is not 50", default, count(50)))
    assert not bad, bad


@check("ITEM6-density-monotone-zero-none-largest-first")
def item6_monotone(page):
    bad, report = [], {}
    for style in ("lines", "columns"):
        for name, rows in SAMPLES.items():
            gaps = {i: r["actual"] - r["forecast"] for i, r in enumerate(rows)}
            for size in DSIZES:
                sets = {}
                for d in range(0, 101, 10):
                    mount(page, dens(style, size, rows, d))
                    sets[d] = [i for i, _ in density_labels(page)]
                full = sorted(sets[100], key=lambda i: (-abs(gaps[i]), -i))
                if sets[0]:
                    bad.append((style, name, size, "density 0 drew", sets[0]))
                for d in range(10, 101, 10):
                    if len(sets[d]) < len(sets[d - 10]):
                        bad.append((style, name, size, "fewer at", d, len(sets[d]), len(sets[d - 10])))
                    if sorted(sets[d], key=lambda i: (-abs(gaps[i]), -i)) != full[:len(sets[d])]:
                        bad.append((style, name, size, "not the largest gaps first at", d, sets[d][:8], full[:8]))
                report[(style, name, size)] = (len(sets[0]), len(sets[50]), len(sets[100]), len(rows))
    for k, v in report.items():
        print(f"    ITEM6 counts {k[0]:7s} {k[1]:8s} {k[2][0]}x{k[2][1]}: density 0/50/100 -> {v[0]}/{v[1]}/{v[2]} of {v[3]}")
    assert not bad, bad[:6]


GLYPHS = r"""() => {
  const out = {overlap: [], hit: [], half: [], zero: [], texts: 0};
  for (const svg of document.querySelectorAll('.forecast-gap svg')) {
    const W = svg.width.baseVal.value, H = svg.height.baseVal.value;
    // Fix round 5, item 7: an svg whose attributes ask for a size but whose box is empty (or the reverse) is collapsed.
    // (The attributes, not width.baseVal, which follows the CSS box and so reads 0 for a collapsed svg.)
    const AW = +(svg.getAttribute('width') || 0), AH = +(svg.getAttribute('height') || 0), SB = svg.getBoundingClientRect();
    if (AW >= 1 && AH >= 1 && (SB.width < 1 || SB.height < 1)) out.zero.push('svg ' + AW + 'x' + AH + ' drawn ' + SB.width + 'x' + SB.height);
    if (!W || !H) continue;
    const els = [...svg.querySelectorAll('text')].filter(t => t.textContent && getComputedStyle(t).display !== 'none');
    for (const t of els) { const b = t.getBoundingClientRect(); if (b.width < 1 || b.height < 1) out.zero.push('text ' + t.textContent); }
    const glyphs = els.map(t => { const g = []; for (let k = 0; k < t.getNumberOfChars(); k++) { if (!t.textContent[k].trim()) continue; const e = t.getExtentOfChar(k); g.push([e.x, e.y, e.x + e.width, e.y + e.height]); } return g; });
    out.texts += els.length;
    const tag = t => (t.getAttribute('class') || 'text') + ':' + t.textContent;
    // glyphs of two different text elements never touch or overlap
    for (let a = 0; a < els.length; a++) for (let b = a + 1; b < els.length; b++) {
      if (els[a].closest('svg') !== els[b].closest('svg')) continue;
      const ta = els[a].getCTM(), tb = els[b].getCTM();
      const ga = glyphs[a].map(r => [r[0] + ta.e, r[1] + ta.f, r[2] + ta.e, r[3] + ta.f]), gb = glyphs[b].map(r => [r[0] + tb.e, r[1] + tb.f, r[2] + tb.e, r[3] + tb.f]);
      if (ga.some(p => gb.some(q => Math.min(p[2], q[2]) - Math.max(p[0], q[0]) > 0 && Math.min(p[3], q[3]) - Math.max(p[1], q[1]) > 0))) out.overlap.push([tag(els[a]), tag(els[b])]);
    }
    // half-drawn: every glyph inside its svg
    els.forEach((t, k) => { const m = t.getCTM(); if (glyphs[k].some(r => r[0] + m.e < -.5 || r[2] + m.e > W + .5 || r[1] + m.f < -.5 || r[3] + m.f > H + .5)) out.half.push(tag(t)); });
    // data labels (gap, value, last) never touch a line, connector, marker or bar
    const segs = [], dots = [], rects = [];
    for (const path of svg.querySelectorAll('.fg-actual-line, .fg-forecast-line')) {
      const pts = [...path.getAttribute('d').matchAll(/([ML])([-\d.e]+),([-\d.e]+)/g)];
      for (let k = 1; k < pts.length; k++) if (pts[k][1] === 'L') segs.push([+pts[k-1][2], +pts[k-1][3], +pts[k][2], +pts[k][3]]);
    }
    for (const l of svg.querySelectorAll('line.fg-gap-tick')) segs.push(['x1','y1','x2','y2'].map(a => +l.getAttribute(a)));
    for (const c of svg.querySelectorAll('circle')) dots.push([+c.getAttribute('cx'), +c.getAttribute('cy'), +c.getAttribute('r')]);
    for (const r of svg.querySelectorAll('rect.fg-bar')) { const x = +r.getAttribute('x'), y = +r.getAttribute('y'); rects.push([x, y, x + +r.getAttribute('width'), y + +r.getAttribute('height')]); }
    const segHit = (s, r) => { let t0 = 0, t1 = 1; const dx = s[2]-s[0], dy = s[3]-s[1];
      for (const [p, q] of [[-dx, s[0]-r[0]], [dx, r[2]-s[0]], [-dy, s[1]-r[1]], [dy, r[3]-s[1]]]) { if (p === 0) { if (q < 0) return false; continue; } const v = q / p; if (p < 0) { if (v > t1) return false; if (v > t0) t0 = v; } else { if (v < t0) return false; if (v < t1) t1 = v; } } return t0 <= t1; };
    els.forEach((t, k) => {
      if (!/fg-gaplabel|fg-value|fg-last/.test(t.getAttribute('class') || '')) return;
      for (const r of glyphs[k]) {
        if (segs.some(s => segHit(s, r)) || dots.some(([cx, cy, rr]) => cx + rr > r[0] && cx - rr < r[2] && cy + rr > r[1] && cy - rr < r[3]) ||
            rects.some(b => Math.min(b[2], r[2]) - Math.max(b[0], r[0]) > 0 && Math.min(b[3], r[3]) - Math.max(b[1], r[1]) > 0)) { out.hit.push(tag(t)); break; }
      }
    });
  }
  return out;
}"""


# Fix round 6, item 2: 16 periods with blanks in both series (every 4th Actual from the 2nd, every 5th Forecast from
# the 4th missing); the review found the last-actual label taking the last gap label's spot on wider cards.
BLANKS16 = [dict(category=f"M{i + 1}", actual=(None if i % 4 == 1 else 500 + 60 * ((i * 7) % 11)),
                 forecast=(None if i % 5 == 3 else 520 + 45 * ((i * 3) % 13))) for i in range(16)]


@check("ITEM6R6-blanks-label-last-larger-never-fewer")
def item6r6_blanks_last(page):
    """A 4:3 ladder, 20 px apart, with labelLast on and off. Fix round 12, R12 (rewritten): (i) with Label last on, and
    with it off, a card at least as wide and tall never shows fewer gap labels; (ii) at the same size Label last on shows
    at most 1 gap label fewer than off (the last value takes one label slot; it may cost that one, never 2)."""
    bad, table, worst = [], [], (0, None)
    for d in (50, 75, 100):
        for last in (True, False):
            counts = []
            for w in range(400, 961, 20):
                size = (w, round(w * 3 / 4))
                mount(page, cfg("lines", size, rows=BLANKS16, objects={"comparison": {"labelDensity": d, "labelLast": last}}))
                counts.append((size, len(density_labels(page))))
            table.append((d, last, counts))
            for i in range(len(counts)):
                for j in range(i + 1, len(counts)):
                    if counts[j][1] < counts[i][1]:
                        bad.append((d, last, counts[i], counts[j]))
        on, off = table[-2][2], table[-1][2]
        for (size, a), (_, b) in zip(on, off):
            if b - a > worst[0]:
                worst = (b - a, (d, size, a, b))
            if b - a > 1:
                bad.append((d, "labelLast cost more than 1 gap label", size, a, b))
    for d, last, counts in table:
        print(f"    ITEM6R6 d{d:<3d} last={last!s:5s} {[c for _, c in counts]}")
    print(f"    ITEM6R6 most gap labels Label last costs at one size: {worst[0]} {worst[1]}")
    assert not bad, f"{len(bad)} failing: {bad[:6]}"


@check("ITEM6-glyph-no-overlap-every-size")
def item6_glyphs(page):
    bad, n, texts_seen = [], 0, 0
    for style in STYLES:
        for name, rows in {**SAMPLES, "plateau": PLATEAU}.items():
            for size in DSIZES:
                for d in (0, 50, 100):
                    for mode, page_bg in (("light", "#ffffff"), ("dark", "#15151e")):
                        if style == "rows" and d != 50:
                            continue
                        mount(page, dens(style, size, rows, d, mode, page_bg))
                        r = page.evaluate(GLYPHS)
                        n += 1
                        texts_seen += r["texts"]
                        for kind in ("overlap", "hit", "half", "zero"):
                            if r[kind]:
                                bad.append((style, name, size, d, mode, kind, r[kind][:3]))
    print(f"    ITEM6 glyph check: {n} renders, {texts_seen} text elements, {len(bad)} failing")
    assert not bad, bad[:6]


@check("ITEM6-period-axis-keeps-first-and-last")
def item6_ends(page):
    bad = []
    for style in ("lines", "columns"):
        for name, rows in SAMPLES.items():
            for size in ((720, 400), (1280, 720)):
                mount(page, dens(style, size, rows, 50))
                shown = texts(page, ".fg-period")
                if not shown or shown[0] != rows[0]["category"] or shown[-1] != rows[-1]["category"]:
                    bad.append((style, name, size, shown[:2], shown[-2:]))
    assert not bad, bad


# Item 5 (found by the full catalogue at ca1e76b): ITEM4-period-axis-always used to die only because the forced axis
# pushed the Columns "Forecast" caption out of the plot; item 6 keeps that caption inside, so the mutant survived.
# The rule it breaks is direct: on a short plot the period axis yields before the data area shrinks below 1.5 lines.
ROOM = """() => {
 const pr=document.querySelector('.fg-plot').getBoundingClientRect();
 const pe=[...document.querySelectorAll('.fg-period')].map(e=>e.getBoundingClientRect());
 return {n:pe.length, h:pe.length?pe[0].height:0, room:pe.length?Math.min(...pe.map(r=>r.top))-pr.top:null};
}"""


@check("ITEM5-short-plot-period-axis-yields-to-data")
def item5_room(page):
    from fix2 import NOTICE_PAIRS, MON
    rows = [dict(category=f"{MON[i % 12]} {2025 + i // 12}", actual=a, forecast=f) for i, (a, f) in enumerate(NOTICE_PAIRS)]
    bad, n, drawn = [], 0, 0
    for style in ("lines", "columns"):
        for h in range(110, 260, 10):
            mount(page, cfg(style, (200, h), rows=rows, objects={"titleSettings": {"showTitle": True, "titleText": "Net migration versus forecast by month"}}))
            r = page.evaluate(ROOM)
            n += 1
            drawn += bool(r["n"])
            if r["n"] and r["room"] < 1.5 * r["h"]:
                bad.append((style, (200, h), "data room", round(r["room"], 1), "label height", round(r["h"], 1)))
    print(f"    ITEM5 short plots: {n} renders, period axis drawn on {drawn}, {len(bad)} with under 1.5 label heights of data room")
    assert drawn and not bad, bad[:6]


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
    print(f"FIX4 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
