"""Fix round 8 browser assertions (independent Codex review 8 of 89b44be: findings 1 and 3, and the Rows geometry gate).

Same exit semantics as fix7.py: a failed `assert` in THIS file prints FAIL and exits 1; any other exception, and an
assertion raised inside an imported helper, prints ERROR and exits 2; an empty selection exits 2. Fixtures come from
formulas that import nothing from production. English locale only (en-US, the harness default).
Usage: python3 -B tests/fix8.py [name-substring ...]
Environment: FG_ROWS_DOCS=standards,quirks (default both) limits the Rows gate's page modes, so the two modes can run
as two processes (at most two headless browsers).
"""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount  # noqa: E402
from fix3 import launch, setup  # noqa: E402
from fix7 import rows as period_rows, LAST  # noqa: E402
from harness_page import own_assertion  # noqa: E402

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


def depot(n):
    """The reviewer's depot fixture (review 8): Actual 16 + (17i mod 131), negated when i mod 19 = 13, blank when
    i mod 37 = 11; Forecast 5 + (23i mod 141); long English category names."""
    return [dict(category=f"Depot throughput week {i + 1}",
                 actual=None if i % 37 == 11 else (16 + i * 17 % 131) * (-1 if i % 19 == 13 else 1),
                 forecast=5 + i * 23 % 141) for i in range(n)]


def rows_card(size, data, pad, title, font, theme=0):
    objects = {"background": {"show": theme != 3}, "comparison": {"fontSize": font, "labelDensity": 100},
               "contentPadding": dict.fromkeys(("top", "right", "bottom", "left"), pad),
               "titleSettings": {"showTitle": title, "titleText": "Regional weekly throughput against forecast"}}
    return cfg("rows", size, rows=data, mode="dark" if theme == 1 else "light", highContrast=theme == 2, objects=objects)


def show(page, c):
    page.set_viewport_size({"width": c["width"], "height": c["height"]})
    mount(page, c)


