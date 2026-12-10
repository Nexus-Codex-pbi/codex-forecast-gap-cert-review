"use strict";

// ─── Codex chart kit (card #1184, 2026-12-10): shared by Annotated Trend and Forecast Gap ───────────
//
// Canonical copy: _shared/charts/chartKit.ts. Each visual vendors it byte-identical as src/shared/chartKit.ts
// (hand-copied; a test in each repo fails when its copy differs from the canonical one).
//
// Lifted verbatim from Annotated Trend's layout.ts (text fitting, leader labels, numbered pins: their comments keep
// their fix-round history), plus the drawing helpers both visuals share: band spans (Forecast Gap shift bands, Annotated
// Trend shade between events), area fill under a line, and the line and gridline dash names.

export type Measure = (text: string) => number;
export interface Rect { x: number; y: number; w: number; h: number; }

// ─── Text fitting ───────────────────────────────────────────────────────────────────────────

/** User-perceived characters, so an ellipsis never splits an emoji, a flag or a combining mark. */
// Fix round 9 (R3): one segmenter for the module (it holds no text; constructing one per call was
// 12.6% of the 10,000-note leader update in round 8's profile).
let segmenter: { segment(s: string): Iterable<{ segment: string }> } | null | undefined;
// ...and each text is split once per update (the visual empties this at every update, so nothing
// survives a data, settings or size change). Callers never modify the returned array.
const graphemeMemo = new Map<string, string[]>();
export function resetTextCaches(): void { graphemeMemo.clear(); truncMemo.clear(); }
export function graphemes(s: string): string[] {
    const hit = graphemeMemo.get(s);
    if (hit) return hit;
    const g = splitGraphemes(s);
    graphemeMemo.set(s, g);
    return g;
}
function splitGraphemes(s: string): string[] {
    if (segmenter === undefined) {
        const Seg = (Intl as unknown as { Segmenter?: new (l?: string, o?: { granularity: string }) => { segment(s: string): Iterable<{ segment: string }> } }).Segmenter;
        segmenter = Seg ? new Seg(undefined, { granularity: "grapheme" }) : null;
    }
    if (segmenter) return Array.from(segmenter.segment(s), x => x.segment);
    return Array.from(s);
}

export const ELLIPSIS = "…";

// Fix round 9 (R3): a text truncated to a width once per update (the leader search re-arranges the
// kept set for every new note and truncated the same caption to the same room each time). Emptied
// with the grapheme memo at every update.
const truncMemo = new Map<Measure, Map<string, { text: string; truncated: boolean }>>();
export function truncateToWidth(s: string, maxW: number, measure: Measure): { text: string; truncated: boolean } {
    let byM = truncMemo.get(measure);
    if (!byM) { byM = new Map(); truncMemo.set(measure, byM); }
    const key = maxW + "\u0000" + s;
    const hit = byM.get(key);
    if (hit) return { text: hit.text, truncated: hit.truncated };
    const r = truncateOnce(s, maxW, measure);
    byM.set(key, r);
    return { text: r.text, truncated: r.truncated };
}
function truncateOnce(s: string, maxW: number, measure: Measure): { text: string; truncated: boolean } {
    if (measure(s) <= maxW) return { text: s, truncated: false };
    const g = graphemes(s);
    let lo = 0, hi = g.length;
    while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (measure(g.slice(0, mid).join("").trimEnd() + ELLIPSIS) <= maxW) lo = mid; else hi = mid - 1;
    }
    if (lo === 0) return { text: measure(ELLIPSIS) <= maxW ? ELLIPSIS : "", truncated: true };
    return { text: g.slice(0, lo).join("").trimEnd() + ELLIPSIS, truncated: true };
}

/** Greedy word wrap into at most `maxLines`; a word wider than the line breaks by grapheme
 *  (CJK has no spaces); text left over truncates the last line with an ellipsis. */
