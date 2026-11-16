import { GapRow } from "./model";
export interface PaintedRow extends GapRow { label: string }
export interface PaintOptions {
    width: number; height: number; font: number; style: string; hc: boolean;
    ink: string; surface: string; forecast: string; actual: string; grid: string;
    labelLast: boolean; color: (r: GapRow) => string;
    number: (v: number | null, percent?: boolean) => string;
    text: (key: string) => string;
    bind: (node: SVGElement, row: PaintedRow) => void;
}
const NS = "http://www.w3.org/2000/svg";
function node<K extends keyof SVGElementTagNameMap>(parent: Element, tag: K, attrs: Record<string, string | number> = {}): SVGElementTagNameMap[K] {
    const el = document.createElementNS(NS, tag);
    for (const [name, value] of Object.entries(attrs)) el.setAttribute(name, String(value));
    parent.appendChild(el); return el;
}
const canvas = document.createElement("canvas");
const ctx = canvas.getContext("2d");
function fit(text: string, width: number, font: number): string {
    if (!ctx) return text;
    ctx.font = `${font}px "Segoe UI", sans-serif`;
    if (ctx.measureText(text).width <= width) return text;
    let output = text;
    while (output && ctx.measureText(output + "\u2026").width > width) output = output.slice(0, -1);
    return output ? output + "\u2026" : "";
}
function text(parent: Element, value: string, x: number, y: number, width: number, p: PaintOptions, anchor = "start", color = p.ink): SVGTextElement {
    const el = node(parent, "text", { x, y, fill: color, "font-size": p.font, "text-anchor": anchor });
    el.textContent = fit(value, Math.max(0, width), p.font);
    node(el, "title").textContent = value;
    return el;
}
export function paint(parent: HTMLElement, rows: PaintedRow[], p: PaintOptions): void {
    const width = Math.max(80, p.width);
    const compact = width >= 400;
    const rowHeight = compact ? Math.max(28, p.font * 2.2) : Math.max(70, p.font * 5);
    const height = p.style === "rows" ? rows.length * rowHeight + (compact ? 48 : 0) : Math.max(170, p.height);
    const svg = node(parent, "svg", { width, height, role: "group", "aria-label": p.text("accessible") });
    const vals = rows.flatMap(r => p.style === "columns" ? [r.gap] : [r.actual, r.forecast]).filter((n): n is number => n !== null);
    const magnitude = vals.reduce((m, n) => Math.max(m, Math.abs(n)), 0) || 1;
    const normalized = vals.map(v => v / magnitude);
    const min = Math.min(0, ...normalized), max = Math.max(0, ...normalized);
    const span = max - min || 1;
    const scale = (v: number, start: number, end: number) => start + ((v / magnitude - min) / span) * (end - start);
    const chartLeft = p.style === "rows" ? 12 : 56, chartRight = width - 12, top = 28, bottom = height - p.font * 3 - 20;
    const y = (v: number) => scale(v, bottom, top);
    const x = (i: number) => p.style === "columns" ? chartLeft + (i + .5) / rows.length * (chartRight - chartLeft) :
        rows.length < 2 ? (chartLeft + chartRight) / 2 : chartLeft + i / (rows.length - 1) * (chartRight - chartLeft);
    if (p.style === "rows") {
        const start = compact ? Math.min(90, width * .18) : chartLeft;
        const end = compact ? width - 160 : chartRight;
        if (compact) {
            text(svg, p.text("gap"), width - 85, p.font, 65, p, "end");
            text(svg, p.text("miss"), width, p.font, 75, p, "end");
            [min, max].forEach(n => {
                const xx = scale(n * magnitude, start, end);
                node(svg, "line", { x1: xx, x2: xx, y1: 22, y2: height - 24, stroke: p.grid, "stroke-dasharray": "2 4" });
                text(svg, p.number(n * magnitude), xx, height - 6, 65, p, "middle");
            });
        }
        rows.forEach((r, i) => {
            const group = node(svg, "g", { transform: `translate(0,${i * rowHeight + (compact ? 24 : 0)})` });
            node(group, "rect", { width, height: rowHeight - 2, fill: p.surface, "fill-opacity": 0 });
            text(group, r.label, 0, p.font + 2, compact ? start - 8 : width * .46, p);
            const gap = `${p.text("gap")} ${p.number(r.gap)}`;
            text(group, compact ? p.number(r.gap) : gap, compact ? width - 85 : width, p.font + 2, compact ? 65 : width * .50, p, "end", p.color(r));
            const axisY = compact ? p.font - 2 : p.font * 2.4;
            node(group, "line", { x1: start, x2: end, y1: axisY, y2: axisY, stroke: p.grid, "stroke-dasharray": "2 4" });
            if (r.actual !== null && r.forecast !== null) {
                const xa = scale(r.actual, start, end), xf = scale(r.forecast, start, end);
                node(group, "line", { x1: xa, x2: xf, y1: axisY, y2: axisY, stroke: p.color(r), "stroke-width": 3 });
                node(group, "circle", { cx: xf, cy: axisY, r: 4, fill: p.surface, stroke: p.forecast, "stroke-width": 2 });
                node(group, "circle", { cx: xa, cy: axisY, r: 3, fill: p.color(r) });
            }
            text(group, compact ? p.number(r.ape, true) : `${p.text("ape")} ${p.number(r.ape, true)}`,
                width, compact ? p.font + 2 : rowHeight - 10, compact ? 75 : width, p, "end");
            p.bind(group, r);
        });
        return;
    }
    [...new Set([min, 0, max])].forEach(n => {
        const yy = scale(n * magnitude, bottom, top);
        node(svg, "line", { x1: chartLeft, x2: chartRight, y1: yy, y2: yy, stroke: p.grid, "stroke-dasharray": "2 4" });
        text(svg, p.number(n * magnitude), chartLeft - 8, yy + p.font / 3, chartLeft - 10, p, "end");
    });
    node(svg, "line", { x1: chartLeft, x2: chartRight, y1: y(0), y2: y(0), stroke: p.grid });
    const stride = Math.max(1, Math.ceil(rows.length / Math.max(1, Math.floor((chartRight - chartLeft) / 85))));
    const labelWidth = Math.min(65, (chartRight - chartLeft) * stride / Math.max(1, rows.length) * .65);
    rows.forEach((r, i) => {
        if (i % stride === 0) text(svg, r.label, x(i), height - 9, labelWidth, p, i === 0 ? "start" : i === rows.length - 1 ? "end" : "middle");
    });
    if (p.style === "lines") {
        // Split the shaded polygon at a sign crossing; neither half inherits the wrong polarity.
        for (let i = 1; i < rows.length; i++) {
            const a = rows[i - 1], b = rows[i];
            if (a.actual === null || a.forecast === null || b.actual === null || b.forecast === null) continue;
            const da = a.actual / magnitude - a.forecast / magnitude;
            const db = b.actual / magnitude - b.forecast / magnitude;
            const polygon = (points: number[][], color: string) => node(svg, "polygon", {
                points: points.map(pt => pt.join(",")).join(" "), fill: color, "fill-opacity": p.hc ? 0 : .18,
                stroke: p.hc ? color : "none", "stroke-dasharray": p.hc ? "2 3" : "none"
            });
            if (da * db < 0) {
                const t = Math.abs(da) / (Math.abs(da) + Math.abs(db));
                const cx = x(i - 1) + t * (x(i) - x(i - 1)), cy = y(a.actual) + t * (y(b.actual) - y(a.actual));
                polygon([[x(i - 1), y(a.actual)], [cx, cy], [x(i - 1), y(a.forecast)]], p.color(a));
                polygon([[cx, cy], [x(i), y(b.actual)], [x(i), y(b.forecast)]], p.color(b));
            } else polygon([[x(i - 1), y(a.actual)], [x(i), y(b.actual)], [x(i), y(b.forecast)], [x(i - 1), y(a.forecast)]], p.color(da === 0 ? b : a));
        }
        for (const key of ["actual", "forecast"] as const) {
            let path = "", open = false;
            rows.forEach((r, i) => {
                const value = r[key];
                if (value === null) { open = false; return; }
                path += `${open ? "L" : "M"}${x(i)},${y(value)} `; open = true;
            });
            node(svg, "path", { d: path, fill: "none", stroke: p[key], "stroke-width": 2,
                "stroke-dasharray": key === "forecast" ? "5 4" : "none" });
        }
    }
    rows.forEach((r, i) => {
        const group = node(svg, "g");
        if (p.style === "columns" && r.gap !== null) {
            const barWidth = Math.max(.5, (chartRight - chartLeft) / Math.max(1, rows.length) * .65);
            const yy = y(r.gap), zy = y(0);
            node(group, "rect", { x: x(i) - barWidth / 2, y: Math.min(yy, zy), width: barWidth,
                height: Math.max(1, Math.abs(zy - yy)), fill: p.color(r), stroke: p.hc ? p.ink : "none" });
            if (rows.length <= Math.floor((chartRight - chartLeft) / 60)) text(group, p.number(r.gap), x(i), r.gap >= 0 ? yy - 6 : yy + p.font + 4, 58, p, "middle", p.ink);
        }
        if (p.style === "lines" && r.actual !== null) node(group, "circle", { cx: x(i), cy: y(r.actual), r: 2.5, fill: p.actual });
        const cell = (chartRight - chartLeft) / Math.max(1, rows.length - (p.style === "columns" ? 0 : 1));
        node(group, "rect", { x: Math.max(0, x(i) - cell / 2), y: top - 10, width: Math.min(cell, width - Math.max(0, x(i) - cell / 2)),
            height: bottom - top + 20, fill: p.surface, "fill-opacity": 0 });
        p.bind(group, r);
    });
    const last = rows[rows.length - 1];
    if (p.style === "lines" && p.labelLast && last?.actual !== null && last?.actual !== undefined) {
        text(svg, p.number(last.actual), width - 12, Math.max(p.font + 2, y(last.actual) - 8), width / 2, p, "end");
    }
}
