"""Card #1184 G2 (Neil's list, 2026-12-10) and the area-fill scope addition, in Chromium.

Each check renders the visual through the mock host with saved objects and reads the DOM. A check that fails prints
FAIL <name>: <detail>. Exit 1 on any FAIL, 2 on a harness error.

Control (`--control BASE_BUNDLE`): the plot svg of every default render (3 styles x 4 themes x 5 sizes) is compared with
the same render from BASE_BUNDLE (1.0.0.1). The summary's text changes by design (Avg. forecast error, Forecast ran high
by); the plot must not, except where the longer headline costs the plot height. Every difference is printed.
"""
import json
import re
import sys
from fractions import Fraction as Fr
from playwright.sync_api import sync_playwright
from harness_page import page_html, bundle_path
from browser import config, mount, GLYPHS, ROWS, PAIRS, SIZES, ROOT

FAILS = []
CHECKS = 0


def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILS.append(name)
        print(f"FAIL {name}: {detail}", flush=True)


def q(page, js):
    return page.evaluate(js)


def text(page, sel):
    return q(page, f"Array.from(document.querySelectorAll({json.dumps(sel)})).map(e=>e.textContent)")


def attrs(page, sel, name):
    return q(page, f"Array.from(document.querySelectorAll({json.dumps(sel)})).map(e=>e.getAttribute({json.dumps(name)}))")


def render(page, style="lines", objects=None, size=(720, 400), theme="light", rows=None, strings=None):
    c = config(style, theme, size, rows, objects)
    if strings is not None:
        c["strings"] = strings
    mount(page, c)


def svg(page):
    return q(page, "document.querySelector('.fg-plot svg')?.outerHTML ?? ''")


def overlaps(page):
    return q(page, GLYPHS)


def wape_expected():
    num = sum(abs(Fr(a) - Fr(f)) for a, f in PAIRS if a is not None and f is not None)
    den = sum(abs(Fr(a)) for a, f in PAIRS if a is not None and f is not None)
    return float(num / den * 100)


def summary_checks(page):
    render(page)
    lead = text(page, ".fg-lead-value")
    check("headline-label", lead and lead[0].startswith("Avg. forecast error "), lead)
    tip = attrs(page, ".fg-lead-value", "title")
    check("headline-tooltip-names-MAPE", tip and tip[0].split("\n")[0] == lead[0] and tip[0].split("\n")[1].startswith("MAPE: mean absolute percentage error"), tip)
    bias = text(page, ".fg-bias")
    check("bias-label", bias and re.match(r"^Forecast ran (high|low) by \d", bias[0]) is not None, bias)
    render(page, objects={"summary": {"metric": "wape"}})
    lead = text(page, ".fg-lead-value")
    want = f"{wape_expected():.1f}".removesuffix(".0") + "%"  # percentFn(1): up to one decimal, a trailing .0 dropped
    check("wape-headline", lead and lead[0] == f"Weighted forecast error {want}", f"{lead} want {want}")
    check("wape-tooltip", (attrs(page, ".fg-lead-value", "title") or [""])[0].split("\n")[-1].startswith("WAPE:"))
    render(page, style="columns")
    labels = text(page, ".fg-metric-label")
    check("scorecard-labels", labels[:1] == ["Avg. forecast error"] and any(l.startswith("Forecast ran") for l in labels), labels)
    render(page, objects={"summary": {"headlineFontSize": 20, "headlineFontFamily": "Georgia, serif", "headlineBold": False,
                                      "headlineColor": {"solid": {"color": "#aa2200"}}, "subFontSize": 13, "subColor": {"solid": {"color": "#0044aa"}}}})
    st = q(page, "(()=>{const e=document.querySelector('.fg-lead-value'),s=getComputedStyle(e),b=getComputedStyle(document.querySelector('.fg-sub'));"
                 "return [s.fontSize,s.fontFamily,s.fontWeight,s.color,b.fontSize,b.color]})()")
    check("summary-fonts-applied", st == ["20px", "Georgia, serif", "400", "rgb(170, 34, 0)", "13px", "rgb(0, 68, 170)"], st)
    render(page)
    st = q(page, "(()=>{const e=document.querySelector('.fg-lead-value');return [e.style.fontSize,e.style.fontFamily,e.style.color]})()")
    check("summary-defaults-leave-css-alone", st == ["", "", ""], st)


