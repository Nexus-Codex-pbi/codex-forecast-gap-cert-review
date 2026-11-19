"""Fix round 7 browser assertions (independent Codex review 7 of 6bf7a01: findings 1 and 2, and the HTML-fit gate).

Each check is named. A failed `assert` in THIS file prints FAIL and exits 1. Any other exception, and an assertion
raised inside an imported helper, prints ERROR and exits 2: a harness error is never a finding. An empty selection
exits 2. Fixtures come from formulas that import nothing from production; expected notice texts are built here from
the harness strings. English locale only (en-US, the harness default).
Usage: python3 -B tests/fix7.py [name-substring ...]
"""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount, STRINGS  # noqa: E402
from fix3 import launch, setup  # noqa: E402
from harness_page import own_assertion  # noqa: E402

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


def rows(n, nulls=None):
    """The reviewer's formula (review 7). nulls: None (no blanks), "review" (Actual blank when i%23==19, Forecast blank
    when i%29==21: the reviewer's second input) or "gate" (Actual blank when i%23==1, so 3 rows carry a blank too)."""
    out = []
    for i in range(n):
        a = (47 + (i * 43) % 137) * (-1 if i % 13 == 7 else 1)
        f = 23 + (i * 31) % 151
        if nulls == "review" and i % 23 == 19 or nulls == "gate" and i % 23 == 1:
            a = None
        if nulls in ("review", "gate") and i % 29 == 21:
            f = None
        out.append(dict(category=f"Period {i + 1}", actual=a, forecast=f))
    return out


def expected_notices(data):
    """The data-quality notices the model must carry, written from the fixture (incomplete pairs only; the formulas
    have no zero actual, no negative or unstable actual total and no more than 1,000 rows)."""
    k = sum(1 for r in data if r["actual"] is None or r["forecast"] is None)
    if not k:
        return []
    return [STRINGS["skippedOne" if k == 1 else "skipped"].replace("{0}", f"{k:,}")]