export function wrapLines(s: string, maxW: number, maxLines: number, measure: Measure): { lines: string[]; truncated: boolean } {
    const words = s.split(/\s+/).filter(Boolean);
    const lines: string[] = [];
    let cur = "";
    let i = 0;
    const pushPiece = (piece: string) => { lines.push(piece); };
    while (i < words.length && lines.length < maxLines) {
        const w = words[i];
        const trial = cur ? cur + " " + w : w;
        if (measure(trial) <= maxW) { cur = trial; i++; continue; }
        if (cur) { pushPiece(cur); cur = ""; continue; }
        // a single word wider than the line: take as many graphemes as fit
        const g = graphemes(w);
        let k = 0;
        while (k < g.length && measure(g.slice(0, k + 1).join("")) <= maxW) k++;
        if (k === 0) k = 1;
        pushPiece(g.slice(0, k).join(""));
        words[i] = g.slice(k).join("");
        if (!words[i]) i++;
    }
    if (cur && lines.length < maxLines) { lines.push(cur); cur = ""; }
    const rest = cur || i < words.length;
    if (!rest) return { lines, truncated: false };
    // Text is left over: the last line carries as much of it as fits, then an ellipsis. The joined
    // tail is always wider than the line (its first word did not fit), so truncation applies.
    const tail = [lines[lines.length - 1], cur, ...words.slice(i)].filter(Boolean).join(" ");
    lines[lines.length - 1] = truncateToWidth(tail, maxW, measure).text;
    return { lines, truncated: true };
}

// ─── A: leader-line labels ──────────────────────────────────────────────────────────────────

export const LEADER = { gap: 6, pad: 10, clear: 3, minCaption: 36 };

/** minRow (fix round 7, M4): the first label row from which this note's leader passes over no
 *  other note's marker (rows count down from the top; a lower row is a shorter leader). */
export interface LeaderNote { id: number; x: number; date: string; caption: string; minRow?: number; }
export interface LeaderPlaced {
    id: number; row: number; anchor: "end" | "start";
    left: number; right: number; x: number;
    date: string; caption: string; truncated: boolean;
}

/** Rows of labels above the plot, row 0 on top. A label sits on one side of its own leader
 *  ("end": right edge `gap` px left of the leader; "start": the mirror). A leader occupies its x
 *  from its own row down to the plot, so: a label may not contain (± clear) the x of any leader
 *  whose row is at or above the label's row, and a leader may not pass through any label at or
 *  below its row. Labels in one row keep `pad` px apart.
 *
 *  WHICH notes get a label is decided in priority order: a note is KEPT when the kept set plus it
 *  still lays out; otherwise it overflows and the kept set is unchanged. WHERE the kept set goes
 *  is decided by `arrangeLeaders`: rightmost leader first, each into the top-most row and side
 *  that is legal, so labels step down-and-left beside their leaders (the drawn look A). In that
 *  arrangement each label first tries its full caption in every row and side, then (only if no
 *  full position exists) a caption truncated to the room on that side up to the nearest blocking
 *  leader or label, never under `minCaption`.
 *  At most `maxTries` notes are tried; the rest overflow (bounds the cost at the row limit). */
export function placeLeaders(
    notes: LeaderNote[], band: { left: number; right: number; rows: number },
    measureDate: Measure, measureCaption: Measure, opts = LEADER, maxTries = 120,
    /** Fix round 6 item 3 (the visual's size guard): the row and side a smaller size gave each
     *  note; a hinted note tries that place first (full caption, then truncated), then the usual
     *  search. Every rule is unchanged. */
    hint?: Map<number, { row: number; anchor: "end" | "start" }>,
    /** Fix round 10 (R7): the notes kept are the longest PREFIX of `notes` that lays out: the first
     *  note that cannot be placed ends it, and every later note overflows (no later note is placed
     *  ahead of a dropped one). */
    prefix = false,
): { placed: LeaderPlaced[]; overflow: number[] } {
    let kept: LeaderNote[] = [];
    let placed: LeaderPlaced[] = [];
    const overflow: number[] = [];
    let tries = 0, stopped = false;
    for (const n of notes) {
        if (stopped || band.rows <= 0 || tries >= maxTries || (n.minRow ?? 0) >= band.rows) { overflow.push(n.id); stopped = prefix; continue; }
        tries++;
        const trial = arrangeLeaders(kept.concat([n]), band, measureDate, measureCaption, opts, hint);
        if (trial) { kept = kept.concat([n]); placed = trial; } else { overflow.push(n.id); stopped = prefix; }
    }
    // Fix round 10 (R7a item 2): the prefix is the LARGEST k whose first k notes the layout places
    // all of, each k laid out from scratch, not the first k whose addition fails: the layout runs
    // right to left, so adding a note can unblock one before it. Searched downward from the longest
    // prefix the hard limits allow (the try budget, a note whose shortest label needs a row the
    // band lacks); the first k that lays out wins.
    if (prefix && stopped && band.rows > 0) {
        let lim = kept.length;
        while (lim < notes.length && lim < maxTries && (notes[lim].minRow ?? 0) < band.rows) lim++;
        for (let k = lim; k > kept.length + 1; k--) {
            const trial = arrangeLeaders(notes.slice(0, k), band, measureDate, measureCaption, opts, hint);
            if (trial) {
                kept = notes.slice(0, k); placed = trial;
                const ids = new Set(kept.map(m => m.id));
                return { placed, overflow: notes.filter(m => !ids.has(m.id)).map(m => m.id) };
            }
        }
    }
    return { placed, overflow };
}

