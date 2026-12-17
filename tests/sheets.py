"""Fix round 2 contact sheets: 3 styles x (light, dark, neon, hc, Background off on #e8f0e0, Background off on #101020)
x (200x150, 300x200, 720x400, 1200x700). Business fixture with real "MMM yyyy" periods. Scrollbars shown.
Each render is also run through the browser.py glyph-overlap check; findings are printed and fail the run.
Output: tests/out/captures/fix2/<style>-sheet.png.   Usage: python3 -B tests/sheets.py
Fix round 3: `--fix3` renders 3 styles x (light, dark, hc, bare page light #e8f0e0, bare page dark #101020)
x (200x150, 300x200, 640x360, 1280x720) into tests/out/captures/fix3/.
"""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from harness_page import page_html, assert_mode, bundle_path  # noqa: E402
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from browser import GLYPHS  # noqa: E402
from fix1 import cfg, mount  # noqa: E402
from fix2 import launch, dated, DATE_OPTS, PAIRS  # noqa: E402

OUT = ROOT / "tests/out/captures/fix2"
SIZES = [(200, 150), (300, 200), (720, 400), (1200, 700)]
THEMES = {
    "light": dict(mode="light"),
    "dark": dict(mode="dark", page="#15151e"),
    "neon": dict(mode="neon", page="#15151e"),
    "hc": dict(highContrast=True, page="#000000"),
    "bgoff-e8f0e0": dict(mode="auto", page="#e8f0e0", pageForeground="#1d1d29", objects={"background": {"show": False}}),
    "bgoff-101020": dict(mode="auto", page="#101020", pageForeground="#ececf4", objects={"background": {"show": False}}),
}


if "--fix3" in sys.argv:
    OUT = ROOT / "tests/out/captures/fix3"
    SIZES = [(200, 150), (300, 200), (640, 360), (1280, 720)]
    THEMES = {k: THEMES[k] for k in ("light", "dark", "hc", "bgoff-e8f0e0", "bgoff-101020")}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    findings, shots = [], 0
    with sync_playwright() as pw:
        browser = launch(pw)
        page = browser.new_page(viewport={"width": 1300, "height": 760}, device_scale_factor=1)
        page.set_content(page_html())
        print(f"DOCUMENT {assert_mode(page)}", flush=True)
        page.add_script_tag(path=bundle_path())
        page.add_script_tag(path=str(ROOT / "tests/host.js"))
        for style in ("lines", "columns", "rows"):
            pad, label = 12, 18
            W = sum(w for w, _ in SIZES) + pad * (len(SIZES) + 1)
            H = sum(max(h for _, h in SIZES) + label + pad for _ in THEMES) + pad
            sheet = Image.new("RGB", (W, H), "#6b6b78")
            draw = ImageDraw.Draw(sheet)
            y = pad
            for theme, t in THEMES.items():
                x = pad
                for size in SIZES:
                    extra = {k: v for k, v in t.items() if k not in ("mode", "objects")}
                    mount(page, cfg(style, size, rows=dated(PAIRS), objects=t.get("objects"), mode=t.get("mode", "light"), **extra, **DATE_OPTS))
                    o = page.evaluate(GLYPHS)
                    if o:
                        findings.append((style, theme, size, o[:3]))
                    f = OUT / f"{style}-{theme}-{size[0]}x{size[1]}.png"
                    page.locator("#host").screenshot(path=str(f))
                    shots += 1
                    pg = t.get("page", "#ffffff")
                    draw.rectangle([x - 2, y + label - 2, x + size[0] + 1, y + label + size[1] + 1], fill=pg)
                    draw.text((x, y + 2), f"{style} {theme} {size[0]}x{size[1]}", fill="white")
                    sheet.paste(Image.open(f).convert("RGB"), (x, y + label))
                    x += size[0] + pad
                y += max(h for _, h in SIZES) + label + pad
            sheet.save(OUT / f"{style}-sheet.png")
        browser.close()
    print(json.dumps(dict(renders=shots, overlapFindings=findings, sheets=[str(OUT / f"{s}-sheet.png") for s in ("lines", "columns", "rows")]), indent=1))
    if findings:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