# Every visible text, HTML and SVG. HTML: each text node's line boxes (Range rectangles) lie inside the card, the
# viewport and every clipping ancestor's padding box; a line cut by `text-overflow: ellipsis` is judged by its own box
# instead and must name its full text in a tooltip (a title on it or an ancestor). Visually hidden screen-reader text
# (clip-path) is skipped. SVG: every glyph's em box (getExtentOfChar, which contains the ink) lies inside its own
# outermost svg. Notices: each expected notice is drawn whole as a notice line, or named both in a tooltip on a drawn
# element and in accessible text (an aria-label, or the role=status region's text).
FIT = r"""expected => {
 const root = document.querySelector('.forecast-gap'), R = root.getBoundingClientRect(), bad = [];
 const stat = {html: 0, ellipsis: 0, svg: 0, drawnNotices: 0, tooltipNotices: 0, marker: 0};
 const hidden = el => { for (let e = el; e && e !== root.parentElement; e = e.parentElement) { const s = getComputedStyle(e);
   if (s.display === 'none' || s.visibility === 'hidden' || (s.clipPath && s.clipPath !== 'none')) return true; } return false; };
 const clipOf = host => { let c = {l: Math.max(R.left, 0), t: Math.max(R.top, 0), r: Math.min(R.right, innerWidth), b: Math.min(R.bottom, innerHeight)};
   for (let e = host; e && e !== root.parentElement; e = e.parentElement) { const s = getComputedStyle(e), q = e.getBoundingClientRect();
     if (s.overflowX !== 'visible') c = {...c, l: Math.max(c.l, q.left + e.clientLeft), r: Math.min(c.r, q.left + e.clientLeft + e.clientWidth)};
     if (s.overflowY !== 'visible') c = {...c, t: Math.max(c.t, q.top + e.clientTop), b: Math.min(c.b, q.top + e.clientTop + e.clientHeight)}; }
   return c; };
 const out = (q, c) => q.left < c.l - .6 || q.right > c.r + .6 || q.top < c.t - .6 || q.bottom > c.b + .6;
 const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
 for (let n; (n = w.nextNode());) {
   const text = n.textContent.trim(), host = n.parentElement;
   if (!text || host.closest('svg') || hidden(host)) continue;
   stat.html++;
   const s = getComputedStyle(host), cls = host.className;
   if (s.textOverflow === 'ellipsis' && host.scrollWidth > host.clientWidth + .5) {
     stat.ellipsis++;
     const tip = host.closest('[title]')?.getAttribute('title') || '';
     if (!tip.includes(text)) bad.push(['ellipsis without the full text in a tooltip', cls, text, tip]);
     const q = host.getBoundingClientRect(), c = clipOf(host.parentElement);
     if (out(q, c)) bad.push(['html clip', cls, text, [q.left, q.top, q.right, q.bottom].map(Math.round), c]);
     continue;
   }
   const range = document.createRange(); range.selectNodeContents(n);
   const c = clipOf(host);
   for (const q of range.getClientRects()) if (q.width > 0 && out(q, c)) { bad.push(['html clip', cls, text, [q.left, q.top, q.right, q.bottom].map(v => Math.round(v * 10) / 10), c]); break; }
 }
 for (const t of root.querySelectorAll('svg text')) {
   if (!t.textContent.trim() || hidden(t)) continue;
   let svg = t.ownerSVGElement; while (svg.ownerSVGElement) svg = svg.ownerSVGElement;
   const S = svg.getBoundingClientRect(), m = t.getScreenCTM(); stat.svg++;
   for (let i = 0; i < t.getNumberOfChars(); i++) {
     if (!t.textContent[i]?.trim()) continue;
     const e = t.getExtentOfChar(i), a = new DOMPoint(e.x, e.y).matrixTransform(m), b = new DOMPoint(e.x + e.width, e.y + e.height).matrixTransform(m);
     if (a.x < S.left - .01 || b.x > S.right + .01 || a.y < S.top - .01 || b.y > S.bottom + .01) {
       bad.push(['svg em box past the svg', t.getAttribute('class'), t.textContent, [a.x - S.left, a.y - S.top, b.x - S.left, b.y - S.top].map(v => Math.round(v * 100) / 100), [S.width, S.height]]); break; }
   }
 }
 stat.marker = root.querySelectorAll('.fg-notice-marker').length;
 const drawnBox = el => { const q = el.getBoundingClientRect(); return q.width > 0 && q.height > 0 && !out(q, clipOf(el.parentElement)) && !hidden(el); };
 for (const want of expected) {
   const whole = [...root.querySelectorAll('.fg-notice')].some(e => e.textContent === want && drawnBox(e) && e.scrollWidth <= e.clientWidth + .5);
   if (whole) { stat.drawnNotices++; continue; }
   const tip = [...root.querySelectorAll('[title]')].some(e => e.getAttribute('title').includes(want) && drawnBox(e));
   const name = [...root.querySelectorAll('[aria-label]')].some(e => e.getAttribute('aria-label').includes(want)) ||
     [...root.querySelectorAll('[role=status]')].some(e => e.textContent.includes(want));
   if (tip && name) stat.tooltipNotices++;
   else bad.push(['notice neither drawn whole nor named', want, {tooltip: tip, accessible: name}]);
 }
 return {bad, stat, noplot: !!root.querySelector('.fg-noplot')};
}"""


def card(style, size, data, pad, title, font=12, theme=0):
    objects = {"background": {"show": theme != 3}, "comparison": {"fontSize": font, "labelDensity": 100},
               "contentPadding": dict.fromkeys(("top", "right", "bottom", "left"), pad),
               "titleSettings": {"showTitle": title, "titleText": "Regional sales against rolling forecast"}}
    return cfg(style, size, rows=data, mode="dark" if theme == 1 else "light", highContrast=theme == 2, objects=objects)


def show(page, c, size):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    mount(page, c)


