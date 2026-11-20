import { GapRow } from "./model";
export interface PaintedRow extends GapRow { label: string }
/** `ticks` labels a whole tick set at once (fix round 4, item 2): distinct ticks never share a label. */
export interface AxisText { ticks: (values: number[], step: number) => string[]; value: (n: number) => string; gap: (n: number) => string }
export interface PaintOptions {
    width: number; height: number; font: number; style: string; hc: boolean;
    ink: string; muted: string; surface: string; grid: string;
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
}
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
function measure(value: string, font: number, bold = false): number {
    const key = `${font}|${bold ? 1 : 0}|${value}`;
    let w = widths.get(key);
    if (w === undefined) {
        if (ctx) { ctx.font = `${bold ? "700 " : ""}${font}px "Segoe UI", sans-serif`; w = ctx.measureText(value).width; }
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
function fit(value: string, width: number, font: number): string {
    if (measure(value, font) <= width) return value;
    const chars = Array.from(value);
    let lo = 0, hi = chars.length;
    while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (measure(chars.slice(0, mid).join("") + "…", font) <= width) lo = mid; else hi = mid - 1;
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
    public clone(): XIndex<T> { const c = new XIndex<T>(); this.cols.forEach((v, k) => c.cols.set(k, v.slice())); return c; }
}
class Placer {
    private boxes = new XIndex<Box>();
    public free(b: Box): boolean {
        return !this.boxes.some(b.l - 1, b.r + 1, o => Math.min(o.r, b.r) - Math.max(o.l, b.l) > -1 && Math.min(o.b, b.b) - Math.max(o.t, b.t) > -1);
    }
    public add(b: Box): void { this.boxes.add(b, b.l, b.r); }
    public clone(): Placer { const c = new Placer(); c.boxes = this.boxes.clone(); return c; }
}
interface LabelSpec {
    cls: string; color: string; font: number; bold?: boolean;
    anchor?: "start" | "middle" | "end";
    /** Text may be ellipsised to this width; numbers never are (they are dropped instead). */
    maxWidth?: number; numeric?: boolean;
    placer?: Placer; bounds?: [number, number];
    /** The label is dropped when its box hits a drawn mark (fix round 2, item 2). */
    avoid?: (b: Box) => boolean;
}
/** The box each drawn label was placed with (fix round 5, item 1: its pointer target covers exactly this box). */
const placedBox = new WeakMap<SVGTextElement, Box>();
/** Fix round 6, item 11: the leader drawn with a label, so it carries the label's row too (selection dims both). */
const leaders = new WeakMap<SVGTextElement, SVGLineElement>();
/** `leader`: fix round 6, item 11, a short line [x1, y, x2] from a Columns bar's side to a label set beside its end; the
 *  label's box then spans the leader too, so nothing else is placed across it. */
interface Layout { shown: string; x: number; y: number; box: Box; leader?: [number, number, number] }
/** Where a label would go (text, anchor x after the bounds shift, box), or null when it cannot: too wide, outside its
 *  bounds, or on a mark. Takes no space; label() places it. */
function layout(value: string, x: number, y: number, s: LabelSpec): Layout | null {
    let shown = value, w = measure(value, s.font, s.bold);
    if (s.maxWidth !== undefined && w > s.maxWidth) {
        if (s.numeric) return null;
        shown = fit(value, s.maxWidth, s.font); w = measure(shown, s.font, s.bold);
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
    const lead = at.leader ? node(parent, "line", { x1: at.leader[0], x2: at.leader[2], y1: at.leader[1], y2: at.leader[1], stroke: s.color, "stroke-width": 1, class: "fg-leader" }) : null;
    const el = node(parent, "text", { x, y, fill: s.color, "font-size": s.font, "text-anchor": anchor, class: s.cls });
    if (s.bold) el.setAttribute("font-weight", "700");
    el.textContent = shown;
    if (shown !== value) node(el, "title").textContent = value;
    placedBox.set(el, box);
    if (lead) leaders.set(el, lead);
    return el;
}
/** Fix round 5, item 1: a data label may extend over a neighbouring period's hit cell, and the label itself takes no
 *  pointer events, so the pointer used to reach the neighbour. Each placed data label gets a transparent target over
 *  its whole box, painted above every hit cell; `data-hit-row` names the label's own period (its mark index). */
function labelTarget(svg: Element, el: SVGTextElement, row: number, surface: string): void {
    const b = placedBox.get(el);
    if (!b) return;
    const pad = .5;
    node(svg, "rect", { x: b.l - pad, y: b.t - pad, width: b.r - b.l + 2 * pad, height: b.b - b.t + 2 * pad, fill: surface, "fill-opacity": 0,
        class: "fg-labelhit", "data-hit-row": row });
}

/** Item 6 (fix round 4): how many gap labels a density allows: that share of the labels that could stand side by
 *  side across the plot (widest label plus 8 px), never more than there are candidates. Monotone in density;
 *  `density` arrives clamped to an integer 0..100 by the visual (0 gives 0). */
export function labelQuota(density: number, room: number, widest: number, candidates: number): number {
    const capacity = Math.max(1, Math.floor(room / Math.max(1, widest + 8)));
    return Math.min(candidates, Math.ceil(capacity * density / 100));
}
/** A spot: label anchor (x, y), text anchor, and for a Columns label beside its bar (fix round 6, item 11) the bar side
 *  x its leader starts from. */
type SpotSpec = [number, number, "start" | "middle" | "end", number?, number?];
interface GapCandidate { i: number; gap: number; text: string; spots: SpotSpec[] }
/** Fix round 6, item 2: the last-actual label (Lines), arranged in the same solve as the gap labels. */
interface LastCandidate { text: string; spots: SpotSpec[]; spec: LabelSpec }
type Spot = [Layout, "start" | "middle" | "end"];
/** A spot's layout before the mark test (null: too wide or out of bounds); `clear` then says whether it misses the marks. */
function spotPlace(text: string, [sx, sy, anchor, side, ly]: SpotSpec, spec: LabelSpec, width?: number): Spot | null {
    // Fix round 6, item 4: a numeric label's box straight from its measured width (what layout() works out, without a
    // spec copy and a width lookup per spot: 1,000 bars carry 33 spots each).
    let at: Layout | null;
    if (width !== undefined && spec.maxWidth === undefined) {
        let x = sx, left = anchor === "start" ? sx : anchor === "end" ? sx - width : sx - width / 2;
        if (spec.bounds) {
            const shift = Math.max(0, spec.bounds[0] - left) - Math.max(0, left + width - spec.bounds[1]);
            left += shift; x += shift;
            if (left < spec.bounds[0] - .5 || left + width > spec.bounds[1] + .5) return null;
        }
        at = { shown: text, x, y: sy, box: { l: left, t: sy - spec.font * .95, r: left + width, b: sy + spec.font * .3 } };
    } else at = layout(text, sx, sy, { ...spec, anchor, avoid: undefined });
    if (!at) return null;
    if (side !== undefined) {
        // The leader runs from 1.5 px off the bar's side to 1.5 px short of the label; the box covers it.
        const near = side < sx ? side + 1.5 : side - 1.5, far = side < sx ? at.box.l - 1.5 : at.box.r + 1.5;
        at = { ...at, leader: [near, ly ?? sy - spec.font * .32, far], box: { ...at.box, l: Math.min(at.box.l, near), r: Math.max(at.box.r, near) } };
    }
    return [at, anchor];
}
function spotLayout(text: string, sp: SpotSpec, spec: LabelSpec): Spot | null {
    const s = spotPlace(text, sp, spec);
    return s && !(spec.avoid && spec.avoid(s[0].box)) ? s : null;
}
/** Item 6 (fix round 4): the largest gaps first (ties: the later period first); each takes its first free spot. Fix round
 *  5, item 4: the full arrangement is settled first, independent of the density; a density shows the largest `quota` of
 *  it, so a higher density is a superset of a lower one. Fix round 10, fix 2: the printed labels are the longest prefix
 *  of that one order whose labels each find a free spot (clear of the labels before it, the marks and the plot edge);
 *  the first label without one ends the prefix. (The left-to-right order and the skip past a blocked label are gone: a
 *  growing card could print a smaller label in a larger one's place and lose two.)
 *  Fix round 6, item 9: the give-up pass (drop a placed label when that lets more stand) is removed: over 380 reviewer
 *  cards it changed no outcome, and it cost most of the time at 1,000 rows (item 4).
 *  Fix round 6, item 2: the last-actual label is part of the same solve. Each of its spots (above, below, left of the
 *  point, in that preference) that is free is tried, and the one leaving the most gap labels is kept (ties: the earlier
 *  spot); before, it took its first free spot alone and a larger card could lose a gap label to it.
 *  Fix round 6, item 4: each candidate's spots are laid out only when a solve first reaches it, and shared by both
 *  orders and every last-label trial. */
function placeGapLabels(svg: Element, candidates: GapCandidate[], quota: number, spec: (c: GapCandidate) => LabelSpec, placer: Placer,
    last: LastCandidate | null, ceiling = Infinity): { gaps: SVGTextElement[]; last: SVGTextElement | null } {
    const order = candidates.slice().sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap) || b.i - a.i);
    // `ceiling`: an arrangement stops once it stands as many labels as the highest density shows.
    const full = Math.min(ceiling, order.length);
    // Per candidate, per spot: the layout (null = cannot stand) and, worked out only when the spot is free of labels,
    // whether it clears the marks. A crowded series rejects most spots on the cheap label test first.
    const places = new Map<number, (Spot | null)[]>(), clear = new Map<number, (boolean | undefined)[]>();
    // Per candidate: its spec and label width, and per spot the layout, each worked out on first use (on 1,000 dense
    // bars most candidates are never reached past their first few spots).
    const specs = new Map<number, [LabelSpec, number]>();
    const solve = (start: Placer, seq: GapCandidate[]): Map<number, Spot> => {
        const room = start.clone(), got = new Map<number, Spot>();
        for (const c of seq) {
            let ps = places.get(c.i), cs = clear.get(c.i), sw = specs.get(c.i);
            if (!ps || !cs || !sw) {
                const s = spec(c);
                sw = [s, measure(c.text, s.font, s.bold)]; ps = new Array(c.spots.length); cs = [];
                specs.set(c.i, sw); places.set(c.i, ps); clear.set(c.i, cs);
            }
            const [s, w] = sw;
            for (let k = 0; k < ps.length; k++) {
                if (cs[k] === false) continue;
                let sp = ps[k];
                if (sp === undefined) sp = ps[k] = spotPlace(c.text, c.spots[k], s, w);
                // A spot already known to hit a mark is skipped before the label test (later arrangements re-walk
                // every candidate; on 1,000 dense bars most spots hit a bar).
                if (!sp || !room.free(sp[0].box)) continue;
                if (cs[k] === undefined) cs[k] = !(s.avoid && s.avoid(sp[0].box));
                if (cs[k]) { room.add(sp[0].box); got.set(c.i, sp); break; }
            }
            // Fix round 10, fix 2: the longest prefix of the order. The first label with no free spot ends it; no smaller
            // label is printed past it.
            if (!got.has(c.i)) break;
            if (got.size >= full) break;
        }
        return got;
    };

    // One arrangement, the fixed order (largest gap first, ties the later period first), stopping at the labels density
    // 100 shows (`full`), so a lower density always shows the largest labels of a higher one. Fix round 10, fix 2: the
    // left-to-right arrangement (kept where it stood more labels) is removed with the greedy skip; a printed set is now
    // always a prefix of the one order, so a card that prints more labels prints every label a card printing fewer does.
    const arrange = (start: Placer): Map<number, Spot> => quota <= 0 || !order.length ? new Map() : solve(start, order);
    // The last label's trials: every free spot, the base placer already holding ticks and periods.
    let chosen: Spot | null = null, best = new Map<number, Spot>();
    const lastSpots = last ? last.spots.map(sp => spotLayout(last.text, sp, last.spec)).filter((x): x is Spot => x !== null && placer.free(x[0].box)) : [];
    if (!lastSpots.length) best = arrange(placer);
    for (const s of lastSpots) {
        const start = placer.clone(); start.add(s[0].box);
        const got = arrange(start);
        if (!chosen || got.size > best.size) { chosen = s; best = got; }
        if (best.size >= full) break;
    }
    const lastEl = last && chosen ? draw(svg, last.text, chosen[0], { ...last.spec, anchor: chosen[1], placer: undefined }) : null;
    if (chosen) placer.add(chosen[0].box);
    const out: SVGTextElement[] = [];
    for (const c of order) {
        if (out.length >= quota) break;
        const hit = best.get(c.i);
        if (!hit) continue;
        const el = draw(svg, c.text, hit[0], { ...spec(c), anchor: hit[1] });
        if (el) { el.setAttribute("data-row", String(c.i)); leaders.get(el)?.setAttribute("data-row", String(c.i)); out.push(el); }
    }
    return { gaps: out, last: lastEl };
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
 *  Fix round 10, fix 1: the period axis gives way to data labels. Where the plot is tall enough for the axis, the plot is
 *  painted with it; unless that already labels every gap and the last value, it is painted again without the axis, and the
 *  axis stays only where the plot with it prints at least as many gap labels and the last value as the plot without it.
 *  Fix round 11, R2: that holds for Lines too, whose gap labels no longer need the axis to exist.
 *  The marks are bound (p.bind) once, for the painting that is kept. */
export function paint(parent: HTMLElement, rows: PaintedRow[], p: PaintOptions): number {
    if (p.style === "rows") return paintRows(parent, rows, p);
    let bound: [SVGElement, PaintedRow][] = [];
    const first = paintPlot(parent, rows, p, true, (n, r) => bound.push([n, r]));
    if (first.axis && !first.complete) {
        const alt = document.createElement("div"), later: [SVGElement, PaintedRow][] = [];
        const second = paintPlot(alt, rows, p, false, (n, r) => later.push([n, r]));
        if (second.gaps > first.gaps || second.last > first.last) { parent.replaceChildren(...Array.from(alt.childNodes)); bound = later; }
    }
    for (const [n, r] of bound) p.bind(n, r);
    return 0;
}
/** One painting of a Lines or Columns plot. `allowAxis` false paints it without the period axis whatever its height.
 *  Returns the gap labels and last-value label printed, whether the axis is drawn, and `complete`: nothing a painting
 *  without the axis could add (every gap labelled, Columns; the last value labelled or not asked for). */
function paintPlot(parent: HTMLElement, rows: PaintedRow[], p: PaintOptions, allowAxis: boolean, bind: (node: SVGElement, row: PaintedRow) => void):
    { gaps: number; last: number; axis: boolean; complete: boolean } {
    // Item 4: the SVG is never taller than the plot box (it used to be at least 60 px and was clipped). Fix round 5,
    // item 5: nor at least 24 px: a plot under plotNeeds().any is never painted (the visual shows its summary).
    const width = Math.max(60, Math.floor(p.width)), height = Math.max(1, Math.floor(p.height));
    const columns = p.style === "columns", font = p.font, lineH = Math.ceil(font * 1.3);
    const svg = node(parent, "svg", { width, height, role: "group", "aria-label": p.text("accessible") });
    const vals: number[] = [];
    for (const r of rows) {
        if (columns) { if (r.gap !== null) vals.push(r.gap); }
        else { if (r.actual !== null) vals.push(r.actual); if (r.forecast !== null) vals.push(r.forecast); }
    }
    const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
    let lane = columns ? lineH + 2 : 0;
    const topPad = Math.ceil(font * .5) + 2;
    // Fix round 3 (axis room): a short plot (under 120 px, e.g. a 200x150 tile) keeps 6 px, not 12, between the
    // plot and the period labels and sets their baseline 4 px from the edge; at 200x150 the data area grows
    // from 48 to 54 px of an 84 px plot (measured).
    const tight = height < 120, gap = tight ? 6 : 12;
    let top = topPad + lane, bottom = height - lineH - 12 - lane;
    if (tight) bottom = height - lineH - gap - lane;
    if (bottom - top < lineH * 2.5) { lane = 0; top = topPad; bottom = height - lineH - gap; }
    // Too short for a period axis: drop it rather than clip it (fix round 10, fix 1: or painted without it, see paint).
    const periodAxis = allowAxis && bottom - top >= lineH * 1.5;
    if (!periodAxis) bottom = height - 4;
    const { ticks, step } = niceTicks(lo, hi, Math.max(2, Math.min(8, Math.floor((bottom - top) / (lineH * 2.2)) + 1)));
    const axis = axisFor(p, ticks, step, width * .4);
    const tickText = ticks.map((t, i) => axis.fits ? axis.labels[i] : "");
    // Item 8: every period label is middle-anchored on its point, so the line plot is inset by half the
    // first and last labels (capped) and they need not be dropped or shifted onto a neighbour.
    const n = rows.length;
    const half = (i: number) => periodAxis && !columns && n > 1 ? Math.ceil(Math.min(measure(rows[i].label, font), width / 3) / 2) + 1 : 0;
    const chartLeft = Math.max(Math.ceil(Math.max(0, ...tickText.map(t => measure(t, font)))) + 8, half(0));
    const chartRight = width - (columns ? 2 : Math.max(6, half(n - 1)));
    const d0 = ticks[0], d1 = ticks[ticks.length - 1];
    const y = linear(d0, d1, bottom, top);
    const cell = (chartRight - chartLeft) / Math.max(1, columns ? n : n - 1);
    const x = (i: number) => columns ? chartLeft + (i + .5) * cell : n < 2 ? (chartLeft + chartRight) / 2 : chartLeft + i * cell;
    const placer = new Placer();
    const tickOrder = ticks.map((t, i) => i).sort((a, b) => Number(ticks[b] === 0) - Number(ticks[a] === 0));
    for (const i of tickOrder) {
        const yy = y(ticks[i]);
        if (ticks[i] !== 0) node(svg, "line", { x1: chartLeft, x2: chartRight, y1: yy, y2: yy, stroke: p.grid, "stroke-dasharray": "2 4", class: "fg-grid" });
        if (tickText[i] && yy + font * .35 - font * .95 >= 0 && yy + font * .35 + font * .3 <= height) label(svg, tickText[i], chartLeft - 6, yy + font * .35, { cls: "fg-tick", color: p.muted, font, anchor: "end", placer, bounds: [0, chartLeft - 4] })?.setAttribute("data-v", String(ticks[i]));
    }
    node(svg, "line", { x1: chartLeft, x2: chartRight, y1: y(0), y2: y(0), stroke: columns ? p.forecast : p.grid, "stroke-width": columns ? 1.5 : 1, class: "fg-zero" });
    const barWidth = Math.max(.5, cell * .7);
    const bars: Box[] = [];
    if (columns) {
        // Item 7 (fix round 3): the caption is drawn before the bars, so it must not sit where a bar will paint
        // over it. Candidates: above the zero line at the left, then right, then below it left, right; a box
        // that meets any bar (1 px pad) is rejected; with no free spot the caption is omitted (the legend and
        // each bar's aria-label still state the formula).
        const zy = y(0), cf = Math.max(9, Math.round(font * .85));
        rows.forEach((r, i) => { if (r.gap !== null) { const yy = y(r.gap); bars.push({ l: x(i) - barWidth / 2, r: x(i) + barWidth / 2, t: Math.min(yy, zy), b: Math.max(yy, zy + 1) }); } });
        const avoid = (b: Box) => bars.some(o => Math.min(o.r, b.r + 1) - Math.max(o.l, b.l - 1) > 0 && Math.min(o.b, b.b + 1) - Math.max(o.t, b.t - 1) > 0);
        const below = zy + cf * .95 + 3;
        const spots: [number, number, "start" | "end"][] = [[chartLeft + 2, zy - 4, "start"], [chartRight - 2, zy - 4, "end"]];
        if (below + cf * .3 <= bottom + lane) spots.push([chartLeft + 2, below, "start"], [chartRight - 2, below, "end"]);
        for (const [cx, cy, anchor] of spots) {
            // Item 6 (fix round 4): never half-drawn above the plot (all-negative gaps put the zero line at the top).
            if (cy - cf * .95 < 0) continue;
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
    let lastLabel: [string, number, number] | null = null;
    let lastCandidate: LastCandidate | null = null;
    // Item 2: a label box is rejected when either polyline, a gap connector or a dot passes through it (padded
    // for stroke width). Item 6 (fix round 4): gap labels use the same test.
    const segs: number[][] = [], dots: number[][] = [];
    if (!columns) {
        const showDots = n <= (chartRight - chartLeft) / 3;
        for (const key of ["actual", "forecast"] as const) {
            for (let i = 1; i < n; i++) {
                const a = rows[i - 1][key], b = rows[i][key];
                if (a !== null && b !== null) segs.push([x(i - 1), y(a), x(i), y(b)]);
            }
        }
        if (connect) rows.forEach((r, i) => { if (r.actual !== null && r.forecast !== null && r.actual !== r.forecast) segs.push([x(i), y(r.actual), x(i), y(r.forecast)]); });
        rows.forEach((r, i) => {
            if (r.actual !== null && (showDots || i === n - 1 || isolated(i, "actual"))) dots.push([x(i), y(r.actual), i === n - 1 ? 5.5 : 3]);
            if (r.forecast !== null && isolated(i, "forecast")) dots.push([x(i), y(r.forecast), 4]);
        });
    }
    const pad = 1.5;
    // Fix round 6, item 4: marks indexed by x, so a label spot is tested against the marks near it only.
    const segIndex = new XIndex<number[]>(), dotIndex = new XIndex<number[]>();
    for (const sg of segs) segIndex.add(sg, Math.min(sg[0], sg[2]), Math.max(sg[0], sg[2]));
    for (const d of dots) dotIndex.add(d, d[0] - d[2], d[0] + d[2]);
    const avoid = (b: Box) => {
        const q = { l: b.l - pad, t: b.t - pad, r: b.r + pad, b: b.b + pad };
        return segIndex.some(q.l, q.r, sg => segmentHitsBox(sg[0], sg[1], sg[2], sg[3], q)) ||
            dotIndex.some(q.l, q.r, ([cx, cy, r]) => cx + r > q.l && cx - r < q.r && cy + r > q.t && cy - r < q.b);
    };
    if (!columns && last && last.actual !== null) {
        const lx = x(n - 1), ly = y(last.actual);
        if (p.labelLast) {
            // Above and below the point are preferred, left of it last; no free spot = no label (the value stays
            // in the tooltip and the mark's aria-label). Fix round 6, item 2: placed in the gap labels' solve below.
            // Fix round 6, item 2: then further above and below (three quarters and one and a half label heights out), so
            // the solve can move the label off a gap label's only free spot.
            // Fix round 7, finding 2: a spot whose em box would end past the svg's bottom edge is no spot: a descender ("kg",
            // "p", "y") lost its last pixel row there. Fix round 8, finding 3: judged by this label's measured extent at the
            // spot (the font's em box and the text's ink, whichever is larger), not a rounded-up .3 em, which dropped a
            // label whose whole em box fitted.
            const lastValue = axis.value(last.actual), vm = vmetrics(lastValue, font, true);
            const spots = ([[lx - 6, ly - 11], [lx - 6, ly + font + 7], [lx - 9, ly + font * .35], [lx - 6, ly - 11 - font * .75],
                [lx - 6, ly + font + 7 + font * .75], [lx - 6, ly - 11 - font * 1.5], [lx - 6, ly + font + 7 + font * 1.5]] as [number, number][])
                .filter(([, ay]) => !(ay - vm.ascent < 0 || ay > bottom + lineH * .2 || ay + vm.descent > height)).map(([ax, ay]) => [ax, ay, "end"] as SpotSpec);
            lastCandidate = { text: lastValue, spots,
                spec: { cls: "fg-last", color: p.ink, font, bold: true, anchor: "end", numeric: true, placer, bounds: [chartLeft, width], avoid } };
        }
        lastLabel = [p.color(last), lx, ly];
    }
    // Period axis: the last period always first, then every stride-th period back from it.
    // A short label (e.g. "MMM yyyy") is never cut to a stub: the cap is a third of the plot or half the
    // visual, whichever is wider; fewer labels are drawn instead (item 8 follow-up).
    const maxLabel = Math.max(30, Math.min(Math.max((chartRight - chartLeft) / 3, (width - 4) / 2), Math.max(...rows.map(r => measure(r.label, font)))));
    const stride = Math.max(1, Math.ceil((maxLabel + 10) / Math.max(1e-9, cell)));
    // Fix round 6, item 12: the baseline sits far enough up for the em box's descent (font * .3, as every label box), so a
    // large font's period label no longer runs up to 1 px past the svg's bottom edge.
    const periodY = height - Math.max(tight ? 4 : 6, Math.ceil(font * .3)), periods: [number, SVGTextElement][] = [];
    // Item 6 (fix round 4): the last period, then the first where it fits (native axes keep both ends), then
    // every stride-th back from the last; a label that would touch a placed one (1 px) is dropped.
    const order: number[] = [];
    for (let i = n - 1; periodAxis && i >= 0; i -= stride) order.push(i);
    if (periodAxis && n > 1 && order[order.length - 1] !== 0) order.splice(1, 0, 0);
    for (const i of order) {
        const el = label(svg, rows[i].label, x(i), periodY, { cls: "fg-period", color: p.muted, font, anchor: "middle", maxWidth: maxLabel, placer, bounds: [0, width] });
        if (el) periods.push([i, el]);
    }
    periods.sort((a, b) => a[0] - b[0]).forEach(([, el]) => svg.appendChild(el)); // placed by priority, kept in reading order
    if (!columns) {
        // Split the shaded polygon at a sign crossing; neither half inherits the wrong polarity.
        for (let i = 1; i < n; i++) {
            const a = rows[i - 1], b = rows[i];
            if (a.actual === null || a.forecast === null || b.actual === null || b.forecast === null) continue;
            const m = Math.max(Math.abs(a.actual), Math.abs(a.forecast), Math.abs(b.actual), Math.abs(b.forecast)) || 1;
            const da = a.actual / m - a.forecast / m, db = b.actual / m - b.forecast / m;
            const polygon = (points: number[][], row: GapRow) => node(svg, "polygon", {
                points: points.map(pt => pt.join(",")).join(" "), fill: p.color(row), "fill-opacity": p.hc ? 0 : connect ? .3 : p.shadeAlpha(row),
                stroke: p.hc ? p.color(row) : "none", "stroke-dasharray": p.hc ? "2 3" : "none", class: "fg-shade"
            });
            if (da * db < 0) {
                const t = Math.abs(da) / (Math.abs(da) + Math.abs(db));
                const cx = x(i - 1) + t * (x(i) - x(i - 1)), cy = y(a.actual) + t * (y(b.actual) - y(a.actual));
                polygon([[x(i - 1), y(a.actual)], [cx, cy], [x(i - 1), y(a.forecast)]], a);
                polygon([[cx, cy], [x(i), y(b.actual)], [x(i), y(b.forecast)]], b);
            } else polygon([[x(i - 1), y(a.actual)], [x(i), y(b.actual)], [x(i), y(b.forecast)], [x(i - 1), y(a.forecast)]], da === 0 ? b : a);
        }
        if (connect) rows.forEach((r, i) => {
            if (r.actual === null || r.forecast === null || r.actual === r.forecast) return;
            node(svg, "line", { x1: x(i), x2: x(i), y1: y(r.actual), y2: y(r.forecast), stroke: p.color(r), "stroke-width": 1.5, class: "fg-gap-tick" });
        });
        for (const key of ["forecast", "actual"] as const) {
            let path = "", open = false;
            rows.forEach((r, i) => {
                const value = r[key];
                if (value === null) { open = false; return; }
                path += `${open ? "L" : "M"}${x(i)},${y(value)} `; open = true;
            });
            node(svg, "path", { d: path, fill: "none", stroke: p[key], "stroke-width": key === "actual" ? 2 : 1.6,
                "stroke-dasharray": key === "forecast" ? "4 3" : "none", class: `fg-${key}-line` });
        }
    }
    const gapCandidates: GapCandidate[] = [];
    rows.forEach((r, i) => {
        const group = node(svg, "g");
        const left = columns ? x(i) - cell / 2 : x(i) - cell / 2;
        node(group, "rect", { x: Math.max(0, left), y: top - lane, width: Math.max(1, Math.min(cell, width - Math.max(0, left))),
            height: bottom - top + 2 * lane, fill: p.surface, "fill-opacity": 0, class: "fg-hit" });
        if (columns && r.gap !== null) {
            const yy = y(r.gap), zy = y(0);
            const hollow = p.hollowBelow && r.gap < 0;
            node(group, "rect", { x: x(i) - barWidth / 2, y: Math.min(yy, zy), width: barWidth, height: Math.max(1, Math.abs(zy - yy)),
                rx: barWidth > 6 ? 1.5 : 0, fill: hollow ? p.surface : p.color(r), "fill-opacity": p.hc || hollow ? 1 : .9,
                stroke: hollow ? p.color(r) : p.hc ? p.ink : "none", "stroke-width": hollow ? 1.5 : 1, class: "fg-bar" });
            // Fix round 5, item 6: a bar's value is a candidate at every size (it used to need the value lane, so a
            // small card labelled nothing). Beyond the bar's end (centred, then flush with either bar edge), then beside
            // the bar straddling its end, right then left, at every box position on the end in 1 px steps (the contact
            // sheet showed a bar running to the svg edge, with no room beyond it, left unlabelled while room stood
            // beside it). Each spot must clear every bar and stay 1 px inside the svg (columnGap), so a label wider than
            // its cell sits only where the neighbouring bars leave room. Beyond the end the box clears the bar by 1.2 px
            // (the bar test pads 1 px; the old baseline put a positive label's box 0.4 px into its bar).
            const end = r.gap >= 0 ? Math.min(yy, zy) : Math.max(yy, zy);
            const beyond = r.gap >= 0 ? end - font * .3 - 1.2 : end + font * .95 + 1.2;
            const spots: GapCandidate["spots"] = [[x(i), beyond, "middle"], [x(i) - barWidth / 2, beyond, "start"],
                [x(i) + barWidth / 2, beyond, "end"]];
            // Fix round 6, item 11: a label beside its bar stays attached to the bar end (a spot the svg edge would push
            // off the end is dropped, no longer clamped) and gets a short leader from the bar's side, so it never reads
            // as the neighbouring bar's label.
            const inside = (yb: number) => yb - font * .95 - 1.2 >= 0 && yb + font * .3 + 1.2 <= height;
            // The bar end stays within the label's own glyph height (its ink runs .8 em above the baseline, .2 below).
            const ybs: number[] = [];
            for (let yb = end - font * .2; yb <= end + font * .8; yb += 1) if (inside(yb)) ybs.push(yb);
            for (const yb of ybs) spots.push([x(i) + barWidth / 2 + 7, yb, "start", x(i) + barWidth / 2, end], [x(i) - barWidth / 2 - 7, yb, "end", x(i) - barWidth / 2, end]);
            // Last, flush against the bar's side at its end (2.5 px, no room for a leader): where a neighbouring bar
            // leaves no room for the leader, the label still reads as this bar's by touching its end.
            for (const yb of ybs) spots.push([x(i) + barWidth / 2 + 2.5, yb, "start"], [x(i) - barWidth / 2 - 2.5, yb, "end"]);
            gapCandidates.push({ i, gap: r.gap, text: axis.gap(r.gap), spots });
        }
        if (!columns && r.forecast !== null && isolated(i, "forecast")) node(group, "circle", { cx: x(i), cy: y(r.forecast), r: 3, fill: p.surface, stroke: p.forecast, "stroke-width": 1.6, class: "fg-forecast-dot" });
        if (!columns && r.actual !== null && (n <= (chartRight - chartLeft) / 3 || isolated(i, "actual"))) node(group, "circle", { cx: x(i), cy: y(r.actual), r: 2.5, fill: p.actual });
        // Item 4 (fix round 3): the highlighted last Actual dot lives inside its own row's bound group, so a
        // click, hover or context menu on it carries that row's identity. The last group is painted last.
        if (lastLabel && i === n - 1) node(group, "circle", { cx: lastLabel[1], cy: lastLabel[2], r: 4, fill: lastLabel[0], stroke: p.surface, "stroke-width": 1.5, class: "fg-last-dot" });
        bind(group, r);
    });
    // Item 6 (fix round 4): gap labels by Label density, the largest gaps first. Columns label each bar's end;
    // Lines label each period's gap beside its connector (right, left, above, below), clear of both lines, the
    // connectors, every marker and every label already placed (axis ticks, periods, the last-actual label).
    // Fix round 11, R2: Lines gap labels are candidates whether or not the period axis is drawn (since ed7a756 they were
    // built only with the axis, so the axis decided whether a Lines card printed any gap label at all).
    if (!columns) rows.forEach((r, i) => {
        if (r.gap === null || r.actual === null || r.forecast === null) return;
        const ya = y(r.actual), yf = y(r.forecast), mid = (ya + yf) / 2 + font * .35;
        // Fix round 5, item 4: side offsets that grow with the period spacing, as well as the fixed 6 px. With 6 px
        // alone, a growing card's lines (whose run beside the connector scales with the card) crossed a label that
        // fitted at a smaller size, so the larger card showed fewer labels. Nearest first; right side, then left.
        // (Capped at two label heights, so a label on a sparse series still sits by its own connector.)
        const offsets = [6, cell * .3, cell * .4, cell * .5].map(o => Math.min(o, font * 2)).filter((o, k, all) => o >= 6 && all.slice(0, k).every(q => Math.abs(q - o) >= 1));
        // Then above and below the connector; then, on a connector at least two labels tall, beside its upper and
        // lower quarters (a growing card lengthens connectors, so it gains places rather than losing them).
        const side = (yy: number): [number, number, "start" | "end"][] => [...offsets.map(o => [x(i) + o, yy, "start"] as [number, number, "start"]),
            ...offsets.map(o => [x(i) - o, yy, "end"] as [number, number, "end"])];
        const quarters = Math.abs(ya - yf) >= font * 2.5 ? [...side(ya + (yf - ya) * .25 + font * .35), ...side(ya + (yf - ya) * .75 + font * .35)] : [];
        // Above and below also step further out with the spacing, for the same reason as the side offsets.
        const lifts = [0, Math.min(cell * .3, font * .75), Math.min(cell * .6, font * 1.5)].filter((o, k, all) => k === 0 || o >= 2 && o - all[k - 1] >= 1);
        gapCandidates.push({ i, gap: r.gap, text: axis.gap(r.gap), spots: [...side(mid),
            ...lifts.flatMap(o => [[x(i), Math.min(ya, yf) - 7 - o, "middle"], [x(i), Math.max(ya, yf) + font * .95 + 5 + o, "middle"]] as [number, number, "middle"][]),
            ...quarters,
            // Fix round 6, item 2: last, beside the connector three quarters of a label height lower and higher, so a label
            // the last-actual label displaces from its middle spot still has a place by its own connector.
            ...side(mid + font * .75), ...side(mid - font * .75)] });
    });
    const widestGap = Math.max(0, ...gapCandidates.map(c => measure(c.text, font, true)));
    const quota = labelQuota(p.density, chartRight - chartLeft, widestGap, gapCandidates.length);
    const lineGap = (c: GapCandidate): LabelSpec => ({ cls: "fg-gaplabel", color: p.textColor(rows[c.i]), font, bold: true, numeric: true,
        placer, bounds: [chartLeft, chartRight], avoid: (b: Box) => b.t < 0 || avoid(b) });
    const barIndex = new XIndex<Box>();
    for (const o of bars) barIndex.add(o, o.l, o.r);
    const columnGap = (): LabelSpec => ({ cls: "fg-value", color: p.ink, font, bold: true, numeric: true, placer, bounds: [chartLeft - 2, width],
        avoid: (b: Box) => b.t < 0 || b.b > height || barIndex.some(b.l - 1, b.r + 1, o => Math.min(o.r, b.r + 1) - Math.max(o.l, b.l - 1) > 0 && Math.min(o.b, b.b + 1) - Math.max(o.t, b.t - 1) > 0) });
    // Fix round 6, item 4: arrangements stop at the labels density 100 would show (the same at every density, so a
    // lower density still shows the largest labels of a higher one).
    const ceiling = labelQuota(100, chartRight - chartLeft, widestGap, gapCandidates.length);
    const { gaps: placed, last: lastText } = placeGapLabels(svg, gapCandidates, quota, columns ? columnGap : lineGap, placer, lastCandidate, ceiling);
    if (lastText) lastText.setAttribute("data-row", String(n - 1));
    // Fix round 5, item 1: pointer targets for every data label, above all hit cells, each bound to the label's period.
    if (lastText) labelTarget(svg, lastText, n - 1, p.surface);
    for (const el of placed) labelTarget(svg, el, Number(el.getAttribute("data-row")), p.surface);
    return { gaps: placed.length, last: lastText ? 1 : 0, axis: periodAxis,
        // Without the axis both styles print at most the quota of the whole svg width.
        complete: placed.length >= labelQuota(p.density, width, widestGap, gapCandidates.length) && (!lastCandidate || !!lastText) };
}

export type CompleteOptions = Pick<PaintOptions, "width" | "height" | "font" | "hc" | "axis" | "percent" | "text" | "density" | "labelLast">;
/** Fix round 11, R3: true where a plot of this size is complete, so the summary may take its expanded form there. Rows:
 *  rowsComplete. Columns and Lines: the plot keeps its period axis and prints every gap label the density allows across
 *  the whole svg width and the last value (counted on a detached painting). */
export function plotComplete(style: string, rows: PaintedRow[], o: CompleteOptions): boolean {
    if (style === "rows") return rowsComplete(rows, o);
    const c = "#000000", p: PaintOptions = { ...o, style, ink: c, muted: c, surface: c, grid: c, forecast: c, actual: c, forecastText: c,
        hollowBelow: false, color: () => c, shadeAlpha: () => 1, textColor: () => c, bind: () => undefined };
    const first = paintPlot(document.createElement("div"), rows, p, true, () => undefined);
    return first.axis && first.complete;
}
/** Fix round 10, fix 3: true where a Rows plot of this size draws every row whole (no scroller) with its column headings,
 *  its scale and Miss (wherever Miss fits the width). The visual uses the expanded summary on a Rows card only where the
 *  plot it leaves is complete, so the summary's extra line never costs a row, a heading or a row value. */
export function rowsComplete(rows: PaintedRow[], p: Pick<PaintOptions, "width" | "height" | "font" | "axis" | "percent" | "text">): boolean {
    const q = rowsPlan(rows, p);
    return !q.scroll && q.headH > 0 && q.footH > 0 && (q.L.miss !== "none" || q.missW > q.total - 4);
}
/** Paint-free part of the Rows layout: columns, row height floor, strips and whether the body scrolls. */
function rowsPlan(rows: PaintedRow[], p: Pick<PaintOptions, "width" | "height" | "font" | "axis" | "percent" | "text">) {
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
    const L = layout(total, height);
    const rowMin = rowMinOf(L.twoLine, L.miss);
    // Item 5: at least one whole row before chrome. The column heads go first, then the scale footer; the
    // body is never taller than what is left, so nothing is clipped at the plot edge.
    // Fix round 6, item 3: the body starts ROW_GAP below the column heads (and ends ROW_GAP above the scale), never
    // under them; a scrolling body shows whole rows only, so no row text is cut by its clip at rest.
    const ROW_GAP = 2;
    let headH = lineH + 4, footH = lineH + 6;
    if (height - headH - footH - 2 * ROW_GAP < rowMin) headH = 0;
    if (height - headH - footH - (headH ? 2 : 1) * ROW_GAP < rowMin) footH = 0;
    const gaps = (headH ? ROW_GAP : 0) + (footH ? ROW_GAP : 0);
    const bodyH = Math.max(1, height - headH - footH - gaps);
    const scroll = n * rowMin > bodyH + .5;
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
        if (foot && tickLabels[k]) label(foot, tickLabels[k], sx(t), footH - Math.ceil(font * .32) - 1, { cls: "fg-tick", color: p.muted, font, anchor: "middle", placer, bounds: [0, w] })?.setAttribute("data-v", String(t));
    });
    // Fix round 6, item 3: the head's baseline clears the font's descent as the scale's does (a fixed 5 px left the
    // descent of a 24 px head flush with its strip's bottom edge, against the 1 px every label keeps inside its svg).
    const headY = headH - Math.ceil(font * .32) - 1;
    if (head) {
        if (L.showGap) label(head, p.text("gap"), L.gapR, headY, { cls: "fg-colhead", color: p.muted, font, anchor: "end" });
        if (L.miss !== "none") label(head, p.text("miss"), L.missR, headY, { cls: "fg-colhead", color: p.muted, font, anchor: "end" });
    }
    rows.forEach((r, i) => {
        const group = node(svg, "g", { transform: `translate(0,${i * rowH})` });
        node(group, "rect", { width: w, height: rowH, fill: p.surface, "fill-opacity": 0, class: "fg-hit" });
        label(group, r.label, 0, base, { cls: "fg-label", color: p.ink, font, maxWidth: L.labelW });
        if (L.showGap) label(group, gapText[i], L.gapR, base, { cls: "fg-gap", color: r.gap === null ? p.muted : p.textColor(r), font, anchor: "end" });
        if (L.miss !== "none") label(group, missText[i], L.missR, missY, { cls: "fg-miss", color: p.ink, font, bold: true, anchor: "end" });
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
