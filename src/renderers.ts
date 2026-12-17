import { GapRow } from "./model";
import { drawArea, drawBands, bandSpans, placePins, PINS } from "./shared/chartKit";
export interface PaintedRow extends GapRow { label: string }
/** `ticks` labels a whole tick set at once (fix round 4, item 2): distinct ticks never share a label. */
export interface AxisText { ticks: (values: number[], step: number) => string[]; value: (n: number) => string; gap: (n: number) => string }
export interface PaintOptions {
    width: number; height: number; font: number; style: string; hc: boolean;
    ink: string; muted: string; surface: string; grid: string;
    /** Format parity 2026-12-03: the text inks (Comparison > Text / Secondary text). Equal to `ink` / `muted` unless the
     *  author set a text colour; `ink` / `muted` stay the marks' and chrome's colours. */
    textInk: string; textMuted: string;
    forecast: string; actual: string; forecastText: string;
    labelLast: boolean;
    /** Item 6 (fix round 4): Label density, 0..100. 0 draws no gap labels; higher never draws fewer. */
    density: number;
    /** Item 10: above and below share one colour (high contrast, Neutral polarity): below-forecast bars are
     *  drawn hollow (surface fill, coloured outline) so the legend and bars stay distinguishable. */
    hollowBelow: boolean;
    color: (r: GapRow) => string;
    /** Item 8 (fix round 3): fill opacity of the shaded gap for this row's colour when no gap connectors are
     *  drawn (dense Lines): reaches 3:1 against the surface for default colours, 0.3 for an author's colour. */
    shadeAlpha: (r: GapRow) => number;
    textColor: (r: GapRow) => string;
    /** Axis/value text for a scale whose largest tick is maxAbs, in the chosen Display units (item 3: an
     *  explicit choice is never replaced; Auto adapts to the scale). */
    axis: (maxAbs: number, step: number) => AxisText;
    percent: (n: number | null) => string;
    text: (key: string) => string;
    bind: (node: SVGElement, row: PaintedRow) => void;
    /** Fix round 12, R7: the Rows scroller's width in px (the 3-rows-in-view rule is judged beside it). */
    scrollbar?: number;
    /** Card #1184 (G2): the Lines, X axis, Y axis, Gridlines and gap-label options. Absent: DEFAULT_CHART, which draws
     *  exactly what 1.0.0.1 drew. */
    chart?: ChartOpts;
}
export type MarkerMode = "auto" | "on" | "off";
/** Card #1184 (G2). A null font, family or colour follows the chart's own (Comparison > Label font size, Segoe UI, the
 *  theme's secondary text ink); a null bound is Auto. */
export interface ChartOpts {
    actualWidth: number; forecastWidth: number; forecastDash: string;
    /** auto: today's rule (Actual: a dot per point while points are sparse; Forecast: a ring on an isolated point only).
     *  on: a marker on every point. off: none, except on an isolated point (it has no line to show it). */
    actualMarkers: MarkerMode; forecastMarkers: MarkerMode; markerShape: "circle" | "square" | "diamond"; markerSize: number | null;
    xShow: boolean; xFont: number | null; xFamily: string | null; xColor: string | null;
    yShow: boolean; yFont: number | null; yFamily: string | null; yColor: string | null;
    yStart: number | null; yEnd: number | null; invert: boolean;
    gridShow: boolean; gridColor: string | null; gridWidth: number; gridDash: string; gridOpacity: number;
    /** Gap labels beside each gap (above or below it) instead of in the label band across the top. */
    along: boolean;
    /** Lines: a filled area under a series down to the axis (zero, or the nearer plot edge when zero is off the range), drawn
     *  under the gap shading so the shading always reads; `gradient` fades it to clear at the axis. Null: no fill. */
    actualArea: AreaFill | null; forecastArea: AreaFill | null;
    /** Lines: the gap shading's opacity where the report saved Gap shading transparency; null keeps the 1.0.0.1 rule. */
    shadeOpacity: number | null;
    /** Card #1184 (G3): Data labels card. Each null draws what 1.0.0.1 drew (Segoe UI, the gap's or ink colour, no box). */
    labelFamily: string | null;
    labelColor: string | null;
    labelBg: { color: string; opacity: number } | null;
    /** Card #1184 (G4): the optional roles. Each null (its field empty) draws exactly what was drawn without it. */
    events: EventPlot | null;
    shifts: ShiftPlot | null;
    strip: StripPlot | null;
    /** Card #1190: px kept free between the chart and the staffing strip for the legend at Bottom (0 or absent: none). */
    legendRoom?: number;
}
export interface AreaFill { color: string; opacity: number; gradient: boolean }
/** Card #1184 (G4): an event note per painted row (null: none). Pins carry their number (1-based, in date order). */
export interface EventPlot { notes: (string | null)[]; color: string; numbered: boolean }
/** Card #1184 (G4): a shift name per painted row (null: none); consecutive equal names make one band. */
export interface ShiftPlot { names: (string | null)[]; colors: [string, string]; opacity: number; labels: boolean }
/** Card #1184 (G4): the staffing strip under the plot, with its own small axis. `pct` of the plot height. */
export interface StripPlot {
    on: (number | null)[]; off: (number | null)[]; scheduled: (number | null)[]; status: (string | null)[];
    colors: { on: string; off: string; scheduled: string }; pct: number; text: (n: number) => string;
    names: { title: string; on: string; off: string; scheduled: string; status: string };
    /** Card #1190: where the key sits: beside the title (top, as 1.0.0.7), under the strip (bottom), or not drawn (off). */
    key?: "top" | "bottom" | "off";
}
export const DEFAULT_CHART: ChartOpts = {
    actualWidth: 2, forecastWidth: 1.6, forecastDash: "4 3", actualMarkers: "auto", forecastMarkers: "auto", markerShape: "circle", markerSize: null,
    xShow: true, xFont: null, xFamily: null, xColor: null, yShow: true, yFont: null, yFamily: null, yColor: null,
    yStart: null, yEnd: null, invert: false, gridShow: true, gridColor: null, gridWidth: 1, gridDash: "2 4", gridOpacity: 1, along: false,
    actualArea: null, forecastArea: null, shadeOpacity: null, labelFamily: null, labelColor: null, labelBg: null,
    events: null, shifts: null, strip: null
};
/** The family every label is measured and drawn in unless an axis sets its own. */
const FAM = '"Segoe UI", sans-serif';
const NS = "http://www.w3.org/2000/svg";
const NONE = "—";
function node<K extends keyof SVGElementTagNameMap>(parent: Element, tag: K, attrs: Record<string, string | number> = {}): SVGElementTagNameMap[K] {
    const el = document.createElementNS(NS, tag);
    for (const name in attrs) el.setAttribute(name, String(attrs[name]));
    parent.appendChild(el); return el;
}

// ---- text measurement (one canvas, cached per font) ----
const canvas = document.createElement("canvas");
const ctx = canvas.getContext("2d");
const widths = new Map<string, number>();
function measure(value: string, font: number, bold = false, fam = FAM): number {
    const key = fam === FAM ? `${font}|${bold ? 1 : 0}|${value}` : `${font}|${bold ? 1 : 0}|${fam}|${value}`;
    let w = widths.get(key);
    if (w === undefined) {
        if (ctx) { ctx.font = `${bold ? "700 " : ""}${font}px ${fam}`; w = ctx.measureText(value).width; }
        else w = value.length * font * .6;
        if (widths.size > 20000) widths.clear();
        widths.set(key, w);
    }
    return w;
}
/** Fix round 8, finding 3: a text's measured extent above and below its baseline, the larger of the font's em box and
 *  the glyphs' own ink (the em box is what getExtentOfChar reports; it contains the ink). Falls back to .95/.3 em. */
const extents = new Map<string, [number, number]>();
function vmetrics(value: string, font: number, bold = false): { ascent: number; descent: number } {
    const key = `${font}|${bold ? 1 : 0}|${value}`;
    let e = extents.get(key);
    if (e === undefined) {
        e = [font * .95, font * .3];
        if (ctx) {
            ctx.font = `${bold ? "700 " : ""}${font}px "Segoe UI", sans-serif`;
            const m = ctx.measureText(value);
            const a = Math.max(m.fontBoundingBoxAscent || 0, m.actualBoundingBoxAscent || 0), d = Math.max(m.fontBoundingBoxDescent || 0, m.actualBoundingBoxDescent || 0);
            if (a > 0 && d > 0) e = [a, d];
        }
        if (extents.size > 20000) extents.clear();
        extents.set(key, e);
    }
    return { ascent: e[0], descent: e[1] };
}
/** Text (never a number) shortened with an ellipsis to fit `width`. */
function fit(value: string, width: number, font: number, fam = FAM): string {
    if (measure(value, font, false, fam) <= width) return value;
    const chars = Array.from(value);
    let lo = 0, hi = chars.length;
    while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (measure(chars.slice(0, mid).join("") + "…", font, false, fam) <= width) lo = mid; else hi = mid - 1;
    }
    return lo ? chars.slice(0, lo).join("") + "…" : "";
}

// ---- label placement: a label is drawn only where it collides with no earlier label ----
interface Box { l: number; t: number; r: number; b: number }
/** Fix round 6, item 4: items indexed by 64 px columns of x, so a test against one box reads only the items near it
 *  (1,000 periods used to test every label spot against every mark and every placed label). */
const BUCKET = 64;
class XIndex<T> {
    private cols = new Map<number, T[]>();
    public add(item: T, l: number, r: number): void {
        for (let k = Math.floor(l / BUCKET); k <= Math.floor(r / BUCKET); k++) {
            const col = this.cols.get(k);
            if (col) col.push(item); else this.cols.set(k, [item]);
        }
    }
    public some(l: number, r: number, test: (item: T) => boolean): boolean {
        for (let k = Math.floor(l / BUCKET); k <= Math.floor(r / BUCKET); k++) {
            const col = this.cols.get(k);
            if (col && col.some(test)) return true;
        }
        return false;
    }
}
class Placer {
    private boxes = new XIndex<Box>();
    public free(b: Box): boolean {
        return !this.boxes.some(b.l - 1, b.r + 1, o => Math.min(o.r, b.r) - Math.max(o.l, b.l) > -1 && Math.min(o.b, b.b) - Math.max(o.t, b.t) > -1);
    }
    public add(b: Box): void { this.boxes.add(b, b.l, b.r); }
}
interface LabelSpec {
    cls: string; color: string; font: number; bold?: boolean;
    /** Card #1184 (G2): an axis's own font family (measured and drawn in it); Segoe UI when absent. */
    family?: string;
    anchor?: "start" | "middle" | "end";
    /** Text may be ellipsised to this width; numbers never are (they are dropped instead). */
    maxWidth?: number; numeric?: boolean;
    placer?: Placer; bounds?: [number, number];
    /** The label is dropped when its box hits a drawn mark (fix round 2, item 2). */
    avoid?: (b: Box) => boolean;
}
/** The box each drawn label was placed with (fix round 5, item 1: its pointer target covers exactly this box). */
const placedBox = new WeakMap<SVGTextElement, Box>();
interface Layout { shown: string; x: number; y: number; box: Box }
/** Where a label would go (text, anchor x after the bounds shift, box), or null when it cannot: too wide, outside its
 *  bounds, or on a mark. Takes no space; label() places it. */