# ---------------- Finding 1: the reviewer's two inputs ----------------
@check("F1-reviewer-inputs-summary-whole")
def f1(page):
    bad, n = [], 0
    for style in ("lines", "columns", "rows"):
        for data in (rows(17), rows(200, "review")):
            show(page, card(style, (120, 80), data, 16, False, font=9), (120, 80))
            g = page.evaluate(FIT, expected_notices(data))
            n += 1
            bad += [(style, len(data)) + tuple(f) for f in g["bad"]]
            # The reviewer's cards have room for the whole summary once it fits: MAPE, the bias and (with blanks) the
            # notes marker are all drawn; nothing is shed there.
            lines = page.evaluate(STATE)["lines"]
            want = [".fg-lead-value", ".fg-bias"] + ([".fg-notice-marker"] if expected_notices(data) else [])
            if lines != want:
                bad.append((style, len(data), "summary line shed on the reviewer's card", lines))
    print(f"    F1 reviewer inputs: {n} cards (3 styles x 17 rows / 200 rows with blanks, 120x80, padding 16, font 9); findings {len(bad)}")
    for b in bad[:6]:
        print(f"    F1 {b}")
    assert not bad, f"{len(bad)} findings: {bad[:6]}"


# ---------------- Finding 1: the order the summary fits in, and no growth reversal ----------------
STATE = """() => { const c = document.querySelector('.fg-content'), s = getComputedStyle(c);
  const drawn = sel => { const e = document.querySelector(sel); if (!e) return false; const q = e.getBoundingClientRect(); return q.width > 0 && q.height > 0; };
  return {lines: ['.fg-lead-value', '.fg-bias', '.fg-notice-marker'].filter(drawn), line: c.classList.contains('fg-fit-line'),
    small: c.classList.contains('fg-fit-small'), pads: [s.paddingTop, s.paddingRight, s.paddingBottom, s.paddingLeft].map(parseFloat)}; }"""


