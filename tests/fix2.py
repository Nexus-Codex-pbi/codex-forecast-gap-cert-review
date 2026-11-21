"""Fix round 2 assertions (reviewer items 1-10 and the reviewer's surviving mutants).

Each check is named; the runner prints PASS/FAIL per check and exits 1 if any check fails.
ITEM checks were written before their fix and run red at 1281945 (tests/receipts/fix2/red-*.txt).
MUT2 checks pin behaviour that already holds and must fail under the named reviewer mutant.
Chromium runs with scrollbars SHOWN (Playwright's default --hide-scrollbars is removed).
Usage: python3 -B tests/fix2.py [name-substring ...]
"""
import json
import os
import re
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
from fix1 import cfg, mount, texts, inner, VISIBLE, BIG, AXIS_EXCUSED  # noqa: E402

MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def dated(pairs):
    """Rows whose Period is a real date (dateTime category); pair with DATE_OPTS for "MMM yyyy" labels."""
    return [dict(category=f"@@date:{2025 + i // 12}-{i % 12 + 1:02d}-01", actual=a, forecast=f) for i, (a, f) in enumerate(pairs)]


DATE_OPTS = dict(categoryType="dateTime", categoryFormat="MMM yyyy")
PAIRS = [(r["actual"], r["forecast"]) for r in ROWS]
SALES = [(812000 + i * 3100, 805000 + i * 3000) for i in range(18)]
FLAT = [(1234567890 + i * 1000, 1234000000 + i * 900) for i in range(12)]
# The last actual falls 45% under a forecast that keeps rising: both lines run up-left through "above".
DROP = [(812000 + i * 3100, 805000 + i * 3000) for i in range(9)] + [(470000, 845000)]
SIZES5 = [(200, 150), (300, 200), (440, 300), (720, 400), (1200, 700)]
MINUS = "−"

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


def launch(pw):
    b = pw.chromium.launch(headless=True, executable_path=CHROME, ignore_default_args=["--hide-scrollbars"])
    print(f"BROWSER {b.version} {os.environ.get('FG_CHROME') or 'playwright default'}", flush=True)
    return b


# ---------------- Item 1: Keep report colours defaults to false ----------------
@check("ITEM1-keep-report-colours-default-false")
def item1(page):
    stroke = lambda: page.evaluate("document.querySelector('svg path.fg-actual-line').getAttribute('stroke')").lower()
    ink = lambda: page.evaluate("getComputedStyle(document.querySelector('.forecast-gap')).getPropertyValue('--fg-ink').trim()").lower()
    # Forced Dark, Keep report colours never touched: the guard must reject a near-invisible author colour
    # and replace it with the default (the mode ink for Actual).
    mount(page, cfg(mode="dark", page="#15151e", objects={"comparison": {"actualColor": {"solid": {"color": "#202030"}}}}))
    assert stroke() != "#202030", ("default keepReportColours kept an invisible colour", stroke())
    assert stroke() == ink(), ("guard-rejected colour not replaced by the default", stroke(), ink())
    # The pane carries the suite description and its localisation key.
    src = (ROOT / "src/settings.ts").read_text()
    m = re.search(r"keepReportColours\s*=\s*new f\.ToggleSwitch\(\{(.*?)\}\)", src, re.S)
    assert m, "keepReportColours is not a ToggleSwitch with its own options"
    body = m.group(1)
    assert re.search(r"value:\s*false", body), body
    want = "In Dark, Light and Neon modes, keep every colour set in this report (including conditional formatting) instead of replacing low-contrast ones"
    assert want in body, "suite description missing"
    key = re.search(r'descriptionKey:\s*"([^"]+)"', body)
    assert key, "descriptionKey missing"
    res = json.loads((ROOT / "stringResources/en-US/resources.resjson").read_text())
    assert res.get(key.group(1)) == want, ("resjson description", key.group(1), res.get(key.group(1)))
    caps = json.loads((ROOT / "capabilities.json").read_text())
    prop = caps["objects"]["codexTheme"]["properties"]["keepReportColours"]
    assert prop.get("description") == want, prop


