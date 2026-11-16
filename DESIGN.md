# Forecast Gap Design

## Authority

The approved card #1142 variant drawings define the three styles. This is a chart inside Power BI, not a standalone web dashboard. Preserve the established Codex suite framing, theme and licence controls.

## Surface

Mode: Operate/Read. The reader compares actual and forecast direction, magnitude and error. The chart is the primary surface; scorecard, legend and notices support it without nested cards.

## Built Rules

- Edge-to-edge host root; two-pixel Codex signature; author padding measured inside it.
- Segoe UI/sans-serif labels, default 12px; scorecard values 18px.
- Actual is solid ink, Forecast is violet and dashed/ringed. Good gaps use green, bad gaps magenta, neutral gaps amber. Bad polarity reverses sign colours.
- Light and dark colours come from shared theme resolution plus this visual's contrast-aware defaults. Neon is the shared opt-in glow. High contrast uses host foreground/background with line and marker distinctions, no coloured shading.
- Shared zero-inclusive numeric scale within a visual, normalized before interpolation to avoid span overflow.
- Shaded lines split fills at crossings. Columns retain a zero reference. Dumbbells share a scale and show Gap/Miss columns at wide sizes.
- Narrow dumbbells stack row label, track and miss. Dense charts thin period labels. Content scrolls rather than hiding its overflow.
- No animated transitions, external images, decorative cards or marketing copy.

## Evidence And Limits

`tests/out/captures/*-contact.png` records light/dark/neon/high-contrast narrow and wide outputs. `tests/browser.py` checks visible text-line overlap at the specified five viewports. Custom title/font/format combinations still need independent review and the Desktop checks in CHECKLIST.md.
