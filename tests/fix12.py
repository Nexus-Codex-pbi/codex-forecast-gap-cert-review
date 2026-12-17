"""Fix round 12 browser assertions (coordinator rulings R7-R13 answering round 11's stop findings; see tests/README.md, Fix
Round 12).

R7   Rows: three states decided by room alone (whole list with full chrome, whole list with chrome shed, scrolling list);
     in the scrolling state the scale, heads, legend and title are drawn in priority order while 3 whole rows stay in view.
R10  the data area of a Lines or Columns plot has a floor (DATA_FLOOR, 48 px); short cards give way in reverse priority
     (title and legend, the period axis, the expanded summary, then the label band) until it holds.

Same exit semantics as fix7.py-fix11.py: a failed `assert` in THIS file prints FAIL and exits 1; any other exception, and an
assertion raised inside an imported helper, prints ERROR and exits 2; an empty selection exits 2. Fixtures come from
formulas that import nothing from production. English locale only (en-US, the harness default).
Usage: python3 -B tests/fix12.py [name-substring ...]
"""
import json
import math
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix3 import launch, setup  # noqa: E402
from fix9 import card  # noqa: E402
from fix10 import ladder  # noqa: E402
from harness_page import own_assertion  # noqa: E402

CHECKS = []
DATA_FLOOR = 48  # README, Fix Round 12, R10


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


# ---------------- R10: the data area has a floor ----------------
AREA = r"""() => { const root = document.querySelector('.forecast-gap');
 const hit = root.querySelector('.fg-plot > svg .fg-hit');
 return {area: hit ? +hit.getAttribute('height') : 0, top: hit ? +hit.getAttribute('y') : -1, plot: hit ? 1 : 0,
   axis: root.querySelector('.fg-period') ? 1 : 0, title: root.querySelector('.fg-title') ? 1 : 0,
   legend: root.querySelector('.fg-legend') ? 1 : 0, compact: root.querySelector('.fg-compact') ? 1 : 0}; }"""
R10_W = list(range(160, 321, 10))
R10_H = list(range(110, 221, 10))


@check("R12-R10-data-area-floor-grid")
def r10_grid(page):
    """Grid W 160..320 x H 110..220 (10 px), Lines and Columns, title on/off, 1/7/60 periods, fonts 8/12/24 (7,344 cards):
    (i) wherever a0db1a2 (round 10 head) gave the data area at least the floor, this build does too (reference:
    tests/receipts/fix12/r10-a0db1a2-data-area.json); (ii) a plot under the floor has given way in full: no period axis, no
    title, no legend, the compact summary and no label band (the data starts at the plain top pad)."""
    ref = json.loads((ROOT / "tests/receipts/fix12/r10-a0db1a2-data-area.json").read_text())["cells"]
    sizes = [(w, h) for w in R10_W for h in R10_H]
    compared, worse, partial, cells = 0, [], [], 0
    for style in ("lines", "columns"):
        for title in (1, 0):
            for n in (1, 7, 60):
                for font in (8, 12, 24):
                    v = dict(n=n, font=font) if title else dict(n=n, font=font, title=None)
                    ms = ladder(page, card(style, sizes[0], **v), sizes, AREA)
                    for (w, h), m in zip(sizes, ms):
                        cells += 1
                        key = f"{style}|{title}|{n}|{font}|{w}|{h}"
                        if ref[key] >= DATA_FLOOR:
                            compared += 1
                            if m["area"] < DATA_FLOOR:
                                worse.append((key, ref[key], m["area"]))
                        if m["plot"] and m["area"] < DATA_FLOOR:
                            pad = math.ceil(max(9, font) * .5) + 2
                            if m["axis"] or m["title"] or m["legend"] or not m["compact"] or abs(m["top"] - pad) > .01:
                                partial.append((key, m))
    print(f"    R10 grid cells {cells}; floor {DATA_FLOOR}; compared (a0db1a2 met the floor) {compared}; worse than a0db1a2 {len(worse)}; "
          f"under the floor without giving way in full {len(partial)}")
    for x in (worse + partial)[:6]:
        print(f"    R10 {x}")
    assert cells == 7344 and compared > 0, (cells, compared)
    assert not worse and not partial, f"worse {len(worse)} {worse[:4]}; partial {len(partial)} {partial[:4]}"


