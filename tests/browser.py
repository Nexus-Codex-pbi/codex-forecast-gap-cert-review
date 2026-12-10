"""Serial Chromium verification; all output stays in this visual's tests/out."""
import json
import os
import time
from pathlib import Path
CHROME = os.environ.get("FG_CHROME") or None  # fix round 4: the browser executable under test
from playwright.sync_api import sync_playwright
from harness_page import page_html, assert_mode, bundle_path  # noqa: E402
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests/out"
OUT.mkdir(exist_ok=True)
CAP = OUT / "captures"
CAP.mkdir(exist_ok=True)
STRINGS = json.loads((ROOT/"stringResources/en-US/resources.resjson").read_text())
PAIRS = json.loads((ROOT/"tests/cases.json").read_text())[0]["pairs"]
ROWS = [dict(category=f"{i+1:02d}", actual=a, forecast=f) for i,(a,f) in enumerate(PAIRS)]
THEMES = {
    "light": {"objects":{"codexTheme":{"mode":"light"}}},
    "dark": {"objects":{"codexTheme":{"mode":"dark"}}, "pageBackground":"#15151e"},
    "neon": {"objects":{"codexTheme":{"mode":"dark","neon":True}}, "pageBackground":"#15151e"},
    "hc": {"highContrast":True,"pageBackground":"#000000"},
    # Show Background off on a dark report page (2026-11-17 amendment column).
    "bgoff-darkpage": {"objects":{"codexTheme":{"mode":"auto"},"background":{"show":False}}, "pageBackground":"#101020", "pageForeground":"#ececf4"},
}
OVERLAP_THEMES = ("light","dark","neon","hc")
BIG = [dict(category=f"{i+1:02d}", actual=1250000+i*91000, forecast=1300000-i*50000) for i in range(10)]
MANY = [dict(category=f"Period {i+1}",actual=100+i%77,forecast=130+i%51) for i in range(1000)]
SIZES = [(200,150),(300,200),(440,300),(720,400),(1200,700)]
GLYPHS = """() => {
 const root=document.querySelector('.forecast-gap'), bounds=root.getBoundingClientRect(), boxes=[];
 const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
 let node;
 while(node=walker.nextNode()){
  if(!node.textContent.trim() || node.parentElement.closest('title'))continue;
  const range=document.createRange(); range.selectNodeContents(node);
  for(const r of range.getClientRects()){
   if(r.width<1||r.height<1)continue;
   let l=Math.max(r.left,bounds.left),t=Math.max(r.top,bounds.top),rr=Math.min(r.right,bounds.right),b=Math.min(r.bottom,bounds.bottom);
   for(let p=node.parentElement;p&&p!==root;p=p.parentElement){
    const css=getComputedStyle(p),pr=p.getBoundingClientRect();
    if(['auto','scroll','hidden'].includes(css.overflowX)){l=Math.max(l,pr.left);rr=Math.min(rr,pr.right);}
    if(['auto','scroll','hidden'].includes(css.overflowY)){t=Math.max(t,pr.top);b=Math.min(b,pr.bottom);}
   }
   if(rr-l>1&&b-t>1)boxes.push({text:node.textContent,l,t,r:rr,b});
  }
 }
 const errors=[];
 for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++){
  const a=boxes[i],b=boxes[j];
  if(Math.min(a.r,b.r)-Math.max(a.l,b.l)>1&&Math.min(a.b,b.b)-Math.max(a.t,b.t)>1)
   errors.push([a.text,b.text]);
 }
 return errors;
}"""
def config(style="lines", theme="light", size=(720,400), rows=None, objects=None, **extra):
    """Mock-host config for one render (theme objects merged under explicit objects)."""
    t=THEMES[theme]
    obj={**t.get("objects",{}),"comparison":{"style":style}}
    if objects:
        for k,v in objects.items():
            obj[k]={**obj.get(k,{}),**v}
    return dict(width=size[0],height=size[1],strings=STRINGS,rows=rows if rows is not None else ROWS,
                objects=obj,**{k:v for k,v in t.items() if k!="objects"},**extra)
def mount(page,c):
    page.evaluate("""c=>{
      if(window.TBH?.instances.host)TBH.instances.host.visual.destroy();
      document.body.replaceChildren();
      TBH.mountVisual(c);
    }""",c)
    page.evaluate("TBH.settle()")
    receipt=page.evaluate("({started:TBH.instances.host.receipts.started,finished:TBH.instances.host.receipts.finished,failed:TBH.instances.host.receipts.failed})")
    assert not receipt["failed"],receipt
    assert receipt["started"]==receipt["finished"],receipt
