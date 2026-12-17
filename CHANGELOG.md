# Changelog

## Unreleased

- 1.0.0.10: shared number formatting brought to the canonical copy. A value under a format such as `#,0.0` now rounds as Power BI Desktop prints it (864.15 shows 864.2), and a bare `C` format prints a plain number with two decimals (-431.00), as Desktop's own table does. Dependency security updates (no visible change).
- Under a forced Light or Dark Codex Theme, an explicit title colour and an explicit Positive, Negative, Neutral or Forecast colour used for gap-label and forecast-caption text now read on the card: a near-neutral colour that would be unreadable (such as navy text on Dark) switches to the mode's ink, and a hued colour keeps its hue at a lighter (on Dark) or darker (on Light) shade until it reads at 4.5:1; bars, lines and shading keep the colour as set, and Automatic is unchanged.