function layout(value: string, x: number, y: number, s: LabelSpec): Layout | null {
    const fam = s.family ?? FAM;
    let shown = value, w = measure(value, s.font, s.bold, fam);
    if (s.maxWidth !== undefined && w > s.maxWidth) {
        if (s.numeric) return null;
        shown = fit(value, s.maxWidth, s.font, fam); w = measure(shown, s.font, s.bold, fam);
        if (!shown) return null;
    }
    const anchor = s.anchor ?? "start";
    let left = anchor === "start" ? x : anchor === "end" ? x - w : x - w / 2;
    if (s.bounds) {
        const shift = Math.max(0, s.bounds[0] - left) - Math.max(0, left + w - s.bounds[1]);
        left += shift; x += shift;
        if (left < s.bounds[0] - .5 || left + w > s.bounds[1] + .5) return null;
    }
    const box = { l: left, t: y - s.font * .95, r: left + w, b: y + s.font * .3 };
    if (s.avoid && s.avoid(box)) return null;
    return { shown, x, y, box };
}
function label(parent: Element, value: string, x0: number, y0: number, s: LabelSpec): SVGTextElement | null {
    const at = layout(value, x0, y0, s);
    if (!at) return null;
    return draw(parent, value, at, s);
}
function draw(parent: Element, value: string, at: Layout, s: LabelSpec): SVGTextElement | null {
    const { shown, x, y, box } = at, anchor = s.anchor ?? "start";
    if (s.placer) { if (!s.placer.free(box)) return null; s.placer.add(box); }
    const el = node(parent, "text", { x, y, fill: s.color, "font-size": s.font, "text-anchor": anchor, class: s.cls });
    if (s.bold) el.setAttribute("font-weight", "700");
    if (s.family) el.setAttribute("font-family", s.family);
    el.textContent = shown;
    if (shown !== value) node(el, "title").textContent = value;
    placedBox.set(el, box);
    return el;
}
/** Fix round 5, item 1: a data label may extend over a neighbouring period's hit cell, and the label itself takes no
 *  pointer events, so the pointer used to reach the neighbour. Each placed data label gets a transparent target over
 *  its whole box, painted above every hit cell; `data-hit-row` names the label's own period (its mark index). */
/** Card #1184 (G3): the Data labels card's family and colour on a data label spec (unchanged when unsaved). */
function dataSpec<T extends LabelSpec>(c: ChartOpts, s: T): T {
    return { ...s, ...(c.labelColor ? { color: c.labelColor } : {}), ...(c.labelFamily ? { family: c.labelFamily } : {}) };
}
/** Card #1184 (G3): Data labels > Background, a rounded box behind the placed label (drawn under it). */
function labelBack(c: ChartOpts, el: SVGTextElement): void {
    const b = placedBox.get(el);
    if (!b || !c.labelBg || c.labelBg.opacity <= 0) return;
    const r = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    for (const [k, v] of Object.entries({ x: b.l - 3, y: b.t - 1.5, width: b.r - b.l + 6, height: b.b - b.t + 3, rx: 3, fill: c.labelBg.color,
        "fill-opacity": c.labelBg.opacity, class: "fg-label-bg" })) r.setAttribute(k, String(v));
    el.parentNode?.insertBefore(r, el);
}
function labelTarget(svg: Element, el: SVGTextElement, row: number, surface: string): void {
    const b = placedBox.get(el);
    if (!b) return;
    const pad = .5;
    node(svg, "rect", { x: b.l - pad, y: b.t - pad, width: b.r - b.l + 2 * pad, height: b.b - b.t + 2 * pad, fill: surface, "fill-opacity": 0,
        class: "fg-labelhit", "data-hit-row": row });
}

/** Item 6 (fix round 4): how many gap labels a density allows. Fix round 14, F1: that share of the candidates (the
 *  periods with a gap), rounded up, never more than there are candidates: a function of the data and the setting only,
 *  never of the card's width (a width-based quota stepped up as the card widened, and the value ticks, which wait for
 *  the labels inside the quota, left at each step). The longest prefix of the fixed order that stands in the band, up to
 *  the quota, is printed. Monotone in density; `density` arrives clamped to an integer 0..100 by the visual (0 gives 0). */
export function labelQuota(density: number, candidates: number): number {
    return Math.min(candidates, Math.ceil(candidates * density / 100));
}
/** True when segment (x1,y1)-(x2,y2) enters box b (Liang-Barsky clip). */
export function segmentHitsBox(x1: number, y1: number, x2: number, y2: number, b: Box): boolean {
    let t0 = 0, t1 = 1;
    const dx = x2 - x1, dy = y2 - y1;
    for (const [p, q] of [[-dx, x1 - b.l], [dx, b.r - x1], [-dy, y1 - b.t], [dy, b.b - y1]]) {
        if (p === 0) { if (q < 0) return false; continue; }
        const r = q / p;
        if (p < 0) { if (r > t1) return false; if (r > t0) t0 = r; } else { if (r < t0) return false; if (r < t1) t1 = r; }
    }
    return t0 <= t1;
}

// ---- nice ticks ----
/** Nice decimal ticks covering [lo, hi]. Fix round 3, item 2: the step's decimal exponent comes from the
 *  normalised span (log10 of the larger end plus log10 of span / end), so subnormal domains no longer
 *  underflow to a zero step; the tick loop is bounded by count; anything non-finite, non-ascending or not
 *  covering the domain falls back to the domain ends (and zero), which are always finite. */
export function niceTicks(lo: number, hi: number, maxCount: number): { ticks: number[]; step: number } {
    if (!(hi > lo)) { hi = lo === 0 ? 1 : lo + Math.abs(lo); if (!(hi > lo)) return { ticks: [lo], step: 1 }; }
    const count = Math.max(1, Math.min(50, Math.floor(maxCount) || 1));
    const fallback = { ticks: [lo, 0, hi].filter((v, i, a) => a.indexOf(v) === i).sort((a, b) => a - b), step: 0 };
    const end = Math.max(Math.abs(lo), Math.abs(hi));
    const span = hi / end - lo / end; // in (0, 2]: never underflows or overflows
    const mag = Math.pow(10, Math.floor(Math.log10(end) + Math.log10(span / count)));
    if (!(mag > 0) || !Number.isFinite(mag)) return fallback;
    let step = 10 * mag;
    for (const m of [1, 2, 2.5, 5, 10]) { if (span * (end / (m * mag)) <= count + 1e-9) { step = m * mag; break; } }
    const i0 = Math.floor(lo / step + 1e-9), i1 = Math.ceil(hi / step - 1e-9);
    if (!(step > 0) || !Number.isFinite(step) || !Number.isFinite(i0) || !Number.isFinite(i1) || i1 - i0 > count + 2) return fallback;
    const ticks: number[] = [];
    for (let i = i0; i <= i1; i++) ticks.push(Number((i * step).toPrecision(12)));
    const ok = ticks.length >= 2 && ticks.every((t, k) => Number.isFinite(t) && (k === 0 || t > ticks[k - 1])) && ticks[0] <= lo && ticks[ticks.length - 1] >= hi;
    return ok ? { ticks, step } : fallback;
}
/** Linear scale safe against overflow: values are normalised by the larger domain end first. */
function linear(d0: number, d1: number, r0: number, r1: number): (v: number) => number {
    const m = Math.max(Math.abs(d0), Math.abs(d1)) || 1;
    const a = d0 / m, span = (d1 / m - a) || 1;
    return v => r0 + ((v / m - a) / span) * (r1 - r0);
}
/** Axis text in the chosen units; `fits` is false when the widest tick label exceeds `room`, and the
 *  caller then drops tick labels instead of switching units (item 3). */
function axisFor(p: PaintOptions, ticks: number[], step: number, room: number): AxisText & { fits: boolean; labels: string[] } {
    const maxAbs = ticks.reduce((m, t) => Math.max(m, Math.abs(t)), 0);
    const axis = p.axis(maxAbs, step);
    const labels = axis.ticks(ticks, step);
    return { ...axis, labels, fits: Math.max(...labels.map(t => measure(t, p.font))) <= room };
}

/** Fix round 5, item 5: the plot heights below which a style loses its axis labels (`axis`) and below which it
 *  cannot draw at all (`any`). The visual sheds the title before `axis` is crossed and swaps the plot for its compact
 *  summary below `any`, so paint never draws a plot that does not fit. Mirrors the cut-offs in paint/paintRows. */
export function plotNeeds(style: string, font: number): { axis: number; any: number } {
    const lineH = Math.ceil(font * 1.3), topPad = Math.ceil(font * .5) + 2;
    if (style === "rows") { const rowMin = lineH + 10; return { axis: rowMin + (lineH + 4) + (lineH + 6), any: rowMin }; }
    return { axis: Math.ceil(topPad + lineH * 2.5 + 6), any: topPad + font + 4 };
}

/** Returns the width (px) the plot lacks to show every row's Miss whole beside its category (Rows only; 0 otherwise):
 *  fix round 8, finding 1, the visual lets the saved side padding give way by that much and paints again.
 *  Fix round 11, R1/R2: a Lines or Columns plot is laid out once, from plotPlan; the marks are bound (p.bind) as painted. */
export function paint(parent: HTMLElement, rows: PaintedRow[], p: PaintOptions): number {
    if (p.style === "rows") return paintRows(parent, rows, p);
    const q = plotPlan(rows, p);
    paintPlot(parent, rows, p, q);
    // Card #1184 (G4): the staffing strip under the chart, sharing its periods' x positions.
    if (q.strip && p.chart?.strip && !q.invalid) paintStrip(parent, rows, p, q, p.chart.strip);
    return plotShort(p.width);
}
/** Fix round 11, R5: a Lines or Columns plot is laid out at least PLOT_MIN_W wide; a narrower plot box would clip the
 *  svg (a period label, a bar value or the last value cut at the box's edge), so the visual's side padding gives way by
 *  what the box lacks, as it does for Rows' Miss. */
const PLOT_MIN_W = 60;
/** Fix round 12, R10: the least data area (px between the plot's top and bottom value lines) a Lines or Columns plot keeps
 *  while it can: three label lines at the default font. */
export const DATA_FLOOR = 48;
const plotShort = (width: number) => Math.max(0, PLOT_MIN_W - Math.floor(width));

/** Fix round 11, R1: a gap label in the label band: its period, text, anchor x and box edges. */
interface BandLabel { i: number; text: string; x: number; l: number; r: number }
/** Desktop fix round 1, fix 4: a band label being placed: its period, text, width and centred left edge `b` (already
 *  shifted inside the band's ends). */
interface Slot { i: number; text: string; w: number; b: number }
/** Desktop fix round 1, fix 4: left edges for labels in period order, each within half its own width of `b` (its box
 *  still spans its own period's centre) and inside [bl, br], with LABEL_GAP between neighbours; null when no such
 *  placement exists.
 *  The edges are the least-squares fit to `b` under the spacing (pool-adjacent-violators on b minus the running widths),
 *  kept inside the feasible range, so a label that touches no neighbour stays exactly at `b`, and two that touch slide
 *  apart by equal amounts. Feasibility only grows as the periods spread (a wider card), so the printed prefix never
 *  shortens as the card widens. */
/** Desktop fix round 1, fix 4: the space between two neighbouring band labels. The band kept 1 px, which read
 *  "+$12,500.10($18,000.25)" as one run once neighbours slide together; 6 px is about two spaces at the 11 px label
 *  font. */
