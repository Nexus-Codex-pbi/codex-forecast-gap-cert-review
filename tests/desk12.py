"""Desk round 12 browser assertions: forced Light/Dark text inks (owner rule, Neil 2026-11-23; hue ruling 2026-11-24).

D12-forced-dark-navy-text-reads      forced Dark, #101018 on the title and every comparison colour: every text paint reads
                                     at >= 4.5:1 on the surface it sits on (at 7083758 the title and gap labels were navy).
D12-forced-light-near-white-text-reads  forced Light, #f5f5f5 on the same properties: the same.
D12-ambiguous-hue-kept-mark-as-set   forced Dark, Positive #2e7d32 / Negative #c62828: the marks keep the colour as set; the
                                     gap-label text keeps the hue (within 4 degrees), is lighter and reads >= 4.5:1. Neutral /
                                     Forecast #e8a33d already reads on dark: text and mark stay #e8a33d.
D12-auto-keeps-explicit-colours      Automatic: an explicit #101018 title and #2e7d32 positive colour are painted as set.

Same exit semantics as fix7.py-fix14.py. Usage: python3 -B tests/desk12.py [name-substring ...]
"""
import colorsys
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount, parse_rgb, hex_rgb, ratio  # noqa: E402
from fix3 import launch, setup  # noqa: E402
from fix9 import depot  # noqa: E402
from harness_page import own_assertion  # noqa: E402

CHECKS = []
KEYS = ("actualColor", "forecastColor", "positiveColor", "negativeColor", "neutralColor")


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


INKS = r"""() => {
  const root = document.querySelector('.fg-content')?.parentElement;
  const surface = getComputedStyle(root).getPropertyValue('--fg-surface').trim();
  const out = [];
  for (const e of root.querySelectorAll('text')) if (e.textContent.trim()) out.push([e.getAttribute('class') || 'text', e.getAttribute('fill')]);
  for (const e of root.querySelectorAll('div, span')) {
    if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    out.push([e.className || e.tagName, getComputedStyle(e).color]);
  }
  const marks = [...root.querySelectorAll('.fg-shade, .fg-bar, .fg-gap-tick')].map(e => [e.getAttribute('class'),
    (e.getAttribute('class') === 'fg-gap-tick' ? e.getAttribute('stroke') : e.getAttribute('fill')) || '']);
  return { surface, inks: out, marks };
}"""


def rgb(c):
    c = (c or "").strip()
    if c.startswith("#"):
        return hex_rgb(c)
    p = parse_rgb(c)
    return p[:3] if p else None


def hue(c):
    r, g, b = (v / 255 for v in rgb(c))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360, l, s


def text_card(mode, colour, style="lines", size=(720, 400)):
    objects = {"comparison": {k: {"solid": {"color": colour}} for k in KEYS} | {"labelDensity": 100},
               "titleSettings": {"showTitle": True, "titleText": "Forecast accuracy", "titleColor": {"solid": {"color": colour}}}}
    return cfg(style, size, rows=depot(7), mode=mode, page="#ffffff", objects=objects)


def low_inks(page):
    g = page.evaluate(INKS)
    s = rgb(g["surface"])
    low = [(cls, c, round(ratio(rgb(c), s), 2)) for cls, c in g["inks"] if rgb(c) and ratio(rgb(c), s) < 4.5]
    return g, low


def forced(page, mode, colour):
    bad, seen = [], 0
    for style in ("lines", "columns", "rows"):
        mount(page, text_card(mode, colour, style))
        g, low = low_inks(page)
        seen += len(g["inks"])
        title = [c for cls, c in g["inks"] if "fg-title" in cls]
        print(f"    {mode} {colour} {style}: surface {g['surface']}, {len(g['inks'])} text paints, title {title}, below 4.5:1 {low[:4]}",
              flush=True)
        if low or not title:
            bad.append((style, low[:4], title))
    assert seen and not bad, bad


