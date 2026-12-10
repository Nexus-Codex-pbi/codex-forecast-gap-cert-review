"""Card #1184 G4 (new optional roles), in Chromium: event notes (pins, pins and a list), shift bands, staffing strip.

Each check renders through the mock host and reads the DOM. FAIL <name>: <detail> per failure; exit 1 on any FAIL, 2 on a
harness error.

Control (`--control BASE_BUNDLE`): with every new field empty, the whole visual (document body) of every default render
(3 styles x 4 themes x 5 sizes) must be byte-identical to BASE_BUNDLE (the G3 commit), and one screenshot per style must be
pixel-identical. The same holds for the new bundle with the new fields bound but blank on every row.
"""
import sys
from playwright.sync_api import sync_playwright
from harness_page import page_html, bundle_path
from browser import SIZES, ROWS, ROOT, GLYPHS
from g2 import check, q, text, attrs, render
import g2

ALL = "document.querySelectorAll"
NOTES = {2: ("Outage", "Phones down 40 min"), 5: (None, "Campaign launch"), 8: ("Holiday", "Public holiday")}
SHIFTS = ["Day", "Day", "Day", "Night", "Night", "Day", "Day", "Night", "Night", "Night"]


def with_events(rows=None):
    out = []
    for i, r in enumerate(rows or ROWS):
        r = dict(r)
        if i in NOTES:
            t, n = NOTES[i]
            r["eventNote"] = n
            if t:
                r["eventType"] = t
        else:
            r["eventNote"] = None
        out.append(r)
    return out


def with_shifts(rows=None):
    return [{**r, "shift": SHIFTS[i % len(SHIFTS)]} for i, r in enumerate(rows or ROWS)]


def with_staff(rows=None):
    return [{**r, "onQueue": 10 + i, "offQueue": 3 + i % 3, "scheduled": 14 + (i % 4), "staffStatus": "Short" if i == 4 else "OK"}
            for i, r in enumerate(rows or ROWS)]


def blank_fields(rows=None):
    keys = ("eventNote", "eventType", "shift", "onQueue", "offQueue", "scheduled", "staffStatus")
    return [{**r, **{k: None for k in keys}} for r in (rows or ROWS)]


PIN_HITS = """(()=>{const pins=[...document.querySelectorAll('.fg-pin circle')].map(c=>c.getBoundingClientRect());
 const labs=[...document.querySelectorAll('.fg-gaplabel,.fg-value,.fg-last,.fg-period,.fg-tick,.fg-shift-name')].map(t=>t.getBoundingClientRect());
 const hit=(a,b)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>0.5&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>0.5;
 let n=0;for(let i=0;i<pins.length;i++){for(const l of labs)if(hit(pins[i],l))n++;for(let j=i+1;j<pins.length;j++)if(hit(pins[i],pins[j]))n++;}return n})()"""