def accuracy_checks(page):
    """Fix round (card #1184, Lyra's spec): Show as Error | Accuracy. Display only, Error by default."""
    def rows(pairs):
        return [dict(category=f"{i+1:02d}", actual=a, forecast=f) for i, (a, f) in enumerate(pairs)]
    acc = {"summary": {"showAs": "accuracy"}}
    # 12% WAPE: sum |A - F| = 24 over sum |A| = 200.
    render(page, rows=rows([(100, 112), (100, 112)]), objects={"summary": {"metric": "wape", "showAs": "accuracy"}})
    lead, tip = text(page, ".fg-lead-value"), attrs(page, ".fg-lead-value", "title")
    check("accuracy-wape-12-shows-88", lead == ["Weighted forecast accuracy 88%"], lead)
    check("accuracy-tooltip-gives-the-error", tip and "WAPE 12%" in tip[0] and tip[0].split("\n")[-1].startswith("WAPE:"), tip)
    # 140% error: accuracy floors at 0% and the tooltip gives the real 140%.
    render(page, rows=rows([(10, 24), (10, 24)]), objects=acc)
    lead, tip = text(page, ".fg-lead-value"), attrs(page, ".fg-lead-value", "title")
    check("accuracy-140-floors-at-0", lead == ["Avg. forecast accuracy 0%"], lead)
    check("accuracy-floor-tooltip-shows-140", tip and "MAPE is 140%, above 100%" in tip[0], tip)
    # Error not computable (every actual is 0: MAPE and WAPE are undefined): Unavailable; accuracy is blank, never 0%.
    # (With no complete pair at all the visual shows its own "No complete numeric Actual / Forecast pairs." state.)
    render(page, rows=rows([(0, 5), (0, 7)]), objects=acc)
    lead, tip = text(page, ".fg-lead-value"), attrs(page, ".fg-lead-value", "title")
    check("accuracy-no-data-blank", lead == ["Avg. forecast accuracy"] and "0%" not in lead[0], lead)
    check("accuracy-no-data-tooltip-says-why", tip and "cannot be computed" in tip[0], tip)
    render(page, rows=rows([(0, 5), (0, 7)]))
    check("error-no-data-unchanged", text(page, ".fg-lead-value") == ["Avg. forecast error Unavailable"], text(page, ".fg-lead-value"))
    # Compact: the short label.
    render(page, rows=rows([(100, 112), (100, 112)]), objects=acc, size=(200, 150))
    lead = text(page, ".fg-lead-value")
    check("accuracy-compact-short-label", q(page, "!!document.querySelector('.fg-compact')") and lead == ["Accuracy 88%"], lead)
    # Columns scorecard tile and the default (Error) unchanged.
    render(page, rows=rows([(100, 112), (100, 112)]), objects=acc, style="columns")
    check("accuracy-scorecard-tile", text(page, ".fg-metric-label")[:1] == ["Avg. forecast accuracy"] and text(page, ".fg-metric-value")[:1] == ["88%"],
          [text(page, ".fg-metric-label")[:1], text(page, ".fg-metric-value")[:1]])
    render(page, rows=rows([(100, 112), (100, 112)]))
    d0 = q(page, "document.querySelector('#host').innerHTML")
    render(page, rows=rows([(100, 112), (100, 112)]), objects={"summary": {"showAs": "error"}})
    check("show-as-error-is-the-default", q(page, "document.querySelector('#host').innerHTML") == d0 and text(page, ".fg-lead-value") == ["Avg. forecast error 12%"],
          text(page, ".fg-lead-value"))


def lines_checks(page):
    render(page, objects={"lines": {"actualWidth": 4, "forecastWidth": 3, "forecastStyle": "dotted"}})
    check("actual-width", attrs(page, ".fg-actual-line", "stroke-width") == ["4"])
    check("forecast-width-dotted", attrs(page, ".fg-forecast-line", "stroke-width") == ["3"] and attrs(page, ".fg-forecast-line", "stroke-dasharray") == ["1.5 3"])
    render(page, objects={"lines": {"forecastStyle": "solid"}})
    check("forecast-solid", attrs(page, ".fg-forecast-line", "stroke-dasharray") == ["none"])
    n = len(ROWS)
    render(page, objects={"lines": {"actualMarkers": "on", "forecastMarkers": "on", "markerShape": "square", "markerSize": 5}})
    sq = q(page, "document.querySelectorAll('.fg-plot rect.fg-forecast-dot').length")
    check("forecast-markers-on-square", sq == sum(1 for a, f in PAIRS if f is not None), sq)
    render(page, objects={"lines": {"actualMarkers": "off"}})
    dots = q(page, "document.querySelectorAll('.fg-plot g[role=button] > circle:not(.fg-forecast-dot):not(.fg-last-dot)').length")
    check("actual-markers-off", dots == 0, dots)
    render(page)
    dots = q(page, "document.querySelectorAll('.fg-plot g[role=button] > circle:not(.fg-forecast-dot):not(.fg-last-dot)').length")
    check("actual-markers-auto-sparse", dots == sum(1 for a, f in PAIRS if a is not None), f"{dots} of {n}")
    render(page, objects={"lines": {"gapTransparency": 0}})
    check("gap-transparency-0", set(attrs(page, ".fg-shade", "fill-opacity")) == {"1"})
    render(page, objects={"lines": {"gapTransparency": 100}})
    check("gap-transparency-100", set(attrs(page, ".fg-shade", "fill-opacity")) == {"0"})


