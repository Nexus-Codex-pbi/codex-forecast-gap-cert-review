"""Fix round 13 browser assertions (coordinator rulings L1 and L2 under delegation, going to the owner for review; see
tests/README.md, Fix Round 13).

L1   the value ticks and the period axis each have a room condition that stays true as the card grows; where each fits
     alone but not both, the period axis keeps and the ticks wait until both fit (the order that lost fewer elements over
     the round 12 growth grid; the brief's default, ticks keep, lost more: tests/README.md, Fix Round 13). "Costs no gap
     label" is tested on the longest prefix of labels each geometry can stand (no density quota), so the quota stepping
     up as the card widens cannot send an axis out a second time.
L2   the legend leaves at most once per ladder: its room is tested beside the expanded summary and, in Columns and Lines,
     beside the wrapped title, so a taller or wider card never takes it back for one of them.

The ladders are round 12's witnesses (tests/fix10.py growth sweep at 35f8566: 26 Lines steps where the ticks fell as the
axis arrived; Rows ladders where the legend left twice, Lines grid rows where it left twice). The full grid stays in
fix10 (GATE-R10-growth-sweep-exception-class-and-geometry).

Same exit semantics as fix7.py-fix12.py: a failed `assert` in THIS file prints FAIL and exits 1; any other exception, and
an assertion raised inside an imported helper, prints ERROR and exits 2; an empty selection exits 2. English locale only.
Usage: python3 -B tests/fix13.py [name-substring ...]
"""
import hashlib
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix3 import launch, setup  # noqa: E402
from fix9 import card, GRID_W, GRID_H, SHORT_TITLE, LONG_TITLE  # noqa: E402
from fix10 import ladder, falls12, flicker, grid_ladders  # noqa: E402
from harness_page import own_assertion  # noqa: E402

CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


def h_ladder(w):
    return [(w, h) for h in range(60, 401)]


def w_ladder(h):
    return [(w, h) for w in range(90, 641)]


def runs(page, style, v, sizes=None, pick=None):
    """(label, sizes, ms) for a 1 px ladder, or for the grid ladders whose name is in `pick`."""
    if sizes is not None:
        return [(f"{style} {v}", sizes, ladder(page, card(style, sizes[0], **v), sizes))]
    gs = [(w, h) for w in GRID_W for h in GRID_H]
    ms = ladder(page, card(style, gs[0], **v), gs)
    return [(f"{style} grid {v} {name}", s, m) for name, s, m in grid_ladders(ms) if name in pick]


@check("R13-L1-ticks-and-axis-each-leave-at-most-once")
def l1(page):
    """Round 12 witnesses: Lines h-ladder w180 font 8 (ticks fell at 141->142 as the axis arrived), h-ladder w300 pad 32,
    w-ladder h163 (ticks left twice: 183 and 205), and grid columns where the same step fell. On each: 0 steps outside the
    named growth classes, and the ticks and the axis each go from drawn to not drawn at most once."""
    page.set_viewport_size({"width": 1400, "height": 800})
    cases = [("lines", dict(font=8), h_ladder(180), None), ("lines", dict(pad=32), h_ladder(300), None),
             ("lines", dict(), w_ladder(163), None), ("columns", dict(), h_ladder(180), None)]
    for title in (None, SHORT_TITLE):
        cases += [("lines", dict(title=title, pad=8, font=8, n=7), None, {"col w180"}),
                  ("lines", dict(title=title, pad=32, font=24, n=7), None, {"col w520"}),
                  ("lines", dict(title=title, pad=16, font=12, n=7), None, {"col w260"})]
    bad, n = [], 0
    for style, v, sizes, pick in cases:
        for label, s, ms in runs(page, style, v, sizes, pick):
            n += 1
            font = v.get("font", 12)
            hard = [f for f in falls12(style, font, s, ms) if f[0] == "fall"]
            fl = flicker(font, s, ms)
            if hard or len(fl["ticks"]) > 1 or len(fl["axis"]) > 1:
                bad.append((label, [(f[1], f[2], f[3], f[4]) for f in hard[:2]], fl["ticks"][:3], fl["axis"][:3]))
    print(f"    L1 ladders {n}; with a fall outside the classes or ticks/axis leaving twice {len(bad)}", flush=True)
    assert n >= 10, f"only {n} ladders"
    assert not bad, f"{len(bad)} ladders: {bad[:4]}"