const LABEL_GAP = 6;
export function arrange(s: Slot[], bl: number, br: number, slide = true): number[] | null {
    const n = s.length, lo: number[] = [], hi: number[] = [], L: number[] = [], R: number[] = [];
    for (let k = 0; k < n; k++) {
        const d = slide ? s[k].w / 2 : 0;
        lo[k] = Math.max(bl, s[k].b - d); hi[k] = Math.min(br - s[k].w, s[k].b + d);
        L[k] = k ? Math.max(lo[k], L[k - 1] + s[k - 1].w + LABEL_GAP) : lo[k];
        if (L[k] > hi[k] + .01) return null;
    }
    for (let k = n - 1; k >= 0; k--) R[k] = k < n - 1 ? Math.min(hi[k], R[k + 1] - s[k].w - LABEL_GAP) : hi[k];
    // Isotonic fit of t_k = b_k - S_k (S_k: the widths and gaps before label k): the spacing is u non-decreasing.
    const S: number[] = [], blocks: { sum: number; count: number }[] = [];
    for (let k = 0; k < n; k++) {
        S[k] = k ? S[k - 1] + s[k - 1].w + LABEL_GAP : 0;
        blocks.push({ sum: s[k].b - S[k], count: 1 });
        while (blocks.length > 1) {
            const a = blocks[blocks.length - 2], z = blocks[blocks.length - 1];
            if (a.sum / a.count <= z.sum / z.count) break;
            a.sum += z.sum; a.count += z.count; blocks.pop();
        }
    }
    const out: number[] = [];
    let k = 0;
    for (const blk of blocks) for (let j = 0; j < blk.count; j++, k++) {
        let l = Math.min(Math.max(blk.sum / blk.count + S[k], L[k]), R[k]);
        if (k) l = Math.max(l, out[k - 1] + s[k - 1].w + LABEL_GAP);
        out.push(l);
    }
    return out;
}
/** Fix round 11, R1: the paint-free layout of a Lines or Columns plot. */
interface PlotPlan {
    width: number; height: number; columns: boolean; font: number; lineH: number; n: number; tight: boolean;
    band: boolean; bandBottom: number; bandY: number; top: number; bottom: number; periodAxis: boolean; axisRoom: boolean;
    ticks: number[]; step: number; tickText: string[];
    /** Card #1184 (G2): the label room the band test found (complete plots need it, whichever way labels are placed);
     *  Along the lines: the labels to place beside their gaps, in priority order (the band is not reserved); the axis
     *  fonts; a typed Y bound (the marks are clipped to the plot); start >= end (nothing is plotted, a message is). */
    labelRoom: boolean; along: GapCand[]; xf: number; xfam: string; yf: number; yfam: string; clip: boolean; invalid: boolean;
    domain: [number, number];
    /** Card #1184 (G4): the staffing strip's height under the chart (0: none). */
    strip: number;
    chartLeft: number; chartRight: number; cell: number; x: (i: number) => number; y: (v: number) => number;
    labels: BandLabel[]; last: { text: string; x: number; y: number; w: number } | null;
}
type PlanOptions = Pick<PaintOptions, "width" | "height" | "font" | "style" | "axis" | "density" | "labelLast" | "chart">;
interface GapCand { i: number; gap: number; text: string; w: number }
/** Fix round 11, R1: what a Lines or Columns plot prints is decided from the room alone, from lengths that do not move with
 *  the value scale.
 *  - Gap labels sit in a label band across the top of the plot: one label line plus its clearance (lineH + 2 px, the
 *    height of the old Columns value lane). Each label is centred on its period (shifted to stay inside the band's ends).
 *    The printed set is the longest prefix of one fixed order (largest absolute gap first, ties the later period first,
 *    at most the Label density quota) whose labels stand 1 px clear of each other inside the band. Nothing in that test
 *    depends on where a mark sits at this scale, and every period's x moves apart as the card widens, so a wider card
 *    prints every label a narrower one does and a taller card prints the same labels.
 *  - Lines: the last value has one fixed slot, right of the line's end (the plot's right edge leaves room for it), at its
 *    point's height kept inside the plot; it prints wherever the plot is drawn.
 *  - The value axis leaves room for its widest tick label over every tick count the plot can choose (2 to 8), and the
 *    label text takes its units and digits from the finest tick set, so neither moves as the card grows taller.
 *  - Vertical room goes in priority order as the card grows: the marks; the band (where the marks keep at least one font
 *    height below it); the period axis (as before, 1.5 lines of plot left with it). The axis is laid out in the room left
 *    after the labels (R2): a Lines axis whose period-label insets would print fewer gap labels, or lose the last value,
 *    is not drawn. Columns' axis takes no width, so it never costs a label. The value ticks give way the same way: their
 *    reserve is taken only where it costs no gap label and not the last value. */