def area_checks(page):
    render(page)
    check("area-default-off", q(page, "document.querySelectorAll('.fg-area').length") == 0)
    on = {"lines": {"actualArea": True, "forecastArea": True}}
    render(page, objects=on)
    order = q(page, "Array.from(document.querySelectorAll('.fg-plot svg polygon')).map(e=>e.getAttribute('class'))")
    first_shade = next((i for i, c in enumerate(order) if c == "fg-shade"), -1)
    last_area = max((i for i, c in enumerate(order) if c and "fg-area" in c), default=-1)
    check("area-under-gap-shading", last_area >= 0 and first_shade > last_area, order[:6])
    check("area-default-transparency-80", set(attrs(page, ".fg-area", "fill-opacity")) == {"0.2"}, attrs(page, ".fg-area", "fill-opacity"))
    render(page, objects={"lines": {"actualArea": True, "actualAreaTransparency": 0}})
    check("area-transparency-0", attrs(page, ".fg-actual-area", "fill-opacity") == ["1"] * len(attrs(page, ".fg-actual-area", "fill-opacity")) and attrs(page, ".fg-actual-area", "fill-opacity"))
    render(page, objects={"lines": {"actualArea": True, "actualAreaTransparency": 100}})
    check("area-transparency-100-draws-nothing", q(page, "document.querySelectorAll('.fg-area').length") == 0)
    render(page, objects={"lines": {"actualArea": True, "actualAreaGradient": True, "actualAreaColor": {"solid": {"color": "#00aa55"}}}})
    fill = attrs(page, ".fg-actual-area", "fill")
    stops = attrs(page, ".fg-plot linearGradient stop", "stop-color")
    check("area-gradient-and-colour", fill and fill[0].startswith("url(#fg-area-") and stops == ["#00aa55", "#00aa55"], (fill, stops))
    render(page, objects={**on, "lines": {**on["lines"], "gapTransparency": 50}})
    check("area-and-gap-both-on", q(page, "document.querySelectorAll('.fg-area').length") > 0 and set(attrs(page, ".fg-shade", "fill-opacity")) == {"0.5"})