# Rows geometry. Number texts: fg-miss, fg-gap (row values) and the scale's fg-tick. Every one is whole (no ellipsis,
# no shortened text with a <title>), its em box (getExtentOfChar, which contains the ink) lies inside its own svg, the
# row body's visible width and the card. Column: every Miss value's right edge is the svg's missR (svg width - 2, the
# heading's anchor), every Gap value's right edge equals the Gap heading's. Headings: em box inside their strip and the
# card. No two text em boxes intersect (head, rows at every scroll position, foot), category against Miss included.
ROWS = r"""() => {
 const root = document.querySelector('.forecast-gap'), R = root.getBoundingClientRect(), bad = [];
 const st = {numbers: 0, texts: 0, scroll: 0, same: 0, own: 0, none: 0, rows: 0, noplot: !!root.querySelector('.fg-noplot')};
 const body = root.querySelector('.fg-rowbody');
 if (!body) return {bad, st};
 st.scroll = body.scrollHeight > body.clientHeight + .5 ? 1 : 0;
 const B = body.getBoundingClientRect(), bodyR = B.left + body.clientLeft + body.clientWidth;
 const em = t => { const m = t.getScreenCTM(); let l = 1e9, tp = 1e9, r = -1e9, b = -1e9;
   for (let i = 0; i < t.getNumberOfChars(); i++) { if (!t.textContent[i]?.trim()) continue; const e = t.getExtentOfChar(i);
     const a = new DOMPoint(e.x, e.y).matrixTransform(m), z = new DOMPoint(e.x + e.width, e.y + e.height).matrixTransform(m);
     l = Math.min(l, a.x); tp = Math.min(tp, a.y); r = Math.max(r, z.x); b = Math.max(b, z.y); }
   return {l, t: tp, r, b}; };
 const outer = t => { let s = t.ownerSVGElement; while (s.ownerSVGElement) s = s.ownerSVGElement; return s; };
 const r2 = v => Math.round(v * 100) / 100;
 const texts = [...root.querySelectorAll('svg text')].filter(t => t.textContent.trim());
 const boxes = [];
 for (const t of texts) {
   st.texts++;
   const cls = t.getAttribute('class'), svg = outer(t), S = svg.getBoundingClientRect(), q = em(t);
   const inBody = body.contains(t), number = /\bfg-(miss|gap|tick)\b/.test(cls);
   const lim = {l: Math.max(S.left, R.left), r: Math.min(S.right, R.right, inBody ? bodyR : 1e9), t: S.top, b: S.bottom};
   if (number) {
     st.numbers++;
     if (t.textContent.includes('…') || t.querySelector('title')) bad.push(['number shortened', cls, t.firstChild.textContent]);
     if (q.l < lim.l - .01 || q.r > lim.r + .01 || q.t < lim.t - .01 || q.b > lim.b + .01)
       bad.push(['number not whole inside its svg/body/card', cls, t.textContent, [q.l - lim.l, q.r - lim.r, q.t - lim.t, q.b - lim.b].map(r2)]);
     if (/\bfg-miss\b/.test(cls)) { const bb = t.getBBox(), want = +svg.getAttribute('width') - 2;
       if (Math.abs(bb.x + bb.width - want) > .6) bad.push(['miss off its column', t.textContent, r2(bb.x + bb.width), want]); }
   }
   if (/\bfg-colhead\b/.test(cls) && (q.l < lim.l - .01 || q.r > lim.r + .01 || q.t < lim.t - .01 || q.b > lim.b + .01))
     bad.push(['heading outside its strip', t.textContent, [q.l - lim.l, q.r - lim.r, q.t - lim.t, q.b - lim.b].map(r2)]);
   boxes.push([t, q, inBody, !inBody || q.b > B.top + body.clientTop && q.t < B.top + body.clientTop + body.clientHeight]);
 }
 const heads = root.querySelectorAll('.fg-rowhead .fg-colhead'), gh = heads.length === 2 ? heads[0] : null; // Gap is drawn before Miss
 if (gh) { const want = gh.getBBox().x + gh.getBBox().width;
   for (const t of root.querySelectorAll('.fg-rowbody .fg-gap')) { const bb = t.getBBox(); if (Math.abs(bb.x + bb.width - want) > .6) { bad.push(['gap off its column', t.textContent]); break; } } }
 boxes.sort((a, b) => a[1].t - b[1].t);
 for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length && boxes[j][1].t < boxes[i][1].b; j++) {
   const a = boxes[i][1], b = boxes[j][1];
   // A row scrolled out of the body is compared with the other rows only (it never meets the heads or the scale on screen).
   if (boxes[i][2] !== boxes[j][2] && !(boxes[i][3] && boxes[j][3])) continue;
   if (Math.min(a.r, b.r) - Math.max(a.l, b.l) > .01 && Math.min(a.b, b.b) - Math.max(a.t, b.t) > .01) {
     bad.push(['text boxes intersect', boxes[i][0].firstChild.textContent, boxes[j][0].firstChild.textContent]); i = boxes.length; break; }
 }
 for (const g of body.querySelectorAll('svg > g')) {
   st.rows++;
   const l = g.querySelector('.fg-label'), m = g.querySelector('.fg-miss');
   if (!m) st.none++; else if (l && Math.abs(+l.getAttribute('y') - +m.getAttribute('y')) > .1) st.own++; else st.same++;
   if (!l || !l.firstChild.textContent.trim()) bad.push(['category missing', m?.textContent]);
 }
 return {bad, st};
}"""


def plant(page, how):
    if how == "miss":
        page.evaluate("""() => { const t = document.querySelector('.fg-rowbody .fg-miss'); t.setAttribute('x', +t.getAttribute('x') - 10); }""")
    else:
        page.evaluate("""() => { const g = [...document.querySelectorAll('.fg-rowbody svg > g')].find(g => g.querySelector('.fg-label') && g.querySelector('.fg-miss'));
          const l = g.querySelector('.fg-label'), m = g.querySelector('.fg-miss'), bb = m.getBBox();
          l.setAttribute('x', bb.x + bb.width / 2 - l.getBBox().width / 2); }""")


