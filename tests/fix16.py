"""Card #1190 (Neil 2026-12-11), in Chromium: the legend at Bottom sits under the main chart's period axis and above the
staffing strip, and the strip's key has a position (Top, Bottom, Off).

    python3 -B tests/fix16.py                       # the checks, on tests/out/bundle (or $FG_OUT)
    python3 -B tests/fix16.py --control BASE_BUNDLE # byte identity against BASE_BUNDLE (1.0.0.7) per scenario

Control scenarios (3 styles x 4 themes x 5 sizes each, document body compared byte for byte):
  default          nothing saved                                   must be identical
  strip            strip on, no legend position, no key position  must be identical
  strip-key-top    strip on, keyPosition "top" saved               must be identical (the base ignores the property)
  bottom-nostrip   legend Bottom, strip off                        must be identical
  bottom-strip     legend Bottom, strip on                         may differ: the only changed case; listed
FAIL <name>: <detail> per failure; exit 1 on any FAIL, 2 on a harness error.
"""
import sys
from playwright.sync_api import sync_playwright
from harness_page import page_html, bundle_path
from browser import SIZES, ROOT, GLYPHS
from g2 import check, q, text, render
from g4 import with_staff
import g2

STYLES = ("lines", "columns", "rows")
THEMES = ("light", "dark", "neon", "hc")
STRIP = {"staffing": {"show": True}}
SCENARIOS = {
    "default": (None, None),
    "strip": (STRIP, True),
    "strip-key-top": ({"staffing": {"show": True, "keyPosition": "top"}}, True),
    "bottom-nostrip": ({"legend": {"position": "bottom"}}, True),
    "bottom-strip": ({"legend": {"position": "bottom"}, "staffing": {"show": True}}, True),
}
MAY_DIFFER = {"bottom-strip"}

# Boxes, in page coordinates, of the parts the checks compare.
GEOM = """(() => {
  const box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const all = s => [...document.querySelectorAll(s)];
  const lg = document.querySelector('.fg-legend'), st = document.querySelector('.fg-strip');
  const root = document.querySelector('.fg-content') || document.body.firstElementChild;
  return {
    legend: lg ? box(lg) : null, legendInPlot: !!(lg && lg.closest('.fg-plot')),
    keys: all('.fg-legend .fg-key').map(box),
    periods: all('.fg-plot > svg:not(.fg-strip) .fg-period').map(box),
    chart: (() => { const c = document.querySelector('.fg-plot > svg:not(.fg-strip)'); return c ? box(c) : null; })(),
    strip: st ? box(st) : null,
    stripBars: all('.fg-strip-on, .fg-strip-off').map(box),
    stripTitle: all('.fg-strip-title').map(box),
    stripKey: all('.fg-strip-key').map(box),
    stripKeyText: all('.fg-strip-key-text').map(e => e.textContent),
    root: root ? box(root) : null
  };
})()"""


def geom(page):
    return q(page, GEOM)


def bottom_strip_checks(page):
    # Lines and Columns at a large card: the legend is drawn, under the period labels and above the strip.
    for style in ("lines", "columns"):
        for theme in ("light", "dark"):
            render(page, style=style, theme=theme, rows=with_staff(), size=(1200, 700), objects=SCENARIOS["bottom-strip"][0])
            g = geom(page)
            ok = g["legend"] and g["strip"] and g["periods"]
            check(f"B1-{style}-{theme}-legend-and-strip-drawn", bool(ok), g)
            if not ok:
                continue
            axis_bottom = max(b[3] for b in g["periods"])
            check(f"B1-{style}-{theme}-legend-top-at-or-below-x-axis-labels", g["legend"][1] >= axis_bottom - .5, (g["legend"], axis_bottom))
            check(f"B1-{style}-{theme}-legend-bottom-at-or-above-strip-top", g["legend"][3] <= g["strip"][1] + .5, (g["legend"], g["strip"]))
            check(f"B1-{style}-{theme}-legend-in-plot-between-chart-and-strip", g["legendInPlot"] and g["chart"][3] <= g["legend"][1] + .5, g)
            keys_inside = all(g["legend"][1] - .5 <= k[1] and k[3] <= g["legend"][3] + .5 for k in g["keys"])
            check(f"B1-{style}-{theme}-legend-keys-inside-their-room", keys_inside and len(g["keys"]) == 2, (g["keys"], g["legend"]))
            check(f"B1-{style}-{theme}-no-text-overlap", q(page, GLYPHS) == [], q(page, GLYPHS)[:3])
    # Strip on, legend Top: the legend stays at the top, outside the plot (the 1.0.0.7 place).
    render(page, style="lines", rows=with_staff(), size=(1200, 700), objects=STRIP)
    g = geom(page)
    check("B2-legend-top-unchanged-above-the-plot", g["legend"] and not g["legendInPlot"] and g["legend"][3] <= g["chart"][1] + .5, g)
    # Legend Bottom with no strip: under the plot, outside it (the 1.0.0.7 place).
    render(page, style="lines", rows=with_staff(), size=(1200, 700), objects=SCENARIOS["bottom-nostrip"][0])
    g = geom(page)
    check("B3-legend-bottom-without-strip-stays-under-the-plot", g["legend"] and not g["legendInPlot"] and g["legend"][1] >= g["chart"][3] - .5, g)