def axis_checks(page):
    for style in ("lines", "columns"):
        render(page, style=style, objects={"xAxis": {"show": False}})
        check(f"{style}-x-hidden", q(page, "document.querySelectorAll('.fg-period').length") == 0)
        render(page, style=style, objects={"yAxis": {"show": False}})
        check(f"{style}-y-hidden", q(page, "document.querySelectorAll('.fg-tick').length") == 0)
        render(page, style=style, objects={"xAxis": {"fontSize": 15, "fontFamily": "Georgia, serif", "color": {"solid": {"color": "#112233"}}},
                                           "yAxis": {"fontSize": 10, "color": {"solid": {"color": "#445566"}}}})
        px = attrs(page, ".fg-period", "font-size"); fam = attrs(page, ".fg-period", "font-family"); yc = attrs(page, ".fg-tick", "fill")
        check(f"{style}-axis-fonts", px and set(px) == {"15"} and set(fam) == {"Georgia, serif"} and set(yc) == {"#445566"}
              and set(attrs(page, ".fg-tick", "font-size")) == {"10"}, (px, fam, yc))
        check(f"{style}-axis-fonts-no-overlap", not overlaps(page), overlaps(page))
        render(page, style=style, objects={"xAxis": {"showTitle": True}, "yAxis": {"showTitle": True}})
        t = text(page, ".fg-axis-title")
        check(f"{style}-axis-titles", len(t) == 2, t)
        check(f"{style}-axis-titles-no-overlap", not overlaps(page), overlaps(page))
    # Y range: Auto under filtered data, each bound alone, both, invalid.
    vals = [v for p in PAIRS for v in p if v is not None]
    render(page, rows=ROWS[:4])
    ticks = [float(v) for v in attrs(page, ".fg-tick", "data-v")]
    sub = [v for p in PAIRS[:4] for v in p if v is not None]
    check("y-auto-follows-filtered-data", ticks and min(ticks) <= min(0, min(sub)) and max(ticks) >= max(sub) and max(ticks) < max(vals) * 1.5, ticks)
    for name, yobj in (("start", {"start": 30}), ("end", {"end": 60}), ("both", {"start": 30, "end": 60})):
        render(page, objects={"yAxis": yobj})
        ticks = [float(v) for v in attrs(page, ".fg-tick", "data-v")]
        lo, hi = yobj.get("start", -1e18), yobj.get("end", 1e18)
        check(f"y-range-{name}-ticks-inside", ticks and all(lo - 1e-9 <= t <= hi + 1e-9 for t in ticks), ticks)
        check(f"y-range-{name}-marks-clipped", q(page, "!!document.querySelector('.fg-plot clipPath') && !!document.querySelector('.fg-marks .fg-actual-line')"))
        check(f"y-range-{name}-no-overlap", not overlaps(page), overlaps(page))
    render(page, objects={"yAxis": {"start": 60, "end": 30}})
    msg = text(page, ".fg-range-invalid")
    check("y-range-invalid-message", msg[:1] == ["Y axis Start must be below End."] and q(page, "document.querySelectorAll('.fg-actual-line').length") == 0, msg)
    render(page, objects={"yAxis": {"start": 500}})
    check("y-range-start-above-data-invalid", text(page, ".fg-range-invalid")[:1] == ["Y axis Start must be below End."])
    render(page, objects={"yAxis": {"invert": True}})
    ys = q(page, "Array.from(document.querySelectorAll('.fg-tick')).map(e=>[+e.getAttribute('data-v'),+e.getAttribute('y')])")
    ys.sort()
    check("y-invert", len(ys) > 1 and ys[0][1] < ys[-1][1], ys)
    render(page, objects={"yAxis": {"decimals": 2}})
    tt = text(page, ".fg-tick")
    check("y-decimals", tt and all(re.search(r"\.\d\d$", t) for t in tt), tt)
    render(page, objects={"comparison": {"displayUnits": "thousands"}, "yAxis": {"decimals": 1}})
    tt = text(page, ".fg-tick")
    check("y-display-units-with-decimals", tt and all(t.endswith("K") for t in tt if t not in ("0", "0.0")), tt)


def grid_checks(page):
    render(page, objects={"gridlines": {"show": False}})
    check("grid-off", q(page, "document.querySelectorAll('.fg-grid').length") == 0)
    render(page, objects={"gridlines": {"style": "solid", "width": 2, "transparency": 100, "color": {"solid": {"color": "#ff0000"}}}})
    a = q(page, "(()=>{const e=document.querySelector('.fg-grid');return [e.getAttribute('stroke-dasharray'),e.getAttribute('stroke-width'),e.getAttribute('stroke-opacity'),e.getAttribute('stroke')]})()")
    check("grid-style-width-transparency-colour", a == ["none", "2", "0", "#ff0000"], a)
    render(page, objects={"gridlines": {"transparency": 0}})
    check("grid-transparency-0-is-1.0.0.1", q(page, "document.querySelector('.fg-grid').getAttribute('stroke-opacity')") is None)