function plotPlan(rows: PaintedRow[], p: PlanOptions): PlotPlan {
    // Item 4: the SVG is never taller than the plot box (it used to be at least 60 px and was clipped). Fix round 5,
    // item 5: nor at least 24 px: a plot under plotNeeds().any is never painted (the visual shows its summary).
    const c = p.chart ?? DEFAULT_CHART;
    // Card #1184 (G4): the staffing strip takes its share of the plot box's bottom; the chart is planned in what is left.
    // Card #1190: with the legend at Bottom over a strip, the legend's room comes off the box first, so the chart and the
    // strip are planned exactly as they were with the legend under the whole plot (0: the box as before).
    const box = Math.floor(p.height) - Math.max(0, Math.round(c.legendRoom ?? 0));
    const strip = stripHeight(c, box);
    const width = Math.max(PLOT_MIN_W, Math.floor(p.width)), height = Math.max(1, box - strip);
    const columns = p.style === "columns", font = p.font, lineH = Math.ceil(font * 1.3), n = rows.length;
    const xf = c.xFont ?? font, xfam = c.xFamily ?? FAM, xLineH = Math.ceil(xf * 1.3), yf = c.yFont ?? font, yfam = c.yFamily ?? FAM;
    const vals: number[] = [];
    for (const r of rows) {
        if (columns) { if (r.gap !== null) vals.push(r.gap); }
        else { if (r.actual !== null) vals.push(r.actual); if (r.forecast !== null) vals.push(r.forecast); }
    }
    // Card #1184 (G2): a typed Start or End replaces that end of the value range (the other stays Auto, from the data).
    const lo = c.yStart ?? Math.min(0, ...vals), hi = c.yEnd ?? Math.max(0, ...vals);
    const invalid = !(hi > lo) && (c.yStart !== null || c.yEnd !== null);
    const topPad = Math.ceil(font * .5) + 2;
    // Fix round 3 (axis room): a short plot (under 120 px, e.g. a 200x150 tile) keeps 6 px, not 12, between the plot and
    // the period labels and sets their baseline 4 px from the edge.
    const tight = height < 120, gap = tight ? 6 : 12;
    const bandBottom0 = lineH + 2, bandTop = bandBottom0 + 4;
    // Fix round 12, R10: the data area (the marks' value range) has a floor; marks in a sliver are not shown. Where the
    // height is short, the period axis gives way first (here), then the expanded summary (the visual: plotComplete), then
    // the band; the title and legend give way before all of them (they return only over a complete plot).
    const labelRoom = height - 4 - bandTop >= Math.max(font, DATA_FLOOR);
    // Card #1184 (G2): Along the lines reserves no band; its labels stand beside their gaps in the marks' own room.
    const band = labelRoom && !c.along;
    const top = band ? bandTop : topPad;
    // Too short for a period axis: drop it rather than clip it, and never under the data-area floor.
    const axisRoom = height - xLineH - gap - top >= Math.max(xLineH * 1.5, DATA_FLOOR);
    const fine = niceTicks(lo, hi, 8);
    const refAxis = p.axis(fine.ticks.reduce((m, t) => Math.max(m, Math.abs(t)), 0), fine.step);
    // Item 3: tick labels are dropped (never switched to other units) when wider than 40% of the plot. Fix round 12, R11:
    // that test is per tick count: the counts (2 to 8) whose labels all fit are the ones the ticks may use, and the reserve
    // is the widest of their labels (both from the width alone). Before, one count with long labels (an exact value in
    // exponent form) dropped every tick label: a Columns card at 300x200 had none (fix4 ITEM2).
    let reserve = 0;
    const allowed: number[] = [];
    for (let k = 2; k <= 8; k++) {
        const t = niceTicks(lo, hi, k);
        const w = refAxis.ticks(t.ticks, t.step).reduce((m, s) => Math.max(m, measure(s, yf, false, yfam)), 0);
        if (w <= width * .4) { allowed.push(k); reserve = Math.max(reserve, w); }
    }
    const fits = allowed.length > 0 && c.yShow;
    const base = (ticksOn: boolean) => (ticksOn ? Math.ceil(reserve) : 0) + 8;
    // Item 8: every period label is middle-anchored on its point, so with the axis the line plot is inset by half the first
    // and last labels (capped at a third of the width; unrounded, so the plot widens at every step the card does).
    const half = (i: number) => !columns && n > 1 ? Math.min(measure(rows[i].label, xf, false, xfam), width / 3) / 2 + 1 : 0;
    const last = rows[n - 1];
    const lastText = !columns && p.labelLast && last && last.actual !== null ? refAxis.value(last.actual) : null;
    const lastW = lastText === null ? 0 : measure(lastText, font, true);
    const lastVm = lastText === null ? null : vmetrics(lastText, font, true);
    const cands: GapCand[] = [];
    rows.forEach((r, i) => {
        if (r.gap === null || (!columns && (r.actual === null || r.forecast === null))) return;
        const text = refAxis.gap(r.gap);
        cands.push({ i, gap: r.gap, text, w: measure(text, font, true) });
    });
    const order = cands.sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap) || b.i - a.i);
    // Fix round 14, F1: the Label density quota comes from the data and the setting alone (labelQuota), and from the
    // plot's height through the band; never from the width, so it cannot step up on a width ladder. Neither axis nor the
    // last value lowers it; they cost a gap label only where it can no longer stand in the band.
    const quota = labelRoom ? labelQuota(p.density, order.length) : 0;
    const geometry = (axis: boolean, ticksOn: boolean, q = quota, slide = true) => {
        const chartLeft = Math.max(base(ticksOn), axis ? half(0) : 0);
        const chartRight = width - (columns ? 2 : Math.max(6, axis ? half(n - 1) : 0, lastText === null ? 0 : lastW + 7));
        const cell = (chartRight - chartLeft) / Math.max(1, columns ? n : n - 1);
        const x = (i: number) => columns ? chartLeft + (i + .5) * cell : n < 2 ? (chartLeft + chartRight) / 2 : chartLeft + i * cell;
        const labels: BandLabel[] = [];
        if (band) {
            // Fix round 12, R12: the band runs over the last value's slot column (the last value sits under the band), so
            // Label last costs a gap label only where one no longer stands; measured before: up to 4 (16 periods, 540x405).
            // Fix round 12 (R13, fix5 ITEM9): with no value tick labels the band starts at the svg's left edge, so the first
            // period's label is centred on it (shifted only to stay inside the band); with tick labels it starts at the
            // ticks' column (R2 then keeps the ticks only where they cost no gap label).
            const bl = ticksOn ? chartLeft - 2 : 1, br = width - 1;
            // Desktop fix round 1, fix 4: neighbouring labels slide apart (each up to half its own width, so its box still spans
            // its period's centre) before one is dropped. Before, two neighbours that touched ended the prefix, and with the
            // owner's alternating gaps every positive label (the smaller miss beside each larger negative one) vanished
            // under Display units None. Still the longest prefix of the fixed order whose labels all stand.
            let picked: Slot[] = [], lefts: number[] = [];
            for (const c of order) {
                if (picked.length >= q) break;
                let b = x(c.i) - c.w / 2;
                b += Math.max(0, bl - b) - Math.max(0, b + c.w - br);
                // The first label that cannot stand ends the prefix.
                if (b < bl - .01 || b + c.w > br + .01) break;
                const trial = [...picked, { i: c.i, text: c.text, w: c.w, b }].sort((u, v) => u.i - v.i);
                const at = arrange(trial, bl, br, slide);
                if (!at) break;
                picked = trial; lefts = at;
            }
            picked.forEach((s, k) => labels.push({ i: s.i, text: s.text, x: lefts[k] + s.w / 2, l: lefts[k], r: lefts[k] + s.w }));
        }
        return { chartLeft, chartRight, cell, x, labels };
    };
    // Fix round 7, finding 2 / round 8, finding 3: the last value's measured extent stays inside the svg, and above the
    // period labels where the axis is drawn.
    const lastLimit = (axis: boolean) => axis ? height - Math.max(tight ? 4 : 6, Math.ceil(xf * .3)) - xf * .95 - 2 : height - 1;
    const lastFloor = () => (band ? bandBottom0 : 0) + 1 + (lastVm ? lastVm.ascent : 0);
    const lastFits = (axis: boolean) => !!lastVm && lastLimit(axis) - lastVm.descent >= lastFloor();
    // Fix round 11 (R1/R2): both axes are priority 4, so each is drawn only where it costs no gap label and not the last
    // value. Fix round 13, L1 (two elements of the same priority never swap): each has its own room condition, and the one
    // that waits is tested beside the other's room as if both were drawn, so where each fits alone but not together it
    // stays out. Order measured over the round 12 growth grid (tests/README.md, Fix Round 13): the period axis keeps its
    // place and the value ticks wait (551 cards lose ticks against 35f8566; ticks keeping lost the axis on 3891). The
    // axis's room: axis room under the plot, the last period's label drawable, no gap label and not the last value. The
    // ticks' room: a tick count whose labels fit and, beside the axis's insets (drawn or not), the last period's label
    // drawable and no gap label. Fix round 14, F1: for the ticks, "no gap label" means no label that will be drawn: the
    // labels inside the Label density quota keep their room; labels beyond it never hold the ticks back (round 13 tested
    // every label the geometry could stand, and a wide Lines card at 720x400 lost its value ticks for a label it never
    // draws). The quota no longer depends on the width, so it cannot make the ticks leave twice on a width ladder (round
    // 13's width-based quota: Lines, 1 px width ladder at 163 px, ticks off at 183, back at 204, off at 205). The axis's
    // room was tested on the longest prefix each geometry can stand (no quota) until Desktop fix round 1 (below). Both
    // rooms -> both drawn.
    const bareLast = lastFits(false);
    const capOk = (gi: { chartLeft: number; chartRight: number }) => {
        const cap = periodCap(rows, xf, width, gi.chartLeft, gi.chartRight, xfam), lbl = rows[n - 1].label;
        return measure(lbl, xf, false, xfam) <= cap || !!fit(lbl, cap, xf, xfam);
    };
    // Desktop fix round 1 (owner, 2026-11-22: "the value axis prints no numbers" at 760x400 under K units): the value ticks
    // no longer wait for gap labels. Their room is a tick count whose labels fit (40% of the width) and the last period's
    // label drawable beside their column; the gap labels are then laid out beside the ticks. Before, a tick column that
    // cost one gap label against a plot with no axis at all removed every tick label (Desktop: Lines and Columns, Auto or
    // Thousands, 760x400). The ticks arrive once on a width ladder (the 40% test only gains counts as the card widens), the
    // growth gate's "axis-arrives" class.
    const ticksTest = geometry(n > 0, true);
    const ticksRoom = fits && (n === 0 || capOk(ticksTest));
    const axisOnly = geometry(true, false);
    // Desktop fix round 1: the axis's "no gap label" test is made beside the ticks as they will be drawn (the ticks no
    // longer wait for labels, so they are settled first), on the labels inside the Label density quota, each at its own
    // period's centre (no sliding): the axis yields only where its insets cost a label that stands unmoved. Testing it
    // against a plot with no ticks made the period axis leave with no drawn label changing (fix9 A1: 499 'lines:axis'
    // falls at 9f3396f), and testing it on sliding labels made it leave and return every ~20 px of a Lines width ladder
    // (fix13 L1: 193 and 218 px at 163 px high), as a slid label gains its room a few px before the axis's does. The
    // unslid test alone made it leave where every label was drawn either way (fix9 A1: 65 falls at af317e4), so the axis
    // yields only where both tests say it costs a label.
    const cost = (slide: boolean) => geometry(true, ticksRoom, quota, slide).labels.length < geometry(false, ticksRoom, quota, slide).labels.length;
    const axisCost = !band || !cost(false) || !cost(true);
    const axisRoomAll = c.xShow && axisRoom && n > 0 && capOk(axisOnly) && axisCost && (lastFits(true) || !bareLast);
    let periodAxis = axisRoomAll, ticksOn = ticksRoom;
    let g = geometry(periodAxis, ticksOn);
    // Both rooms hold but the pair, at the ticks' own column, costs the last period's label: the axis keeps its place.
    if (periodAxis && ticksOn && !capOk(g)) { ticksOn = false; g = geometry(true, false); }
    const bottom = periodAxis ? height - xLineH - gap : height - 4;
    const want = Math.max(2, Math.min(8, Math.floor((bottom - top) / (lineH * 2.2)) + 1));
    const nice = niceTicks(lo, hi, ticksOn ? (allowed.filter(k => k <= want).pop() ?? allowed[0]) : want);
    // Card #1184 (G2): a typed bound is the axis's end exactly; ticks outside it are not drawn.
    const d0 = c.yStart ?? nice.ticks[0], d1 = c.yEnd ?? nice.ticks[nice.ticks.length - 1];
    const ticks = c.yStart === null && c.yEnd === null ? nice.ticks : nice.ticks.filter(t => t >= d0 - Math.abs(nice.step) * 1e-9 && t <= d1 + Math.abs(nice.step) * 1e-9);
    const step = nice.step;
    const tickLabels = refAxis.ticks(ticks, step);
    const y = c.invert ? linear(d0, d1, top, bottom) : linear(d0, d1, bottom, top);
    let lastAt: PlotPlan["last"] = null;
    if (lastText !== null && lastVm && lastFits(periodAxis) && last.actual !== null && !invalid && last.actual >= d0 && last.actual <= d1) {
        const yy = Math.min(Math.max(y(last.actual) + font * .35, lastFloor()), lastLimit(periodAxis) - lastVm.descent);
        lastAt = { text: lastText, x: g.chartRight + 6, y: yy, w: lastW };
    }
    return { width, height, columns, font, lineH, n, tight, band, bandBottom: band ? bandBottom0 : 0, bandY: Math.ceil(font * .95) + 1, top, bottom,
        periodAxis, axisRoom, ticks, step, tickText: ticks.map((t, i) => ticksOn ? tickLabels[i] : ""),
        labelRoom, along: c.along && labelRoom ? order.slice(0, quota) : [], xf, xfam, yf, yfam, clip: c.yStart !== null || c.yEnd !== null, invalid, domain: [d0, d1], strip,
        chartLeft: g.chartLeft, chartRight: g.chartRight, cell: g.cell, x: g.x, y, labels: g.labels, last: lastAt };
}

/** The widest a period label may be drawn (an ellipsis past it). */
function periodCap(rows: PaintedRow[], font: number, width: number, chartLeft: number, chartRight: number, fam = FAM): number {
    return Math.max(30, Math.min(Math.max((chartRight - chartLeft) / 3, (width - 4) / 2), widestLabel(rows, font, fam)));
}
/** Fix round 14, F2: the widest period label of a row set, measured once per rows array and font (the plan tests the
 *  cap for several geometries, and each test measured every label of up to 1,000 rows again). Same number. */
const widestLabels = new WeakMap<PaintedRow[], { font: number; w: number; fam: string }>();
function widestLabel(rows: PaintedRow[], font: number, fam = FAM): number {
    const kept = widestLabels.get(rows);
    if (kept && kept.font === font && kept.fam === fam) return kept.w;
    const w = Math.max(...rows.map(r => measure(r.label, font, false, fam)));
    widestLabels.set(rows, { font, w, fam });
    return w;
}
let clipSeq = 0;
/** Card #1184 (G3): a point marker. A circle is drawn exactly as 1.0.0.1 drew it; square and diamond have the same area
 *  as the circle of radius r, so a shape change never reads as a size change. */