def key_checks(page):
    for style in ("lines", "columns"):
        render(page, style=style, rows=with_staff(), size=(1200, 700), objects={"staffing": {"show": True, "keyPosition": "bottom"}})
        g = geom(page)
        check(f"K1-{style}-bottom-key-lists-bound-series", g["stripKeyText"] == ["On queue", "Off queue", "Scheduled"], g["stripKeyText"])
        bars_bottom = max(b[3] for b in g["stripBars"]) if g["stripBars"] else None
        below = bars_bottom is not None and all(k[1] >= bars_bottom - .5 and k[3] <= g["strip"][3] + .5 for k in g["stripKey"])
        check(f"K1-{style}-bottom-key-under-the-bars-inside-the-strip", below and len(g["stripKey"]) == 3, (g["stripKey"], bars_bottom, g["strip"]))
        check(f"K1-{style}-bottom-title-still-drawn", len(g["stripTitle"]) == 1, g["stripTitle"])
        check(f"K1-{style}-bottom-no-text-overlap", q(page, GLYPHS) == [], q(page, GLYPHS)[:3])
        render(page, style=style, rows=with_staff(), size=(1200, 700), objects={"staffing": {"show": True, "keyPosition": "off"}})
        g = geom(page)
        check(f"K2-{style}-off-no-key", g["stripKey"] == [] and g["stripKeyText"] == [], g["stripKeyText"])
        check(f"K2-{style}-off-title-and-bars-drawn", len(g["stripTitle"]) == 1 and len(g["stripBars"]) > 0, g)
        # Bottom key with the legend at Bottom too: legend above the strip, key under the bars.
        render(page, style=style, rows=with_staff(), size=(1200, 700),
               objects={"legend": {"position": "bottom"}, "staffing": {"show": True, "keyPosition": "bottom"}})
        g = geom(page)
        check(f"K3-{style}-legend-bottom-and-key-bottom", g["legend"] and g["legend"][3] <= g["strip"][1] + .5 and len(g["stripKey"]) == 3
              and q(page, GLYPHS) == [], (g["legend"], g["strip"], q(page, GLYPHS)[:3]))


def small_checks(page):
    """Small cards: wherever the legend and the strip are both drawn the order holds; nothing overlaps and nothing is
    drawn past the card, for every key position."""
    sizes = [(300, 200), (440, 300), (480, 320), (520, 360), (640, 420)]
    bad, both = [], 0
    for style in ("lines", "columns"):
        for size in sizes:
            for key in ("top", "bottom", "off"):
                render(page, style=style, rows=with_staff(), size=size,
                       objects={"legend": {"position": "bottom"}, "staffing": {"show": True, "keyPosition": key}})
                g = geom(page)
                glyphs = q(page, GLYPHS)
                if glyphs:
                    bad.append((style, size, key, "overlap", glyphs[:2]))
                if g["legend"] and g["strip"]:
                    both += 1
                    if not (g["legend"][3] <= g["strip"][1] + .5 and (not g["periods"] or g["legend"][1] >= max(b[3] for b in g["periods"]) - .5)):
                        bad.append((style, size, key, "order", g["legend"], g["strip"]))
                for part in ("legend", "strip", "chart"):
                    b = g[part]
                    if b and (b[2] > size[0] + .5 or b[3] > size[1] + .5):
                        bad.append((style, size, key, f"{part}-past-card", b))
    print(f"  small: renders {2 * len(sizes) * 3}; legend and strip both drawn {both}", flush=True)
    check("S1-small-cards-order-no-overlap-inside-card", not bad, bad[:4])
    check("S1-small-cards-some-draw-both", both > 0, both)


def control(page, base):
    renders, svgs = {}, {}
    for tag, bundle in (("base", base), ("new", bundle_path())):
        page.set_content(page_html()); page.add_script_tag(path=bundle); page.add_script_tag(path=str(ROOT / "tests/host.js"))
        for name, (objects, staffed) in SCENARIOS.items():
            for style in STYLES:
                for theme in THEMES:
                    for size in SIZES:
                        render(page, style=style, theme=theme, size=size, objects=objects, rows=with_staff() if staffed else None)
                        renders.setdefault((name, style, theme, size), {})[tag] = q(page, "document.body.innerHTML")
                        if name in MAY_DIFFER:
                            svgs.setdefault((name, style, theme, size), {})[tag] = q(page, "[...document.querySelectorAll('.fg-plot > svg')].map(e => e.outerHTML)")
    failing = 0
    for name in SCENARIOS:
        keys = [k for k in renders if k[0] == name]
        diff = [k[1:] for k in keys if renders[k]["base"] != renders[k]["new"]]
        print(f"CONTROL {name}: {len(keys) - len(diff)} identical, {len(diff)} differ, of {len(keys)}", flush=True)
        for d in diff:
            print(f"  CHANGED {name} {d}", flush=True)
        if diff and name not in MAY_DIFFER:
            failing += len(diff)
    # A changed render moves the legend only: the chart svg and the strip svg are byte-identical to the base.
    moved = [k for k in svgs if renders[k]["base"] != renders[k]["new"]]
    svg_diff = [k[1:] for k in moved if svgs[k]["base"] != svgs[k]["new"]]
    print(f"CONTROL changed renders whose chart and strip svgs are byte-identical: {len(moved) - len(svg_diff)} of {len(moved)}", flush=True)
    for d in svg_diff:
        print(f"  SVG-CHANGED {d}", flush=True)
    failing += len(svg_diff)
    print(f"CONTROL unexpected differences {failing}", flush=True)
    return failing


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
        for fn in (bottom_strip_checks, key_checks, small_checks):
            fn(page)
        check("no-page-errors", not errors, errors[:3])
    print(f"FIX16 {g2.CHECKS - len(g2.FAILS)}/{g2.CHECKS} checks passed; 0 harness errors")
    return 1 if g2.FAILS else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print(f"ERROR harness: {e!r}")
        sys.exit(2)