# ---------------- Item 2: the last-point label is never struck through ----------------
LAST_HITS = """() => {
 const last=document.querySelector('.fg-last'); if(!last) return {label:null,hits:0,dots:0};
 const b=last.getBoundingClientRect(), h=b.bottom-b.top;
 const g={l:b.left,r:b.right,t:b.top+h*.2,b:b.bottom-h*.18};
 let hits=0, dots=0;
 for(const path of document.querySelectorAll('path.fg-actual-line, path.fg-forecast-line')){
  const m=path.getScreenCTM(), L=path.getTotalLength();
  for(let s=0;s<=L;s+=0.5){const p=path.getPointAtLength(s);const x=m.a*p.x+m.c*p.y+m.e,y=m.b*p.x+m.d*p.y+m.f;
   if(x>=g.l&&x<=g.r&&y>=g.t&&y<=g.b)hits++;}
 }
 for(const c of document.querySelectorAll('.fg-plot circle')){const r=c.getBoundingClientRect();
  if(Math.min(r.right,g.r)-Math.max(r.left,g.l)>0&&Math.min(r.bottom,g.b)-Math.max(r.top,g.t)>0)dots++;}
 return {label:last.textContent,hits,dots};
}"""


@check("ITEM2-last-label-not-struck-by-lines")
def item2(page):
    bad, shown, n = [], 0, 0
    # Brief fixtures (sloped sales, flat 1.23bn) plus a falling series whose lines run through the space
    # above-left of the last point, so "above" alone cannot pass.
    for name, pairs in (("sales", SALES), ("flat", FLAT), ("falling", SALES[::-1]), ("drop", DROP)):
        for size in SIZES5:
            for units in ("auto", "none"):
                mount(page, cfg("lines", size, rows=dated(pairs), objects={"comparison": {"displayUnits": units}}, **DATE_OPTS))
                r = page.evaluate(LAST_HITS)
                n += 1
                shown += r["label"] is not None
                if r["hits"] or r["dots"]:
                    bad.append((name, size, units, r))
    print(f"    ITEM2 {n} cases, label shown in {shown}, struck {len(bad)}")
    assert not bad, f"{len(bad)} of {n} struck: {bad[:4]}"
    # The value stays reachable when the label is dropped: the last mark's aria-label carries it.
    # Fix round 4: thousands separators come from the measure's format (Learn: only a comma between digit
    # placeholders groups), so this fixture states a grouped format; the host default "0" prints 864700.
    mount(page, cfg("lines", (200, 150), rows=dated(SALES), formats={"actual": "#,0", "forecast": "#,0"}, **DATE_OPTS))
    aria = page.evaluate("[...document.querySelectorAll('[role=button]')].at(-1).getAttribute('aria-label')")
    assert "864,700" in aria, aria


# ---------------- Item 3: an explicit Display units choice is never overridden ----------------
SUFFIX = re.compile(r"\d(K|M|bn)$")


@check("ITEM3-explicit-display-units-honoured")
def item3(page):
    bad, n = [], 0
    flat = [dict(category=f"P{i+1}", actual=a, forecast=f) for i, (a, f) in enumerate(FLAT)]
    for style in ("lines", "columns", "rows"):
        for size in ((200, 150), (300, 200), (720, 400)):
            for name, rows in (("big", BIG), ("flat", flat)):
                for units, want in (("none", None), ("thousands", "K"), ("millions", "M"), ("billions", "bn")):
                    mount(page, cfg(style, size, rows=rows, objects={"comparison": {"displayUnits": units}}))
                    n += 1
                    ticks = texts(page, ".fg-tick")
                    values = texts(page, ".fg-value, .fg-last, .fg-gap")
                    for t in ticks + values:
                        m = SUFFIX.search(t)
                        got = m.group(1) if m else None
                        if t != "—" and got != want:
                            bad.append((style, size, name, units, t))
    assert not bad, f"{len(bad)} texts in {n} renders: {bad[:6]}"