# ---------------- R7: Rows, three states decided by room alone ----------------
ROWSTATE = r"""() => { const root = document.querySelector('.forecast-gap'), R = root.getBoundingClientRect();
 const body = root.querySelector('.fg-rowbody'); let rows = 0, total = 0;
 if (body) { const B = body.getBoundingClientRect(), top = B.top + body.clientTop, bot = Math.min(top + body.clientHeight, R.bottom);
   for (const g of body.querySelectorAll('svg > g')) { total++; const r = g.getBoundingClientRect(); if (r.height > 0 && r.top >= top - .5 && r.bottom <= bot + .5) rows++; } }
 return {plot: body ? 1 : 0, rows, total, scrolls: body && body.scrollHeight > body.clientHeight + .5 ? 1 : 0,
   scale: root.querySelector('.fg-rowfoot') ? 1 : 0, heads: root.querySelectorAll('.fg-colhead').length,
   legend: root.querySelector('.fg-legend') ? 1 : 0, title: root.querySelector('.fg-title') ? 1 : 0}; }"""


def rows_state(m):
    if not m["plot"]:
        return "no plot"
    if m["scrolls"]:
        return "scrolling list"
    return "whole list, full chrome" if m["scale"] and m["heads"] and m["legend_ok"] and m["title_ok"] else "whole list, chrome shed"


@check("R12-R7-rows-scrolling-list-draws-chrome")
def r7_witness(page):
    """The round 11 sheet cases: 440x300, 640x400 and 1280x720 with 60 rows and the long title scroll, so the scale, heads,
    legend and title are drawn with at least 3 whole rows in view (finding c). 300x200 with 7 rows: its state is printed."""
    bad, out = [], []
    for size, n in (((440, 300), 60), ((640, 400), 60), ((1280, 720), 60), ((300, 200), 7)):
        m = ladder(page, card("rows", size, n=n), [size], ROWSTATE)[0]
        m["legend_ok"] = m["title_ok"] = True
        st = "scrolling list" if m["scrolls"] else "whole list"
        out.append((size, n, st, {k: m[k] for k in ("rows", "scale", "heads", "legend", "title")}))
        if n == 60 and not (m["scrolls"] and m["title"] and m["legend"] and m["scale"] and m["heads"] == 2 and m["rows"] >= 3):
            bad.append((size, n, m))
    for o in out:
        print(f"    R7 {o[0][0]}x{o[0][1]} n={o[1]}: {o[2]}; {o[3]}")
    assert not bad, bad


@check("R12-R7-rows-states-by-room-no-chrome-blink")
def r7_ladders(page):
    """Rows height ladders 60..420 (1 px) at widths 127/180/300, 7 and 60 rows, fonts 12/24, title on: (i) a scrolling list
    that draws any of scale, heads, legend, title keeps at least 3 whole rows in view; (ii) a whole list draws every row
    whole; (iii) inside one stretch of the scrolling state no chrome item (scale, heads, legend, title) goes on then off as
    the card grows (the round 11 head blinked the title up to 12 times on one ladder)."""
    bad, blinks, renders, states = [], [], 0, {}
    for w in (127, 180, 300):
        for n in (7, 60):
            for font in (12, 24):
                sizes = [(w, h) for h in range(60, 421)]
                ms = ladder(page, card("rows", sizes[0], n=n, font=font), sizes, ROWSTATE)
                renders += len(ms)
                prev = None
                for (sw, sh), m in zip(sizes, ms):
                    if not m["plot"]:
                        prev = None
                        continue
                    st = "scroll" if m["scrolls"] else "whole"
                    states[st] = states.get(st, 0) + 1
                    if st == "scroll" and (m["scale"] or m["heads"] or m["legend"] or m["title"]) and m["rows"] < min(3, n):
                        bad.append(((sw, sh), n, font, "chrome with fewer than 3 rows in view", m))
                    if st == "whole" and m["rows"] != n:
                        bad.append(((sw, sh), n, font, "whole list not whole", m))
                    if prev and prev[0] == "scroll" and st == "scroll":
                        for k in ("scale", "heads", "legend", "title"):
                            if prev[1][k] and not m[k]:
                                blinks.append(((sw, sh), n, font, k))
                    prev = (st, m)
    print(f"    R7 ladders renders {renders}; states {states}; chrome off-steps inside a scrolling stretch {len(blinks)}; failing {len(bad)}")
    for x in (bad + blinks)[:6]:
        print(f"    R7 {x}")
    assert states.get("scroll") and states.get("whole"), states
    assert not bad and not blinks, (bad[:3], blinks[:3])


def main():
    wanted = sys.argv[1:]
    selected = [(n, f) for n, f in CHECKS if not wanted or any(w in n for w in wanted)]
    if not selected:
        print(f"ERROR no checks selected by {wanted}")
        raise SystemExit(2)
    failed, errored = [], []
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
    print(f"FIX12 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