function marker(parent: Element, shape: ChartOpts["markerShape"], cx: number, cy: number, r: number, attrs: Record<string, string | number>): SVGElement {
    if (shape === "circle") return node(parent, "circle", { cx, cy, r, ...attrs });
    const h = r * Math.sqrt(Math.PI) / 2;
    if (shape === "square") return node(parent, "rect", { x: cx - h, y: cy - h, width: 2 * h, height: 2 * h, ...attrs });
    const d = h * Math.SQRT2;
    return node(parent, "polygon", { points: `${cx},${cy - d} ${cx + d},${cy} ${cx},${cy + d} ${cx - d},${cy}`, ...attrs });
}
/** One painting of a Lines or Columns plot from its plan. */
function paintPlot(parent: HTMLElement, rows: PaintedRow[], p: PaintOptions, q: PlotPlan): void {
    const { width, height, columns, font, n, tight, top, bottom, periodAxis, ticks, tickText, chartLeft, chartRight, cell, x, y, xf, yf } = q;
    const c = p.chart ?? DEFAULT_CHART;
    const svg = node(parent, "svg", { width, height, role: "group", "aria-label": p.text("accessible") });
    // Card #1184 (G2): a Start not below End plots nothing; the reason is drawn where the chart would be, never a blank plot.
    if (q.invalid) {
        const lines = [p.text("rangeInvalid"), p.text("rangeInvalidFix")];
        lines.forEach((t, k) => label(svg, t, width / 2, height / 2 + (k - .5) * Math.ceil(font * 1.4) + font * .35,
            { cls: "fg-range-invalid", color: p.textInk, font, anchor: "middle", maxWidth: width - 8, bounds: [2, width - 2] }));
        svg.setAttribute("aria-label", `${p.text("rangeInvalid")} ${p.text("rangeInvalidFix")}`);
        return;
    }
    const placer = new Placer();
    // Card #1184 (G4): shift bands first, behind the gridlines and the marks (the shared chart kit draws them).
    if (c.shifts) drawBands(svg, shiftSpans(q, c.shifts), top, bottom, "fg-shift");
    // Card #1184 (G2): with a typed bound the marks are clipped at the plot's top and bottom edges.
    let layer: SVGElement = svg;
    if (q.clip) {
        const id = `fg-clip-${++clipSeq}`;
        const cp = node(node(svg, "defs"), "clipPath", { id });
        node(cp, "rect", { x: 0, y: top, width, height: Math.max(0, bottom - top) });
        layer = node(svg, "g", { "clip-path": `url(#${id})`, class: "fg-marks" });
    }
    const tickOrder = ticks.map((t, i) => i).sort((a, b) => Number(ticks[b] === 0) - Number(ticks[a] === 0));
    // Fix round 11, R1: where the period axis is drawn, a value tick label never reaches into the period labels' line
    // (1 px clear), so the axis the plan chose is the axis painted.
    const periodY = height - Math.max(tight ? 4 : 6, Math.ceil(xf * .3)), tickFloor = periodAxis ? periodY - xf * .95 - 1 : height;
    const gridAttrs: Record<string, string | number> = { stroke: c.gridColor ?? p.grid, "stroke-dasharray": c.gridDash, class: "fg-grid" };
    if (c.gridWidth !== 1) gridAttrs["stroke-width"] = c.gridWidth;
    if (c.gridOpacity !== 1) gridAttrs["stroke-opacity"] = c.gridOpacity;
    const yFamily = c.yFamily ?? undefined, xFamily = c.xFamily ?? undefined;
    for (const i of tickOrder) {
        const yy = y(ticks[i]);
        if (ticks[i] !== 0 && c.gridShow) node(svg, "line", { x1: chartLeft, x2: chartRight, y1: yy, y2: yy, ...gridAttrs });
        if (tickText[i] && yy + yf * .35 - yf * .95 >= 0 && yy + yf * .35 + yf * .3 <= tickFloor) label(svg, tickText[i], chartLeft - 6, yy + yf * .35, { cls: "fg-tick", color: c.yColor ?? p.textMuted, font: yf, family: yFamily, anchor: "end", placer, bounds: [0, chartLeft - 4] })?.setAttribute("data-v", String(ticks[i]));
    }
    const zeroIn = !q.clip || (0 >= q.domain[0] && 0 <= q.domain[1]);
    if (zeroIn) node(svg, "line", { x1: chartLeft, x2: chartRight, y1: y(0), y2: y(0), stroke: columns ? p.forecast : p.grid, "stroke-width": columns ? 1.5 : 1, class: "fg-zero" });
    // Fix round 11, R1: the band labels are settled before anything else is placed, so no caption or axis label can take
    // their room; they are drawn last, above the marks.
    const bandBox = (b: BandLabel): Box => ({ l: b.l, t: q.bandY - font * .95, r: b.r, b: q.bandY + font * .3 });
    for (const b of q.labels) placer.add(bandBox(b));
    const barWidth = Math.max(.5, cell * .7);
    if (columns && zeroIn) {
        // Item 7 (fix round 3): the caption is drawn before the bars, so it must not sit where a bar will paint
        // over it. Candidates: above the zero line at the left, then right, then below it left, right; a box
        // that meets any bar (1 px pad) is rejected; with no free spot the caption is omitted (the legend and
        // each bar's aria-label still state the formula).
        const bars: Box[] = [];
        const zy = y(0), cf = Math.max(9, Math.round(font * .85));
        rows.forEach((r, i) => { if (r.gap !== null) { const yy = y(r.gap); bars.push({ l: x(i) - barWidth / 2, r: x(i) + barWidth / 2, t: Math.min(yy, zy), b: Math.max(yy, zy + 1) }); } });
        const avoid = (b: Box) => bars.some(o => Math.min(o.r, b.r + 1) - Math.max(o.l, b.l - 1) > 0 && Math.min(o.b, b.b + 1) - Math.max(o.t, b.t - 1) > 0);
        const below = zy + cf * .95 + 3;
        const spots: [number, number, "start" | "end"][] = [[chartLeft + 2, zy - 4, "start"], [chartRight - 2, zy - 4, "end"]];
        if (below + cf * .3 <= bottom) spots.push([chartLeft + 2, below, "start"], [chartRight - 2, below, "end"]);
        for (const [cx, cy, anchor] of spots) {
            // Item 6 (fix round 4): never half-drawn above the plot (all-negative gaps put the zero line at the top); fix
            // round 11, R1: nor in the label band.
            if (cy - cf * .95 < q.bandBottom) continue;
            if (label(svg, p.text("forecast"), cx, cy, { cls: "fg-zero-caption", color: p.forecastText, font: cf, anchor, placer, bounds: [chartLeft, chartRight], avoid })) break;
        }
    }
    // Item 6 (fix round 3): a value with no drawn neighbour (a single period, or one between blanks) has no
    // line segment, so Lines gives it a point mark: a Forecast ring, an Actual dot (the Actual dot otherwise
    // only shows while points are sparse).
    // Item 8 (fix round 3): the translucent gap fill alone misses 3:1, so while periods are at least 4 px apart
    // each complete period gets a gap connector (Actual to Forecast) in its sign colour at full opacity, the
    // encoding Dumbbell rows use; denser Lines raise a default fill's opacity to 3:1 instead.
    const connect = !columns && !p.hc && n > 1 && cell >= 4;
    const isolated = (i: number, key: "actual" | "forecast") => rows[i][key] !== null && (i === 0 || rows[i - 1][key] === null) && (i === n - 1 || rows[i + 1][key] === null);
    const last = rows[n - 1];
    const lastDot: [string, number, number] | null = !columns && last && last.actual !== null ? [p.color(last), x(n - 1), y(last.actual)] : null;
    // Period axis: the last period always first, then every stride-th period back from it.
    // A short label (e.g. "MMM yyyy") is never cut to a stub: the cap is a third of the plot or half the
    // visual, whichever is wider; fewer labels are drawn instead (item 8 follow-up).
    const maxLabel = periodCap(rows, xf, width, chartLeft, chartRight, q.xfam);
    const stride = Math.max(1, Math.ceil((maxLabel + 10) / Math.max(1e-9, cell)));
    // Fix round 6, item 12: the baseline sits far enough up for the em box's descent (font * .3, as every label box), so a
    // large font's period label no longer runs up to 1 px past the svg's bottom edge.
    const periods: [number, SVGTextElement][] = [];
    // Item 6 (fix round 4): the last period, then the first where it fits (native axes keep both ends), then
    // every stride-th back from the last; a label that would touch a placed one (1 px) is dropped.
    const order: number[] = [];
    for (let i = n - 1; periodAxis && i >= 0; i -= stride) order.push(i);
    if (periodAxis && n > 1 && order[order.length - 1] !== 0) order.splice(1, 0, 0);
    for (const i of order) {
        const el = label(svg, rows[i].label, x(i), periodY, { cls: "fg-period", color: c.xColor ?? p.textMuted, font: xf, family: xFamily, anchor: "middle", maxWidth: maxLabel, placer, bounds: [0, width] });
        if (el) periods.push([i, el]);
    }
    periods.sort((a, b) => a[0] - b[0]).forEach(([, el]) => svg.appendChild(el)); // placed by priority, kept in reading order
    if (!columns) {
        // Split the shaded polygon at a sign crossing; neither half inherits the wrong polarity. Desktop fix round 1, fix 3
        // (selection dims every unselected mark): each piece names the period it belongs to (data-row, read by the visual's
        // applySelection), and outside high contrast a span is also split at its midpoint, so each period owns the shading
        // from half-way to its left neighbour to half-way to its right one. High contrast draws the shading as a dashed
        // outline, where a midpoint cut would draw an edge that is not there; there a piece belongs to its colour's period.
        // Card #1184 (G2, Neil 2026-12-10): area fills first, so the gap shading and the lines are drawn over them.
        const base = Math.min(Math.max(0, Math.min(q.domain[0], q.domain[1])), Math.max(q.domain[0], q.domain[1]));
        for (const key of ["forecast", "actual"] as const) {
            const fill = key === "actual" ? c.actualArea : c.forecastArea;
            if (!fill || fill.opacity <= 0) continue;
            // Card #1184 (G5): the shared chart kit draws it (Annotated Trend uses the same helper).
            const runs: [number, number][][] = [[]];
            rows.forEach((r, i) => { if (r[key] === null) { if (runs[runs.length - 1].length) runs.push([]); } else runs[runs.length - 1].push([x(i), y(r[key] as number)]); });
            drawArea(layer, runs, y(base), fill, `fg-area fg-${key}-area`, `fg-area-${++clipSeq}`, top);
        }
        for (let i = 1; i < n; i++) {
            const a = rows[i - 1], b = rows[i];
            if (a.actual === null || a.forecast === null || b.actual === null || b.forecast === null) continue;
            const m = Math.max(Math.abs(a.actual), Math.abs(a.forecast), Math.abs(b.actual), Math.abs(b.forecast)) || 1;
            const da = a.actual / m - a.forecast / m, db = b.actual / m - b.forecast / m;
            const polygon = (points: number[][], row: GapRow, owner: number) => node(layer, "polygon", {
                points: points.map(pt => pt.join(",")).join(" "), fill: p.color(row), "fill-opacity": p.hc ? 0 : c.shadeOpacity ?? (connect ? .3 : p.shadeAlpha(row)),
                stroke: p.hc ? p.color(row) : "none", "stroke-dasharray": p.hc ? "2 3" : "none", class: "fg-shade", "data-row": owner
            });
            const cross = da * db < 0 ? Math.abs(da) / (Math.abs(da) + Math.abs(db)) : -1;
            const X = (t: number) => x(i - 1) + t * (x(i) - x(i - 1));
            const YA = (t: number) => y(a.actual as number) + t * (y(b.actual as number) - y(a.actual as number));
            const YF = (t: number) => y(a.forecast as number) + t * (y(b.forecast as number) - y(a.forecast as number));
            const cuts = [0, ...(cross > 0 ? [cross] : []), ...(p.hc ? [] : [.5]), 1].sort((u, v) => u - v).filter((t, k, s) => k === 0 || t > s[k - 1]);
            for (let k = 1; k < cuts.length; k++) {
                const t0 = cuts[k - 1], t1 = cuts[k], mid = (t0 + t1) / 2;
                const row = cross > 0 ? (mid < cross ? a : b) : da === 0 ? b : a;
                const owner = p.hc ? (row === a ? i - 1 : i) : mid < .5 ? i - 1 : i;
                const pts = [[X(t0), YA(t0)], [X(t1), YA(t1)], [X(t1), YF(t1)], [X(t0), YF(t0)]];
                // A piece that ends on the crossing is a triangle (its actual and forecast meet there).
                polygon(pts.filter((pt, j) => !(j === 2 && t1 === cross) && !(j === 3 && t0 === cross)), row, owner);
            }
        }
        if (connect) rows.forEach((r, i) => {
            if (r.actual === null || r.forecast === null || r.actual === r.forecast) return;
            node(layer, "line", { x1: x(i), x2: x(i), y1: y(r.actual), y2: y(r.forecast), stroke: p.color(r), "stroke-width": 1.5, class: "fg-gap-tick", "data-row": i });
        });
        for (const key of ["forecast", "actual"] as const) {
            let path = "", open = false;
            rows.forEach((r, i) => {
                const value = r[key];
                if (value === null) { open = false; return; }
                path += `${open ? "L" : "M"}${x(i)},${y(value)} `; open = true;
            });
            node(layer, "path", { d: path, fill: "none", stroke: p[key], "stroke-width": key === "actual" ? c.actualWidth : c.forecastWidth,
                "stroke-dasharray": key === "forecast" ? c.forecastDash : "none", class: `fg-${key}-line` });
        }
    }
    rows.forEach((r, i) => {
        const group = node(layer, "g");
        const left = x(i) - cell / 2;
        node(group, "rect", { x: Math.max(0, left), y: top, width: Math.max(1, Math.min(cell, width - Math.max(0, left))),
            height: bottom - top, fill: p.surface, "fill-opacity": 0, class: "fg-hit" });
        if (columns && r.gap !== null) {
            const yy = y(r.gap), zy = y(0);
            const hollow = p.hollowBelow && r.gap < 0;
            node(group, "rect", { x: x(i) - barWidth / 2, y: Math.min(yy, zy), width: barWidth, height: Math.max(1, Math.abs(zy - yy)),
                rx: barWidth > 6 ? 1.5 : 0, fill: hollow ? p.surface : p.color(r), "fill-opacity": p.hc || hollow ? 1 : .9,
                stroke: hollow ? p.color(r) : p.hc ? p.ink : "none", "stroke-width": hollow ? 1.5 : 1, class: "fg-bar" });
        }
        // Card #1184 (G2/G3): Markers per series (Auto is the 1.0.0.1 rule), shape and size. An isolated point keeps its marker.
        if (!columns && r.forecast !== null && (c.forecastMarkers === "on" || isolated(i, "forecast")))
            marker(group, c.markerShape, x(i), y(r.forecast), c.markerSize ?? 3, { fill: p.surface, stroke: p.forecast, "stroke-width": 1.6, class: "fg-forecast-dot" });
        if (!columns && r.actual !== null && (c.actualMarkers === "on" || (c.actualMarkers === "auto" && n <= (chartRight - chartLeft) / 3) || isolated(i, "actual")))
            marker(group, c.markerShape, x(i), y(r.actual), c.markerSize ?? 2.5, { fill: p.actual });
        // Item 4 (fix round 3): the highlighted last Actual dot lives inside its own row's bound group, so a
        // click, hover or context menu on it carries that row's identity. The last group is painted last.
        if (lastDot && i === n - 1) node(group, "circle", { cx: lastDot[1], cy: lastDot[2], r: 4, fill: lastDot[0], stroke: p.surface, "stroke-width": 1.5, class: "fg-last-dot" });
        p.bind(group, r);
    });
    // Fix round 11, R1: the band labels (Columns: in ink; Lines: in their gap's colour) and the last value in its slot, each
    // with a pointer target over its box bound to its own period (fix round 5, item 1).
    for (const b of q.labels) {
        const el = draw(svg, b.text, { shown: b.text, x: b.x, y: q.bandY, box: bandBox(b) },
            dataSpec(c, { cls: columns ? "fg-value" : "fg-gaplabel", color: columns ? p.textInk : p.textColor(rows[b.i]), font, bold: true, anchor: "middle" }));
        if (!el) continue;
        labelBack(c, el);
        el.setAttribute("data-row", String(b.i));
        labelTarget(svg, el, b.i, p.surface);
    }
    // Card #1184 (G2): Along the lines. Each label in the quota stands just outside its gap (above the upper mark, or below
    // the lower one when there is no room above), else it is left out: never on another label, an axis label, the last
    // value, a line or a bar. The quota and its order are the band's (largest gap first), so density means the same.
    if (q.along.length) {
        const lastBox = q.last ? { l: q.last.x, t: q.last.y - font * .95, r: q.last.x + q.last.w, b: q.last.y + font * .3 } : null;
        if (lastBox) placer.add(lastBox);
        const segs = new XIndex<[number, number, number, number]>();
        if (columns) rows.forEach((r, i) => { if (r.gap !== null) { const yy = y(r.gap), zy = y(0); segs.add([x(i) - barWidth / 2, Math.min(yy, zy), x(i) + barWidth / 2, Math.max(yy, zy)], x(i) - barWidth / 2, x(i) + barWidth / 2); } });
        else for (const key of ["actual", "forecast"] as const) for (let i = 1; i < n; i++) {
            const a = rows[i - 1][key], b = rows[i][key];
            if (a !== null && b !== null) segs.add([x(i - 1), y(a), x(i), y(b)], x(i - 1), x(i));
        }
        const hits = (b: Box) => b.t < top - .5 || b.b > bottom + .5 || segs.some(b.l, b.r, s => columns
            ? Math.min(s[2], b.r + 1) - Math.max(s[0], b.l - 1) > 0 && Math.min(s[3], b.b + 1) - Math.max(s[1], b.t - 1) > 0
            : segmentHitsBox(s[0], s[1], s[2], s[3], { l: b.l - 1, t: b.t - 1, r: b.r + 1, b: b.b + 1 }));
        for (const cnd of q.along) {
            const r = rows[cnd.i];
            const ends = columns ? [y(r.gap as number), y(0)] : [y(r.actual as number), y(r.forecast as number)];
            const hiY = Math.min(...ends), loY = Math.max(...ends);
            // Fix round (card #1184, reviewer residual): where both sides touch a line (period 01's -36: the Actual line
            // falling right passed 0.1 px inside the margin below, the Forecast line rising right crossed the box above),
            // the same two sides are tried again 4 and 8 px further out before the label is left out. Offset 0 goes first,
            // so every label placed before is placed where it was.
            const tries: [number, boolean][] = [];
            for (const out of [0, 4, 8]) {
                const above = hiY - 4 - out, below = loY + font * .95 + 4 + out;
                // The side of the mark that leads (Actual in Lines, the bar's end in Columns) first, the other second.
                for (const t of (ends[0] <= ends[1] ? [[above, true], [below, false]] : [[below, false], [above, true]]) as [number, boolean][]) tries.push(t);
            }
            const spec = dataSpec(c, { cls: columns ? "fg-value fg-along" : "fg-gaplabel fg-along", color: columns ? p.textInk : p.textColor(r), font, bold: true,
                anchor: "middle" as const, numeric: true, bounds: [chartLeft, width] as [number, number], avoid: hits });
            for (const [yy, isAbove] of tries) {
                const at = layout(cnd.text, x(cnd.i), yy, spec);
                if (!at || !placer.free(at.box)) continue;
                const el = draw(svg, cnd.text, at, { ...spec, placer });
                if (!el) continue;
                el.setAttribute("data-row", String(cnd.i));
                el.setAttribute("data-pos", isAbove ? "above" : "below");
                labelBack(c, el);
                labelTarget(svg, el, cnd.i, p.surface);
                break;
            }
        }
    }
    if (q.last) {
        const el = draw(svg, q.last.text, { shown: q.last.text, x: q.last.x, y: q.last.y, box: { l: q.last.x, t: q.last.y - font * .95, r: q.last.x + q.last.w, b: q.last.y + font * .3 } },
            dataSpec(c, { cls: "fg-last", color: p.textInk, font, bold: true, anchor: "start" }));
        if (el) {
            labelBack(c, el);
            el.setAttribute("data-row", String(n - 1));
            labelTarget(svg, el, n - 1, p.surface);
        }
    }
    // Card #1184 (G4): event pins and shift names come after every data label (a data label keeps its place; a pin or a
    // name with no free place is left out, its text still in the tooltip, the list and the accessible name).
    if (c.events) paintPins(svg, rows, p, q, c.events, placer);
    if (c.shifts?.labels) shiftNames(svg, q, c.shifts, placer, p);
}

