"""Fix round 1 assertions (F1-F10, LOW, drawn look, reviewer mutants).

Each check is named; the runner prints PASS/FAIL per check and exits 1 if any check fails.
Written before the fixes and run red against 3db38d2 (tests/receipts/fix1/red.log).
Usage: python3 -B tests/fix1.py [name-substring ...]
"""
import json
import os
import math
import re
import statistics
import subprocess
import sys
from pathlib import Path
CHROME = os.environ.get("FG_CHROME") or None  # fix round 4: the browser executable under test
from playwright.sync_api import sync_playwright
from harness_page import page_html, assert_mode, bundle_path  # noqa: E402
from harness_page import own_assertion  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests/out"
sys.path.insert(0, str(ROOT / "tests"))
from browser import GLYPHS, STRINGS, ROWS  # noqa: E402

BIG = [dict(category=f"{i+1:02d}", actual=1250000 + i * 91000, forecast=1300000 - i * 50000) for i in range(10)]
NEG = [dict(category=f"{i+1:02d}", actual=a, forecast=f) for i, (a, f) in enumerate([[-100, -80], [-50, -40]])]
MIXED_SIGN = [dict(category=f"{i+1:02d}", actual=a, forecast=f) for i, (a, f) in enumerate([[-20, -10], [30, 10]])]
LIGHT_PAGE, DARK_PAGE = "#e8f0e0", "#101020"
MODES = {"auto": {}, "light": {"mode": "light"}, "dark": {"mode": "dark"}, "neon": {"mode": "dark", "neon": True}}


def cfg(style="lines", size=(720, 400), rows=None, objects=None, mode="light", page="#ffffff", **extra):
    obj = {"codexTheme": dict(MODES[mode]), "comparison": {"style": style}}
    for key, value in (objects or {}).items():
        obj[key] = {**obj.get(key, {}), **value}
    return dict(width=size[0], height=size[1], strings=STRINGS, rows=ROWS if rows is None else rows,
                objects=obj, pageBackground=page, **extra)


def mount(page, c):
    page.evaluate("""c=>{
      if(window.TBH?.instances.host)TBH.instances.host.visual.destroy();
      document.body.replaceChildren();
      TBH.mountVisual(c);
    }""", c)
    page.evaluate("TBH.settle()")
    r = page.evaluate("TBH.instances.host.receipts.failed")
    assert not r, r


def parse_rgb(css):
    m = re.match(r"rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)", css or "")
    if not m:
        return None
    return tuple(float(m.group(i)) for i in range(1, 4)) + (float(m.group(4)) if m.group(4) else 1.0,)


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lum(rgb):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2])