# ---------------- Item 4: notices never collapse the plot at compact sizes ----------------
NOTICE_PAIRS = [(-a, -f) for a, f in PAIRS]
NOTICE_PAIRS[2] = (None, -30)
NOTICE_PAIRS[4] = (0, -12)
FIT = """() => {
 const root=document.querySelector('.forecast-gap'), c=root.querySelector('.fg-content'), cs=getComputedStyle(c), cr=c.getBoundingClientRect();
 const inner={l:cr.left+parseFloat(cs.paddingLeft),t:cr.top+parseFloat(cs.paddingTop),r:cr.right-parseFloat(cs.paddingRight),b:cr.bottom-parseFloat(cs.paddingBottom)};
 // Fix round 5: a card too short for any plot sheds it (item 5); a missing plot is a 0 px plot, a finding, not a crash.
 const plot=root.querySelector('.fg-plot'), pr=plot?plot.getBoundingClientRect():{top:0,bottom:0,left:0,right:0,height:0}, out=[];
 if(!plot) out.push('no plot drawn');
 for(const el of c.children){const r=el.getBoundingClientRect(); if(r.height<1)continue;
  if(r.bottom>inner.b+.5||r.top<inner.t-.5||r.right>inner.r+.5||r.left<inner.l-.5) out.push('outside content box: '+el.className);}
 for(const el of plot?plot.querySelectorAll('svg text, svg circle, svg rect:not(.fg-hit), svg path, svg polygon'):[]){
  if(el.closest('.fg-rowbody'))continue; const r=el.getBoundingClientRect(); if(r.width<=0&&r.height<=0)continue;
  if(r.bottom>pr.bottom+.5||r.top<pr.top-.5||r.right>pr.right+.5||r.left<pr.left-.5) out.push('clipped by plot: '+(el.getAttribute('class')||el.tagName)+' '+(el.textContent||'').slice(0,20));}
 const n=root.querySelector('.fg-notices');
 return {problems:out, plotH:pr.height, noticesH:n?n.getBoundingClientRect().height:0,
   noticeText:n?n.textContent:'', title:n?(n.querySelector('[title]')||n).title:''};
}"""


@check("ITEM4-compact-notices-fold-plot-keeps-height")
def item4(page):
    bad = []
    rows = [dict(category=f"{MON[i % 12]} {2025 + i // 12}", actual=a, forecast=f) for i, (a, f) in enumerate(NOTICE_PAIRS)]
    want = ["incomplete pair", "zero actual", STRINGS["negativeBias"].split(":")[0]]
    for style in ("lines", "columns", "rows"):
        for size, title in (((200, 150), "Net migration vs forecast"), ((300, 200), "Net migration vs forecast"),
                            ((240, 170), "Net migration versus forecast by month"), ((200, 130), "Net migration versus forecast by month")):
            if style == "rows" and size == (200, 130):
                continue  # rows at tiny heights: item 5
            mount(page, cfg(style, size, rows=rows, objects={"titleSettings": {"showTitle": True, "titleText": title}}))
            r = page.evaluate(FIT)
            key = (style, size)
            if r["problems"]:
                bad.append((key, r["problems"][:3]))
            if size == (200, 130):
                continue  # beyond the brief's sizes: only "nothing clipped" is required; the plot may lose its axis
            if r["plotH"] < 60:
                bad.append((key, "plot height", round(r["plotH"], 1)))
            if r["noticesH"] > 20:
                bad.append((key, "notices take more than one line", round(r["noticesH"], 1)))
            for w in want:
                if w not in r["noticeText"] or w not in r["title"]:
                    bad.append((key, "notice not reachable (text + tooltip)", w))
            axis = page.evaluate(VISIBLE, ".fg-tick" if style == "rows" else ".fg-period")
            if not any(a["full"] for a in axis):
                why = page.evaluate(AXIS_EXCUSED)  # fix round 12: R10 / R7, measured independently (fix1)
                if why:
                    print(f"    ITEM4 {key}: no axis by ruling: {why}")
                    continue
                bad.append((key, "no fully visible axis label"))
    assert not bad, f"{len(bad)} findings: {bad[:6]}"