def event_checks(page):
    for style in ("lines", "columns"):
        render(page, style=style, rows=with_events(), size=(1200, 700))
        n = q(page, f"{ALL}('.fg-pin').length")
        check(f"events-{style}-a-pin-per-note-on-a-large-card", n == 3, n)
        titles = text(page, ".fg-pin title")
        check(f"events-{style}-pin-tooltip-has-type-and-note", any("Outage: Phones down 40 min" in t for t in titles), titles)
        check(f"events-{style}-pins-clear-of-labels-and-each-other", q(page, PIN_HITS) == 0, q(page, PIN_HITS))
        check(f"events-{style}-no-text-overlap", q(page, GLYPHS) == [], q(page, GLYPHS)[:3])
        rows_of = attrs(page, ".fg-pin", "data-row")
        check(f"events-{style}-pin-bound-to-its-period", sorted(rows_of) == ["2", "5", "8"], rows_of)
        check(f"events-{style}-pins-default-unnumbered", q(page, f"{ALL}('.fg-pin-n').length") == 0 and q(page, f"{ALL}('.fg-events').length") == 0)
        render(page, style=style, rows=with_events(), size=(1200, 700), objects={"events": {"style": "list"}})
        items = text(page, ".fg-event")
        check(f"events-{style}-list-numbered-in-date-order", items[:3] == ["1. 03: Outage: Phones down 40 min", "2. 06: Campaign launch", "3. 09: Holiday: Public holiday"], items)
        check(f"events-{style}-list-pins-numbered", text(page, ".fg-pin-n") == ["1", "2", "3"] or sorted(text(page, ".fg-pin-n")) == ["1", "2", "3"], text(page, ".fg-pin-n"))
        check(f"events-{style}-list-no-text-overlap", q(page, GLYPHS) == [], q(page, GLYPHS)[:3])
        render(page, style=style, rows=with_events(), size=(1200, 700), objects={"events": {"show": False}})
        check(f"events-{style}-off-round-trip", q(page, f"{ALL}('.fg-pin').length") == 0)
    # A small card keeps every label it had; pins that have no room are left out, never drawn over a label.
    for size in SIZES:
        render(page, rows=with_events(), size=size)
        check(f"events-pins-clear-at-{size[0]}x{size[1]}", q(page, PIN_HITS) == 0 and q(page, GLYPHS) == [], (q(page, PIN_HITS), q(page, GLYPHS)[:2]))
    render(page, style="rows", rows=with_events())
    check("events-rows-style-draws-no-pins", q(page, f"{ALL}('.fg-pin').length") == 0)


def shift_checks(page):
    render(page, rows=with_shifts(), size=(1200, 700))
    bands = attrs(page, "rect.fg-shift", "data-band")
    check("shift-one-band-per-run", bands == ["Day", "Night", "Day", "Night"], bands)
    check("shift-default-transparency-88", set(attrs(page, "rect.fg-shift", "fill-opacity")) == {"0.12"}, attrs(page, "rect.fg-shift", "fill-opacity"))
    fills = attrs(page, "rect.fg-shift", "fill")
    check("shift-names-alternate-colours", fills[0] == fills[2] and fills[1] == fills[3] and fills[0] != fills[1], fills)
    order = q(page, "[...document.querySelector('.fg-plot svg').children].map(e=>e.getAttribute('class')||e.tagName)")
    first_band = next(i for i, c in enumerate(order) if c == "fg-shift")
    first_grid = next((i for i, c in enumerate(order) if c and "fg-grid" in c), 10 ** 6)
    first_mark = next((i for i, c in enumerate(order) if c and ("line" in c or "fg-marks" in c or "polygon" in c.lower())), 10 ** 6)
    check("shift-bands-behind-gridlines-and-marks", first_band < first_grid and first_band < first_mark, order[:8])
    names = text(page, ".fg-shift-name")
    check("shift-names-drawn", names and set(names) <= {"Day", "Night"}, names)
    check("shift-no-text-overlap", q(page, GLYPHS) == [], q(page, GLYPHS)[:3])
    render(page, rows=with_shifts(), size=(1200, 700), objects={"shiftBands": {"transparency": 0, "color1": {"solid": {"color": "#112233"}}}})
    check("shift-transparency-0", set(attrs(page, "rect.fg-shift", "fill-opacity")) == {"1"} and "#112233" in attrs(page, "rect.fg-shift", "fill"),
          (attrs(page, "rect.fg-shift", "fill-opacity"), attrs(page, "rect.fg-shift", "fill")))
    render(page, rows=with_shifts(), size=(1200, 700), objects={"shiftBands": {"transparency": 100}})
    check("shift-transparency-100-draws-nothing", q(page, f"{ALL}('rect.fg-shift').length") == 0)
    render(page, rows=with_shifts(), size=(1200, 700), objects={"shiftBands": {"show": False}})
    check("shift-off-round-trip", q(page, f"{ALL}('rect.fg-shift').length") == 0 and q(page, f"{ALL}('.fg-shift-name').length") == 0)
    render(page, rows=with_shifts(), size=(1200, 700), objects={"shiftBands": {"showLabels": False}})
    check("shift-names-off", q(page, f"{ALL}('.fg-shift-name').length") == 0 and q(page, f"{ALL}('rect.fg-shift').length") == 4)
    render(page, rows=with_shifts(), theme="hc")
    check("shift-hc-no-tint", q(page, f"{ALL}('rect.fg-shift').length") == 0)


