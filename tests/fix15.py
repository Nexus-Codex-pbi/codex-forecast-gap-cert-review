"""Fix round 15 (Neil 2026-12-05: "the neon setting for forecast gap card is ignoring the all selected colours and using
the single flare colour to change the colour of the corner accents too").

N1  Neon on, Neon Applies To = "All selected colours": the corner accents keep their own (non-flare) colour and the plot
    glows through the per-mark own-colour SVG filter, never a flare-coloured drop-shadow.
N2  Neon on, "Flare colour only" (the default): the corner accents take the flare colour and the plot glow is the flare
    drop-shadow, exactly as before.
Usage: python3 -B tests/fix15.py   (build first: node tests/build.cjs). Exit 1 on a failed check.
"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fix1 import cfg, mount  # noqa: E402
from fix3 import launch, setup  # noqa: E402

FLARE = "#ff2bd6"
READ = """() => {
  const tl = document.querySelector('.codex-card-signature-tl');
  const plot = document.querySelector('.fg-plot');
  const cs = tl ? getComputedStyle(tl) : null;
  const colours = cs ? [cs.borderTopColor, cs.borderLeftColor, cs.backgroundColor, cs.color] : [];
  return {colours, filter: plot ? plot.style.filter : null, defs: !!document.querySelector('svg.fg-neon-defs filter')};
}"""


def rgb(h):
    return "rgb(%d, %d, %d)" % (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


def run(page, scope):
    c = cfg("lines", (720, 400), mode="neon", page="#15151e",
            objects={"codexTheme": {"neonColor": {"solid": {"color": FLARE}}, "neonScope": scope, "glowStrength": 60}})
    mount(page, c)
    return page.evaluate(READ)


def main():
    fails = []
    with sync_playwright() as pw:
        b = launch(pw)
        page = setup(b)
        a = run(page, "all")
        f = run(page, "flare")
        b.close()
    print("N1 all  :", a)
    print("N2 flare:", f)
    flare = rgb(FLARE)
    if flare in a["colours"]:
        fails.append("N1 corner accent took the flare colour under 'All selected colours'")
    if not (a["filter"] or "").startswith("url(") or not a["defs"]:
        fails.append("N1 plot glow is not the own-colour filter: %r" % a["filter"])
    if "drop-shadow" in (a["filter"] or ""):
        fails.append("N1 plot glow is a flare drop-shadow")
    if flare not in f["colours"]:
        fails.append("N2 corner accent lost the flare colour under 'Flare colour only'")
    if "drop-shadow" not in (f["filter"] or ""):
        fails.append("N2 plot glow is not the flare drop-shadow: %r" % f["filter"])
    for x in fails:
        print("FAIL", x)
    print("PASS" if not fails else "FAILED %d" % len(fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