# ---------------- Item 5: rows at tiny sizes and large fonts: no clipped text, every row has its period ----------------
ROWS_FIT = """() => {
 const root=document.querySelector('.forecast-gap'), plot=root.querySelector('.fg-plot'), pr=plot.getBoundingClientRect();
 const body=root.querySelector('.fg-rowbody'), br=body.getBoundingClientRect(), out=[];
 for(const t of plot.querySelectorAll('.fg-rowhead text, .fg-rowfoot text')){const r=t.getBoundingClientRect();
  const vis=Math.max(0,Math.min(r.bottom,pr.bottom)-Math.max(r.top,pr.top))*Math.max(0,Math.min(r.right,pr.right)-Math.max(r.left,pr.left));
  if(vis<r.width*r.height-0.5) out.push('clipped '+t.getAttribute('class')+' '+t.textContent+' '+Math.round(100*vis/(r.width*r.height))+'%');}
 const groups=[...body.querySelectorAll('[role=button]')];
 let full=0;
 for(const g of groups){const r=g.getBoundingClientRect();
  if(r.top>=br.top-.5&&r.bottom<=br.bottom+.5){full++;
   const l=g.querySelector('.fg-label'); if(!l||!l.textContent.trim()) out.push('row without period label');
   for(const t of g.querySelectorAll('text')){const q=t.getBoundingClientRect(); if(q.left<br.left-.5||q.right>Math.min(br.right,br.left+body.clientWidth)+.5) out.push('cut sideways '+t.textContent);}}}
 if(br.bottom>pr.bottom+.5) out.push('row body runs past the plot');
 // Priority: the column heads yield before the scale footer.
 if(!root.querySelector('.fg-rowfoot') && root.querySelector('.fg-rowhead')) out.push('scale dropped while column heads kept');
 return {problems:out, full, rows:groups.length};
}"""


@check("ITEM5-rows-tiny-sizes-fonts-no-clipping")
def item5(page):
    bad = []
    for size in ((200, 150), (300, 200)):
        for font in (12, 18, 24):
            mount(page, cfg("rows", size, rows=dated(PAIRS), objects={"comparison": {"fontSize": font}}, **DATE_OPTS))
            r = page.evaluate(ROWS_FIT)
            if r["problems"] or r["full"] < 1:
                bad.append((size, font, r["full"], r["problems"][:4]))
    assert not bad, f"{len(bad)} cases: {bad[:6]}"


# ---------------- Item 6: rows grid never crosses a row's text ----------------
GRID_CROSS = """() => {
 const segs=[];
 for(const g of document.querySelectorAll('.fg-rowbody .fg-grid')){
  const m=g.getScreenCTM(), P=(x,y)=>[m.a*x+m.c*y+m.e, m.b*x+m.d*y+m.f];
  if(g.tagName==='line'){segs.push([...P(+g.getAttribute('x1'),+g.getAttribute('y1')),...P(+g.getAttribute('x2'),+g.getAttribute('y2'))]);continue;}
  const d=g.getAttribute('d')||'', re=/M\\s*([-\\d.e]+)[ ,]([-\\d.e]+)\\s*V\\s*([-\\d.e]+)/g; let k;
  while(k=re.exec(d)) segs.push([...P(+k[1],+k[2]),...P(+k[1],+k[3])]);
 }
 const out=[];
 for(const t of document.querySelectorAll('.fg-rowbody text')){const b=t.getBoundingClientRect(); if(b.width<1)continue;
  if(segs.some(([x1,y1,x2,y2])=>Math.max(x1,x2)>b.left+.5&&Math.min(x1,x2)<b.right-.5&&Math.max(y1,y2)>b.top+.5&&Math.min(y1,y2)<b.bottom-.5)) out.push(t.textContent);}
 return {crossed:out, segments:segs.length};
}"""


@check("ITEM6-rows-grid-stays-in-track-band")
def item6(page):
    bad = []
    for size in ((200, 150), (300, 200), (380, 400), (720, 400)):
        for theme in ({}, {"highContrast": True, "page": "#000000"}):
            hc = bool(theme)
            for font in (12, 18):
                mount(page, cfg("rows", size, rows=dated(PAIRS), objects={"comparison": {"fontSize": font}}, **DATE_OPTS, **({"highContrast": True} if hc else {})))
                r = page.evaluate(GRID_CROSS)
                if r["crossed"] or not r["segments"]:
                    bad.append((size, font, "hc" if hc else "light", r["segments"], r["crossed"][:6]))
    assert not bad, f"{len(bad)} cases: {bad[:6]}"


