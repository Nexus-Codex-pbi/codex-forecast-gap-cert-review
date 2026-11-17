"""The one harness page every browser suite loads (fix round 5, item 7).

Before fix round 5 the page had no doctype, so every suite ran in quirks mode, where a CSS length set without a
unit still applies; in standards mode it is ignored (another visual drew at 0x0 while its suite passed). Power BI
hosts a visual in a standards-mode document, so the page now starts with <!doctype html>. FG_DOCTYPE=quirks
reproduces the old page for comparison runs only.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def page_html():
    mode = os.environ.get("FG_DOCTYPE", "standards")
    if mode not in ("quirks", "standards"):
        raise ValueError(f"FG_DOCTYPE must be quirks or standards, not {mode!r}")
    return ("<!doctype html>" if mode == "standards" else "") + "<html><head></head><body style='margin:0'></body></html>"


def assert_mode(page):
    """The document's real compatibility mode matches the one asked for (CSS1Compat = standards, BackCompat = quirks)."""
    want = "CSS1Compat" if os.environ.get("FG_DOCTYPE", "standards") == "standards" else "BackCompat"
    got = page.evaluate("document.compatMode")
    assert got == want, f"harness page compatMode {got}, expected {want}"
    return got


def bundle_path():
    """The harness bundle: $FG_OUT/bundle/visual.js when FG_OUT is set (the folder tests/build.cjs wrote), else tests/out."""
    return str(Path(os.environ.get("FG_OUT") or ROOT / "tests/out") / "bundle/visual.js")