/** Card #1184 (G4): shift bands, consecutive periods with the same shift name, each a span from half-way to its left
 *  neighbour to half-way to its right one; names alternate between the two colours in order of appearance. */
function shiftSpans(q: PlotPlan, sh: ShiftPlot) {
    const seen = new Map<string, number>(), cuts: number[] = [], keys: (string | null)[] = [];
    const half = q.n > 1 ? (q.x(1) - q.x(0)) / 2 : (q.chartRight - q.chartLeft) / 2;
    let prev: string | null | undefined;
    sh.names.forEach((name, i) => {
        if (name === prev) return;
        prev = name; cuts.push(Math.max(q.chartLeft, q.x(i) - half)); keys.push(name);
    });
    const right = Math.min(q.chartRight, q.x(q.n - 1) + half);
    for (const k of keys) if (k !== null && !seen.has(k)) seen.set(k, seen.size);
    return bandSpans(cuts, right, k => {
        const name = keys[k];
        return { color: name === null ? "none" : sh.colors[(seen.get(name) ?? 0) % 2], key: name ?? "", label: name ?? undefined };
    }, sh.opacity).filter(b => b.label !== undefined);
}
function shiftNames(svg: SVGElement, q: PlotPlan, sh: ShiftPlot, placer: Placer, p: PaintOptions): void {
    const f = Math.max(8, Math.round(q.font * .85));
    for (const b of shiftSpans(q, sh)) {
        if (!b.label) continue;
        label(svg, b.label, b.x0 + 3, q.top + f, { cls: "fg-shift-name", color: p.textMuted, font: f, anchor: "start", maxWidth: b.x1 - b.x0 - 6, placer, bounds: [b.x0, b.x1] });
    }
}

/** Card #1184 (G4): a pin above each event's period (the shared chart kit's numbered-pin placement), clear of the marks,
 *  the plot top, every other pin and every data label. */
function paintPins(svg: SVGElement, rows: PaintedRow[], p: PaintOptions, q: PlotPlan, ev: EventPlot, placer: Placer): void {
    const tops = rows.map(r => {
        const vs = (q.columns ? [r.gap, r.gap === null ? null : 0] : [r.actual, r.forecast]).filter((v): v is number => v !== null);
        return vs.length ? Math.min(...vs.map(q.y)) : null;
    });
    const xs = rows.map((r, i) => q.x(i));
    const opts = ev.numbered ? PINS : { ...PINS, r: 5, levelStep: 12 };
    const notes = ev.notes.map((t, i) => t ? { id: i, x: xs[i], top: tops[i] ?? q.bottom } : null).filter((m): m is { id: number; x: number; top: number } => m !== null);
    const numberOf = new Map(notes.map((m, k) => [m.id, k + 1]));
    const placed = placePins(notes, { x: q.chartLeft, y: q.top, w: q.chartRight - q.chartLeft, h: q.bottom - q.top },
        { xs, tops, band: q.columns ? q.cell * .6 : 0 }, notes.length, opts, { left: q.chartLeft, right: q.chartRight }).placed;
    const ink = p.hc ? p.surface : contrastOn(ev.color);
    for (const pin of placed) {
        const box = { l: pin.cx - opts.r, t: pin.cy - opts.r, r: pin.cx + opts.r, b: pin.cy + opts.r };
        if (!placer.free(box)) continue;
        placer.add(box);
        const g = node(svg, "g", { class: "fg-pin", "data-row": pin.id });
        node(g, "line", { x1: pin.x, x2: pin.x, y1: pin.cy + opts.r, y2: pin.top - 2, stroke: ev.color, "stroke-width": 1, class: "fg-pin-stem" });
        node(g, "circle", { cx: pin.cx, cy: pin.cy, r: opts.r, fill: ev.color, stroke: p.surface, "stroke-width": 1 });
        const k = numberOf.get(pin.id) ?? 0;
        if (ev.numbered) {
            const t = node(g, "text", { x: pin.cx, y: pin.cy + 3.5, "font-size": 10, "font-weight": "700", fill: ink, "text-anchor": "middle", class: "fg-pin-n" });
            t.textContent = String(k);
        }
        node(g, "title").textContent = `${ev.numbered ? `${k}. ` : ""}${rows[pin.id].label}: ${ev.notes[pin.id]}`;
    }
}
/** Dark or light text on a pin's fill, whichever reads (the pin number). */
function contrastOn(hex: string): string {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
    if (!m) return "#ffffff";
    const v = parseInt(m[1], 16), lum = (.2126 * (v >> 16) + .7152 * (v >> 8 & 255) + .0722 * (v & 255)) / 255;
    return lum > .55 ? "#1b1b24" : "#ffffff";
}

/** Card #1184 (G4): Staffing strip, its own svg under the chart: on-queue and off-queue stacked per period, scheduled as
 *  a step line, a small axis (0 and the top tick) in the value ticks' column, the status in each period's tooltip. */