# ---------------- Item 7: every harness shows scrollbars; the docs say so truthfully ----------------
@check("ITEM7-harness-shows-scrollbars")
def item7(page):
    width = page.evaluate("""()=>{const d=document.createElement('div');d.style.cssText='width:100px;height:50px;overflow:scroll';
      document.body.appendChild(d);const w=d.offsetWidth-d.clientWidth;d.remove();return w;}""")
    assert width > 0, f"this harness hides scrollbars (scrollbar width {width})"
    bad = []
    for name in ("tests/browser.py", "tests/fix1.py"):
        src = (ROOT / name).read_text()
        launches = re.findall(r"chromium\.launch\(([^)]*)\)", src)
        if not launches or not all('ignore_default_args=["--hide-scrollbars"]' in a for a in launches):
            bad.append((name, launches))
    for name in ("REPORT.md", "tests/README.md"):
        text = (ROOT / name).read_text()
        if re.search(r"No scrollbar-hiding normalization is used|Scrollbars are not hidden\.", text):
            bad.append((name, "claims scrollbars were never hidden"))
        if "--hide-scrollbars" not in text:
            bad.append((name, "does not state the --hide-scrollbars handling"))
    assert not bad, bad


# ---------------- Item 8: period labels that fit are all drawn, middle-anchored and inside the plot ----------------
@check("ITEM8-period-labels-all-drawn-when-they-fit")
def item8(page):
    bad = []
    for style in ("lines", "columns"):
        for size, n in (((720, 400), 10), ((1200, 700), 10), ((1200, 700), 18)):
            mount(page, cfg(style, size, rows=dated((PAIRS * 2)[:n]), **DATE_OPTS))
            labels = page.evaluate("""()=>{const p=document.querySelector('.fg-plot').getBoundingClientRect();
              return [...document.querySelectorAll('.fg-period')].map(t=>{const r=t.getBoundingClientRect();
                return {t:t.textContent,a:t.getAttribute('text-anchor'),in:r.left>=p.left-.5&&r.right<=p.right+.5}});}""")
            if len(labels) != n:
                bad.append((style, size, n, "drawn", len(labels), [l["t"] for l in labels]))
            if any(l["a"] != "middle" or not l["in"] for l in labels):
                bad.append((style, size, n, "anchor/bounds", [(l["t"], l["a"], l["in"]) for l in labels if l["a"] != "middle" or not l["in"]][:4]))
            if any("…" in l["t"] for l in labels):
                bad.append((style, size, n, "ellipsised"))
    # Small plots: fewer labels, never ellipsised "MMM yyyy" stubs when one full label fits.
    for style in ("lines", "columns"):
        for size in ((200, 150), (300, 200)):
            mount(page, cfg(style, size, rows=dated(PAIRS), **DATE_OPTS))
            labels = texts(page, ".fg-period")
            if not labels and page.evaluate(AXIS_EXCUSED):  # fix round 12: R10, measured independently (fix1)
                print(f"    ITEM8 {style} {size}: no period axis by ruling: {page.evaluate(AXIS_EXCUSED)}")
                continue
            if not labels or any("…" in t for t in labels):
                bad.append((style, size, "small plot labels", labels))
    assert not bad, f"{len(bad)} cases: {bad[:6]}"


# ---------------- Item 9: signs and wording ----------------
ALL_TEXT = "()=>{const r=document.querySelector('.forecast-gap');const w=document.createTreeWalker(r,NodeFilter.SHOW_TEXT);const o=[];let n;while(n=w.nextNode()){if(n.parentElement.closest('title'))continue;if(n.textContent.trim())o.push(n.textContent)}return o}"
HYPHEN_NUMBER = re.compile(r"(^|[^\w])-\d")


