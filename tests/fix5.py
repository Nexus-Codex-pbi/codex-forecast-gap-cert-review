"""Fix round 5 browser assertions (Codex review 5: findings 1-6, the named-format survivors, the standards-mode page).

Each check is named. A failed `assert` prints FAIL and exits 1. Any other exception prints ERROR and exits 2: a
harness error is never a finding. An empty selection exits 2. Every expected string is written by hand (or by a
few lines of Python that never import production code). English locales only (en-US, en-GB, en-AU).
Usage: python3 -B tests/fix5.py [name-substring ...]
"""
import json
import math
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount, texts  # noqa: E402
from fix3 import launch, setup, receipts, FIVE  # noqa: E402
from fix4 import fields, marks_aria, tooltip_of, tick_pairs, gap_labels, GLYPHS, SALES18, DENSE48, density_labels  # noqa: E402
from browser import ROWS  # noqa: E402

M = "−"
LOCALES = ("en-US", "en-GB", "en-AU")
STYLES = ("lines", "columns", "rows")
CHECKS = []


def check(name):
    def wrap(fn):
        CHECKS.append((name, fn))
        return fn
    return wrap


def codex_rows(n):
    """Codex review 5's interaction fixture (finding 1): row i has Actual 50+(i*37)%113, Forecast 80+(i*19)%59."""
    return [dict(category=f"M{i + 1}", actual=50 + (i * 37) % 113, forecast=80 + (i * 19) % 59) for i in range(n)]


def dens(style, size, rows, d, **extra):
    return cfg(style, size, rows=rows, objects={"comparison": {"labelDensity": d}}, **extra)


# ---------------- Item 2: scientific-format ticks state their own value ----------------
def read_sci(text):
    """The value an English tick label states: strips currency, grouping and units, reads U+2212 and E exponents."""
    t = text.replace(M, "-").replace(",", "")
    t = "".join(ch for ch in t if ch in "0123456789.-+eE")
    return float(t)


SCI_FORMATS = ("0E+00", "0.0E+00", "0.00E+00", "Scientific", "0.0e-0")
SCI_ENDS = (2.3e-9, 1.6e-8, 2.6e-7, 37, 135, 1250, 1234567)


@check("ITEM2-scientific-ticks-exact-and-distinct")
def item2(page):
    bad, n = [], 0
    for fmt in SCI_FORMATS:
        for end in SCI_ENDS:
            for style in STYLES:
                mount(page, cfg(style, (720, 400), rows=[dict(category="Only", actual=end, forecast=-end / 3)], formats={"actual": fmt, "forecast": fmt},
                                objects={"comparison": {"displayUnits": "none"}}))
                pairs = [(float(v), t) for v, t in tick_pairs(page) if t]
                if not pairs:
                    bad.append((fmt, end, style, "no tick labels"))
                    continue
                shown = [t for _, t in pairs]
                if len(set(shown)) != len(shown):
                    bad.append((fmt, end, style, "distinct ticks share a label", shown))
                for v, t in pairs:
                    n += 1
                    if not re.search("[Ee]", t) and v != 0:
                        bad.append((fmt, end, style, "lost the exponent notation", v, t))
                    got = read_sci(t)
                    if abs(got - v) > max(abs(v) * 1e-9, 1e-320):
                        bad.append((fmt, end, style, "states another value", v, t))
    # The review's exact witnesses: 135 / -45 at 0E+00 drew tick 25 as 3E+01, 75 as 8E+01 and 150 as 2E+02.
    mount(page, cfg("lines", (720, 400), rows=[dict(category="Only", actual=135, forecast=-45)], formats={"actual": "0E+00", "forecast": "0E+00"},
                    objects={"comparison": {"displayUnits": "none"}}))
    witness = {float(v): t for v, t in tick_pairs(page) if t}
    for v, wrong in ((25, "3E+01"), (75, "8E+01"), (150, "2E+02")):
        if v in witness and witness[v] == wrong:
            bad.append(("witness", v, witness[v]))
    print(f"    ITEM2 {n} tick labels over {len(SCI_FORMATS)} formats x {len(SCI_ENDS)} domains x 3 styles; wrong {len(bad)}; witness {witness}")
    assert n and not bad, f"{len(bad)} wrong: {bad[:8]}"


def main():
    wanted = sys.argv[1:]
    selected = [(n, f) for n, f in CHECKS if not wanted or any(w in n for w in wanted)]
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
                failed.append(name)
                print(f"FAIL {name}: {str(e)[:1500]}", flush=True)
            except Exception as e:  # noqa: BLE001 - a harness error is reported, never counted as a finding
                errored.append(name)
                print(f"ERROR {name}: {type(e).__name__}: {str(e)[:600]}", flush=True)
        if errors:
            failed.append("page-errors")
            print("FAIL page-errors:", errors[:3])
        browser.close()
    print(f"FIX5 {len(selected) - len([f for f in failed if f != 'page-errors']) - len(errored)}/{len(selected)} checks passed; {len(errored)} harness errors")
    if errored:
        raise SystemExit(2)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