def along_checks(page):
    for style in ("lines", "columns"):
        for theme in ("light", "dark"):
            for size in SIZES:
                render(page, style=style, theme=theme, size=size, objects={"comparison": {"labelPosition": "along", "labelDensity": 100}})
                ov = overlaps(page)
                check(f"along-{style}-{theme}-{size[0]}x{size[1]}-no-overlap", not ov, ov)
        render(page, style=style, objects={"comparison": {"labelPosition": "along", "labelDensity": 100}})
        n = q(page, "document.querySelectorAll('.fg-along').length")
        pos = set(attrs(page, ".fg-along", "data-pos"))
        check(f"along-{style}-labels-drawn", n > 0, n)
        check(f"along-{style}-both-sides-used-or-one", pos <= {"above", "below"} and pos, pos)
        render(page, style=style, objects={"comparison": {"labelPosition": "along", "labelDensity": 0}})
        check(f"along-{style}-density-0-none", q(page, "document.querySelectorAll('.fg-along').length") == 0)
        render(page, style=style, objects={"comparison": {"labelPosition": "along", "labelDensity": 30}})
        d30 = q(page, "document.querySelectorAll('.fg-along').length")
        check(f"along-{style}-density-monotone", d30 <= n, (d30, n))
    # Lines labels never sit on a line: each label box is tested against the polylines in the page.
    render(page, objects={"comparison": {"labelPosition": "along", "labelDensity": 100}})
    hit = q(page, """(()=>{const out=[];const segs=[];for(const c of ['.fg-actual-line','.fg-forecast-line']){const d=document.querySelector(c).getAttribute('d');
      const pts=[];let run=[];for(const m of d.matchAll(/([ML])([-\\d.e]+),([-\\d.e]+)/g)){if(m[1]==='M'&&run.length){pts.push(run);run=[]}run.push([+m[2],+m[3]])}if(run.length)pts.push(run);
      for(const r of pts)for(let i=1;i<r.length;i++)segs.push([r[i-1],r[i]]);}
      const svg=document.querySelector('.fg-plot svg').getBoundingClientRect();
      for(const el of document.querySelectorAll('.fg-along')){const b=el.getBBox();
        for(const [a,z] of segs){for(let t=0;t<=1;t+=.02){const x=a[0]+(z[0]-a[0])*t,y=a[1]+(z[1]-a[1])*t;if(x>b.x&&x<b.x+b.width&&y>b.y&&y<b.y+b.height){out.push(el.textContent);t=2;}}}}
      return out})()""")
    check("along-lines-never-on-a-line", not hit, hit)
    # Fix round (reviewer residual): period 01's -36 was left out (both sides touched a line at the default offset).
    render(page, objects={"comparison": {"labelPosition": "along"}}, theme="dark", size=(1000, 560))
    rows = q(page, "[...document.querySelectorAll('.fg-along')].map(e=>e.getAttribute('data-row')+':'+e.textContent)")
    check("along-period-01-label-placed", "0:\u221236" in rows, rows)


def control(page, base, base_strings):
    """Default renders: the plot svg must match 1.0.0.1 wherever the summary keeps the same height."""
    same = diff = 0
    renders = {}
    for tag, bundle, strings in (("base", base, base_strings), ("new", bundle_path(), None)):
        page.set_content(page_html()); page.add_script_tag(path=bundle); page.add_script_tag(path=str(ROOT / "tests/host.js"))
        for style in ("lines", "columns", "rows"):
            for theme in ("light", "dark", "neon", "hc"):
                for size in SIZES:
                    render(page, style=style, theme=theme, size=size, strings=strings)
                    plot = q(page, "(()=>{const p=document.querySelector('.fg-plot');return p?[p.clientWidth,p.clientHeight,p.innerHTML]:null})()")
                    renders.setdefault((style, theme, size), {})[tag] = plot
    for key, r in renders.items():
        if r["base"] == r["new"]:
            same += 1
        else:
            diff += 1
            b, n = r["base"], r["new"]
            print(f"CONTROL-DIFF {key[0]} {key[1]} {key[2][0]}x{key[2][1]} plot box {b[:2] if b else None} -> {n[:2] if n else None}"
                  f"{' (same box: svg differs)' if b and n and b[:2] == n[:2] else ''}", flush=True)
    print(f"CONTROL {same} identical plots, {diff} differ, of {same + diff}", flush=True)
    return diff


def main():
    base = sys.argv[sys.argv.index("--control") + 1] if "--control" in sys.argv else None
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1250, "height": 750}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        if base:
            # The base bundle renders with its own strings (--control BUNDLE RESJSON): text widths decide the header.
            control(page, base, json.loads(open(sys.argv[sys.argv.index("--control") + 2], encoding="utf-8").read()))
            return 0
        page.set_content(page_html())
        page.add_script_tag(path=bundle_path())
        page.add_script_tag(path=str(ROOT / "tests/host.js"))
        for fn in (summary_checks, accuracy_checks, lines_checks, area_checks, axis_checks, grid_checks, along_checks):
            fn(page)
        check("no-page-errors", not errors, errors[:3])
    print(f"G2 {CHECKS - len(FAILS)}/{CHECKS} checks passed; 0 harness errors")
    return 1 if FAILS else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError:
        raise
    except Exception as e:  # noqa: BLE001
        print(f"ERROR harness: {e!r}")
        sys.exit(2)