export function stripHeight(c: ChartOpts, height: number): number {
    if (!c.strip) return 0;
    const h = Math.round(height * c.strip.pct / 100);
    return h >= 36 && height - h >= 80 ? h : 0;
}
function paintStrip(parent: HTMLElement, rows: PaintedRow[], p: PaintOptions, q: PlotPlan, st: StripPlot): void {
    const h = q.strip, f = Math.max(8, Math.round(Math.min(q.yf, q.font) * .85));
    const svg = node(parent, "svg", { width: q.width, height: h, role: "group", "aria-label": st.names.title, class: "fg-strip" });
    // Card #1190: Key position. Bottom keeps a key row (the title row's height) under the bars; Off draws no key. The key
    // is chrome: on a strip too short to keep the bars' two ticks apart with that row taken, the Bottom key is left out
    // (as a Top key item that does not fit is), never the axis.
    const top = Math.ceil(f * 1.3) + 2, row = Math.ceil(f * 1.3) + 2;
    const keyAt = st.key === "bottom" && h - 3 - row - top < Math.ceil(f * 1.35) + 1 ? "off" : st.key ?? "top";
    const keyRow = keyAt === "bottom" ? row : 0, bottom = h - 3 - keyRow;
    const totals = rows.map((r, i) => (st.on[i] ?? 0) + (st.off[i] ?? 0));
    const max = Math.max(0, ...totals, ...st.scheduled.map(v => v ?? 0));
    const hi = max > 0 ? niceTicks(0, max, 2).ticks.slice(-1)[0] || max : 1;
    const y = linear(0, hi, bottom, top);
    node(svg, "line", { x1: q.chartLeft, x2: q.chartRight, y1: bottom, y2: bottom, stroke: p.grid, class: "fg-strip-base" });
    node(svg, "line", { x1: q.chartLeft, x2: q.chartRight, y1: y(hi), y2: y(hi), stroke: p.grid, "stroke-dasharray": "2 4", class: "fg-strip-grid" });
    // Review fix (card #1184 G6): a key for the strip's three marks beside its title, each item kept only while it fits.
    const titleW = measure(st.names.title, f);
    label(svg, st.names.title, q.chartLeft, f, { cls: "fg-strip-title", color: p.textMuted, font: f, anchor: "start", maxWidth: q.chartRight - q.chartLeft, bounds: [0, q.width] });
    let kx = keyAt === "bottom" ? q.chartLeft : q.chartLeft + titleW + f;
    const ky = keyAt === "bottom" ? h - 2 - Math.ceil(f * 1.3) : 0;
    // Per-well renders (coordinator 2026-12-10): a series whose well is empty has no key item.
    const has = (v: (number | null)[]) => v.some(x => x !== null);
    const keyItems = ([[st.names.on, st.colors.on, false, has(st.on)], [st.names.off, st.colors.off, false, has(st.off)],
        [st.names.scheduled, st.colors.scheduled, true, has(st.scheduled)]] as [string, string, boolean, boolean][]).filter(k => k[3] && keyAt !== "off");
    for (const [name, colour, line] of keyItems) {
        const w = f * .9 + 4 + measure(name, f);
        if (kx + w > q.chartRight) break;
        const k = node(svg, "g", { class: "fg-strip-key" });
        if (line) node(k, "line", { x1: kx, x2: kx + f * .9, y1: ky + f * .62, y2: ky + f * .62, stroke: colour, "stroke-width": 1.5 });
        else node(k, "rect", { x: kx, y: ky + f * .2, width: f * .9, height: f * .8, fill: colour });
        label(k, name, kx + f * .9 + 4, ky + f, { cls: "fg-strip-key-text", color: p.textMuted, font: f, anchor: "start", bounds: [0, q.width] });
        kx += w + f;
    }
    label(svg, st.text(hi), q.chartLeft - 4, y(hi) + f * .35, { cls: "fg-strip-tick", color: p.textMuted, font: f, anchor: "end", numeric: true, bounds: [0, q.width] });
    label(svg, st.text(0), q.chartLeft - 4, bottom, { cls: "fg-strip-tick", color: p.textMuted, font: f, anchor: "end", numeric: true, bounds: [0, q.width] });
    const step = q.n > 1 ? q.x(1) - q.x(0) : q.chartRight - q.chartLeft;
    const bw = Math.max(1, Math.min(step * .6, 16));
    let sched = "";
    rows.forEach((r, i) => {
        const x = q.x(i), on = st.on[i], off = st.off[i], sc = st.scheduled[i];
        const g = node(svg, "g", { class: "fg-strip-period", "data-row": i });
        // Review fix (G6): bars stay inside the plot's x range (the first and last overhung it and covered the "0"), and a
        // 1 px gap separates the off-queue segment from the on-queue one.
        // Fix round (card #1184, reviewer residual): the first and last bars keep their full width, moved inside the plot
        // (on Lines the end periods sit on the plot's edges; clipping halved those two bars).
        const bwi = Math.max(0, Math.min(bw, q.chartRight - q.chartLeft));
        const bx0 = Math.min(Math.max(q.chartLeft, x - bw / 2), q.chartRight - bwi);
        if (on !== null && on > 0) node(g, "rect", { x: bx0, y: y(on), width: bwi, height: bottom - y(on), fill: st.colors.on, class: "fg-strip-on" });
        if (off !== null && off > 0) node(g, "rect", { x: bx0, y: y((on ?? 0) + off), width: bwi, height: Math.max(0.5, y(on ?? 0) - y((on ?? 0) + off) - (on ? 1 : 0)), fill: st.colors.off, class: "fg-strip-off" });
        if (sc !== null) sched += `M${Math.max(q.chartLeft, x - step / 2)},${y(sc)}H${Math.min(q.chartRight, x + step / 2)}`;
        const parts = [on !== null ? `${st.names.on} ${st.text(on)}` : "", off !== null ? `${st.names.off} ${st.text(off)}` : "",
            sc !== null ? `${st.names.scheduled} ${st.text(sc)}` : "", st.status[i] ? `${st.names.status} ${st.status[i]}` : ""].filter(Boolean);
        node(g, "rect", { x: x - step / 2, y: top, width: step, height: bottom - top, fill: p.surface, "fill-opacity": 0, class: "fg-strip-hit" });
        node(g, "title").textContent = `${r.label}: ${parts.join(" \u00b7 ")}`;
    });
    if (sched) node(svg, "path", { d: sched, fill: "none", stroke: st.colors.scheduled, "stroke-width": 1.5, class: "fg-strip-sched" });
}

export type CompleteOptions = Pick<PaintOptions, "width" | "height" | "font" | "axis" | "percent" | "text" | "density" | "labelLast" | "chart">;
/** Fix round 11, R3: true where a plot of this size is complete, so the summary may take its expanded form there. Rows:
 *  rowsComplete. Columns and Lines: the plot has its label band and room for its period axis (R1: the labels and the last
 *  value no longer depend on the height once the band is drawn, so a plot with both shows all a taller one does). */
export function plotComplete(style: string, rows: PaintedRow[], o: CompleteOptions): boolean {
    if (style === "rows") return rowsComplete(rows, o);
    const q = plotPlan(rows, { ...o, style });
    return q.labelRoom && q.axisRoom;
}
export type CountOptions = CompleteOptions & { style: string; scrollbar: number };
/** Fix round 11, R4 (the round 10 fix 4 dry run, re-applied): what a plot of this size shows, without painting.
 *  `counts`: Rows [whole rows, column headings, row values in whole rows, scale]; Columns and Lines [gap labels, last
 *  value, period axis, label band]. `complete`: Rows draws its scale; Columns and Lines have the band and axis room (the
 *  frame a taller card has too). `need`: the width Rows lacks (paint's return value). `scrollbar`: the Rows scroller's
 *  width in px. */
export function plotCounts(rows: PaintedRow[], o: CountOptions): { counts: number[]; complete: boolean; need: number; scroll: boolean; cols: number } {
    if (o.style === "rows") {
        const q = rowsPlan(rows, o);
        let L = q.L, rowH = q.rowMin;
        if (q.scroll) { L = q.layout(Math.max(1, q.total - o.scrollbar), q.bodyH); rowH = q.rowMinOf(L.twoLine, L.miss); }
        const whole = q.scroll ? Math.max(1, Math.floor(q.bodyH / rowH)) : q.n;
        const cols = (L.showGap ? 1 : 0) + (L.miss !== "none" ? 1 : 0);
        return { counts: [whole, q.headH ? cols : 0, whole * cols, q.footH ? 1 : 0], complete: q.footH > 0, need: L.need, scroll: q.scroll, cols };
    }
    const q = plotPlan(rows, o);
    return { counts: [q.labels.length + q.along.length, q.last ? 1 : 0, q.periodAxis ? 1 : 0, q.labelRoom ? 1 : 0], complete: q.labelRoom && q.axisRoom, need: plotShort(o.width), scroll: false, cols: 0 };
}
/** Fix round 10, fix 3: true where a Rows plot of this size draws every row whole (no scroller) with its column headings,
 *  its scale and Miss (wherever Miss fits the width). The visual uses the expanded summary on a Rows card only where the
 *  plot it leaves is complete, so the summary's extra line never costs a row, a heading or a row value. */