# ---------------- Finding 1: the reviewer's two 110x420 Rows inputs ----------------
@check("F8-1-reviewer-rows-110x420-miss-whole")
def f1(page):
    bad = []
    one = [dict(category="Depot throughput week 1", actual=16, forecast=5)]
    for name, c in (("one row, padding 32, font 24, title off", rows_card((110, 420), one, 32, False, 24)),
                    ("7 rows, padding 32, font 8, title on, high contrast", rows_card((110, 420), depot(7), 32, True, 8, theme=2))):
        show(page, c)
        g = page.evaluate(ROWS)
        miss = page.evaluate("[...document.querySelectorAll('.fg-rowbody .fg-miss')].map(t => t.textContent)")
        pads = page.evaluate("getComputedStyle(document.querySelector('.fg-content')).padding")
        print(f"    F8-1 {name}: findings {len(g['bad'])}; rows {g['st']['rows']} (Miss beside {g['st']['same']}, own line {g['st']['own']}, "
              f"left out {g['st']['none']}); Miss texts {miss}; padding {pads}")
        for b in g["bad"][:4]:
            print(f"    F8-1 {b}")
        bad += [(name,) + tuple(b) for b in g["bad"]]
        # Fit order: padding gives way first. The one-row card cannot fit 68.8% beside even with every side padding gone,
        # so the sides go to the 2 px stroke and Miss takes its own line; the seven-row card fits Miss beside once part of
        # the padding has given way.
        if name.startswith("one") and (miss != ["68.8%"] or pads != "34px 2px" or g["st"]["own"] != 1):
            bad.append((name, "want the whole 68.8% on its own line with the side padding at 2 px", miss, pads, g["st"]))
        if name.startswith("7") and (g["st"]["same"] != 7 or pads in ("34px", "34px 2px")):
            bad.append((name, "want Miss beside every category after part of the side padding gave way", pads, g["st"]))
    assert not bad, f"{len(bad)} findings: {bad[:6]}"


# ---------------- Finding 3: a Lines last-value label that fits is drawn ----------------
INK = """() => { const t = document.querySelector('.fg-last'); if (!t) return null; const svg = t.ownerSVGElement;
  let top = 1e9, bottom = -1; for (let i = 0; i < t.getNumberOfChars(); i++) { const e = t.getExtentOfChar(i); top = Math.min(top, e.y); bottom = Math.max(bottom, e.y + e.height); }
  return [t.textContent, Math.round(top * 1000) / 1000, Math.round(bottom * 1000) / 1000, +svg.getAttribute('height')]; }"""


def lines_card(size, font, fmt, data, zero_pad=False):
    objects = {"comparison": {"fontSize": font, "labelDensity": 100}}
    if zero_pad:
        objects["contentPadding"] = dict.fromkeys(("top", "right", "bottom", "left"), 0)
    return cfg("lines", size, rows=data, formats=dict(actual=fmt, forecast=fmt), objects=objects)


@check("F8-3-lines-last-label-160x107-whole-and-160x110-clip-rejected")
def f3(page):
    bad = []
    show(page, lines_card((160, 107), 12, '0" kg"', period_rows(17)))
    got = page.evaluate(INK)
    print(f"    F8-3 160x107 font 12 kg: last label {got}")
    if got is None or got[0] != "50 kg" or got[2] > got[3] + .01 or got[1] < -.01:
        bad.append(("160x107: the whole '50 kg' is not drawn inside its svg", got))
    show(page, lines_card((160, 110), 24, '0" kg"', period_rows(17), zero_pad=True))
    got2 = page.evaluate(INK)
    print(f"    F8-3 160x110 padding 0 font 24 kg: last label {got2} (absent, or whole inside the svg)")
    if got2 is not None and (got2[2] > got2[3] + .01 or got2[1] < -.01):
        bad.append(("160x110: a clipped last label is drawn", got2))
    assert not bad, bad


@check("F8-3-lines-last-label-sweep-384")
def f3_sweep(page):
    """The reviewer's 384-card sweep (review 8): 160 x 103..124, 200x110, 300x200; font 12/16/20/24; formats kg/plain;
    the review-7 periods and the depot fixture. Every drawn last label's em box lies inside its svg; prints the count."""
    drawn, bad, missing = 0, [], []
    for size in [(160, h) for h in range(103, 125)] + [(200, 110), (300, 200)]:
        for font in (12, 16, 20, 24):
            for fmt in ('0" kg"', "0"):
                for src in ("original", "depot"):
                    show(page, lines_card(size, font, fmt, period_rows(17) if src == "original" else depot(17)))
                    got = page.evaluate(LAST)
                    if got is None:
                        missing.append((size, font, fmt, src))
                        continue
                    drawn += 1
                    if got[1] > got[2] + .01:
                        bad.append((size, font, fmt, src) + tuple(got))
    print(f"    F8-3 sweep 384 cards; last labels drawn {drawn}; em box past the svg {len(bad)}")
    os.makedirs(ROOT / "tests" / "out", exist_ok=True)
    (ROOT / "tests" / "out" / "fix8_last_missing.txt").write_text("\n".join(map(repr, missing)) + "\n")
    assert drawn, "no last label drawn"
    assert not bad, bad[:6]