def main():
    failures=[]; captures=[]; checks=0; timing={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True, executable_path=CHROME, ignore_default_args=["--hide-scrollbars"])
        print(f"BROWSER {browser.version} {os.environ.get('FG_CHROME') or 'playwright default'}", flush=True)
        page=browser.new_page(viewport={"width":1250,"height":750},device_scale_factor=1)
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.set_content(page_html())
        print(f"DOCUMENT {assert_mode(page)}", flush=True)
        page.add_script_tag(path=bundle_path())
        page.add_script_tag(path=str(ROOT/"tests/host.js"))
        LONG=[{**r,"category":f"期間 {i+1} — Marketplace release forecast and actual"} for i,r in enumerate(ROWS)]
        fixtures={"short":(ROWS,None),"long":(LONG,None),"big":(BIG,None),"font24":(ROWS,24),"big-font24":(BIG,24)}
        for style in ("lines","columns","rows"):
            for theme in OVERLAP_THEMES:
                for size in SIZES:
                    for fname,(rows,font) in fixtures.items():
                        obj={"comparison":{"fontSize":font}} if font else None
                        mount(page,config(style,theme,size,rows,obj))
                        overlap=page.evaluate(GLYPHS)
                        if overlap:failures.append(dict(style=style,theme=theme,size=size,fixture=fname,overlap=overlap))
                        checks+=1
        # Contact sheets: 5 theme rows x (narrow, wide, big values, 1,000 rows).
        for style in ("lines","columns","rows"):
            for theme in THEMES:
                for col,(size,rows) in {"narrow":((300,200),ROWS),"wide":((720,400),ROWS),"big":((720,400),BIG),"1000rows":((720,400),MANY)}.items():
                    mount(page,config(style,theme,size,rows))
                    if col!="1000rows":
                        overlap=page.evaluate(GLYPHS)
                        if overlap:failures.append(dict(style=style,theme=theme,size=size,fixture=col,overlap=overlap))
                        checks+=1
                    name=f"{style}-{theme}-{col}.png"
                    page.locator("#host").screenshot(path=str(CAP/name))
                    captures.append(name)
        # Independent state and interaction assertions, not derived from renderer output.
        mount(page,config())
        assert "Avg. forecast error 74.9%" in page.locator(".fg-summary").inner_text()  # card #1184 (G2)
        assert "Forecast ran low by 8.8%" in page.locator(".fg-summary").inner_text()
        assert "6 of 10 above forecast" in page.locator(".fg-summary").inner_text()
        marks=page.locator("svg [role=button]")
        # Desktop fix round 1, fix 2: a click on a period's empty cell clears (Power BI's own visuals); the clicks aim at the
        # drawn mark (Lines: the point) instead of the centre of the whole period cell.
        point=lambda i:marks.nth(i).locator("circle").first
        point(2).click()
        assert page.evaluate("TBH.instances.host.receipts.selectCalls.at(-1).keys")==["cat:2"]
        point(4).click(modifiers=["Control"])
        assert page.evaluate("TBH.instances.host.receipts.selectCalls.at(-1).multi")
        marks.nth(1).focus()
        assert page.evaluate("TBH.instances.host.receipts.tooltipShows.at(-1).keys")==["cat:1"]
        before=page.evaluate("TBH.instances.host.receipts.clearCalls")
        page.keyboard.press("Escape")
        assert page.evaluate("TBH.instances.host.receipts.clearCalls")==before
        page.keyboard.press("Escape")
        assert page.evaluate("TBH.instances.host.receipts.clearCalls")==before+1
        page.locator("#host").click(position={"x":1,"y":1},button="right")
        assert page.evaluate("TBH.instances.host.receipts.contextMenus.at(-1).empty")
        point(3).click(button="right")
        assert page.evaluate("TBH.instances.host.receipts.contextMenus.at(-1).keys")==["cat:3"]
        assert page.evaluate("TBH.formattingDescriptors().error") is None
        desc=page.evaluate("TBH.formattingDescriptors().found")
        assert any(d["object"]=="comparison" and d["property"]=="style" for d in desc)
        for key,label in [("category","Add a Period"),("actual","Add an Actual"),("forecast","Add a Forecast")]:
            mount(page,config(rows=[{k:v for k,v in r.items() if k!=key} for r in ROWS]))
            assert label in page.locator("#host").inner_text()
        mount(page,config(noDataView=True));assert "Add Period, Actual and Forecast" in page.locator("#host").inner_text()
        mount(page,config(rows=[{"category":"x","actual":None,"forecast":1}]))
        assert "No complete numeric" in page.locator("#host").inner_text()
        mount(page,config(segment=True));assert "more data is available" in page.locator("#host").inner_text()
        mount(page,config(objects={"comparison":{"actualColor":{"solid":{"color":"#cc1100"}}}}))
        assert page.locator("svg path.fg-actual-line").get_attribute("stroke")=="#cc1100"
        mount(page,config("rows","hc"))
        paints=page.locator("svg [fill],svg [stroke]").evaluate_all("(els)=>els.flatMap(e=>['fill','stroke'].map(a=>e.getAttribute(a))).filter(Boolean)")
        assert set(paints).issubset({"#ffffff","#000000","none"}),set(paints)
        mount(page,config(licencePlans={"isLicenseInfoAvailable":True,"isLicenseUnsupportedEnv":False,"plans":[]}))
        assert page.locator("svg").count()==0
        assert page.evaluate("TBH.instances.host.receipts.licenceNotices")>0
        mount(page,config(noLicenseManager=True));assert page.locator(".fg-plot svg").count()==1
        mount(page,config(objects={"comparison":{"style":"bogus","polarity":"bogus"}}))
        assert page.locator("svg path").count()==2
        for style,caption in (("columns","Actual above forecast"),("rows","Forecast"),("lines","Forecast")):
            mount(page,config(style))
            assert caption in page.locator(".fg-legend").inner_text()
        mount(page,config(rows=[{"category":"x","actual":1,"actual2":2,"forecast":1}]))
        assert "exactly one field" in page.locator("#host").inner_text()
        for theme in ("light","dark","hc"):
            mount(page,config("columns",theme,rows=[{"category":"x","actual":"@@MAX","forecast":"@@-MAX"}]))
            assert "supported numeric range" in page.locator("#host").inner_text()
            assert "NaN" not in page.locator("#host").evaluate("(e)=>e.outerHTML")
        mount(page,config("rows",rows=[{"category":"zero","actual":0,"forecast":10}]))
        assert "1 zero actual excluded from MAPE" in page.locator("#host").inner_text()
        assert "Unavailable" in page.locator(".fg-summary").inner_text()
        mount(page,config(allowInteractions=False))
        page.locator("svg [role=button]").nth(0).click(force=True)  # aria-disabled: Playwright would refuse
        assert not page.evaluate("TBH.instances.host.receipts.selectCalls")
        # An exception must emit failed, not both failed and finished.
        mount(page,config())
        event_result=page.evaluate("""()=>{
          const inst=TBH.instances.host,r=inst.receipts;
          const before={s:r.started,f:r.finished,e:r.failed.length};
          const bad={...inst.options};
          Object.defineProperty(bad,'dataViews',{get(){throw Error('injected test failure')}});
          inst.visual.update(bad);
          return [r.started-before.s,r.finished-before.f,r.failed.length-before.e];
        }""")
        assert event_result==[1,0,1],event_result
        for style in ("lines","columns","rows"):
            mount(page,config(style,rows=MANY))
            samples=page.evaluate("""()=>{
              const v=TBH.instances.host, times=[];
              for(let i=0;i<5;i++){const t=performance.now();v.visual.update(v.options);times.push(performance.now()-t);}
              return times;
            }""")
            timing[style]=samples
            assert page.locator("svg [role=button]").count()==1000
            assert "more data is available" not in page.locator("#host").inner_text()  # F7: no segment, no notice
            assert "NaN" not in page.locator("#host").evaluate("(e)=>e.outerHTML")
            page.evaluate("TBH.instances.host.visual.destroy()")
            assert page.locator("svg").count()==0
        assert not errors,errors
        browser.close()
    cols={"narrow":0,"wide":310,"big":1040,"1000rows":1770}
    for style in ("lines","columns","rows"):
        sheet=Image.new("RGB",(2500,len(THEMES)*430),"#777777"); draw=ImageDraw.Draw(sheet)
        for r,theme in enumerate(THEMES):
            for col,x in cols.items():
                file=CAP/f"{style}-{theme}-{col}.png"
                im=Image.open(file).convert("RGB")
                draw.text((x+4,r*430+6),file.stem,fill="white")
                sheet.paste(im,(x,r*430+25))
        sheet.save(CAP/f"{style}-contact.png")
    # Real theme paint must differ, not just the surrounding page.
    for style in ("lines","columns","rows"):
        assert (CAP/f"{style}-light-wide.png").read_bytes() != (CAP/f"{style}-dark-wide.png").read_bytes()
    report=dict(layoutCases=checks,overlapFindings=failures,pageErrors=errors,captures=len(captures),timingMs=timing)
    (OUT/"browser-results.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if failures:raise SystemExit(1)
if __name__=="__main__":main()