AXIS_ROOM = r"""() => {
 const svg = document.querySelector('.forecast-gap .fg-plot svg');
 if (!svg) return {axis: 0, above: null};
 const S = svg.getBoundingClientRect(), ps = [...svg.querySelectorAll('.fg-period')].filter(t => t.textContent.trim());
 return {axis: ps.length ? 1 : 0, above: ps.length ? Math.min(...ps.map(t => t.getBoundingClientRect().top)) - S.top : null};
}"""


@check("R13-L1-axis-only-under-a-full-data-area")
def l1_floor(page):
    """Found by the touched mutants after L1 (ITEM4-period-axis-always survived): the period axis's own room (the data area
    above it at least DATA_FLOOR, 48 px) was no longer witnessed, because on the fix5 cards the last value and the gap
    labels already keep the axis out of short cards. Witness: no last value, no gap labels, no title, padding 0, 1 px
    height ladders 40-140 at 300 and 520 px, Lines and Columns. Where a period label is drawn, the plot above its top is
    at least 48 px, and the axis is drawn somewhere on each ladder (else vacuous)."""
    page.set_viewport_size({"width": 1400, "height": 800})
    bad, n, drawn = [], 0, 0
    for style in ("lines", "columns"):
        for w in (300, 520):
            for density in (0, 100):
                sizes = [(w, h) for h in range(40, 141)]
                c = card(style, sizes[0], pad=0, title=None, objects={"comparison": {"labelLast": False, "labelDensity": density}})
                ms = ladder(page, c, sizes, AXIS_ROOM)
                n += 1
                drawn += any(m["axis"] for m in ms)
                low = [(s[1], round(m["above"], 1)) for s, m in zip(sizes, ms) if m["axis"] and m["above"] < 48]
                if low:
                    bad.append((style, w, density, low[:3]))
    print(f"    axis floor ladders {n}; axis drawn on {drawn}; axis over a data area under 48 px on {len(bad)}", flush=True)
    assert drawn == n, f"axis drawn on only {drawn} of {n} ladders: vacuous"
    assert not bad, f"{len(bad)} ladders: {bad[:4]}"


@check("R13-L2-legend-leaves-at-most-once")
def l2(page):
    """Round 12 witnesses: Rows h-ladders at w300 and w180 (legend left where the list first fit, returned, then left for the
    expanded summary), and the Lines grid row h240 with the long title, pad 0, font 24, 1 period (legend left when the title
    wrapped, returned, then left for the expanded summary). On each: the legend goes from drawn to not drawn at most once,
    and the legend is drawn somewhere on the ladder (a check that never draws it would be vacuous)."""
    page.set_viewport_size({"width": 1400, "height": 800})
    cases = [("rows", dict(), h_ladder(300), None), ("rows", dict(title=SHORT_TITLE), h_ladder(300), None),
             ("rows", dict(), h_ladder(180), None), ("rows", dict(font=8), h_ladder(300), None),
             ("lines", dict(title=LONG_TITLE, pad=0, font=24, n=1), None, {"row h240", "row h260", "row h300"}),
             ("columns", dict(title=LONG_TITLE, pad=0, font=24, n=1), None, {"row h240", "row h260", "row h300"})]
    bad, n, drawn = [], 0, 0
    for style, v, sizes, pick in cases:
        for label, s, ms in runs(page, style, v, sizes, pick):
            n += 1
            offs = flicker(v.get("font", 12), s, ms)["legend"]
            drawn += any(m["legend"] for m in ms)
            if len(offs) > 1:
                bad.append((label, offs[:4]))
    print(f"    L2 ladders {n}; legend drawn on {drawn}; legend leaving twice {len(bad)}", flush=True)
    assert drawn >= 4, f"legend drawn on only {drawn} of {n} ladders: vacuous"
    assert not bad, f"{len(bad)} ladders: {bad[:4]}"


def main():
    wanted = sys.argv[1:]
    selected = [(n, f) for n, f in CHECKS if not wanted or any(w in n for w in wanted)]
    if not selected:
        print(f"ERROR no checks selected by {wanted}")
        raise SystemExit(2)
    failed, errored = [], []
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
    print(f"FIX13 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