# ---------------- Permanent gate: Rows numbers whole, in their column, no text overlap ----------------
def rows_matrix(page, doc):
    bad, n, stat = [], 0, dict(numbers=0, texts=0, scroll=0, same=0, own=0, none=0, rows=0, noplot=0)
    for width in range(90, 201, 10):
        for height in (80, 200, 420):
            for pad in (0, 16, 32):
                for font in (8, 12, 24, 40):
                    for title in (False, True):
                        for count in (1, 7, 60):
                            show(page, rows_card((width, height), depot(count), pad, title, font, theme=n % 4))
                            g = page.evaluate(ROWS)
                            n += 1
                            for k, v in g["st"].items():
                                stat[k] += v
                            bad += [(doc, width, height, pad, font, title, count) + tuple(f) for f in g["bad"]]
    return bad, n, stat


def planted_rows(page):
    caught, clean = {}, []
    for how, label in (("miss", "a percentage 10 px left of its column"), ("cat", "a category over Miss")):
        show(page, rows_card((200, 200), depot(7), 0, False, 12))
        g = page.evaluate(ROWS)
        clean += g["bad"]
        if how == "cat" and not g["st"]["same"]:
            clean.append(("planted card has no row with category and Miss on one line", g["st"]))
        plant(page, how)
        caught[label] = sorted({f[0] for f in page.evaluate(ROWS)["bad"]})
    return caught, clean


@check("F8-ROWS-GATE-numbers-whole-in-column-no-overlap")
def rows_gate(page):
    bar = page.evaluate("""()=>{const d=document.createElement('div');d.style.cssText='width:100px;height:50px;overflow:scroll';
      document.body.appendChild(d);const w=d.offsetWidth-d.clientWidth;d.remove();return w;}""")
    assert bar > 0, f"this run hides scrollbars (scrollbar width {bar})"
    caught, clean = planted_rows(page)
    docs = [d for d in os.environ.get("FG_ROWS_DOCS", "standards,quirks").split(",") if d]
    bad, total, stats = [], 0, []
    keep = os.environ.get("FG_DOCTYPE")
    browser = page.context.browser
    try:
        for doc in docs:
            os.environ["FG_DOCTYPE"] = doc
            p = setup(browser)
            errors = []
            p.on("pageerror", lambda e: errors.append(str(e)))
            b, n, stat = rows_matrix(p, doc)
            p.close()
            bad += b
            total += n
            stats.append((doc, n, stat))
            assert not errors, f"page errors in {doc}: {errors[:3]}"
    finally:
        if keep is None:
            os.environ.pop("FG_DOCTYPE", None)
        else:
            os.environ["FG_DOCTYPE"] = keep
    for doc, n, stat in stats:
        print(f"    ROWS {doc}: {n} cards; {stat}")
    kinds = {}
    for f in bad:
        kinds[f[7]] = kinds.get(f[7], 0) + 1
    cards = len({f[:7] for f in bad})
    print(f"    ROWS {total} cards ({'+'.join(docs)} x widths 90..200 step 10 x heights 80/200/420 x padding 0/16/32 x font 8/12/24/40 "
          f"x title off/on x 1/7/60 rows); failing cards {cards}; findings by kind {kinds}")
    print(f"    ROWS planted: {caught}; clean before planting {len(clean)}")
    for f in bad[:8]:
        print(f"    ROWS {f}")
    assert not clean, f"a planted control's card was not clean first: {clean[:3]}"
    assert all(caught.values()), f"a planted break was not caught: {caught}"
    assert not bad, f"{len(bad)} findings on {cards} cards: {bad[:6]}"


def main():
    wanted = sys.argv[1:]
    selected = [(n, f) for n, f in CHECKS if not wanted or any(w in n for w in wanted)]
    if not selected:
        print(f"ERROR no checks selected by {wanted}")
        raise SystemExit(2)
    failed, errored = [], []
    # Fix round 8: name the bundle under test (a stale tests/out bundle once failed a check its own commit passes).
    import hashlib
    from harness_page import bundle_path
    bp = Path(bundle_path())
    print(f"BUNDLE {bp} sha256 {hashlib.sha256(bp.read_bytes()).hexdigest()[:16]} identity {' '.join((bp.parent / 'identity.json').read_text().split())}", flush=True)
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
                if own_assertion(e, __file__):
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
    print(f"FIX8 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
