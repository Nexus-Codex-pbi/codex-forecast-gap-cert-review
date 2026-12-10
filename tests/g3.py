"""Card #1184 G3 (native parity), in Chromium: Legend card, Data labels card, cross-highlight, drill-down levels.

Each check renders the visual through the mock host and reads the DOM. FAIL <name>: <detail> per failure; exit 1 on any
FAIL, 2 on a harness error.

Control (`--control BASE_BUNDLE`): the whole visual (document body) of every default render (3 styles x 4 themes x 5
sizes) is compared with the same render from BASE_BUNDLE (the G2 commit, same strings). G3 options are off or neutral by
default, so every one must be byte-identical.
"""
import re
import sys
from playwright.sync_api import sync_playwright
from harness_page import page_html, bundle_path
from browser import SIZES, ROWS, ROOT
from g2 import check, q, text, attrs, render
import g2

ALL = "document.querySelectorAll"


def legend_checks(page):
    render(page)
    d = q(page, "(()=>{const l=document.querySelector('.fg-legend');return l?[l.style.cssText,l.className]:null})()")
    check("legend-default-untouched", d == ["", "fg-legend"], d)
    render(page, objects={"legend": {"position": "bottom", "fontSize": 16, "fontFamily": "Georgia, serif", "color": {"solid": {"color": "#aa3300"}}}})
    r = q(page, """(()=>{const l=document.querySelector('.fg-legend'),p=document.querySelector('.fg-plot');const cs=getComputedStyle(l);
        return {below:l.getBoundingClientRect().top>=p.getBoundingClientRect().bottom-0.5,size:cs.fontSize,family:cs.fontFamily,color:cs.color}})()""")
    check("legend-bottom", r["below"], r)
    check("legend-font-size", r["size"] == "16px", r)
    check("legend-font-family", "Georgia" in r["family"], r)
    check("legend-colour", r["color"] == "rgb(170, 51, 0)", r)
    render(page, objects={"legend": {"position": "top"}})
    r = q(page, "document.querySelector('.fg-legend').getBoundingClientRect().bottom<=document.querySelector('.fg-plot').getBoundingClientRect().top+0.5")
    check("legend-top-saved", r)


def label_checks(page):
    sel = ".fg-gaplabel, .fg-value, .fg-last"
    for style in ("lines", "columns"):
        render(page, style=style)
        base_fill = attrs(page, sel, "fill")
        check(f"labels-{style}-default-no-family", set(attrs(page, sel, "font-family")) <= {None}, attrs(page, sel, "font-family"))
        check(f"labels-{style}-default-no-box", q(page, f"{ALL}('.fg-label-bg').length") == 0)
        check(f"labels-{style}-drawn", len(base_fill) > 0, base_fill)
        render(page, style=style, objects={"dataLabels": {"color": {"solid": {"color": "#123456"}}, "fontFamily": "Georgia, serif"}})
        check(f"labels-{style}-colour", set(attrs(page, sel, "fill")) == {"#123456"}, attrs(page, sel, "fill"))
        check(f"labels-{style}-family", set(attrs(page, sel, "font-family")) == {"Georgia, serif"}, attrs(page, sel, "font-family"))
        render(page, style=style, objects={"dataLabels": {"decimals": 3}})
        t = text(page, sel)
        check(f"labels-{style}-decimals-3", t and all(re.search(r"\.\d{3}\b", x) for x in t), t)
        render(page, style=style, objects={"dataLabels": {"decimals": 0}})
        t = text(page, sel)
        check(f"labels-{style}-decimals-0", t and not any(re.search(r"\.\d", x) for x in t), t)
        render(page, style=style, objects={"dataLabels": {"background": True}})
        n_lab, n_bg = len(text(page, sel)), q(page, f"{ALL}('.fg-label-bg').length")
        check(f"labels-{style}-background-one-per-label", n_bg == n_lab and n_lab > 0, (n_bg, n_lab))
        check(f"labels-{style}-background-default-transparency-20", set(attrs(page, ".fg-label-bg", "fill-opacity")) == {"0.8"}, attrs(page, ".fg-label-bg", "fill-opacity"))
        bg_under = q(page, "[...document.querySelectorAll('.fg-label-bg')].every(r=>r.nextElementSibling&&r.nextElementSibling.tagName==='text')")
        check(f"labels-{style}-background-under-text", bg_under)
        render(page, style=style, objects={"dataLabels": {"background": True, "backgroundTransparency": 0, "backgroundColor": {"solid": {"color": "#ffee00"}}}})
        check(f"labels-{style}-background-transparency-0", set(attrs(page, ".fg-label-bg", "fill-opacity")) == {"1"} and set(attrs(page, ".fg-label-bg", "fill")) == {"#ffee00"},
              (attrs(page, ".fg-label-bg", "fill-opacity"), attrs(page, ".fg-label-bg", "fill")))
        render(page, style=style, objects={"dataLabels": {"background": True, "backgroundTransparency": 100}})
        check(f"labels-{style}-background-transparency-100-draws-nothing", q(page, f"{ALL}('.fg-label-bg').length") == 0)
        render(page, style=style, objects={"dataLabels": {"background": False}})
        check(f"labels-{style}-background-off-round-trip", q(page, f"{ALL}('.fg-label-bg').length") == 0)
    render(page, style="lines", objects={"dataLabels": {"background": True}}, theme="hc")
    check("labels-hc-no-box", q(page, f"{ALL}('.fg-label-bg').length") == 0)