@check("D12-forced-dark-navy-text-reads")
def d1(page):
    forced(page, "dark", "#101018")


@check("D12-forced-light-near-white-text-reads")
def d2(page):
    forced(page, "light", "#f5f5f5")


@check("D12-ambiguous-hue-kept-mark-as-set")
def d3(page):
    bad = []
    orange = 0
    for style in ("lines", "columns", "rows"):
        objects = {"comparison": {"positiveColor": {"solid": {"color": "#2e7d32"}}, "negativeColor": {"solid": {"color": "#c62828"}},
                                  "neutralColor": {"solid": {"color": "#e8a33d"}}, "forecastColor": {"solid": {"color": "#e8a33d"}},
                                  "labelDensity": 100}}
        mount(page, cfg(style, (720, 400), rows=depot(7), mode="dark", page="#ffffff", objects=objects))
        g = page.evaluate(INKS)
        s = rgb(g["surface"])
        marks = sorted({c.lower() for _, c in g["marks"]})
        texts = sorted({c.lower() for cls, c in g["inks"] if cls in ("fg-gaplabel", "fg-gap", "fg-zero-caption")})
        orange += sum(1 for cls, c in g["inks"] if cls == "fg-zero-caption" and c.lower() == "#e8a33d")
        print(f"    {style}: surface {g['surface']}, marks {marks}, gap text {texts}", flush=True)
        if not set(marks) <= {"#2e7d32", "#c62828", "#e8a33d"} or (style != "rows" and not marks):
            bad.append((style, "mark changed", marks))
        for t in texts:
            h, l, _ = hue(t)
            near = min(("#2e7d32", "#c62828", "#e8a33d"), key=lambda c: min(abs(hue(c)[0] - h), 360 - abs(hue(c)[0] - h)))
            dh = min(abs(hue(near)[0] - h), 360 - abs(hue(near)[0] - h))
            r = ratio(rgb(t), s)
            print(f"      text {t} from {near}: hue moved {dh:.1f} deg, lightness {hue(near)[1]:.2f}->{l:.2f}, {r:.2f}:1", flush=True)
            if r < 4.5 or dh > 4 or (near == "#e8a33d" and t != near) or (near != "#e8a33d" and l <= hue(near)[1]):
                bad.append((style, t, near, round(dh, 1), round(r, 2)))
        if not texts:
            bad.append((style, "no gap text"))
    print(f"    forecast caption painted #e8a33d (it reads on dark, so it stays): {orange}", flush=True)
    assert not bad and orange, (bad, orange)


@check("D12-auto-keeps-explicit-colours")
def d4(page):
    objects = {"comparison": {"positiveColor": {"solid": {"color": "#2e7d32"}}, "labelDensity": 100},
               "titleSettings": {"showTitle": True, "titleText": "Forecast accuracy", "titleColor": {"solid": {"color": "#101018"}}}}
    mount(page, cfg("lines", (720, 400), rows=depot(7), mode="auto", page="#101020", objects=objects))
    g = page.evaluate(INKS)
    title = [c for cls, c in g["inks"] if "fg-title" in cls]
    gap = sorted({c.lower() for cls, c in g["inks"] if cls == "fg-gaplabel"})
    print(f"    auto, dark page: title {title}, gap text {gap}", flush=True)
    assert title == ["rgb(16, 16, 24)"], title
    assert "#2e7d32" in gap, gap


def main():
    wanted = sys.argv[1:]
    selected = [c for c in CHECKS if not wanted or any(w in c[0] for w in wanted)]
    if not selected:
        print(f"ERROR no checks selected by {wanted}")
        raise SystemExit(2)
    failed, errored = [], []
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
            except Exception as e:  # noqa: BLE001
                errored.append(name)
                print(f"ERROR {name}: {type(e).__name__}: {str(e)[:600]}", flush=True)
        if errors:
            failed.append("page-errors")
            print("FAIL page-errors:", errors[:3])
        browser.close()
    print(f"DESK12 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