/** Lay out a whole set (see placeLeaders), or null when any member has no legal position. */
export function arrangeLeaders(
    notes: LeaderNote[], band: { left: number; right: number; rows: number },
    measureDate: Measure, measureCaption: Measure, opts = LEADER,
    hint?: Map<number, { row: number; anchor: "end" | "start" }>,
): LeaderPlaced[] | null {
    const placed: LeaderPlaced[] = [];
    const ok = (row: number, left: number, right: number, x: number): boolean => {
        if (left < band.left - 0.01 || right > band.right + 0.01) return false;
        for (const p of placed) {
            if (p.row === row && !(right + opts.pad <= p.left || left >= p.right + opts.pad)) return false;
            if (p.row <= row && p.x >= left - opts.clear && p.x <= right + opts.clear) return false;
            if (p.row >= row && x >= p.left - opts.clear && x <= p.right + opts.clear) return false;
        }
        return true;
    };
    const order = notes.slice().sort((a, b) => b.x - a.x || a.id - b.id);
    for (const n of order) {
        const dw = n.date ? measureDate(n.date) : 0;
        const cw = n.caption ? measureCaption(n.caption) : 0;
        let done: LeaderPlaced | null = null;
        const want = hint?.get(n.id);
        const tries: [number, number, "end" | "start"][] = [];
        if (want && want.row < band.rows) for (let pass = 0; pass < 2; pass++) tries.push([pass, want.row, want.anchor]);
        for (let pass = 0; pass < 2; pass++) for (let row = 0; row < band.rows; row++) for (const anchor of ["end", "start"] as const) tries.push([pass, row, anchor]);
        for (const [pass, row, anchor] of tries) {
            if (done) break;
            if (row < (n.minRow ?? 0)) continue;
            let caption = n.caption, truncated = false, w = dw + cw;
            const edge = anchor === "end" ? n.x - opts.gap : n.x + opts.gap;
            const room = anchor === "end" ? edge - band.left : band.right - edge;
            if (pass === 0 && w > room) continue;
            if (pass === 1) {
                // Truncate only when the full caption has no legal place on this side. The room
                // ends at the nearest blocker in this row on this side (a leader at or above the
                // row, less `clear`; a label in the row, less `pad`), else at the band edge, so a
                // truncated caption fits before it instead of overflowing (degradation step 2).
                let lim = anchor === "end" ? band.left : band.right;
                for (const p of placed) {
                    if (anchor === "end") {
                        if (p.row <= row && p.x < edge) lim = Math.max(lim, p.x + opts.clear + 0.01);
                        if (p.row === row && p.right <= edge) lim = Math.max(lim, p.right + opts.pad);
                    } else {
                        if (p.row <= row && p.x > edge) lim = Math.min(lim, p.x - opts.clear - 0.01);
                        if (p.row === row && p.left >= edge) lim = Math.min(lim, p.left - opts.pad);
                    }
                }
                const roomHere = anchor === "end" ? edge - lim : lim - edge;
                const capRoom = roomHere - dw;
                if (w <= roomHere || !n.caption || capRoom < opts.minCaption) continue;
                const t = truncateToWidth(n.caption, capRoom, measureCaption);
                caption = t.text; truncated = t.truncated; w = dw + measureCaption(caption);
            }
            const left = anchor === "end" ? edge - w : edge;
            const right = anchor === "end" ? edge : edge + w;
            if (ok(row, left, right, n.x)) { done = { id: n.id, row, anchor, left, right, x: n.x, date: n.date, caption, truncated }; break; }
        }
        if (!done) return null;
        placed.push(done);
    }
    return placed;
}