def strip_checks(page):
    render(page, rows=with_staff(), size=(1200, 700))
    check("strip-off-by-default-even-with-fields", q(page, f"{ALL}('.fg-strip').length") == 0)
    render(page, rows=with_staff(), size=(1200, 700), objects={"staffing": {"show": True}})
    d = q(page, """(()=>{const p=document.querySelector('.fg-plot'),s=[...p.querySelectorAll(':scope > svg')];
        return {n:s.length,h:s.map(x=>+x.getAttribute('height')),box:p.clientHeight,strip:s[1]?.getAttribute('class')}})()""")
    check("strip-drawn-under-chart", d["n"] == 2 and d["strip"] == "fg-strip", d)
    check("strip-default-height-22pct", d["n"] == 2 and d["h"][1] == round(d["box"] * .22) and d["h"][0] + d["h"][1] == d["box"], d)
    check("strip-bars", q(page, f"{ALL}('.fg-strip-on').length") == len(ROWS) and q(page, f"{ALL}('.fg-strip-off').length") == len(ROWS))
    check("strip-scheduled-line", q(page, f"{ALL}('.fg-strip-sched').length") == 1)
    ticks = text(page, ".fg-strip-tick")
    check("strip-own-axis", "0" in ticks and len(ticks) == 2, ticks)
    tip = text(page, ".fg-strip-period title")
    check("strip-status-in-tooltip", any("Status Short" in t and "On queue 14" in t for t in tip), tip[4:5])
    check("strip-no-text-overlap", q(page, GLYPHS) == [], q(page, GLYPHS)[:3])
    bars = q(page, """(()=>{const r=[...document.querySelectorAll('.fg-strip-on')].map(e=>[+e.getAttribute('x'),+e.getAttribute('width')]);
        const b=document.querySelector('.fg-strip-base');return {r,l:+b.getAttribute('x1'),R:+b.getAttribute('x2')}})()""")
    ws = [w for _, w in bars["r"]]
    check("strip-end-bars-full-width-inside-plot", len(set(ws)) == 1 and all(bars["l"] - 1e-6 <= x and x + w <= bars["R"] + 1e-6 for x, w in bars["r"]),
          {"widths": sorted(set(ws)), "first": bars["r"][:1], "last": bars["r"][-1:], "plot": [bars["l"], bars["R"]]})
    keys = text(page, ".fg-strip-key-text")
    check("strip-key-lists-bound-series", keys == ["On queue", "Off queue", "Scheduled"], keys)
    render(page, rows=[{k: v for k, v in r.items() if k not in ("offQueue", "scheduled", "staffStatus")} for r in with_staff()],
           size=(1200, 700), objects={"staffing": {"show": True}})
    keys = text(page, ".fg-strip-key-text")
    check("strip-key-omits-empty-wells", keys == ["On queue"], keys)
    render(page, rows=with_staff(), size=(1200, 700), objects={"staffing": {"show": True}})
    xs_main = q(page, "[...document.querySelectorAll('.fg-plot > svg:first-of-type .fg-period')].length")
    check("strip-keeps-period-axis-on-large-card", xs_main > 0, xs_main)
    render(page, rows=with_staff(), size=(1200, 700), objects={"staffing": {"show": True, "height": 40}})
    d2 = q(page, "+document.querySelector('.fg-strip').getAttribute('height')")
    check("strip-height-saved", d2 == round(q(page, "document.querySelector('.fg-plot').clientHeight") * .4), d2)
    render(page, size=(1200, 700), objects={"staffing": {"show": True}})
    check("strip-on-without-fields-draws-nothing", q(page, f"{ALL}('.fg-strip').length") == 0)
    render(page, rows=with_staff(), size=(300, 200), objects={"staffing": {"show": True}})
    check("strip-small-card-gives-way", q(page, f"{ALL}('.fg-strip').length") == 0 or q(page, GLYPHS) == [], q(page, GLYPHS)[:2])