@check("ITEM9-signs-and-wording")
def item9(page):
    bad = []
    simple = lambda pairs: [dict(category=f"P{i+1}", actual=a, forecast=f) for i, (a, f) in enumerate(pairs)]
    # (a) bias unavailable because actuals sum to zero; (b) unstable when |sum A| < 10% of sum |A|.
    mount(page, cfg(rows=simple([(10, 12), (-10, -9)])))
    if "sum to zero" not in inner(page, ".fg-notices"):
        bad.append(("zero-sum notice", inner(page, ".fg-notices")))
    mount(page, cfg(rows=simple([(100, 110), (-95, -90)])))
    if "under 10%" not in inner(page, ".fg-notices"):
        bad.append(("unstable notice", inner(page, ".fg-notices")))
    mount(page, cfg(rows=simple([(100, 110), (-50, -45)])))  # |50| / 150 = 33%: no notice
    if "under 10%" in inner(page, ".fg-notices") or "sum to zero" in inner(page, ".fg-notices"):
        bad.append(("unstable notice on a stable total", inner(page, ".fg-notices")))
    # (c) compact "<0.1%" bias keeps its sign and its direction.
    for f, sign, word in ((1000000.5, "+", "high"), (999999.5, MINUS, "low")):
        mount(page, cfg("lines", (200, 150), rows=simple([(1000000, f)])))
        b = inner(page, ".fg-bias")
        if "<0.1%" not in b or sign not in b or word not in b:
            bad.append(("compact tiny bias", f, b))
    # (d) signed gap labels in Columns and Rows; (e) U+2212 everywhere, never a hyphen before a digit.
    for style, sel in (("columns", ".fg-value"), ("rows", ".fg-gap")):
        mount(page, cfg(style, (720, 400)))
        vals = texts(page, sel)
        if "+141" not in vals or MINUS + "36" not in vals:
            bad.append((style, "signed gap labels", vals))
        if any(v not in ("0", "—") and v[0] not in ("+", MINUS) for v in vals):
            bad.append((style, "unsigned gap label", vals))
    for style in ("lines", "columns", "rows"):
        for rows in (None, simple(NOTICE_PAIRS)):
            mount(page, cfg(style, (720, 400), rows=rows))
            hy = [t for t in page.evaluate(ALL_TEXT) if HYPHEN_NUMBER.search(t)]
            if hy:
                bad.append((style, "hyphen-minus numbers", hy[:5]))
            ticks = texts(page, ".fg-tick")
            if rows and not any(t.startswith(MINUS) for t in ticks):
                bad.append((style, "negative ticks without U+2212", ticks))
    # (f) singular and plural notices.
    for pairs, want in (([(None, 1), (1, 2)], "1 incomplete pair excluded"), ([(None, 1), (None, 2), (1, 2)], "2 incomplete pairs excluded"),
                        ([(0, 1), (1, 2)], "1 zero actual excluded from MAPE"), ([(0, 1), (0, 3), (1, 2)], "2 zero actuals excluded from MAPE")):
        mount(page, cfg(rows=simple(pairs)))
        got = inner(page, ".fg-notices")
        if want not in got.split("\n"):
            bad.append(("plural", want, got))
    assert not bad, f"{len(bad)} findings: {bad[:8]}"


# ---------------- Item 10: columns legend swatches distinguishable without colour ----------------
SWATCH = """()=>{const k=e=>['fill','stroke','stroke-dasharray'].map(a=>e.getAttribute(a)||'').join('|');
 const keys=[...document.querySelectorAll('.fg-legend svg rect')].map(k);
 const bars=[...document.querySelectorAll('[role=button] rect.fg-bar')].map(k);
 return {keys,bars};}"""


@check("ITEM10-columns-legend-swatches-distinct")
def item10(page):
    bad = []
    # Business gaps: index 0 is -36 (below forecast), index 9 is +141 (above).
    for name, extra, obj in (("hc", {"highContrast": True, "page": "#000000"}, None), ("neutral", {}, {"comparison": {"polarity": "neutral"}})):
        mount(page, cfg("columns", (720, 400), objects=obj, **{k: v for k, v in extra.items() if k != "page"}))
        r = page.evaluate(SWATCH)
        if len(r["keys"]) != 2 or r["keys"][0] == r["keys"][1]:
            bad.append((name, "legend swatches identical", r["keys"]))
        elif r["bars"][9] != r["keys"][0] or r["bars"][0] != r["keys"][1]:
            bad.append((name, "bars do not match their legend swatch", r["keys"], r["bars"][0], r["bars"][9]))
    assert not bad, bad


# ---------------- Deviation (found writing MUT2): drawn text must not swallow clicks meant for a mark ----------------
@check("DEV-labels-do-not-intercept-mark-clicks")
def dev_pointer(page):
    bad = []
    for style in ("lines", "columns", "rows"):
        mount(page, cfg(style))
        hits = page.evaluate("""()=>[...document.querySelectorAll('.fg-plot svg text')].filter(t=>{
            const r=t.getBoundingClientRect(); if(r.width<1)return false;
            if(t.closest('[role=button]'))return false;
            const all=document.elementsFromPoint(r.left+r.width/2,r.top+r.height/2);
            return all[0]===t && all.some(e=>e.closest&&e.closest('[role=button]'));}).map(t=>t.textContent)""")
        if hits:
            bad.append((style, hits[:5]))
    assert not bad, bad