// ─── Index search ─────────────────────────────────────────────────────────────────────────

/** First index with xs[i] >= x (xs ascending). */
export function lowerBound(xs: number[], x: number): number {
    let lo = 0, hi = xs.length;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (xs[mid] < x) lo = mid + 1; else hi = mid; }
    return lo;
}

// ─── C: numbered pins ───────────────────────────────────────────────────────────────────────

export const PINS = { r: 8, stem: 6, levelStep: 18, gap: 1, columnClear: 2 };

export interface PinNote { id: number; x: number; top: number; }
export interface PinPlaced { id: number; cx: number; cy: number; level: number; top: number;
    /** The point's x (the stem's x); differs from cx only at a drawing edge (round 6 item 1). */
    x: number; }

/** `tops[i]`: the highest y the column i occupies (min of its top and the zero line), or null
 *  for no column. A pin sits above its own column at the first level whose circle clears every
 *  column within reach, the plot top, every placed pin and every placed stem, and whose own
 *  stem passes through no placed pin; levels climb until the plot top (no fixed count). At most
 *  `capacity` pins (the key's rows). */
export function placePins(
    notes: PinNote[], plot: Rect, columns: { xs: number[]; tops: (number | null)[]; band: number },
    capacity: number, opts = PINS,
    /** Fix round 6 item 1: the drawing's horizontal extent. A pin's centre stays at least
     *  r + 1 px inside it (with Content padding 0 a pin over the last point was half drawn);
     *  its stem stays on the point. Omitted: no clamp. */
    bounds?: { left: number; right: number },
    /** Fix round 10 (R7): keep the longest prefix of `notes` that places (see placeLeaders). */
    prefix = false,
): { placed: PinPlaced[]; overflow: number[] } {
    const placed: PinPlaced[] = [];
    const overflow: number[] = [];
    const reach = opts.r + Math.max(0.5, columns.band / 2);
    const minTopNear = (x: number, x2 = x) => {
        let m = Infinity;
        for (let i = lowerBound(columns.xs, Math.min(x, x2) - reach); i < columns.xs.length && columns.xs[i] <= Math.max(x, x2) + reach; i++) {
            const t = columns.tops[i];
            if (t !== null && t < m) m = t;
        }
        return m;
    };
    let stopped = false;
    for (const n of notes) {
        if (stopped || placed.length >= capacity) { overflow.push(n.id); stopped = prefix; continue; }
        let done: PinPlaced | null = null;
        const inset = opts.r + 1;
        const cx = bounds && bounds.right - bounds.left >= 2 * inset ? Math.max(bounds.left + inset, Math.min(bounds.right - inset, n.x)) : n.x;
        const near = minTopNear(n.x, cx);
        // Levels climb in levelStep until the circle would leave the plot top: a stem may grow as
        // tall as the plot (F5), so a dip between tall columns keeps its pin as the visual grows.
        // Round 5 item 2: the first level sits just clear of the tallest column within reach (not
        // a whole levelStep above its own): rev52 at 440x300 lost a pin that missed by 0.2 px,
        // whose next level left the plot, while 360x240 placed it (a larger visual, fewer pins).
        const base = Math.min(n.top - opts.r - opts.stem, near - opts.r - opts.columnClear);
        for (let level = 0; !done; level++) {
            const cy = base - level * opts.levelStep;
            if (!(cy - opts.r >= plot.y - 0.01)) break;   // written so a NaN top also stops the climb
            if (cy + opts.r + opts.columnClear > near + 0.01) continue;
            let clash = false;
            for (const q of placed) {
                if (Math.hypot(q.cx - cx, q.cy - cy) < 2 * opts.r + opts.gap) { clash = true; break; }
                if (Math.abs(q.cx - n.x) < opts.r + opts.gap && q.cy > cy && q.cy < n.top) { clash = true; break; }   // my stem through q
                if (Math.abs(q.x - cx) < opts.r + opts.gap && cy > q.cy && cy < q.top) { clash = true; break; }       // q's stem through me
            }
            if (!clash) done = { id: n.id, cx, cy, level, top: n.top, x: n.x };
        }
        if (done) placed.push(done); else { overflow.push(n.id); stopped = prefix; }
    }
    return { placed, overflow };
}