@check("F1-fit-order-pad-gives-way-before-lines-go")
def f1_order(page):
    """Rule order: one line (ellipsis) -> smaller type -> padding gives way -> lines shed. A line is shed only once the
    type has stepped down and every side's padding is at the 2 px bracket stroke (or capped below it); padding gives
    way only after the type step; and a taller card never draws fewer summary lines than a shorter one."""
    bad, n, shed_cards, yielded, reversals, ell, tipped = [], 0, 0, 0, [], 0, 0
    for style in ("lines", "columns", "rows"):
        for width in (90, 120):
            for pad in (0, 16, 32):
                for blanks in (None, "gate"):
                    data = rows(17, blanks)
                    want = expected_notices(data)
                    full = 3 if want else 2
                    prev = None
                    for h in range(24, 100, 8):
                        show(page, card(style, (width, h), data, pad, False), (width, h))
                        n += 1
                        g = page.evaluate(FIT, want)
                        st = page.evaluate(STATE)
                        ell += g["stat"]["ellipsis"]
                        tipped += g["stat"]["tooltipNotices"]
                        bad += [(style, width, h, pad, bool(blanks)) + tuple(f) for f in g["bad"]]
                        sv, sh = min(pad + 2, h // 2), min(pad + 2, width // 2)
                        saved = [sv, sh, sv, sh]
                        if len(st["lines"]) < full:
                            shed_cards += 1
                            if not (st["line"] and st["small"] and all(v <= 2.01 for v in st["pads"])):
                                bad.append((style, width, h, pad, bool(blanks), "line shed before the padding gave way", st))
                        if any(v < s - .01 for v, s in zip(st["pads"], saved)):
                            yielded += 1
                            if not st["small"]:
                                bad.append((style, width, h, pad, bool(blanks), "padding gave way before the type step", st))
                        if prev is not None and len(st["lines"]) < prev:
                            reversals.append((style, width, h, pad, bool(blanks), prev, st["lines"]))
                        prev = len(st["lines"])
    print(f"    F1-order {n} cards (3 styles x widths 90/120 x heights 24..96 x padding 0/16/32 x 17 rows, blanks off/on); "
          f"cards with a shed line {shed_cards}; cards whose padding gave way {yielded}; ellipsised texts {ell}; "
          f"notices named by tooltip {tipped}; findings {len(bad)}; growth reversals {len(reversals)}")
    for b in (bad + reversals)[:6]:
        print(f"    F1-order {b}")
    assert shed_cards and yielded, f"the ladder never reached shedding ({shed_cards}) or padding giving way ({yielded})"
    assert not bad and not reversals, f"{len(bad)} findings, {len(reversals)} reversals: {(bad + reversals)[:6]}"


@check("F1-marker-whole-beside-the-bias-on-a-short-card")
def f1_marker(page):
    """Small-size polish: at 120x40 and 120x44 (padding 0) the fitted summary has room for two lines (12 px lead at
    1.25 = 15 px, 2 px gap, 11 px bias at 1.3 = 14.3 px: 31.3 px of the 36/40 px inside the bracket stroke) but not three
    (47.6 px). The notes marker rides whole on the bias line, so MAPE, bias and marker are all drawn."""
    bad, n = [], 0
    data = rows(17, "gate")
    for style in ("lines", "columns", "rows"):
        for h in (40, 44):
            show(page, card(style, (120, h), data, 0, False), (120, h))
            n += 1
            g = page.evaluate(FIT, expected_notices(data))
            lines = page.evaluate(STATE)["lines"]
            bad += [(style, h) + tuple(f) for f in g["bad"]]
            if lines != [".fg-lead-value", ".fg-bias", ".fg-notice-marker"]:
                bad.append((style, h, "summary lines drawn", lines))
    print(f"    F1-marker {n} cards; findings {len(bad)} {bad[:4]}")
    assert not bad, bad


# ---------------- Finding 2: the Lines last-value label keeps its descender ----------------
LAST = """() => { const t = document.querySelector('.fg-last'); if (!t) return null; const svg = t.ownerSVGElement;
  let bottom = -1; for (let i = 0; i < t.getNumberOfChars(); i++) { const e = t.getExtentOfChar(i); bottom = Math.max(bottom, e.y + e.height); }
  return [t.textContent, Math.round(bottom * 1000) / 1000, +svg.getAttribute('height')]; }"""


@check("F2-last-label-em-box-inside-the-svg")
def f2(page):
    bad, drawn, n = [], 0, 0
    for fmt in ('0" kg"', '0"g"', '0"p"', '0"y"', "0"):
        for size in ((160, 110), (160, 120), (200, 110), (240, 150), (300, 200)):
            for font in (16, 20, 24):
                c = cfg("lines", size, rows=rows(17), formats=dict(actual=fmt, forecast=fmt),
                        objects={"comparison": {"fontSize": font, "labelDensity": 100},
                                 "contentPadding": dict.fromkeys(("top", "right", "bottom", "left"), 0)})
                show(page, c, size)
                n += 1
                got = page.evaluate(LAST)
                if got is None:
                    continue
                drawn += 1
                if got[1] > got[2] + .01:
                    bad.append((fmt, size, font) + tuple(got))
    print(f"    F2 {n} Lines cards; last-value label drawn on {drawn}; em box past the svg bottom {len(bad)} {bad[:4]}")
    assert drawn, "no last-value label drawn: the check would pass on nothing"
    assert not bad, f"{len(bad)} past the svg bottom: {bad[:6]}"


# ---------------- Permanent gate: every text whole or absent, notices never lost ----------------
SIZES = ((90, 60), (100, 70), (120, 80), (160, 110), (200, 150), (240, 180), (360, 240), (640, 400), (960, 540), (1280, 720))


def matrix(page, doc):
    bad, n, stat = [], 0, dict(html=0, ellipsis=0, svg=0, drawnNotices=0, tooltipNotices=0, marker=0, noplot=0, expected=0)
    for style in ("lines", "columns", "rows"):
        for size in SIZES:
            for pad in (0, 16, 32):
                for title in (False, True):
                    for count in (3, 17, 200):
                        for blanks in (None, "gate"):
                            data = rows(count, blanks)
                            want = expected_notices(data)
                            show(page, card(style, size, data, pad, title, font=(9, 24, 40)[n % 3], theme=n % 4), size)
                            g = page.evaluate(FIT, want)
                            n += 1
                            stat["expected"] += len(want)
                            stat["noplot"] += g["noplot"]
                            for k, v in g["stat"].items():
                                stat[k] += v
                            bad += [(doc, style, size, pad, title, count, bool(blanks)) + tuple(f) for f in g["bad"]]
    return bad, n, stat


def planted(page):
    """Three planted breaks, each on a card that passes, each of which the gate must catch."""
    caught = {}
    data = rows(17)
    show(page, card("lines", (360, 240), data, 16, False), (360, 240))
    clean = page.evaluate(FIT, [])["bad"]
    page.evaluate("""() => { const r = document.querySelector('.forecast-gap').getBoundingClientRect(), e = document.querySelector('.fg-lead-value');
      e.style.position = 'relative'; e.style.top = (r.bottom - e.getBoundingClientRect().bottom + 6) + 'px'; }""")
    caught["summary line 6 px below the card"] = [f[0] for f in page.evaluate(FIT, [])["bad"]]
    data = rows(17, "gate")
    show(page, card("lines", (360, 160), data, 16, False), (360, 160))
    has_marker = page.evaluate("!!document.querySelector('.fg-notice-marker')")
    clean += page.evaluate(FIT, expected_notices(data))["bad"]
    page.evaluate("""() => { const r = document.querySelector('.forecast-gap').getBoundingClientRect(), e = document.querySelector('.fg-notice-marker');
      e.style.position = 'relative'; e.style.top = (r.bottom - e.getBoundingClientRect().top + 1) + 'px'; }""")
    caught["notice marker below the card"] = [f[0] for f in page.evaluate(FIT, expected_notices(data))["bad"]]
    data = rows(17)
    show(page, card("lines", (360, 240), data, 16, False), (360, 240))
    clean += page.evaluate(FIT, [])["bad"]
    page.evaluate("""() => { const t = document.querySelector('.fg-tick'), svg = t.ownerSVGElement; t.setAttribute('y', svg.getAttribute('height')); }""")
    caught["label baseline at the svg bottom"] = [f[0] for f in page.evaluate(FIT, [])["bad"]]
    return caught, clean, has_marker


@check("GATE-html-fit-every-text-whole-or-absent")
def gate(page):
    bar = page.evaluate("""()=>{const d=document.createElement('div');d.style.cssText='width:100px;height:50px;overflow:scroll';
      document.body.appendChild(d);const w=d.offsetWidth-d.clientWidth;d.remove();return w;}""")
    assert bar > 0, f"this run hides scrollbars (scrollbar width {bar})"
    caught, clean, has_marker = planted(page)
    bad, total, stats = [], 0, []
    keep = os.environ.get("FG_DOCTYPE")
    browser = page.context.browser
    try:
        for doc in ("standards", "quirks"):
            os.environ["FG_DOCTYPE"] = doc
            p = setup(browser)
            errors = []
            p.on("pageerror", lambda e: errors.append(str(e)))
            b, n, stat = matrix(p, doc)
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
    page.set_viewport_size({"width": 1400, "height": 800})
    for doc, n, stat in stats:
        print(f"    GATE {doc}: {n} cards; {stat}")
    kinds = {}
    for f in bad:
        kinds[f[7]] = kinds.get(f[7], 0) + 1
    cards = len({f[:7] for f in bad})
    print(f"    GATE {total} cards (standards+quirks x 3 styles x {len(SIZES)} sizes x padding 0/16/32 x title off/on x 3/17/200 rows "
          f"x blanks off/on); failing cards {cards}; findings by kind {kinds}")
    print(f"    GATE planted: {caught}; clean before planting {len(clean)}; marker on the planted notice card {has_marker}")
    for f in bad[:8]:
        print(f"    GATE {f}")
    assert not clean and has_marker, f"a planted control's card was not clean first: {clean[:3]} marker {has_marker}"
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
    print(f"FIX7 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