export function rowsComplete(rows: PaintedRow[], p: Pick<PaintOptions, "width" | "height" | "font" | "axis" | "percent" | "text">): boolean {
    const q = rowsPlan(rows, p);
    return !q.scroll && q.headH > 0 && q.footH > 0 && (q.L.miss !== "none" || q.missW > q.total - 4);
}
/** Paint-free part of the Rows layout: columns, row height floor, strips and whether the body scrolls. */
function rowsPlan(rows: PaintedRow[], p: Pick<PaintOptions, "width" | "height" | "font" | "axis" | "percent" | "text"> & { scrollbar?: number }) {
    const font = p.font, lineH = Math.ceil(font * 1.3), n = rows.length;
    const total = Math.max(40, Math.floor(p.width)), height = Math.max(1, Math.floor(p.height));
    const gapText: string[] = rows.map(r => r.gap === null ? NONE : "");
    const missText = rows.map(r => r.ape === null ? NONE : p.percent(r.ape));
    const vals: number[] = [];
    for (const r of rows) { if (r.actual !== null) vals.push(r.actual); if (r.forecast !== null) vals.push(r.forecast); }
    const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
    // A first pass of ticks fixes the display units used by the gap column too.
    const { ticks, step } = niceTicks(lo, hi, 5);
    const axis = axisFor(p as PaintOptions, ticks, step, total * .3);
    rows.forEach((r, i) => { if (r.gap !== null) gapText[i] = axis.gap(r.gap); });
    const missW = Math.max(measure(p.text("miss"), font), ...missText.map(t => measure(t, font, true)));
    const gapW = Math.max(measure(p.text("gap"), font), ...gapText.map(t => measure(t, font)));
    const maxLabel = Math.max(...rows.map(r => measure(r.label, font)));
    // Fix round 8, finding 1: the narrowest a category may get beside Miss: its first character and an ellipsis (or the
    // whole label when shorter), the widest such stub over the rows.
    const catMin = Math.min(maxLabel, Math.max(...rows.map(r => Math.min(measure(r.label, font), measure(`${Array.from(r.label)[0] ?? ""}…`, font)))));
    type MissAt = "same" | "own" | "none";
    const rowMinOf = (twoLine: boolean, miss: MissAt) => !twoLine ? Math.max(14, Math.ceil(font * 1.25)) : miss === "own" ? 2 * lineH + 10 : lineH + 10;
    const layout = (w: number, room: number) => {
        const missR = w - 2, gapR = missR - missW - 14;
        const labelW = Math.min(maxLabel, w * .28);
        const x0 = labelW + 12, x1 = gapR - gapW - 16;
        const twoLine = w < 400 || x1 - x0 < 60;
        if (!twoLine) return { twoLine, showGap: true, missR, gapR, labelW, x0, x1, miss: "same" as MissAt, need: 0 };
        // Item 5: when the period label would be cut to a stub, the Gap column yields (it stays in the
        // tooltip and aria-label); the period label and Miss keep the first line.
        const withGap = gapR - gapW - 10, want = Math.min(maxLabel, font * 4);
        const showGap = withGap >= want;
        if (showGap) return { twoLine, showGap, missR, gapR, labelW: withGap, x0: 8, x1: w - 8, miss: "same" as MissAt, need: 0 };
        // Fix round 8, finding 1: a number is whole or absent, never cut. With Gap gone, the category and Miss share the
        // first line only when the measured widths both fit (10 px apart). Otherwise the visual's side padding gives way
        // first (`need`), then Miss takes a line of its own under the category, and only when even that line cannot hold
        // the whole percentage is it left out (it stays in each row's tooltip and accessible name).
        const beside = missR - missW - 10;
        if (beside >= catMin) return { twoLine, showGap, missR, gapR, labelW: beside, x0: 8, x1: w - 8, miss: "same" as MissAt, need: 0 };
        const need = Math.ceil(catMin + 10 + missW + 2 - w);
        const miss: MissAt = missW <= w - 4 && rowMinOf(true, "own") <= room ? "own" : "none";
        return { twoLine, showGap, missR, gapR, labelW: w - 2, x0: 8, x1: w - 8, miss, need };
    };
    // Fix round 6, item 3: the body starts ROW_GAP below the column heads (and ends ROW_GAP above the scale), never
    // under them; a scrolling body shows whole rows only, so no row text is cut by its clip at rest.
    // Fix round 12, R7: the rows take one of three states, decided by the room alone. The column heads and the scale are
    // tried best first (both, the scale only, neither: the heads go first, as before). The first set under which every row
    // fits whole is used (a whole list); where no set fits the whole list, the rows scroll and the first set that leaves at
    // least 3 whole rows in view (every row is reachable by scrolling) is used. A set is used only where it costs no row
    // value: Miss keeps the place it has with the whole plot's height (finding a: the scale arriving used to push Miss off).
    const ROW_GAP = 2;
    const sb = Math.max(0, p.scrollbar ?? 0);
    const missFull = layout(total, height).miss, missScroll = layout(Math.max(1, total - sb), height).miss;
    const minView = Math.min(3, n);
    let pick: { headH: number; footH: number; bodyH: number; L: ReturnType<typeof layout>; rowMin: number; scroll: boolean } | null = null;
    for (const [hh, fh] of [[lineH + 4, lineH + 6], [0, lineH + 6], [0, 0]]) {
        const bodyH = Math.max(1, height - hh - fh - (hh ? ROW_GAP : 0) - (fh ? ROW_GAP : 0));
        const Lw = layout(total, bodyH), rw = rowMinOf(Lw.twoLine, Lw.miss);
        if (Lw.miss === missFull && n * rw <= bodyH + .5) { pick = { headH: hh, footH: fh, bodyH, L: Lw, rowMin: rw, scroll: false }; break; }
        const Ls = layout(Math.max(1, total - sb), bodyH), rs = rowMinOf(Ls.twoLine, Ls.miss);
        if (Ls.miss === missScroll && Math.floor(bodyH / rs) >= minView) { pick = { headH: hh, footH: fh, bodyH, L: Lw, rowMin: rw, scroll: true }; break; }
    }
    // The heads and the scale are part of the plot: a set that scrolls with 3 rows in view is kept rather than shed to make
    // the list whole (the title and the legend are the chrome that gives way for a whole list, in the visual).
    if (!pick) {
        const bodyH = Math.max(1, height), Lw = layout(total, bodyH), rw = rowMinOf(Lw.twoLine, Lw.miss);
        pick = { headH: 0, footH: 0, bodyH, L: Lw, rowMin: rw, scroll: n * rw > bodyH + .5 };
    }
    const { headH, footH, bodyH, L, rowMin, scroll } = pick;
    return { font, lineH, n, total, height, gapText, missText, lo, hi, ticks, step, axis, missW, layout, rowMinOf, L, rowMin, ROW_GAP, headH, footH, bodyH, scroll };
}
function paintRows(parent: HTMLElement, rows: PaintedRow[], p: PaintOptions): number {
    const q = rowsPlan(rows, p);
    const { font, lineH, n, total, gapText, missText, lo, hi, axis, layout, rowMinOf, ROW_GAP, headH, footH, bodyH, scroll } = q;
    let { ticks, step, L, rowMin } = q;
    const head = headH ? node(parent as unknown as Element, "svg", { width: total, height: headH, class: "fg-rowhead", "aria-hidden": "true" }) : null;
    const body = document.createElement("div"); body.className = "fg-rowbody"; parent.appendChild(body);
    const foot = footH ? node(parent as unknown as Element, "svg", { width: total, height: footH, class: "fg-rowfoot", "aria-hidden": "true" }) : null;
    // Fix round 6, item 6: rows grow up to three lines tall (was 1.9-2.2), so a few rows fill a large card; the plot
    // centres whatever height is left (style: .fg-plot-rows justify-content).
    const rowMax = L.twoLine ? Math.ceil(lineH * 3) : Math.max(28, Math.ceil(lineH * 3));
    let rowH = scroll ? rowMin : Math.max(rowMin, Math.min(rowMax, Math.floor(bodyH / Math.max(1, n))));
    body.style.height = `${scroll ? Math.max(rowH, Math.floor(bodyH / rowH) * rowH) : Math.min(bodyH, n * rowH)}px`;
    if (head) body.style.marginTop = `${ROW_GAP}px`;
    if (foot) body.style.marginBottom = `${ROW_GAP}px`;
    if (scroll) body.style.overflowY = "auto";
    const svg = node(body as unknown as Element, "svg", { width: total, height: n * rowH, role: "group", "aria-label": p.text("accessible") });
    let w = total;
    if (scroll) {
        // Fix round 8, finding 1: the rows are exactly as wide as the body beside its scrollbar (a 40 px floor made the
        // svg wider than the body on a narrow card, so its right column ran under the scrollbar).
        w = Math.max(1, body.clientWidth);
        svg.setAttribute("width", String(w));
        const was = rowMin;
        L = layout(w, bodyH);
        if (rowMinOf(L.twoLine, L.miss) !== was) {
            // Fix round 6, item 3: the scrollbar's width can tip the layout into two lines; the rows then take the
            // two-line height (they kept the one-line height, so the last whole row's text ran past the clip). Fix round
            // 8, finding 1: likewise when it moves Miss onto a line of its own.
            rowMin = rowH = rowMinOf(L.twoLine, L.miss);
            body.style.height = `${Math.max(rowH, Math.floor(bodyH / rowH) * rowH)}px`;
            svg.setAttribute("height", String(n * rowH));
        }
    }
    head?.setAttribute("width", String(w)); foot?.setAttribute("width", String(w));
    // Ticks across the track, thinned until their labels fit.
    let tickLabels: string[] = [];
    for (let target = 5; target >= 1; target--) {
        ({ ticks, step } = niceTicks(lo, hi, target));
        tickLabels = axis.ticks(ticks, step);
        const widest = Math.max(...tickLabels.map(t => measure(t, font)));
        if (ticks.length < 2 || (L.x1 - L.x0) / (ticks.length - 1) >= widest + 10) break;
    }
    const sx = linear(ticks[0], ticks[ticks.length - 1], L.x0, L.x1);
    const placer = new Placer();
    // Item 6: in the two-line layout the text shares the track's width, so the grid is drawn only inside
    // each row's track band (one path per tick); the one-line layout keeps full-height lines.
    const base = L.twoLine ? Math.ceil(font * .95) + 2 : rowH / 2 + font * .35;
    // Fix round 8, finding 1: Miss on its own line sits one line under the category; the track follows the lower text.
    const missY = L.miss === "own" ? base + lineH : base, textY = missY;
    const trackY = L.twoLine ? Math.min(rowH - 5, textY + 8) : rowH / 2;
    const band = Math.max(1, Math.min(6, rowH - trackY - .5, trackY - (textY + font * .3) - .5));
    ticks.forEach((t, k) => {
        if (L.twoLine) {
            let d = "";
            for (let i = 0; i < n; i++) d += `M${sx(t)},${i * rowH + trackY - band}V${i * rowH + trackY + band}`;
            node(svg, "path", { d, fill: "none", stroke: p.grid, "stroke-dasharray": "2 2", class: "fg-grid" });
        } else node(svg, "line", { x1: sx(t), x2: sx(t), y1: 0, y2: n * rowH, stroke: p.grid, "stroke-dasharray": "2 4", class: "fg-grid" });
        if (foot && tickLabels[k]) label(foot, tickLabels[k], sx(t), footH - Math.ceil(font * .32) - 1, { cls: "fg-tick", color: p.textMuted, font, anchor: "middle", placer, bounds: [0, w] })?.setAttribute("data-v", String(t));
    });
    // Fix round 6, item 3: the head's baseline clears the font's descent as the scale's does (a fixed 5 px left the
    // descent of a 24 px head flush with its strip's bottom edge, against the 1 px every label keeps inside its svg).
    const headY = headH - Math.ceil(font * .32) - 1;
    if (head) {
        if (L.showGap) label(head, p.text("gap"), L.gapR, headY, { cls: "fg-colhead", color: p.textMuted, font, anchor: "end" });
        if (L.miss !== "none") label(head, p.text("miss"), L.missR, headY, { cls: "fg-colhead", color: p.textMuted, font, anchor: "end" });
    }
    rows.forEach((r, i) => {
        const group = node(svg, "g", { transform: `translate(0,${i * rowH})` });
        node(group, "rect", { width: w, height: rowH, fill: p.surface, "fill-opacity": 0, class: "fg-hit" });
        label(group, r.label, 0, base, { cls: "fg-label", color: p.textInk, font, maxWidth: L.labelW });
        if (L.showGap) label(group, gapText[i], L.gapR, base, { cls: "fg-gap", color: r.gap === null ? p.textMuted : p.textColor(r), font, anchor: "end" });
        if (L.miss !== "none") label(group, missText[i], L.missR, missY, { cls: "fg-miss", color: p.textInk, font, bold: true, anchor: "end" });
        if (L.twoLine && i < n - 1) node(group, "line", { x1: 0, x2: w, y1: rowH - .5, y2: rowH - .5, stroke: p.grid, class: "fg-sep" });
        if (r.actual !== null && r.forecast !== null) {
            const xa = sx(r.actual), xf = sx(r.forecast), c = p.color(r);
            node(group, "line", { x1: xa, x2: xf, y1: trackY, y2: trackY, stroke: c, "stroke-width": 3, "stroke-opacity": .85 });
            node(group, "circle", { cx: xf, cy: trackY, r: 4, fill: p.surface, stroke: p.forecast, "stroke-width": 1.8 });
            node(group, "circle", { cx: xa, cy: trackY, r: 4, fill: c });
        }
        p.bind(group, r);
    });
    return L.need;
}