def ratio(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


PAINT = """() => {
 const root=document.querySelector('.forecast-gap'), out={text:[],chrome:[],zero:[],rootBg:getComputedStyle(root).backgroundColor};
 const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT); let n;
 while(n=walker.nextNode()){
  const el=n.parentElement; if(!n.textContent.trim()||el.closest('title'))continue;
  const cs=getComputedStyle(el); if(cs.display==='none'||cs.visibility==='hidden')continue;
  // Fix round 5, item 7: display alone is not drawn; a text box of zero size (a unitless size in standards mode) is reported.
  const box=el.getBoundingClientRect(); if(box.width<1||box.height<1){out.zero.push(n.textContent.slice(0,40));continue;}
  out.text.push({t:n.textContent.slice(0,40),c:el instanceof SVGElement?cs.fill:cs.color});
 }
 root.querySelectorAll('svg line').forEach(l=>{ if(!l.closest('[role=button]')&&!l.closest('.fg-legend')) out.chrome.push({t:'line',c:getComputedStyle(l).stroke}); });
 root.querySelectorAll('.codex-card-signature, .codex-card-signature *').forEach(e=>{
  const cs=getComputedStyle(e);
  for(const side of ['Top','Left','Bottom','Right']) if(parseFloat(cs['border'+side+'Width'])>0) out.chrome.push({t:'bracket',c:cs['border'+side+'Color']});
 });
 return out;
}"""

VISIBLE = """sel => {
 const root=document.querySelector('.forecast-gap').getBoundingClientRect();
 return [...document.querySelectorAll(sel)].map(e=>{
  const r=e.getBoundingClientRect(); let l=r.left,t=r.top,rr=r.right,b=r.bottom;
  for(let p=e.parentElement;p;p=p.parentElement){
   if(p===document.body)break;
   const cs=getComputedStyle(p),pr=p.getBoundingClientRect();
   if(cs.overflowX!=='visible'){l=Math.max(l,pr.left);rr=Math.min(rr,pr.right);}
   if(cs.overflowY!=='visible'){t=Math.max(t,pr.top);b=Math.min(b,pr.bottom);}
  }
  l=Math.max(l,root.left);t=Math.max(t,root.top);rr=Math.min(rr,root.right);b=Math.min(b,root.bottom);
  return {text:e.textContent,full:rr-l>=r.width-0.5&&b-t>=r.height-0.5&&r.width>0,fullX:rr-l>=r.width-0.5&&r.width>0};
 });
}"""

# Fix round 12: where an axis may be absent by ruling, measured independently of the layout code. R10 (Columns/Lines):
# the period axis gives way where the drawn data area (top to bottom value line), less one axis line, is under the
# 48 px floor. R7 (Rows): over a scrolling list the scale gives way where adding it (one line + 8 px) would leave fewer
# than min(3, periods) whole rows in view. Returns a reason string, or '' when the axis is owed.
AXIS_EXCUSED = """() => {
 const root=document.querySelector('.forecast-gap'), svg=root.querySelector('.fg-plot > svg'), body=root.querySelector('.fg-rowbody');
 const anyText=root.querySelector('.fg-plot text'); const fs=anyText?parseFloat(getComputedStyle(anyText).fontSize):12;
 const line=Math.ceil(Math.min(24,Math.max(9,fs))*1.3);
 if(body){ const rh=(()=>{const g=body.querySelector('svg > g .fg-hit'); return g?parseFloat(g.getAttribute('height')):0;})();
   const n=body.querySelectorAll('[role=button]').length; const scrolls=body.scrollHeight>body.clientHeight+.5;
   if(scrolls&&rh>0&&body.clientHeight-(line+8)<Math.min(3,n)*rh) return 'R7 scale gives way to '+Math.min(3,n)+' rows ('+body.clientHeight+' px, row '+rh+')';
   return ''; }
 if(!svg) return '';
 const ys=[...svg.querySelectorAll('.fg-grid, .fg-zero')].map(g=>+g.getAttribute('y1'));
 if(!ys.length) return '';
 const area=Math.max(...ys)-Math.min(...ys);
 if(area-(line+6)<48) return 'R10 axis gives way to the floor (data area '+area.toFixed(1)+' px, axis line '+(line+6)+')';
 return '';
}"""

SCROLLERS = """() => {
 const root=document.querySelector('.forecast-gap'), all=[root,...root.querySelectorAll('*')];
 const scrollable=all.filter(e=>{const cs=getComputedStyle(e);
   return (['auto','scroll'].includes(cs.overflowY)&&e.scrollHeight>e.clientHeight+1)||(['auto','scroll'].includes(cs.overflowX)&&e.scrollWidth>e.clientWidth+1);});
 const containers=all.filter(e=>{const cs=getComputedStyle(e);return ['auto','scroll'].includes(cs.overflowY)||['auto','scroll'].includes(cs.overflowX);});
 const nested=containers.filter(e=>containers.some(o=>o!==e&&o.contains(e)));
 return {scrolling:scrollable.map(e=>e.className.baseVal??e.className),containers:containers.length,nested:nested.length};
}"""

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


def inner(page, sel):
    return page.evaluate(f"()=>[...document.querySelectorAll({json.dumps(sel)})].map(e=>e.innerText).join('\\n')")


def texts(page, sel="svg text"):
    return page.evaluate(f"()=>[...document.querySelectorAll({json.dumps(sel)})].map(t=>t.textContent)")


# ---------------- F1 ----------------
@check("F1-stylesheet-from-entry")
def f1(page):
    mount(page, cfg())
    rules = page.evaluate("()=>[...document.styleSheets].flatMap(s=>[...s.cssRules].map(r=>r.cssText)).join('\\n')")
    assert ".forecast-gap" in rules, "no .forecast-gap rule reached the page from the entry point"
    ov = page.evaluate("getComputedStyle(document.querySelector('.forecast-gap')).overflow")
    assert ov == "hidden", ov


# ---------------- F2 ----------------
@check("F2-background-off-contrast")
def f2(page):
    bad = []
    n = 0
    for pg, fg in ((LIGHT_PAGE, "#1d1d29"), (DARK_PAGE, "#ececf4")):
        for mode in MODES:
            for style in ("lines", "columns", "rows"):
                mount(page, cfg(style, mode=mode, page=pg, pageForeground=fg, objects={"background": {"show": False}}))
                paint = page.evaluate(PAINT)
                n += 1
                if paint["zero"]:
                    bad.append((pg, mode, style, "text drawn at zero size", paint["zero"][:3]))
                bg = parse_rgb(paint["rootBg"])
                if bg and bg[3] > 0:
                    bad.append((pg, mode, style, "root painted", paint["rootBg"]))
                pgc = hex_rgb(pg)
                for item in paint["text"]:
                    c = parse_rgb(item["c"])
                    if c and ratio(c[:3], pgc) < 4.5:
                        bad.append((pg, mode, style, "text", item["t"], item["c"], round(ratio(c[:3], pgc), 2)))
                for item in paint["chrome"]:
                    c = parse_rgb(item["c"])
                    if c and c[3] > 0 and ratio(c[:3], pgc) < 1.3:
                        bad.append((pg, mode, style, item["t"], item["c"], round(ratio(c[:3], pgc), 2)))
    assert n == 24
    assert not bad, f"{len(bad)} findings, first {bad[:4]}"


@check("F2-background-on-paints")
def f2b(page):
    mount(page, cfg(objects={"background": {"show": True}}))
    bg = parse_rgb(page.evaluate("getComputedStyle(document.querySelector('.forecast-gap')).backgroundColor"))
    assert bg and bg[3] > 0, bg
    mount(page, cfg(objects={"background": {"show": False}}))
    bg = parse_rgb(page.evaluate("getComputedStyle(document.querySelector('.forecast-gap')).backgroundColor"))
    assert bg is None or bg[3] == 0, bg


@check("F2-explicit-colours-verbatim")
def f2k(page):
    # Fix round 14, F4 (owner rule, 2026-11-21; replaces F2-keep-report-colours): an explicit colour is drawn verbatim
    # under Automatic and every forced mode; only high contrast replaces it. Keep report colours no longer exists.
    stroke = lambda: page.evaluate("document.querySelector('svg path.fg-actual-line').getAttribute('stroke')")
    mount(page, cfg(mode="auto", objects={"comparison": {"actualColor": {"solid": {"color": "#cc1100"}}}}))
    assert stroke().lower() == "#cc1100", ("auto", stroke())
    mount(page, cfg(mode="dark", page="#15151e", objects={"comparison": {"actualColor": {"solid": {"color": "#202030"}}}}))
    assert stroke().lower() == "#202030", ("dark replaced an explicit colour", stroke())
    mount(page, cfg(mode="auto", highContrast=True, objects={"comparison": {"actualColor": {"solid": {"color": "#202030"}}}}))
    assert stroke().lower() != "#202030", ("high contrast kept an explicit colour", stroke())


# ---------------- F3 ----------------
@check("F3-negative-sum-bias")
def f3(page):
    mount(page, cfg(rows=NEG))
    summary = inner(page, ".fg-summary")
    assert "+20" in summary or "20%" in summary and "-20" not in summary, summary
    assert "ran high" in summary, summary
    assert STRINGS["negativeBias"].split(":")[0] in page.locator("#host").inner_text()
    title = page.evaluate("document.querySelector('.fg-bias')?.getAttribute('title')||''")
    assert "|" in title or "absolute" in title.lower(), title


@check("F3-notice-only-when-sum-negative")
def f3n(page):
    mount(page, cfg(rows=MIXED_SIGN))
    assert STRINGS["negativeBias"].split(":")[0] not in page.locator("#host").inner_text()


# ---------------- F4 ----------------
@check("F4-no-ellipsis-in-numbers")
def f4(page):
    bad = []
    for style in ("lines", "columns", "rows"):
        for size in ((300, 200), (720, 400), (200, 150)):
            for units in (None, "none", "millions"):
                obj = {"comparison": {"displayUnits": units}} if units else None
                mount(page, cfg(style, size, rows=BIG, objects=obj))
                for t in texts(page):
                    if "…" in t and any(ch.isdigit() for ch in t):
                        bad.append((style, size, units, t))
                for v in page.evaluate(VISIBLE, ".fg-tick, .fg-value, .fg-last"):
                    if not v["full"]:
                        bad.append((style, size, units, "clipped", v["text"]))
                # Row-table numbers may scroll out vertically (rows style scrolls); they must never be cut sideways.
                for v in page.evaluate(VISIBLE, ".fg-gap, .fg-miss"):
                    if not v["fullX"]:
                        bad.append((style, size, units, "clipped sideways", v["text"]))
    assert not bad, bad[:6]


@check("F4-auto-display-units")
def f4u(page):
    mount(page, cfg("lines", rows=BIG))
    ticks = texts(page, ".fg-tick")
    assert ticks and any("M" in t for t in ticks), ticks
    mount(page, cfg("lines", rows=BIG, objects={"comparison": {"displayUnits": "thousands"}}))
    ticks = texts(page, ".fg-tick")
    assert ticks and any("K" in t for t in ticks), ticks


# ---------------- F5 ----------------
@check("F5-overlap-big-values-font-24")
def f5(page):
    found = []
    n = 0
    for style in ("lines", "columns", "rows"):
        for size in ((200, 150), (300, 200), (440, 300), (720, 400), (1200, 700)):
            for rows in (ROWS, BIG):
                for font in (12, 24):
                    mount(page, cfg(style, size, rows=rows, objects={"comparison": {"fontSize": font}}))
                    n += 1
                    o = page.evaluate(GLYPHS)
                    if o:
                        found.append((style, size, font, o[:2]))
    assert n == 60
    assert not found, f"{len(found)} of {n}: {found[:4]}"


# ---------------- F6 ----------------
@check("F6-small-sizes-no-nested-scroll-axis-visible")
def f6(page):
    bad = []
    for style in ("lines", "columns", "rows"):
        for size in ((300, 200), (200, 150)):
            mount(page, cfg(style, size))
            s = page.evaluate(SCROLLERS)
            if s["nested"]:
                bad.append((style, size, "nested", s))
            if style != "rows" and s["scrolling"]:
                bad.append((style, size, "scrolls", s))
            axis = page.evaluate(VISIBLE, ".fg-period, .fg-tick")
            if not axis or not any(a["full"] for a in axis):
                why = page.evaluate(AXIS_EXCUSED)
                if why:
                    print(f"    F6 {style} {size}: no axis by ruling: {why}")
                    continue
                bad.append((style, size, "no visible axis label"))
    assert not bad, bad


@check("F6-rows-compress-before-scroll")
def f6c(page):
    for size in ((440, 300), (720, 400)):
        mount(page, cfg("rows", size))
        s = page.evaluate(SCROLLERS)
        assert not s["scrolling"], (size, s)
        # Fitting rows must not be set up as a scroll container, and every row must be inside the body.
        fit = page.evaluate("""()=>{const b=document.querySelector('.fg-rowbody'),r=b.getBoundingClientRect();
          const rows=[...b.querySelectorAll('[role=button]')].map(g=>g.getBoundingClientRect());
          return {overflowY:getComputedStyle(b).overflowY,n:rows.length,
                  outside:rows.filter(x=>x.top<r.top-.5||x.bottom>r.bottom+.5).length}}""")
        assert fit["overflowY"] not in ("auto", "scroll") and fit["n"] == 10 and fit["outside"] == 0, (size, fit)


@check("F6-rows-narrow-miss-on-row-line")
def f6n(page):
    for size in ((300, 200), (380, 400)):
        mount(page, cfg("rows", size))
        pairs = page.evaluate("""()=>[...document.querySelectorAll('[role=button]')].map(g=>{
          const l=g.querySelector('.fg-label'),m=g.querySelector('.fg-miss');
          if(!l||!m)return null; const a=l.getBoundingClientRect(),b=m.getBoundingClientRect();
          return Math.abs((a.top+a.bottom)/2-(b.top+b.bottom)/2);})""")
        assert pairs and all(p is not None and p < 3 for p in pairs), (size, pairs)


# ---------------- F7 ----------------
@check("F7-row-limit-notice-only-on-segment")
def f7(page):
    rows = [dict(category=f"P{i}", actual=100 + i % 7, forecast=101 + i % 5) for i in range(1000)]
    mount(page, cfg("lines", rows=rows))
    text = inner(page, ".fg-notices")
    assert "more data" not in text and "Showing the first" not in text, "row-limit notice without metadata.segment"
    mount(page, cfg("lines", rows=rows, segment=True))
    text = inner(page, ".fg-notices")
    assert "more data" in text, text


# ---------------- F8 ----------------
@check("F8-percent-formatting")
def f8(page):
    mount(page, cfg(rows=[dict(category="a", actual=1000000, forecast=1000000.5)]))
    s = inner(page, ".fg-summary")
    assert "<0.1%" in s, s
    assert "-0%" not in s and "-0.0%" not in s, s
    mount(page, cfg(rows=[dict(category="a", actual=1000000, forecast=999999.5)]))
    s = inner(page, ".fg-summary")
    assert "-0%" not in s and "-0.0%" not in s and "<0.1%" in s, s
    mount(page, cfg(rows=[dict(category="a", actual=1e-300, forecast=1)]))
    s = inner(page, ".fg-summary")
    longest = max(len(w) for w in s.split())
    assert longest <= 14, s
    assert "e" in s.lower() or ">" in s, s


# ---------------- F9 ----------------
@check("F9-date-format-string")
def f9(page):
    rows = [dict(category=f"@@date:2026-{i+1:02d}-01", actual=a, forecast=f) for i, (a, f) in enumerate([[41, 77.3], [28, 89], [28, 95]])]
    mount(page, cfg("columns", rows=rows, categoryType="dateTime", categoryFormat="MMM yyyy"))
    labels = texts(page, ".fg-period")
    assert "Jan 2026" in labels and "Mar 2026" in labels, labels
    aria = page.evaluate("document.querySelector('[role=button]').getAttribute('aria-label')")
    assert "Jan 2026" in aria, aria
    mount(page, cfg("columns", rows=rows, categoryType="dateTime", categoryFormat="dd/MM/yyyy"))
    labels = texts(page, ".fg-period")
    assert "01/03/2026" in labels, labels


# ---------------- F10 + roving tabindex ----------------
@check("F10-rows-1000-timing-and-formatters")
def f10(page):
    rows = [dict(category=f"Period {i+1}", actual=100 + i % 77, forecast=130 + i % 51) for i in range(1000)]
    mount(page, cfg("rows", rows=rows))
    probe = page.evaluate("""()=>{
      const v=TBH.instances.host; let nf=0, tls=0;
      const NF=Intl.NumberFormat, TLS=Number.prototype.toLocaleString;
      Intl.NumberFormat=function(...a){nf++;return new NF(...a);}; Intl.NumberFormat.prototype=NF.prototype;
      Number.prototype.toLocaleString=function(...a){tls++;return TLS.apply(this,a);};
      v.visual.update(v.options);
      Intl.NumberFormat=NF; Number.prototype.toLocaleString=TLS;
      const times=[]; for(let i=0;i<7;i++){const t=performance.now();v.visual.update(v.options);times.push(performance.now()-t);}
      return {nf,tls,times};
    }""")
    up = subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip()
    med = statistics.median(probe["times"])
    print(f"    F10 rows x1000 update ms {[round(t,1) for t in probe['times']]} median {med:.1f}; uptime: {up}")
    assert page.locator("svg [role=button]").count() == 1000
    assert probe["tls"] == 0, f"Number.toLocaleString called {probe['tls']} times in one render"
    assert probe["nf"] <= 12, f"{probe['nf']} Intl.NumberFormat constructions in one render"
    assert med < 400, f"median {med:.1f} ms"


@check("LOW-roving-tabindex")
def roving(page):
    mount(page, cfg("columns"))
    stops = page.evaluate("document.querySelectorAll('.forecast-gap [tabindex=\"0\"]').length")
    assert stops == 1, stops
    page.locator(".forecast-gap [tabindex='0']").focus()
    first = page.evaluate("document.activeElement.getAttribute('data-i')")
    page.keyboard.press("ArrowRight")
    second = page.evaluate("document.activeElement.getAttribute('data-i')")
    assert (first, second) == ("0", "1"), (first, second)
    page.keyboard.press("End")
    assert page.evaluate("document.activeElement.getAttribute('data-i')") == "9"
    assert page.evaluate("TBH.instances.host.receipts.tooltipShows.at(-1).keys") == ["cat:9"]
    page.keyboard.press("Enter")
    assert page.evaluate("TBH.instances.host.receipts.selectCalls.at(-1).keys") == ["cat:9"]


# ---------------- LOW ----------------
@check("LOW-last-period-label-columns-centred")
def low_last(page):
    for size in ((720, 400), (300, 200), (1200, 700)):
        mount(page, cfg("columns", size))
        labels = page.evaluate("()=>[...document.querySelectorAll('.fg-period')].map(t=>[t.textContent,t.getAttribute('text-anchor')])")
        assert labels and labels[-1][0] == "10", (size, labels)
        assert all(a == "middle" for _, a in labels), (size, labels)


@check("LOW-legend-swatches")
def low_legend(page):
    want = {"lines": ("line", 2), "columns": ("rect", 2), "rows": ("circle", 2)}
    for style, (tag, count) in want.items():
        mount(page, cfg(style))
        n = page.evaluate(f"document.querySelectorAll('.fg-legend svg {tag}').length")
        assert n >= count, (style, tag, n)
    mount(page, cfg("lines"))
    dashes = page.evaluate("()=>[...document.querySelectorAll('.fg-legend svg line')].map(l=>l.getAttribute('stroke-dasharray')||'none')")
    assert "none" in dashes and any(d != "none" for d in dashes), dashes
    mount(page, cfg("rows"))
    fills = page.evaluate("()=>[...document.querySelectorAll('.fg-legend svg circle')].map(c=>c.getAttribute('fill'))")
    assert len(set(fills)) >= 2, fills  # a filled dot and a hollow ring


@check("LOW-no-unused-resource-keys")
def low_keys(page):
    resources = json.loads((ROOT / "stringResources/en-US/resources.resjson").read_text())
    source = "\n".join(p.read_text() for p in (ROOT / "src").glob("*.ts"))
    caps = (ROOT / "capabilities.json").read_text()
    # titleSettings_titleFont is composed at runtime (settings.ts builds `${card.name}_${node.name}` for the
    # shared FontControl composite), so a literal search cannot see it.
    # Card #1184 (G2): the Summary, X axis and Y axis font composites are composed the same way.
    # Card #1184 (G3): the Legend card's font composite too.
    runtime = {"titleSettings_titleFont", "summary_headlineFont", "summary_subFont", "xAxis_font", "yAxis_font", "legend_font"}
    unused = [k for k in resources if k not in runtime and f'"{k}"' not in source and f'"{k}"' not in caps and f"`{k}`" not in source]
    assert not unused, unused
    used = set(re.findall(r'(?:this\.t|p\.text)\("([A-Za-z]+)"', source))
    missing = sorted(k for k in used if k not in resources)
    assert not missing, ("keys used in src but absent from resources", missing)


@check("LOW-docs-no-exact-claim")
def low_docs(page):
    for name in ("README.md", "BUILD_SCOPE.md", "tests/README.md"):
        text = (ROOT / name).read_text()
        assert not re.search(r"exact binary64|exactly rounded|exact ratio", text, re.I), name
    assert "2 ulps" in (ROOT / "BUILD_SCOPE.md").read_text()


# ---------------- Drawn look ----------------
@check("DRAWN-mape-lead-and-bias-phrase")
def drawn_lead(page):
    for style in ("lines", "rows"):
        mount(page, cfg(style))
        sizes = page.evaluate("""()=>{const s=document.querySelector('.fg-summary');
          const lead=s.querySelector('.fg-lead-value'); if(!lead)return null;
          const others=[...s.querySelectorAll('strong, span')].filter(e=>e!==lead&&!lead.contains(e)&&e.textContent.trim());
          return {lead:parseFloat(getComputedStyle(lead).fontSize),text:lead.parentElement.textContent,others:others.map(e=>parseFloat(getComputedStyle(e).fontSize))};}""")
        # Card #1184 (G2, Neil 2026-12-10): the headline reads "Avg. forecast error", MAPE named in its tooltip.
        assert sizes and "Avg. forecast error" in sizes["text"], (style, sizes)
        assert all(sizes["lead"] > o for o in sizes["others"]), (style, sizes)
        assert "Forecast ran low by" in inner(page, ".fg-summary"), style
    mount(page, cfg("columns"))
    assert "Forecast ran low by" in inner(page, ".fg-summary")


@check("DRAWN-nice-ticks")
def drawn_ticks(page):
    for style in ("lines", "columns", "rows"):
        mount(page, cfg(style))
        ticks = [float(t.replace(",", "").replace("−", "-")) for t in texts(page, ".fg-tick")]
        assert len(ticks) >= 3, (style, ticks)
        step = min(abs(b - a) for a, b in zip(sorted(ticks), sorted(ticks)[1:]))
        mant = step / 10 ** math.floor(math.log10(step))
        assert any(abs(mant - m) < 1e-9 for m in (1, 2, 2.5, 5)), (style, ticks)
        assert all(abs(t / step - round(t / step)) < 1e-9 for t in ticks), (style, ticks)


@check("DRAWN-A-last-dot-sign-coloured-bold-label")
def drawn_a(page):
    mount(page, cfg("lines"))
    dot = page.evaluate("document.querySelector('circle.fg-last-dot')?.getAttribute('fill')")
    assert dot and dot.lower() == "#217a40", dot
    weight = page.evaluate("getComputedStyle(document.querySelector('.fg-last')).fontWeight")
    assert int(weight) >= 700, weight
    mount(page, cfg("lines", objects={"comparison": {"polarity": "bad"}}))
    dot = page.evaluate("document.querySelector('circle.fg-last-dot')?.getAttribute('fill')")
    assert dot and dot.lower() == "#b52a65", dot


@check("DRAWN-B-forecast-caption-on-zero-line")
def drawn_b(page):
    mount(page, cfg("columns"))
    info = page.evaluate("""()=>{const c=document.querySelector('.fg-zero-caption'),z=document.querySelector('.fg-zero');
      if(!c||!z)return null;const a=c.getBoundingClientRect(),b=z.getBoundingClientRect();return {t:c.textContent,d:b.top-a.bottom};}""")
    assert info and info["t"] == "Forecast" and -1 <= info["d"] <= 8, info


@check("DRAWN-C-bold-miss-legend-scale-visible")
def drawn_c(page):
    for size in ((720, 400), (300, 200)):
        mount(page, cfg("rows", size))
        weights = page.evaluate("()=>[...document.querySelectorAll('.fg-miss')].map(e=>getComputedStyle(e).fontWeight)")
        assert weights and all(int(w) >= 700 for w in weights), weights
        ticks = page.evaluate(VISIBLE, ".fg-tick")
        assert ticks and all(t["full"] for t in ticks), (size, ticks)


@check("DRAWN-shading-opacity-dark")
def drawn_shade(page):
    for mode, page_bg in (("light", "#ffffff"), ("dark", "#15151e")):
        mount(page, cfg("lines", mode=mode, page=page_bg))
        polys = page.evaluate("()=>[...document.querySelectorAll('polygon')].map(p=>[p.getAttribute('fill'),p.getAttribute('fill-opacity')])")
        assert polys and all(abs(float(o) - 0.3) < 1e-9 for _, o in polys), polys
        surface = parse_rgb(page.evaluate("getComputedStyle(document.querySelector('.forecast-gap')).backgroundColor"))[:3]
        worst = min(ratio(tuple(s + (c - s) * 0.3 for s, c in zip(surface, hex_rgb(f))), surface) for f, _ in polys)
        assert worst >= 1.2, (mode, worst)


# ---------------- Reviewer mutants, each with a real case ----------------
@check("MUT-polarity-bad")
def mut_polarity(page):
    mount(page, cfg("columns", objects={"comparison": {"polarity": "bad"}}))
    fills = page.evaluate("()=>[...document.querySelectorAll('[role=button] rect:not(.fg-hit)')].map(r=>r.getAttribute('fill'))")
    assert fills[0].lower() == "#217a40" and fills[3].lower() == "#b52a65", fills[:4]
    mount(page, cfg("columns", objects={"comparison": {"polarity": "neutral"}}))
    # Fix round 2 item 10: with one shared colour, below-forecast bars are hollow; their colour is the outline.
    fills = page.evaluate("()=>[...document.querySelectorAll('[role=button] rect:not(.fg-hit)')].map(r=>r.getAttribute(r.getAttribute('stroke-width')==='1.5'?'stroke':'fill'))")
    assert set(f.lower() for f in fills) == {"#a36309"}, set(fills)


@check("MUT-negative-bias-notice")
def mut_negnotice(page):
    mount(page, cfg(rows=NEG))
    assert STRINGS["negativeBias"].split(":")[0] in inner(page, ".fg-notices")


@check("MUT-padding-and-bracket-clearance")
def mut_padding(page):
    for pad, want in ((0, 2), (40, 42)):
        mount(page, cfg(objects={"contentPadding": {"top": pad, "left": pad, "right": pad, "bottom": pad}}))
        d = page.evaluate("""()=>{const r=document.querySelector('.forecast-gap').getBoundingClientRect(),
          s=document.querySelector('.fg-summary').getBoundingClientRect();return [s.top-r.top,s.left-r.left];}""")
        assert all(abs(v - want) < 0.6 for v in d), (pad, d)


@check("MUT-show-bias")
def mut_showbias(page):
    mount(page, cfg(objects={"comparison": {"showBias": False}}))
    s = inner(page, ".fg-summary")
    assert "Bias" not in s and "bias" not in s and "ran low" not in s, s
    mount(page, cfg())
    assert "Forecast ran low by" in inner(page, ".fg-summary")


@check("MUT-label-last")
def mut_labellast(page):
    mount(page, cfg("lines", objects={"comparison": {"labelLast": False}}))
    assert page.locator(".fg-last").count() == 0
    mount(page, cfg("lines"))
    assert page.locator(".fg-last").count() == 1
    assert page.locator(".fg-last").text_content() == "214"


@check("MUT-crossing-split")
def mut_crossing(page):
    mount(page, cfg("lines"))
    # Gaps -36,-61,-67,+14,+18,+3,+28,+21,-2,+141: 9 segments, 3 sign crossings -> 12 polygons.
    # Desktop fix round 1, fix 3: each segment is also cut at its midpoint (each half belongs to its own period, so a
    # selection dims it with that period): 9 x 2 + 3 crossings = 21 pieces; segment 3 (-67 -> +14) crosses at t = .83,
    # so its pieces are red, red, green at indices 4, 5, 6. Expected before: 12 pieces, red at 2 and green at 3.
    polys = page.evaluate("()=>[...document.querySelectorAll('polygon')].map(p=>p.getAttribute('fill'))")
    assert len(polys) == 21, polys
    assert polys[5].lower() == "#b52a65" and polys[6].lower() == "#217a40", polys[:8]


# ---------------- Format pane states beyond defaults ----------------
@check("PANE-states")
def pane(page):
    mount(page, cfg("lines", objects={"comparison": {"showLegend": False}}))
    assert page.locator(".fg-legend").count() == 0
    mount(page, cfg("columns", objects={"comparison": {"fontSize": 20}}))
    sizes = set(page.evaluate("()=>[...document.querySelectorAll('.fg-period,.fg-tick')].map(t=>t.getAttribute('font-size'))"))
    assert sizes == {"20"}, sizes
    mount(page, cfg("rows", objects={"titleSettings": {"showTitle": True, "titleText": "Releases: actual vs forecast"}}))
    assert page.locator(".fg-title").inner_text() == "Releases: actual vs forecast"
    assert not page.evaluate(GLYPHS)
    # Fix round 4: grouping follows the measure's format ("0" has none), so the fixture states "#,0".
    mount(page, cfg("lines", objects={"comparison": {"displayUnits": "none"}}, rows=BIG, formats={"actual": "#,0", "forecast": "#,0"}))
    assert any("," in t for t in texts(page, ".fg-tick")), texts(page, ".fg-tick")


def main():
    wanted = sys.argv[1:]
    if not any(not wanted or any(w in c[0] for w in wanted) for c in CHECKS):
        print(f"ERROR no checks selected by {wanted}")
        raise SystemExit(2)
    failed, errored = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=CHROME, ignore_default_args=["--hide-scrollbars"])
        print(f"BROWSER {browser.version} {os.environ.get('FG_CHROME') or 'playwright default'}", flush=True)
        page = browser.new_page(viewport={"width": 1250, "height": 750}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_content(page_html())
        print(f"DOCUMENT {assert_mode(page)}", flush=True)
        page.add_script_tag(path=bundle_path())
        page.add_script_tag(path=str(ROOT / "tests/host.js"))
        for name, fn in CHECKS:
            if wanted and not any(w in name for w in wanted):
                continue
            try:
                fn(page)
                print(f"PASS {name}", flush=True)
            except AssertionError as e:
                if own_assertion(e, __file__):  # fix round 6, item 13: only this file's own assertions are findings
                    failed.append(name)
                    print(f"FAIL {name}: {type(e).__name__}: {str(e)[:600]}", flush=True)
                else:
                    errored.append(name)
                    print(f"ERROR {name}: assertion inside a helper, not this suite: {str(e)[:600]}", flush=True)
            except Exception as e:  # noqa: BLE001 - fix round 3: a harness error is reported, never counted as a finding
                errored.append(name)
                print(f"ERROR {name}: {type(e).__name__}: {str(e)[:600]}", flush=True)
        if errors:
            failed.append("page-errors")
            print("FAIL page-errors:", errors[:3])
        browser.close()
    total = len([c for c in CHECKS if not wanted or any(w in c[0] for w in wanted)])
    print(f"FIX1 {total - len([f for f in failed if f != 'page-errors']) - len(errored)}/{total} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