// ─── Drawing helpers (card #1184) ──────────────────────────────────────────────────────────────

const SVG_NS = "http://www.w3.org/2000/svg";
function el(parent: Element, tag: string, attrs: Record<string, string | number>): SVGElement {
    const e = (parent.ownerDocument as Document).createElementNS(SVG_NS, tag) as SVGElement;
    for (const k in attrs) e.setAttribute(k, String(attrs[k]));
    parent.appendChild(e);
    return e;
}

/** The pane's line style names to an SVG dash array ("none" draws solid). */
export const LINE_DASH: Record<string, string> = { solid: "none", dashed: "4 3", dotted: "1.5 3" };
export const GRID_DASH: Record<string, string> = { solid: "none", dashed: "2 4", dotted: "1 3" };
export function dashOf(map: Record<string, string>, name: string, fallback: string): string { return map[name] ?? fallback; }

/** Transparency 0..100 (the pane's slider) to an opacity, rounded so 80 gives 0.2, not 0.19999999999999996. */
export function opacityOf(transparency: number): number { return Math.round(1000 - transparency * 10) / 1000; }

/** A shaded vertical span of the plot, x0..x1 in px. */
export interface BandSpan { x0: number; x1: number; color: string; opacity: number; key: string; label?: string; }

/** Spans between consecutive cut points. `cuts` are px positions ascending; span k runs cuts[k]..cuts[k+1] and the
 *  last runs to `right`. `colorOf(k)` gives the colour; a span narrower than 0.5 px is skipped. */
export function bandSpans(cuts: number[], right: number, colorOf: (k: number) => { color: string; key: string; label?: string }, opacity: number): BandSpan[] {
    const out: BandSpan[] = [];
    for (let k = 0; k < cuts.length; k++) {
        const x0 = cuts[k], x1 = k + 1 < cuts.length ? cuts[k + 1] : right;
        if (!(x1 - x0 >= 0.5)) continue;
        const c = colorOf(k);
        out.push({ x0, x1, color: c.color, opacity, key: c.key, label: c.label });
    }
    return out;
}

/** Draw band spans as rects from top to bottom into `parent` (call it before gridlines and lines so they stay on top).
 *  Opacity 0 or below draws nothing. Each rect carries `cls` and `data-band` (its key). */
export function drawBands(parent: Element, spans: BandSpan[], top: number, bottom: number, cls: string): SVGElement[] {
    const out: SVGElement[] = [];
    for (const b of spans) {
        if (b.opacity <= 0) continue;
        const r = el(parent, "rect", { x: b.x0, y: top, width: b.x1 - b.x0, height: Math.max(0, bottom - top), fill: b.color, "fill-opacity": b.opacity, class: cls, "data-band": b.key });
        if (b.label) el(r, "title", {}).textContent = b.label;
        out.push(r);
    }
    return out;
}

/** Area fill under a line: one closed polygon per unbroken run of points (px), down to `base` (px). With `gradient` the
 *  fill fades from full strength at `gradTop` (the plot top) to clear at the base. Opacity 0 or below draws nothing. */
export interface AreaFill { color: string; opacity: number; gradient: boolean; }
export function drawArea(parent: Element, runs: [number, number][][], base: number, fill: AreaFill, cls: string, gradientId: string, gradTop: number): SVGElement[] {
    const out: SVGElement[] = [];
    if (fill.opacity <= 0) return out;
    let paint = fill.color;
    if (fill.gradient) {
        const g = el(el(parent, "defs", {}), "linearGradient", { id: gradientId, gradientUnits: "userSpaceOnUse", x1: 0, x2: 0, y1: gradTop, y2: base });
        el(g, "stop", { offset: 0, "stop-color": fill.color, "stop-opacity": 1 });
        // Review fix (card #1184 G6): the gradient keeps 15% at the baseline so the fill still reads over shaded bands.
        el(g, "stop", { offset: 1, "stop-color": fill.color, "stop-opacity": 0.15 });
        paint = `url(#${gradientId})`;
    }
    for (const run of runs) {
        if (!run.length) continue;
        const pts = [...run.map(([x, y]) => `${x},${y}`), `${run[run.length - 1][0]},${base}`, `${run[0][0]},${base}`].join(" ");
        out.push(el(parent, "polygon", { points: pts, fill: paint, "fill-opacity": fill.opacity, class: cls }));
    }
    return out;
}