# ---------------- Reviewer's surviving mutants: pin existing behaviour with a non-timing catcher ----------------
@check("MUT2-background-click-clears-selection")
def mut2_bg(page):
    mount(page, cfg("columns"))
    # Fix round 5, item 1: a gap label's pointer target (rect.fg-labelhit, data-hit-row = its own period) lies over its
    # bar, so Playwright's actionability check sees it "intercept" the click and times out. The pointer still reaches
    # the same period (fix5 ITEM1 pins that), so the mark clicks are dispatched at the mark's centre with force.
    page.locator("svg [role=button]").nth(2).click(force=True)
    before = page.evaluate("TBH.instances.host.receipts.clearCalls")
    page.locator(".fg-summary").click(modifiers=["Control"])
    assert page.evaluate("TBH.instances.host.receipts.clearCalls") == before, "Ctrl+click on the background cleared"
    page.locator(".fg-summary").click()
    assert page.evaluate("TBH.instances.host.receipts.clearCalls") == before + 1, "background click did not clear"
    page.locator("svg [role=button]").nth(3).click(force=True)
    assert page.evaluate("TBH.instances.host.receipts.clearCalls") == before + 1, "a mark click cleared"


@check("MUT2-allow-interactions-false-blocks-keyboard-select")
def mut2_allow(page):
    mount(page, cfg("columns", allowInteractions=False))
    page.locator(".forecast-gap [tabindex='0']").focus()
    page.keyboard.press("Enter")
    page.keyboard.press(" ")
    assert not page.evaluate("TBH.instances.host.receipts.selectCalls"), page.evaluate("TBH.instances.host.receipts.selectCalls")


@check("MUT2-two-digit-year")
def mut2_yy(page):
    mount(page, cfg("columns", rows=dated(PAIRS), categoryType="dateTime", categoryFormat="MMM yy"))
    labels = texts(page, ".fg-period")
    assert "Jan 25" in labels and "Oct 25" in labels, labels


@check("MUT2-exponent-from-1e15")
def mut2_exp(page):
    rows = [dict(category=f"P{i+1}", actual=3e25 + i * 1e24, forecast=2.9e25 + i * 1e24) for i in range(6)]
    for style in ("lines", "columns"):
        mount(page, cfg(style, rows=rows, objects={"comparison": {"displayUnits": "none"}}))
        ticks = texts(page, ".fg-tick")
        nonzero = [t for t in ticks if t != "0"]
        assert nonzero and all("E" in t and "e" not in t and len(t) <= 12 for t in nonzero), (style, ticks)  # fix round 6, item 8: uppercase E


@check("MUT2-row-separators-only-in-two-line-layout")
def mut2_seps(page):
    mount(page, cfg("rows", (720, 400)))
    assert page.evaluate("document.querySelectorAll('.fg-sep').length") == 0
    mount(page, cfg("rows", (300, 200)))
    assert page.evaluate("document.querySelectorAll('.fg-sep').length") > 0


def main():
    wanted = sys.argv[1:]
    if not any(not wanted or any(w in c[0] for w in wanted) for c in CHECKS):
        print(f"ERROR no checks selected by {wanted}")
        raise SystemExit(2)
    failed, errored = [], []
    with sync_playwright() as pw:
        browser = launch(pw)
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
                    print(f"FAIL {name}: {type(e).__name__}: {str(e)[:700]}", flush=True)
                else:
                    errored.append(name)
                    print(f"ERROR {name}: assertion inside a helper, not this suite: {str(e)[:600]}", flush=True)
            except Exception as e:  # noqa: BLE001 - fix round 3: a harness error is reported, never counted as a finding
                errored.append(name)
                print(f"ERROR {name}: {type(e).__name__}: {str(e)[:700]}", flush=True)
        if errors:
            failed.append("page-errors")
            print("FAIL page-errors:", errors[:3])
        browser.close()
    total = len([c for c in CHECKS if not wanted or any(w in c[0] for w in wanted)])
    print(f"FIX2 {total - len([f for f in failed if f != 'page-errors']) - len(errored)}/{total} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