def mounted(page, extra):
    c = g2.config("lines", "light", (720, 400), None, None, **extra)
    g2.mount(page, c)


def highlight_checks(page):
    n = len(ROWS)
    keep = {1, 2}
    hl = [r["actual"] if i in keep else None for i, r in enumerate(ROWS)]
    mounted(page, {"highlights": {"actual": hl, "forecast": [None] * n}})
    ops = q(page, "[...document.querySelectorAll('.fg-plot [role=button]')].map(e=>e.style.opacity)")
    want = ["" if i in keep else "0.35" for i in range(len(ops))]
    check("highlight-dims-unhighlighted-periods", ops == want and len(ops) > 2, (ops, want))
    lines = q(page, "[...document.querySelectorAll('.fg-actual-line,.fg-forecast-line')].map(e=>e.style.opacity)")
    check("highlight-dims-lines", lines and set(lines) == {"0.35"}, lines)
    values = q(page, "[...document.querySelectorAll('.fg-gaplabel')].map(e=>e.textContent)")
    mounted(page, {})
    check("highlight-keeps-full-values", values == q(page, "[...document.querySelectorAll('.fg-gaplabel')].map(e=>e.textContent)"))
    ops = q(page, "[...document.querySelectorAll('.fg-plot [role=button]')].map(e=>e.style.opacity)")
    check("no-highlight-nothing-dimmed", set(ops) == {""}, ops)
    # A click selection overrides the highlight dimming (Power BI shows the selection).
    mounted(page, {"highlights": {"actual": hl, "forecast": [None] * n}})
    page.evaluate("document.querySelectorAll('.fg-plot [role=button]')[4].dispatchEvent(new MouseEvent('click',{bubbles:true}))")
    page.evaluate("TBH.settle()")
    ops = q(page, "[...document.querySelectorAll('.fg-plot [role=button]')].map(e=>e.style.opacity)")
    check("selection-overrides-highlight", ops and ops[4] == "" and ops[1] == "0.35", ops)


def drill_checks(page):
    rows = [{**r, "outer": "2024"} for r in ROWS]
    render(page, rows=rows, size=(1200, 700))
    periods = text(page, ".fg-period")
    check("drill-expanded-label-carries-parent", periods and all(p.startswith("2024 ") or p.startswith("…") or "2024" in p for p in periods), periods[:4])
    tip = q(page, "(()=>{const m=document.querySelector('.fg-plot [role=button]');return m.getAttribute('aria-label')})()")
    check("drill-expanded-aria-carries-parent", tip and "2024 01" in tip, tip)
    render(page, rows=[{**r, "actual2": r["actual"]} for r in ROWS])
    check("two-actuals-still-ambiguous", "exactly one field" in q(page, "document.body.innerText"), q(page, "document.body.innerText")[:120])
    caps = __import__("json").loads((ROOT / "capabilities.json").read_text())
    check("caps-drilldown-period", caps.get("drilldown") == {"roles": ["period"]}, caps.get("drilldown"))
    check("caps-period-max-1", all(c.get("period", {}).get("max") == 1 for m in caps["dataViewMappings"] for c in m["conditions"]))
    check("caps-supports-highlight", caps.get("supportsHighlight") is True)


def control(page, base):
    same = diff = 0
    renders = {}
    for tag, bundle in (("base", base), ("new", bundle_path())):
        page.set_content(page_html()); page.add_script_tag(path=bundle); page.add_script_tag(path=str(ROOT / "tests/host.js"))
        for style in ("lines", "columns", "rows"):
            for theme in ("light", "dark", "neon", "hc"):
                for size in SIZES:
                    render(page, style=style, theme=theme, size=size)
                    renders.setdefault((style, theme, size), {})[tag] = q(page, "document.body.innerHTML")
    for key, r in renders.items():
        if r["base"] == r["new"]:
            same += 1
        else:
            diff += 1
            print(f"CONTROL-DIFF {key}", flush=True)
    print(f"CONTROL {same} identical renders, {diff} differ, of {same + diff}", flush=True)
    return diff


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
        for fn in (legend_checks, label_checks, highlight_checks, drill_checks):
            fn(page)
        check("no-page-errors", not errors, errors[:3])
    print(f"G3 {g2.CHECKS - len(g2.FAILS)}/{g2.CHECKS} checks passed; 0 harness errors")
    return 1 if g2.FAILS else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print(f"ERROR harness: {e!r}")
        sys.exit(2)