def all_on_checks(page):
    rows = with_staff(with_shifts(with_events()))
    for theme in ("light", "dark", "neon"):
        render(page, rows=rows, theme=theme, size=(1200, 700), objects={"staffing": {"show": True}, "events": {"style": "list"}, "comparison": {"labelPosition": "along"}})
        check(f"all-on-{theme}-drawn", q(page, f"{ALL}('.fg-pin').length") > 0 and q(page, f"{ALL}('rect.fg-shift').length") == 4 and q(page, f"{ALL}('.fg-strip').length") == 1)
        check(f"all-on-{theme}-no-text-overlap", q(page, GLYPHS) == [], q(page, GLYPHS)[:3])
        check(f"all-on-{theme}-pins-clear", q(page, PIN_HITS) == 0, q(page, PIN_HITS))


def blank_control(page):
    """New bundle: fields bound but blank on every row renders exactly as fields absent."""
    diff = 0
    for style in ("lines", "columns", "rows"):
        for theme in ("light", "dark", "neon", "hc"):
            for size in SIZES:
                render(page, style=style, theme=theme, size=size)
                a = q(page, "document.body.innerHTML")
                render(page, style=style, theme=theme, size=size, rows=blank_fields())
                if a != q(page, "document.body.innerHTML"):
                    diff += 1
                    print(f"BLANK-DIFF {style} {theme} {size}", flush=True)
    check("blank-fields-render-as-absent-60", diff == 0, diff)


def control(page, base):
    same = diff = 0
    renders, shots = {}, {}
    for tag, bundle in (("base", base), ("new", bundle_path())):
        page.set_content(page_html()); page.add_script_tag(path=bundle); page.add_script_tag(path=str(ROOT / "tests/host.js"))
        for style in ("lines", "columns", "rows"):
            for theme in ("light", "dark", "neon", "hc"):
                for size in SIZES:
                    render(page, style=style, theme=theme, size=size)
                    renders.setdefault((style, theme, size), {})[tag] = q(page, "document.body.innerHTML")
            render(page, style=style, size=(720, 400))
            shots.setdefault(style, {})[tag] = page.screenshot(clip={"x": 0, "y": 0, "width": 720, "height": 400})
    for key, r in renders.items():
        if r["base"] == r["new"]:
            same += 1
        else:
            diff += 1
            print(f"CONTROL-DIFF {key}", flush=True)
    px = sum(1 for s in shots.values() if s["base"] == s["new"])
    print(f"CONTROL {same} identical renders, {diff} differ, of {same + diff}; screenshots byte-identical {px} of {len(shots)}", flush=True)
    return diff + (len(shots) - px)


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1250, "height": 750}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        if "--control" in sys.argv:
            return 1 if control(page, sys.argv[sys.argv.index("--control") + 1]) else 0
        page.set_content(page_html())
        page.add_script_tag(path=bundle_path())
        page.add_script_tag(path=str(ROOT / "tests/host.js"))
        for fn in (event_checks, shift_checks, strip_checks, all_on_checks, blank_control):
            fn(page)
        check("no-page-errors", not errors, errors[:3])
    print(f"G4 {g2.CHECKS - len(g2.FAILS)}/{g2.CHECKS} checks passed; 0 harness errors")
    return 1 if g2.FAILS else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print(f"ERROR harness: {e!r}")
        sys.exit(2)
