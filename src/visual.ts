import powerbi from "powerbi-visuals-api";
import "./../style/visual.less";
import { Settings, bound } from "./settings";
import { PaneFormattingService } from "./paneLayout";
import { compute, GapRow } from "./model";
import { paint, plotNeeds, plotComplete, plotCounts, PaintedRow, PaintOptions, ChartOpts, MarkerMode } from "./renderers";
import { Formatters, NumberFormat, modelNumber, chooseUnits, decimalsFor, percentFn, percentOneDecimal, dateFn, tickTexts } from "./format";
import { LicenseGate } from "./shared/licensing";
import { resolveCodexTheme, neonFilter, backgroundColorIsUnset, forcedInk, neonColorFor, flareHexFor } from "./shared/codexThemeSettings";
import { hueKeptInk, cssHex, keepName } from "./textInk";
import { toRgba, surfaceTone, contrastRatio, contrastInk, mutedInk } from "./shared/colorHelpers";
import { mix } from "./shared/designTokens";
import { makeCornerBrackets, CardSignatureHandle } from "./shared/cardSignature";
import { applyCardSignature } from "./shared/cardSignatureSettings";
import { applyBorder } from "./shared/borderSettings";
import IVisual = powerbi.extensibility.visual.IVisual;
import IVisualHost = powerbi.extensibility.visual.IVisualHost;
import VisualUpdateOptions = powerbi.extensibility.visual.VisualUpdateOptions;
import VisualConstructorOptions = powerbi.extensibility.visual.VisualConstructorOptions;
import ISelectionId = powerbi.visuals.ISelectionId;
import VisualTooltipDataItem = powerbi.extensibility.VisualTooltipDataItem;

type ColorKey = "actualColor" | "forecastColor" | "positiveColor" | "negativeColor" | "neutralColor";
interface Mark { node: SVGElement; id: ISelectionId; row: PaintedRow }
const SVG_NS = "http://www.w3.org/2000/svg";
let glowInstances = 0; // own-colour neon glow filter ids (cert: no Math.random)
/** Fix round 14, F5 (owner, 2026-11-21): ctrl, cmd or shift adds to the selection, as in Power BI's own visuals. */
const multi = (e: MouseEvent | KeyboardEvent) => e.ctrlKey || e.metaKey || e.shiftKey;
/** Fix round 7, finding 1: every header text the fit keeps whole (the plot's own text is paint's). */
const FIT_TEXT = ".fg-title, .fg-notice, .fg-notice-marker, .fg-lead-value, .fg-bias, .fg-above, .fg-metric-label, .fg-metric-value, .fg-key-text";

/** The faintest blend of ink into the surface that still separates from it (chrome >= 1.5:1). */
function chromeOn(ink: string, surface: string): string {
    for (let t = .2; t <= 1.0001; t += .05) { const c = mix(surface, ink, t); if (contrastRatio(c, surface) >= 1.5) return c; }
    return ink;
}

/** Desktop fix round 1, fix 2: how far (px) outside a drawn point or bar a click still picks it. */
const PICK_SLOP = 4;

export class Visual implements IVisual {
    private root: HTMLElement;
    private host: IVisualHost;
    private settings = new Settings();
    private service: PaneFormattingService;
    private gate: LicenseGate;
    private selection: powerbi.extensibility.ISelectionManager;
    private loc: powerbi.extensibility.ILocalizationManager;
    private last?: VisualUpdateOptions;
    private destroyed = false;
    /** Card #1184 (G3): cross-highlight from another visual (supportsHighlight). Per mark, true = not highlighted. */
    private hlDim: boolean[] | null = null;
    private tooltipOpen = false;
    private hovered = -1;
    private focusIndex = 0;
    private cleanup: (() => void)[] = [];
    private marks: Mark[] = [];
    // Per-instance id for the own-colour neon glow filter, so two Forecast Gaps on one page never share a filter.
    private readonly glowId = String(++glowInstances);
    private tooltipFor: (row: PaintedRow) => VisualTooltipDataItem[] = () => [];
    /** Fix round 14, F2: the formatters outlive one update while the locale and the format strings stay the same. Both
     *  are pure caches of their inputs (Intl formatters per option set; a format's parse and the shared formatter's text
     *  per value), so a resize or a selection redraw stops re-parsing every format and re-printing every value; the text
     *  is the same text. A new locale starts a new set. */
    private formatCache: { locale: string | undefined; F: Formatters; formats: Map<string, NumberFormat> } | null = null;
    private formatters(locale: string | undefined): Formatters {
        if (!this.formatCache || this.formatCache.locale !== locale) this.formatCache = { locale, F: new Formatters(locale), formats: new Map() };
        return this.formatCache.F;
    }
    private numberFormat(format: string | null | undefined, F: Formatters): NumberFormat {
        const cache = this.formatCache;
        if (!cache || cache.F !== F) return new NumberFormat(format, F);
        const key = `${typeof format}:${format ?? ""}`;
        let nf = cache.formats.get(key);
        if (!nf) { nf = new NumberFormat(format, F); cache.formats.set(key, nf); }
        return nf;
    }
    private signature?: CardSignatureHandle;
    /** `pick` (a click or a context menu, at its pointer position; not a hover): Desktop fix round 1, fix 2, selection as
     *  Power BI's own visuals. In Lines and Columns a period's hit cell (`.fg-hit`) is empty plot area for a click: it
     *  clears the selection, and the context menu there carries no identity, unless the pointer is within PICK_SLOP px of
     *  one of that period's drawn marks (a 2.5 px point is otherwise hard to hit). A bar, a point, a gap label or the last
     *  value picks its period; a hover over the cell still shows that period's tooltip. A Rows row stays one target, as a
     *  table row is. */
    private markAt = (target: EventTarget | null, pick?: { x: number; y: number }): number => {
        // Fix round 5, item 1: a data label's pointer target names its own period's mark (renderers.ts labelTarget).
        const proxy = (target as Element | null)?.closest?.("[data-hit-row]");
        if (proxy && this.root.contains(proxy)) { const k = Number(proxy.getAttribute("data-hit-row")); return this.marks[k] ? k : -1; }
        if (pick && (target as Element | null)?.classList?.contains("fg-hit") && !(target as Element).closest(".fg-plot-rows")) {
            const cell = (target as Element).closest("[data-i]");
            const near = !!cell && Array.from(cell.querySelectorAll("circle, rect.fg-bar")).some(m => {
                const r = m.getBoundingClientRect();
                return pick.x >= r.left - PICK_SLOP && pick.x <= r.right + PICK_SLOP && pick.y >= r.top - PICK_SLOP && pick.y <= r.bottom + PICK_SLOP;
            });
            if (!near) return -1;
        }
        const el = (target as Element | null)?.closest?.("[data-i]");
        if (!el || !this.root.contains(el)) return -1;
        const i = Number(el.getAttribute("data-i"));
        return this.marks[i]?.node === el ? i : -1;
    };
    private context = (event: MouseEvent) => {
        event.preventDefault();
        const i = this.markAt(event.target, { x: event.clientX, y: event.clientY });
        this.selection.showContextMenu(i >= 0 ? this.marks[i].id : {}, { x: event.clientX, y: event.clientY });
    };
    private key = (event: KeyboardEvent) => {
        if (event.key !== "Escape") return;
        if (this.tooltipOpen) this.hideTooltip();
        else if (this.selection.getSelectionIds().length) this.selection.clear().then(() => this.applySelection());
        else return;
        event.preventDefault(); event.stopPropagation();
    };
    private backgroundClick = (event: MouseEvent) => {
        if (this.host.hostCapabilities?.allowInteractions === false || multi(event) || this.markAt(event.target, { x: event.clientX, y: event.clientY }) >= 0) return;
        this.selection.clear().then(() => this.applySelection());
    };
    constructor(options: VisualConstructorOptions) {
        this.root = options.element; this.host = options.host;
        this.root.classList.add("forecast-gap");
        this.loc = this.host.createLocalizationManager();
        this.service = new PaneFormattingService(this.loc);
        this.selection = this.host.createSelectionManager();
        this.selection.registerOnSelectCallback?.(() => this.applySelection());
        this.root.addEventListener("contextmenu", this.context);
        this.root.addEventListener("keydown", this.key);
        this.root.addEventListener("click", this.backgroundClick);
        this.gate = new LicenseGate(this.host, () => { if (!this.destroyed && this.last) this.update(this.last); }, "forecast-gap");
    }
    private t(key: string, ...args: (string | number)[]): string {
        return args.reduce<string>((s, a, i) => s.split(`{${i}}`).join(String(a)), this.loc.getDisplayName(key));
    }
    /** Fix round 11, R5: the content box measured inside the card. Padding taller than the card makes the border-box
     *  content taller than the card itself, and a text inside that box but below the card's edge was judged whole. */
    private contentBox(content: HTMLElement): { left: number; top: number; right: number; bottom: number } {
        const c = content.getBoundingClientRect(), R = this.root.getBoundingClientRect();
        return { left: Math.max(c.left, R.left), top: Math.max(c.top, R.top), right: Math.min(c.right, R.right), bottom: Math.min(c.bottom, R.bottom) };
    }
    /** Fix round 7, finding 1: a header text runs past the padded card (or past its own box with no ellipsis). */
    private headerOverflow(content: HTMLElement, pads: number[]): boolean {
        const c = this.contentBox(content);
        const l = c.left + pads[3], t = c.top + pads[0], r = c.right - pads[1], b = c.bottom - pads[2];
        for (const el of Array.from(content.querySelectorAll<HTMLElement>(FIT_TEXT))) {
            const q = el.getBoundingClientRect();
            if (!q.width && !q.height) continue;
            if (q.bottom > b + .5 || q.top < t - .5 || q.right > r + .5 || q.left < l - .5) return true;
            if (el.scrollWidth > el.clientWidth + .5 && getComputedStyle(el).textOverflow !== "ellipsis") return true;
        }
        return false;
    }
    /** Fix round 7, finding 1: the saved padding gives way by what the header lacks, bottom then top, right then left,
     *  never under the 2 px bracket stroke. Returns false when there was nothing left to give. */
    private yieldPadding(content: HTMLElement, pads: number[]): boolean {
        const before = pads.join();
        for (let k = 0; k < 4 && this.headerOverflow(content, pads); k++) {
            const c = this.contentBox(content);
            let down = 0, across = 0;
            for (const el of Array.from(content.querySelectorAll<HTMLElement>(FIT_TEXT))) {
                const q = el.getBoundingClientRect();
                if (!q.width && !q.height) continue;
                down = Math.max(down, q.bottom - (c.bottom - pads[2]));
                across = Math.max(across, q.right - (c.right - pads[1]), el.scrollWidth - el.clientWidth);
            }
            const give = (need: number, i: number, j: number) => {
                const a = Math.min(Math.max(0, pads[i] - 2), Math.ceil(need)); pads[i] -= a;
                pads[j] -= Math.min(Math.max(0, pads[j] - 2), Math.ceil(need) - a);
            };
            if (down > .5) give(down, 2, 0);
            if (across > .5) give(across, 1, 3);
            content.style.padding = pads.map(v => `${v}px`).join(" ");
            if (pads.join() === before && k === 0) break;
        }
        // Still short: the rest of the padding goes too (a wider line can put two summary pieces side by side) before
        // any line is shed.
        if (this.headerOverflow(content, pads)) {
            for (let i = 0; i < 4; i++) pads[i] = Math.min(pads[i], 2);
            content.style.padding = pads.map(v => `${v}px`).join(" ");
        }
        return pads.join() !== before;
    }
    private hideTooltip(): void {
        if (this.tooltipOpen) this.host.tooltipService.hide({ immediately: true, isTouchEvent: false });
        this.tooltipOpen = false; this.hovered = -1;
    }
    private showTooltip(i: number, point?: [number, number]): void {
        const mark = this.marks[i];
        if (!mark) return;
        if (!point) { const box = mark.node.getBoundingClientRect(); point = [box.left + box.width / 2, box.top + box.height / 2]; }
        this.host.tooltipService.show({ coordinates: point, isTouchEvent: false, dataItems: this.tooltipFor(mark.row), identities: [mark.id] });
        this.tooltipOpen = true; this.hovered = i;
    }
    private clear(): void {
        this.hideTooltip();
        this.cleanup.splice(0).forEach(fn => fn());
        this.signature?.destroy(); this.signature = undefined;
        this.root.replaceChildren(); this.marks = [];
    }
    private applySelection(): void {
        if (this.destroyed) return;
        const selected = this.selection.getSelectionIds() as ISelectionId[];
        const dim: boolean[] = [];
        const hl = !selected.length && this.hlDim ? this.hlDim : null;
        for (const [k, mark] of this.marks.entries()) {
            const active = selected.length > 0 && selected.some(id => id.equals(mark.id));
            mark.node.setAttribute("aria-pressed", String(active));
            const off = selected.length > 0 ? !active : !!hl?.[k];
            mark.node.style.opacity = off ? ".35" : "";
            dim.push(off);
        }
        // Fix round 6, item 7: a data label (gap, value or last-actual label, and a Columns leader) sits outside its mark's
        // group, so it takes its mark's opacity here; data-row is the mark index (paint binds one mark per row, in order).
        // Desktop fix round 1, fix 3: the shading and the gap connectors carry their period's data-row too (renderers.ts), and
        // the Actual and Forecast lines, which run through every period, dim whenever anything is selected; the selected
        // periods stay full strength in their points, connectors, shading and labels.
        this.root.querySelectorAll<SVGElement>(".fg-plot [data-row]").forEach(el => {
            const k = Number(el.getAttribute("data-row"));
            el.style.opacity = dim[k] ? ".35" : "";
        });
        this.root.querySelectorAll<SVGElement>(".fg-plot .fg-actual-line, .fg-plot .fg-forecast-line").forEach(el => {
            el.style.opacity = selected.length || hl ? ".35" : "";
        });
    }
    private select(i: number, multi: boolean): void {
        if (this.host.hostCapabilities?.allowInteractions === false || !this.marks[i]) return;
        this.selection.select(this.marks[i].id, multi).then(() => this.applySelection());
    }
    private moveFocus(i: number): void {
        const n = this.marks.length;
        if (!n) return;
        i = Math.max(0, Math.min(n - 1, i));
        this.marks[this.focusIndex]?.node.setAttribute("tabindex", "-1");
        this.focusIndex = i;
        const target = this.marks[i].node;
        target.setAttribute("tabindex", "0");
        target.focus();
    }
    /** One listener set on the plot serves every mark (1,000 rows would otherwise carry 6,000). */
    /** A glow in each mark's own colour: blur the plot's own pixels (two radii, alpha scaled by the glow budget exactly as
     *  shared neonFilter's two drop-shadows) and lay the sharp marks back on top. Returns the CSS filter for the plot. */
    private ownColourGlow(plot: HTMLElement, glow: number): string {
        if (glow <= 0) return "none";
        const id = "fg-neon-own-" + this.glowId;
        const svg = document.createElementNS(SVG_NS, "svg");
        svg.setAttribute("width", "0"); svg.setAttribute("height", "0"); svg.setAttribute("aria-hidden", "true");
        svg.style.position = "absolute"; svg.style.width = "0"; svg.style.height = "0"; svg.style.overflow = "hidden";
        const f = document.createElementNS(SVG_NS, "filter");
        for (const [k, val] of [["id", id], ["x", "-50%"], ["y", "-50%"], ["width", "200%"], ["height", "200%"], ["color-interpolation-filters", "sRGB"]]) f.setAttribute(k, val);
        const add = (parent: Element, tag: string, attrs: Record<string, string>): Element => {
            const e = document.createElementNS(SVG_NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent.appendChild(e); return e;
        };
        const halo = (std: string, pct: number, result: string): void => {
            add(f, "feGaussianBlur", { in: "SourceGraphic", stdDeviation: std, result: result + "b" });
            const ct = add(f, "feComponentTransfer", { in: result + "b", result });
            add(ct, "feFuncA", { type: "linear", slope: String(Math.round(pct) / 100) });
        };
        halo("2", glow, "core"); halo("6", glow * 0.45, "wide");
        const m = add(f, "feMerge", {});
        for (const n of ["wide", "core", "SourceGraphic"]) add(m, "feMergeNode", { in: n });
        svg.appendChild(f);
        plot.parentElement?.querySelector("svg.fg-neon-defs")?.remove();
        svg.setAttribute("class", "fg-neon-defs");
        plot.parentElement?.appendChild(svg);
        return `url(#${id})`;
    }

    private wire(plot: HTMLElement): void {
        const on = <K extends keyof HTMLElementEventMap>(name: K, fn: (e: HTMLElementEventMap[K]) => void) => {
            plot.addEventListener(name, fn); this.cleanup.push(() => plot.removeEventListener(name, fn));
        };
        on("click", e => {
            const i = this.markAt(e.target, { x: e.clientX, y: e.clientY });
            if (i < 0 || this.host.hostCapabilities?.allowInteractions === false) return;
            e.stopPropagation(); this.select(i, multi(e));
        });
        on("mouseover", e => { const i = this.markAt(e.target); if (i >= 0 && i !== this.hovered) this.showTooltip(i, [e.clientX, e.clientY]); });
        on("mouseout", e => { if (this.markAt(e.relatedTarget) !== this.hovered) this.hideTooltip(); });
        on("focusin", e => {
            const i = this.markAt(e.target);
            if (i < 0) return;
            if (i !== this.focusIndex) { this.marks[this.focusIndex]?.node.setAttribute("tabindex", "-1"); this.focusIndex = i; this.marks[i].node.setAttribute("tabindex", "0"); }
            this.showTooltip(i);
        });
        on("focusout", () => this.hideTooltip());
        on("keydown", e => {
            const i = this.markAt(e.target);
            if (i < 0) return;
            const step: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
            if (e.key in step) this.moveFocus(i + step[e.key]);
            else if (e.key === "Home") this.moveFocus(0);
            else if (e.key === "End") this.moveFocus(this.marks.length - 1);
            else if (e.key === "Enter" || e.key === " ") { if (this.host.hostCapabilities?.allowInteractions !== false) e.stopPropagation(); this.select(i, multi(e)); }
            else return;
            e.preventDefault();
        });
    }
    public update(options: VisualUpdateOptions): void {
        if (this.destroyed) return;
        this.last = options;
        this.hlDim = null;
        this.host.eventService.renderingStarted(options);
        let failed = false;
        try {
            this.clear();
            // Format parity 2026-12-03: no Border card until the settings are read (a licence-blocked frame paints none).
            applyBorder(this.root, undefined);
            const vw = Math.max(0, options.viewport.width), vh = Math.max(0, options.viewport.height);
            this.root.style.width = `${vw}px`;
            this.root.style.height = `${vh}px`;
            if (this.gate.blockedThisFrame(options.dataViews)) { this.root.style.background = "transparent"; return; }
            const dv = options.dataViews?.[0];
            this.settings = dv ? this.service.populateFormattingSettingsModel(Settings, dv) : new Settings();
            const s = this.settings, palette = this.host.colorPalette, hc = palette.isHighContrast;
            s.codexTheme.reveal();
            const pageBg = palette.background?.value || "#ffffff", pageFg = palette.foreground?.value || "#000000";
            const bg = s.background.backgroundColor.value.value;
            const bgOn = s.background.show.value !== false;
            // Fix round 9, B1: Automatic follows a dark report theme where no Background colour is saved. The colour's fx rule
            // has no data selector, so Power BI delivers a resolved rule in metadata.objects too: a rule reads as set.
            const theme = resolveCodexTheme(s.codexTheme, { hcActive: hc, autoBgHex: bg, autoTheme: surfaceTone(bg),
                autoTransparencyPct: bound(s.background.transparency.value, 0, 0, 100), behindHex: pageBg,
                autoBgIsUnset: backgroundColorIsUnset(dv?.metadata.objects) });
            // Background off (2026-11-17 amendment): no surface is painted in ANY mode, so ink and chrome come
            // from the host page palette; a forced mode keeps only its mark/accent colours.
            const pageDark = surfaceTone(pageBg) === "dark";
            const dark = bgOn ? theme.theme === "dark" : pageDark;
            const marksDark = bgOn ? dark : theme.mode === "auto" ? pageDark : theme.theme === "dark";
            const surface = hc ? pageBg : bgOn ? theme.surfaceHex : pageBg;
            // Item 3 (fix round 4): on a bare page whose own foreground reads below 4.5:1 and where neither suite ink
            // reaches it (mid-grey pages), black or white, whichever reads better.
            const pageInk = contrastInk(pageBg, "#242433", "#f2f2f7");
            const ink = hc ? pageFg : bgOn ? (dark ? "#f2f2f7" : "#242433") :
                contrastRatio(pageFg, pageBg) >= 4.5 ? pageFg : contrastRatio(pageInk, pageBg) >= 4.5 ? pageInk : contrastInk(pageBg, "#000000", "#ffffff");
            // Item 3 (fix round 4): with the background off, a DEFAULT colour (never an author's) is blended toward the
            // ink until it separates from the bare page by `target`; with the background on it is returned unchanged.
            // `alpha`: the lowest fixed opacity the colour is painted at (bars .9, row tracks .85), composited over the page.
            const reach = (c: string, target: number, alpha = 1) => {
                if (bgOn || hc) return c;
                for (let k = 0; k <= 20; k++) { const m = mix(c, ink, k / 20); if (contrastRatio(mix(pageBg, m, alpha), pageBg) >= target) return m; }
                return ink;
            };
            const muted = hc ? ink : mutedInk(ink, surface, 4.5);
            // Format parity 2026-12-03 (Neil: every text colour adjustable): Comparison > Text and Secondary text. Unset,
            // text keeps `ink` / `muted` exactly as before (the marks still use them); set, Automatic paints the colour as
            // set and a forced Codex Theme mode guards it at 4.5:1 on its surface, as the title colour is guarded. High
            // contrast always wins.
            const textObjs = dv?.metadata.objects?.comparison;
            const textLever = (key: "textColor" | "secondaryTextColor", fallback: string) => {
                if (hc || !textObjs?.[key]) return fallback;
                const user = s.comparison[key].value.value;
                return keepName(user, forcedInk(cssHex(user), fallback, theme, false, surface));
            };
            const textInk = textLever("textColor", ink), textMuted = textLever("secondaryTextColor", muted);
            const grid = hc ? ink : chromeOn(ink, surface);
            this.root.style.background = hc ? surface : bgOn ? toRgba(theme.bgHex, theme.transparencyPct) : "transparent";
            this.root.style.color = textInk;
            this.root.style.setProperty("--fg-ink", ink);
            this.root.style.setProperty("--fg-muted", textMuted);
            this.root.style.setProperty("--fg-surface", surface);
            this.root.style.setProperty("--fg-scroll", grid);
            const accent = reach(dark ? "#bea4ed" : "#8056cf", 1.3);
            // Neon scope (Neil 2026-12-05: "ignoring the all selected colours"): only "Flare colour only" repaints the accents in
            // the flare; "All selected colours" keeps the user's colours and glows them. Same helpers as the rest of the suite.
            this.signature = makeCornerBrackets(this.root, hc ? ink : neonColorFor(accent, theme),
                { cardRadius: 0, glowMix: 0, highContrast: hc });
            // Format parity 2026-12-03 (Neil: the corner accents looked hard-coded): the brackets are drawn only through
            // the Corner Accents card. Its defaults (on, Corner Brackets, Auto Color, both corners, radius 10 = keep this
            // visual's 0) repaint exactly the bracket above; Neon's flare outranks Auto and a custom colour, as suite-wide.
            applyCardSignature(this.signature, s.cardSignature, { autoHex: accent, flareHex: flareHexFor(theme),
                hcActive: hc, hcColor: ink, glowMix: 0, mirror: true, cardRadius: 0, muted: false });
            applyBorder(this.root, s.visualBorder, { hcActive: hc, hcColor: pageFg, palette, metadataObjects: dv?.metadata.objects });
            const content = document.createElement("div"); content.className = "fg-content"; this.root.appendChild(content);
            const pad = s.contentPadding;
            // PA1: padding is measured inside the 2px corner-bracket stroke.
            const pads = [pad.top, pad.right, pad.bottom, pad.left].map(v => bound(v.value, 12, 0, 80) + 2);
            content.style.padding = pads.map(v => `${v}px`).join(" ");
            const innerH = vh - pads[0] - pads[2], innerW = vw - pads[1] - pads[3];
            let compact = innerH < 190 || innerW < 240;
            if (compact) content.classList.add("fg-compact");
            const title = s.titleSettings;
            let titleEl: HTMLElement | null = null;
            if (title.showTitle.value && title.titleText.value) {
                const el = titleEl = document.createElement("div"); el.className = "fg-title"; el.textContent = title.titleText.value;
                const user = title.titleColor.value.value, explicit = !!dv?.metadata.objects?.titleSettings?.titleColor;
                Object.assign(el.style, { fontFamily: title.titleFontFamily.value, fontSize: `${bound(title.titleFontSize.value, 14, 9, 36)}px`,
                    fontWeight: title.titleBold.value ? "700" : "400", fontStyle: title.titleItalic.value ? "italic" : "normal",
                    textDecoration: title.titleUnderline.value ? "underline" : "none", textAlign: title.titleAlign.value,
                    // Desk round 12 (owner rule 2026-11-23): under a forced mode an explicit title colour goes through forcedInk
                    // on the surface it sits on, like every text paint; Automatic keeps it as set.
                    color: hc ? ink : keepName(user, forcedInk(cssHex(user), ink, theme, !explicit, surface)) });
                content.appendChild(el);
            }
            let notices: HTMLElement | undefined;
            const noticeTexts: string[] = [];
            const notice = (key: string, ...args: (string | number)[]) => {
                if (!notices) { notices = document.createElement("div"); notices.className = "fg-notices"; notices.setAttribute("role", "status"); content.appendChild(notices); }
                const el = document.createElement("div"); el.className = "fg-notice";
                el.textContent = this.t(key, ...args); el.title = el.textContent; notices.appendChild(el);
                noticeTexts.push(el.textContent);
            };
            if (!dv) { notice("setup"); return; }
            const categories = dv.categorical?.categories?.filter(c => c.source.roles?.period) || [];
            const actuals = dv.categorical?.values?.filter(c => c.source.roles?.actual) || [];
            const forecasts = dv.categorical?.values?.filter(c => c.source.roles?.forecast) || [];
            // Card #1184 (G3): Period is a drill-down role, so "Expand to next level" sends one category column per level
            // (outermost first). The innermost level is the period; the outer ones prefix its label.
            if (actuals.length > 1 || forecasts.length > 1) { notice("ambiguous"); return; }
            let missing = false;
            for (const [length, message] of [[categories.length, "missingPeriod"], [actuals.length, "missingActual"], [forecasts.length, "missingForecast"]] as [number, string][]) {
                if (!length) { notice(message); missing = true; }
            }
            if (missing) return;
            const category = categories[categories.length - 1], outer = categories.slice(0, -1), actual = actuals[0], forecast = forecasts[0];
            if (!category.values.length) { notice("empty"); return; }
            const count = Math.min(1000, category.values.length);
            const model = compute(Array.from({ length: count }, (_, i) => ({ actual: actual.values[i], forecast: forecast.values[i] })));
            const F = this.formatters(this.host.locale);
            // F7: the limit notice fires only when the host says the data was cut (or more arrived than drawn).
            if (dv.metadata.segment || category.values.length > count) notice("rowCap", F.nf(0, 0).format(count));
            const count0 = (n: number) => F.nf(0, 0).format(n);
            if (model.skipped) notice(model.skipped === 1 ? "skippedOne" : "skipped", count0(model.skipped));
            if (model.zeroActual) notice(model.zeroActual === 1 ? "zeroActualOne" : "zeroActual", count0(model.zeroActual));
            if (model.overflow) notice("overflow");
            if (model.negativeSum && s.comparison.showBias.value !== false) notice("negativeBias");
            // Item 9: say why bias is missing or fragile instead of printing a bare "Unavailable" / a huge figure.
            if (model.zeroSum && s.comparison.showBias.value !== false) notice("biasZeroSum");
            if (model.unstable && s.comparison.showBias.value !== false) notice("biasUnstable");
            if (!model.paired) { notice("noPairs"); return; }

            // ---- formatting: one set of formatters per render (F10) ----
            const unavailable = this.t("unavailable");
            const pct1 = percentFn(F, 1, unavailable), miss1 = percentOneDecimal(F, unavailable), pct2 = percentFn(F, 2, unavailable), biasPct = percentFn(F, 1, unavailable, true);
            // Fix round 4, item 1: one token-aware reading of each measure's format serves every surface (axis, gap
            // labels, tooltips, accessible names); "exact" raises precision rather than printing a nonzero value as zero.
            const actualFormat = this.numberFormat(actual.source.format, F), forecastFormat = this.numberFormat(forecast.source.format, F);
            // Fix round 5, item 3: named Currency in a culture with no known currency prints the general number form and says so.
            if (!actualFormat.currencyKnown || !forecastFormat.currencyKnown) notice("currencyUnknown");
            const exact = (nf: NumberFormat) => (n: number | null) => n === null ? unavailable : nf.text(n, { mode: "exact" });
            const actualText = exact(actualFormat), forecastText = exact(forecastFormat);
            const units = String(s.comparison.displayUnits.value?.value ?? "auto");
            const fmtDigits = actualFormat.positive.fracMin;
            // Card #1184 (G2): an option that only matters once saved (a font, a colour, a typed bound, decimals) is read from
            // the report's saved objects, so a report that never set it renders exactly as 1.0.0.1 did.
            const objs: powerbi.DataViewObjects = dv.metadata.objects ?? {};
            const saved = (o: string, k: string) => objs[o]?.[k] !== undefined && objs[o]?.[k] !== null;
            const num = (o: string, k: string, v: unknown) => saved(o, k) && typeof v === "number" && Number.isFinite(v) ? v : null;
            const yDecimals = num("yAxis", "decimals", s.yAxis.decimals.value);
            const dlDecimals = num("dataLabels", "decimals", s.dataLabels.decimals.value);
            const axis = (maxAbs: number, step: number) => {
                const u = chooseUnits(units, maxAbs, !actualFormat.unitsAllowed, k => this.t(k));
                const stepDigits = decimalsFor(step * Math.pow(10, actualFormat.shift) / u.divisor);
                const fixed = yDecimals === null ? -1 : Math.round(bound(yDecimals, 0, 0, 9));
                const ticks = fixed < 0 ? (values: number[], at: number) => tickTexts(actualFormat, values, at, u, u.divisor === 1 ? fmtDigits : 0) :
                    (values: number[]) => values.map(t => actualFormat.text(t, { digits: [fixed, fixed], divisor: u.divisor, unit: u.suffix, mode: "plain", compact: true }));
                const short: [number, number] = [0, Math.min(3, stepDigits + 1)];
                // Desktop fix round 1 (owner ruling 2026-11-22): the last value and the gap labels are in-plot text, compact
                // under display units ("$62.01K", "+$12.5K", "($18K)"); tooltips and accessible names keep 2 decimals.
                const value = u.divisor === 1 ? (n: number) => actualText(n) : (n: number) => actualFormat.text(n, { digits: short, divisor: u.divisor, unit: u.suffix, mode: "less", compact: true });
                // Item 9 (round 2) / item 4 (round 4): gap labels share the ticks' convention and always carry a sign; a
                // nonzero gap that would round to zero prints a "<" form in the measure's format.
                const gap0 = (n: number) => actualFormat.text(n, u.divisor === 1 ? { signed: true, mode: "less" } : { digits: short, divisor: u.divisor, unit: u.suffix, signed: true, mode: "less", compact: true });
                // Card #1184 (G3): Data labels > Decimal places, once saved, fixes the in-plot labels' digits.
                const dl = dlDecimals === null ? -1 : Math.round(bound(dlDecimals, 0, 0, 9));
                if (dl >= 0) {
                    const digits: [number, number] = [dl, dl];
                    return { ticks, value: (n: number) => actualFormat.text(n, { digits, divisor: u.divisor, unit: u.suffix, mode: "less", compact: u.divisor !== 1 }),
                        gap: (n: number) => actualFormat.text(n, { digits, divisor: u.divisor, unit: u.suffix, signed: true, mode: "less", compact: u.divisor !== 1 }) };
                }
                return { ticks, value, gap: gap0 };
            };
            const catFormat = category.source.format;
            const asDate = dateFn(catFormat, F), asNumber = catFormat ? modelNumber(catFormat, F) : null;
            const labelOf = (v: unknown) => v instanceof Date ? asDate(v) : typeof v === "number" && asNumber ? asNumber(v) :
                v === null || v === undefined ? unavailable : String(v);
            const outerOf = (i: number) => outer.map(c => { const v = c.values[i]; return v instanceof Date ? asDate(v) : v === null || v === undefined ? unavailable : String(v); });
            const periodLabel = (i: number) => outer.length ? [...outerOf(i), labelOf(category.values[i])].join(" ") : labelOf(category.values[i]);

            // ---- colours ----
            const explicit = dv.metadata.objects?.comparison;
            const defaults: Record<ColorKey, string> = {
                actualColor: ink, forecastColor: reach(marksDark ? "#bea4ed" : "#8056cf", 3.05, .85),
                positiveColor: reach(marksDark ? "#a3dd55" : "#217a40", 3.05, .85), negativeColor: reach(marksDark ? "#f67da7" : "#b52a65", 3.05, .85),
                neutralColor: reach(marksDark ? "#edc65d" : "#a36309", 3.05, .85)
            };
            const set = (key: ColorKey) => !!explicit?.[key];
            // Mark colours (fix round 14, F4, owner rule): an explicit colour (pane or fx) is drawn verbatim under Light, Dark,
            // Neon and Automatic; only high contrast replaces it. Unset keys take the mode's defaults.
            const mark = (key: ColorKey) => hc ? ink : set(key) ? s.comparison[key].value.value : defaults[key];
            // Text painted in a mark colour. Automatic: the author's colour verbatim; a default colour must read (>= 4.5:1) or
            // takes the ink. Light/Dark (desk round 12, owner rules 2026-11-23 and 2026-11-24): the mark keeps the colour, its
            // text is guarded on the surface it sits on: a hued colour keeps its hue at a lighter/darker shade, a near-neutral
            // one takes the forcedInk result.
            const forced = !hc && theme.mode !== "auto";
            const asText = (key: ColorKey, c: string) => forced && set(key) ? keepName(c, hueKeptInk(cssHex(c), forcedInk(cssHex(c), ink, theme, false, surface), surface)) :
                hc || set(key) || contrastRatio(c, surface) >= 4.5 ? c : ink;
            const colors = { actual: mark("actualColor"), forecast: mark("forecastColor"), positive: mark("positiveColor"),
                negative: mark("negativeColor"), neutral: mark("neutralColor") };
            const textColors = { positive: asText("positiveColor", colors.positive), negative: asText("negativeColor", colors.negative),
                neutral: asText("neutralColor", colors.neutral) };
            const polarity = String(s.comparison.polarity.value?.value ?? "good");
            const sign = (r: GapRow): "positive" | "negative" | "neutral" => r.actual === null || r.forecast === null || r.actual === r.forecast || polarity === "neutral" ? "neutral" :
                ((r.actual > r.forecast) !== (polarity === "bad")) ? "positive" : "negative";
            // Item 8 (fix round 3): the lowest opacity from 0.3 at which a default gap fill reaches 3:1 against the
            // surface (composited as the browser does); an author's colour keeps 0.3 and its colour verbatim.
            const alphaFor = (c: string) => { for (let a = .3; a < 1; a += .02) if (contrastRatio(mix(surface, c, a), surface) >= 3.05) return Math.round(a * 100) / 100; return 1; };
            const shade = { positive: alphaFor(colors.positive), negative: alphaFor(colors.negative), neutral: alphaFor(colors.neutral) };
            const authored = (k: "positive" | "negative" | "neutral") => set(`${k}Color` as ColorKey) && colors[k] === s.comparison[`${k}Color` as ColorKey].value.value;
            const twin = colors[sign({ index: 0, actual: 2, forecast: 1, gap: 1, ape: 0 })] === colors[sign({ index: 0, actual: 1, forecast: 2, gap: -1, ape: 0 })];
            const style = ["lines", "columns", "rows"].includes(String(s.comparison.style.value?.value)) ? String(s.comparison.style.value?.value) : "lines";
            // Fix round 5, item 6: Label density governs Lines and Columns gap labels only; Rows always shows its Gap column.
            s.comparison.labelDensity.visible = style !== "rows";
            // ---- Card #1184 (G2): Summary, Lines, X axis, Y axis, Gridlines, gap label position ----
            const plotted = style !== "rows";
            s.comparison.labelPosition.visible = plotted;
            s.lines.visible = style === "lines";
            s.xAxis.visible = s.yAxis.visible = s.gridlines.visible = plotted;
            const labelFont = bound(s.comparison.fontSize.value, 12, 9, 24);
            // An axis font size that was never saved follows Label font size, and the pane shows the size in use.
            if (!saved("xAxis", "fontSize")) s.xAxis.fontSize.value = labelFont;
            if (!saved("yAxis", "fontSize")) s.yAxis.fontSize.value = labelFont;
            const opacityOf = (transparency: number) => Math.round(1000 - transparency * 10) / 1000;
            const pick = (sl: { value?: { value?: powerbi.EnumMemberValue } }, d: string) => String(sl.value?.value ?? d);
            const userColor = (o: string, k: string, sl: { value: { value: string } }) => !hc && saved(o, k) && sl.value?.value ? sl.value.value : null;
            const family = (o: string, k: string, v: string) => saved(o, k) && v ? v : null;
            const marks3 = (v: string): MarkerMode => v === "on" || v === "off" ? v : "auto";
            const shape = pick(s.lines.markerShape, "circle");
            const area = (key: "actual" | "forecast", base: string) => !hc && s.lines[`${key}Area`].value === true ? {
                color: userColor("lines", `${key}AreaColor`, s.lines[`${key}AreaColor`]) ?? base,
                opacity: opacityOf(bound(s.lines[`${key}AreaTransparency`].value, 80, 0, 100)),
                gradient: s.lines[`${key}AreaGradient`].value === true } : null;
            // Card #1184 (G4): the optional roles, read per model row (its category index). An empty field gives null, and
            // a null option draws nothing: with every new field empty the visual renders as it did without them.
            const roleCol = (r: string) => dv.categorical?.values?.find(col => col.source.roles?.[r]);
            const textAt = (col: powerbi.DataViewValueColumn | undefined, i: number) => {
                const v = col?.values[i]; return v === null || v === undefined || String(v).trim() === "" ? null : String(v);
            };
            const numAt = (col: powerbi.DataViewValueColumn | undefined, i: number) => { const v = col?.values[i]; return typeof v === "number" && Number.isFinite(v) ? v : null; };
            const noteCol = roleCol("eventNote"), typeCol = roleCol("eventType"), shiftCol = roleCol("shift");
            const onCol = roleCol("onQueue"), offCol = roleCol("offQueue"), schedCol = roleCol("scheduled"), statusCol = roleCol("staffStatus");
            const noteOf = (i: number) => { const t = textAt(noteCol, i); if (!t) return null; const ty = textAt(typeCol, i); return ty ? `${ty}: ${t}` : t; };
            const notes = noteCol ? model.rows.map(r => noteOf(r.index)) : [];
            const shiftNames = shiftCol ? model.rows.map(r => textAt(shiftCol, r.index)) : [];
            const staffCols = [onCol, offCol, schedCol];
            const staffHas = staffCols.some(col => col && model.rows.some(r => numAt(col, r.index) !== null));
            const events: ChartOpts["events"] = style !== "rows" && s.events.show.value !== false && notes.some(Boolean) ?
                { notes, color: hc ? ink : userColor("events", "color", s.events.color) ?? muted, numbered: pick(s.events.style, "pins") === "list" } : null;
            const shifts: ChartOpts["shifts"] = style !== "rows" && !hc && s.shiftBands.show.value !== false && shiftNames.some(Boolean) ? {
                names: shiftNames, opacity: opacityOf(bound(s.shiftBands.transparency.value, 88, 0, 100)), labels: s.shiftBands.showLabels.value !== false,
                colors: [userColor("shiftBands", "color1", s.shiftBands.color1) ?? (marksDark ? "#8a90a6" : "#9aa0b4"), userColor("shiftBands", "color2", s.shiftBands.color2) ?? (marksDark ? "#b8bdcc" : "#5f6478")]
            } : null;
            const staffNf = F.nf(0, 1);
            const strip: ChartOpts["strip"] = style !== "rows" && s.staffing.show.value === true && staffHas ? {
                on: model.rows.map(r => numAt(onCol, r.index)), off: model.rows.map(r => numAt(offCol, r.index)),
                scheduled: model.rows.map(r => numAt(schedCol, r.index)), status: model.rows.map(r => textAt(statusCol, r.index)),
                colors: { on: hc ? ink : userColor("staffing", "onQueueColor", s.staffing.onQueueColor) ?? (marksDark ? "#6fb3d2" : "#2f6f8f"),
                    off: hc ? muted : userColor("staffing", "offQueueColor", s.staffing.offQueueColor) ?? (marksDark ? "#5d6675" : "#7f8a9c"),
                    scheduled: hc ? ink : userColor("staffing", "scheduledColor", s.staffing.scheduledColor) ?? ink },
                pct: bound(s.staffing.height.value, 22, 10, 40), text: n => staffNf.format(n),
                names: { title: this.t("staffingTitle"), on: this.t("staffOn"), off: this.t("staffOff"), scheduled: this.t("staffSched"), status: this.t("staffStatus") },
                // Card #1190: Key position (Top, beside the title, is where 1.0.0.7 drew it).
                key: pick(s.staffing.keyPosition, "top") as "top" | "bottom" | "off"
            } : null;
            const chart: ChartOpts = {
                actualWidth: style === "lines" ? bound(s.lines.actualWidth.value, 2, .5, 10) : 2,
                forecastWidth: style === "lines" ? bound(s.lines.forecastWidth.value, 1.6, .5, 10) : 1.6,
                forecastDash: ({ dashed: "4 3", solid: "none", dotted: "1.5 3" } as Record<string, string>)[pick(s.lines.forecastStyle, "dashed")] ?? "4 3",
                actualMarkers: marks3(pick(s.lines.actualMarkers, "auto")), forecastMarkers: marks3(pick(s.lines.forecastMarkers, "auto")),
                markerShape: shape === "square" || shape === "diamond" ? shape : "circle",
                markerSize: num("lines", "markerSize", s.lines.markerSize.value) === null ? null : bound(s.lines.markerSize.value, 3, 1, 10),
                xShow: s.xAxis.show.value !== false, xFont: saved("xAxis", "fontSize") ? bound(s.xAxis.fontSize.value, 12, 6, 40) : null,
                xFamily: family("xAxis", "fontFamily", s.xAxis.fontFamily.value), xColor: userColor("xAxis", "color", s.xAxis.color),
                yShow: s.yAxis.show.value !== false, yFont: saved("yAxis", "fontSize") ? bound(s.yAxis.fontSize.value, 12, 6, 40) : null,
                yFamily: family("yAxis", "fontFamily", s.yAxis.fontFamily.value), yColor: userColor("yAxis", "color", s.yAxis.color),
                yStart: num("yAxis", "start", s.yAxis.start.value), yEnd: num("yAxis", "end", s.yAxis.end.value), invert: s.yAxis.invert.value === true,
                gridShow: s.gridlines.show.value !== false, gridColor: userColor("gridlines", "color", s.gridlines.color),
                gridWidth: bound(s.gridlines.width.value, 1, .5, 4),
                gridDash: ({ dashed: "2 4", solid: "none", dotted: "1 3" } as Record<string, string>)[pick(s.gridlines.style, "dashed")] ?? "2 4",
                gridOpacity: opacityOf(bound(s.gridlines.transparency.value, 0, 0, 100)),
                along: pick(s.comparison.labelPosition, "top") === "along",
                actualArea: style === "lines" ? area("actual", colors.actual) : null,
                forecastArea: style === "lines" ? area("forecast", colors.forecast) : null,
                shadeOpacity: style === "lines" && saved("lines", "gapTransparency") ? opacityOf(bound(s.lines.gapTransparency.value, 70, 0, 100)) : null,
                // Card #1184 (G3): Data labels. Family and colour apply once saved; the background is off by default and, when
                // on, takes the card's surface unless a colour was saved. High contrast keeps the system colours and no box.
                labelFamily: family("dataLabels", "fontFamily", s.dataLabels.fontFamily.value),
                labelColor: userColor("dataLabels", "color", s.dataLabels.color),
                labelBg: !hc && s.dataLabels.background.value === true ? { color: userColor("dataLabels", "backgroundColor", s.dataLabels.backgroundColor) ?? surface,
                    opacity: opacityOf(bound(s.dataLabels.backgroundTransparency.value, 20, 0, 100)) } : null,
                events, shifts, strip
            };
            // The headline measure: MAPE (1.0.0.1) or WAPE = sum |A - F| / sum |A|.
            const wape = pick(s.summary.metric, "mape") === "wape";
            const errValue = wape ? model.wape : model.mape;
            const errLabel = this.t(wape ? "wapeHeadline" : "mapeHeadline"), errDef = this.t(wape ? "wapeDefinition" : "mapeDefinition");
            // Fix round (card #1184, Lyra's spec): Show as Error | Accuracy. Display only: the error is computed as before;
            // accuracy = 100 - the chosen error, floored at 0 (the tooltip then gives the real error), and blank (not 0%)
            // when the error cannot be computed. With Error (the default) every text below is the error's, as before.
            const asAcc = pick(s.summary.showAs, "error") === "accuracy";
            const errShort = this.t(wape ? "wapeHeadlineShort" : "mapeHeadlineShort");
            const errOk = errValue !== null && Number.isFinite(errValue);
            const headLabel = asAcc ? this.t(wape ? "wapeAccuracyHeadline" : "mapeAccuracyHeadline") : errLabel;
            const headShort = asAcc ? this.t("accuracyHeadlineShort") : errShort;
            const headValue = !asAcc ? pct1(errValue) : errOk ? pct1(Math.max(0, 100 - (errValue as number))) : "";
            const headDef = !asAcc ? errDef : `${!errOk ? this.t("accuracyUnavailable", errShort) : (errValue as number) > 100 ?
                this.t("accuracyFloored", errShort, pct1(errValue)) : this.t("accuracyDefinition", errShort, pct1(errValue))}\n${errDef}`;
            const headText = (label: string) => headValue ? `${label} ${headValue}` : label;
            const absBias = model.bias === null ? null : Math.abs(model.bias);
            const styleText = (els: HTMLElement[], o: "headline" | "sub") => {
                const fam = family("summary", `${o}FontFamily`, s.summary[`${o}FontFamily`].value);
                const size = num("summary", `${o}FontSize`, s.summary[`${o}FontSize`].value);
                const color = userColor("summary", `${o}Color`, s.summary[`${o}Color`]);
                for (const el of els) {
                    if (fam) el.style.fontFamily = fam;
                    if (size !== null) el.style.fontSize = `${bound(size, 12, 6, 48)}px`;
                    if (saved("summary", `${o}Bold`)) el.style.fontWeight = s.summary[`${o}Bold`].value ? "700" : "400";
                    if (color) el.style.color = color;
                }
            };

            // ---- summary: MAPE leads, bias reads as a phrase (drawn look) ----
            const summary = document.createElement("div"); summary.className = "fg-summary"; content.appendChild(summary);
            const span = (parent: HTMLElement, cls: string, text: string, tag = "span") => {
                const el = document.createElement(tag); el.className = cls; el.textContent = text; parent.appendChild(el); return el;
            };
            const biasDef = this.t("biasDefinition");
            const showBias = s.comparison.showBias.value !== false;
            let sub: HTMLElement | undefined;
            // Fix round 11, R3: built again in the compact form where the expanded one would leave an incomplete plot.
            const buildSummary = () => {
                summary.replaceChildren(); summary.className = "fg-summary"; sub = undefined;
                if (style === "columns" && !compact) {
                    summary.classList.add("fg-scorecard");
                    // A tile reads as one phrase ("Forecast ran high by 10.4%") in its tooltip and its text, so a label
                    // ellipsised on a narrow card keeps its direction (fix9 A2). The space between the two flex items
                    // is not laid out (a whitespace-only flex item is not rendered).
                    const metric = (label: string, value: string, cls = "", def = "") => {
                        const el = span(summary, `fg-metric ${cls}`.trim(), "", "div");
                        span(el, "fg-metric-label", label); el.appendChild(document.createTextNode(" "));
                        span(el, "fg-metric-value", value, "strong");
                        el.title = def ? `${label} ${value}\n${def}` : `${label} ${value}`;
                        return el;
                    };
                    metric(headLabel, headValue, "", headDef);
                    // Card #1184 (G2): "Forecast ran high by" 3.2%.
                    if (showBias) metric(model.bias === null ? this.t("bias") : model.bias > 0 ? this.t("biasRanHighLabel") : model.bias < 0 ? this.t("biasRanLowLabel") : this.t("biasOnTarget"),
                        model.bias === null ? biasPct(model.bias) : pct1(absBias), "fg-bias", biasDef);
                    metric(this.t("above"), this.t("aboveOf", count0(model.above), count0(model.paired)));
                } else {
                    summary.classList.add("fg-leadline");
                    // The tooltip leads with the headline itself, so an ellipsised headline still shows in full on hover (fix7 F1).
                    // On a compact card the headline names the measure by its abbreviation (MAPE / WAPE): the long label
                    // wrapped to two lines there and took the height from the plot (fix12 R10, 318 cells under the floor).
                    const lead = headText(compact ? headShort : headLabel);
                    span(summary, "fg-lead-value", lead, "strong").title = `${lead}\n${headDef}`;
                    sub = span(summary, "fg-sub", "", "div");
                    if (showBias) {
                        // Card #1184 (G2): "Forecast ran high by 3.2%" ("Ran high by 3.2%" compact).
                        const b = span(sub, "fg-bias", model.bias === null ? `${this.t("bias")} ${biasPct(model.bias)}` :
                            this.t(model.bias > 0 ? (compact ? "biasRanHighShort" : "biasRanHigh") : model.bias < 0 ? (compact ? "biasRanLowShort" : "biasRanLow") :
                                compact ? "biasOnTargetShort" : "biasOnTarget", pct1(absBias)));
                        b.title = `${b.textContent}\n${biasDef}`;
                    }
                    if (!compact) span(sub, "fg-above", this.t("aboveLine", count0(model.above), count0(model.paired)));
                }
                styleText(Array.from(summary.querySelectorAll<HTMLElement>(".fg-lead-value, .fg-metric-value")), "headline");
                styleText(Array.from(summary.querySelectorAll<HTMLElement>(".fg-sub, .fg-metric-label")), "sub");
            };
            buildSummary();
            // Item 4: at compact sizes the notices fold into one marker on the summary line; every notice
            // stays in its tooltip and in screen-reader text, and the plot keeps its height.
            const noteCount = () => noticeTexts.length === 1 ? this.t("noticeOne") : this.t("noticeMany", count0(noticeTexts.length));
            const fold = (el: HTMLElement) => {
                el.replaceChildren();
                el.className = "fg-notices fg-notices-folded";
                el.title = noticeTexts.join("\n");
                span(el, "fg-notice-marker", noteCount()).setAttribute("aria-hidden", "true");
                span(el, "fg-sr", noticeTexts.join(" "));
                summary.appendChild(el);
            };
            if (compact && notices) fold(notices);
            // ---- legend with drawn swatches ----
            let legendEl: HTMLElement | null = null;
            // Fix round 12, R7: in Rows the legend is offered at every size (the arrangement below draws it only where it
            // fits at no cost), so the title, drawn only with it, never swaps with it at a fixed height threshold.
            if (s.comparison.showLegend.value !== false && (style === "rows" || innerH >= 230)) {
                const legend = legendEl = document.createElement("div"); legend.className = "fg-legend"; content.appendChild(legend);
                // Card #1184 (G3): Legend card. Font, size and colour apply once saved; Bottom moves the legend below the plot.
                if (saved("legend", "fontSize")) legend.style.fontSize = `${bound(s.legend.fontSize.value, 11, 6, 40)}px`;
                const legendFamily = family("legend", "fontFamily", s.legend.fontFamily.value);
                if (legendFamily) legend.style.fontFamily = legendFamily;
                const legendColor = userColor("legend", "color", s.legend.color);
                if (legendColor) legend.style.color = legendColor;
                if (pick(s.legend.position, "top") === "bottom") { legend.style.order = "1"; legend.classList.add("fg-legend-bottom"); }
                const key = (text: string, draw: (svg: SVGSVGElement) => void) => {
                    const item = span(legend, "fg-key", "");
                    const svg = document.createElementNS(SVG_NS, "svg"); svg.setAttribute("width", "18"); svg.setAttribute("height", "10");
                    svg.setAttribute("aria-hidden", "true"); draw(svg); item.appendChild(svg); span(item, "fg-key-text", text);
                };
                const el = (svg: SVGSVGElement, tag: string, attrs: Record<string, string | number>) => {
                    const e = document.createElementNS(SVG_NS, tag); for (const k in attrs) e.setAttribute(k, String(attrs[k])); svg.appendChild(e);
                };
                const above = sign({ index: 0, actual: 2, forecast: 1, gap: 1, ape: 0 }), below = sign({ index: 0, actual: 1, forecast: 2, gap: -1, ape: 0 });
                if (style === "lines") {
                    key(this.t("legendActual"), svg => el(svg, "line", { x1: 1, x2: 17, y1: 5, y2: 5, stroke: colors.actual, "stroke-width": 2 }));
                    key(this.t("legendForecast"), svg => el(svg, "line", { x1: 1, x2: 17, y1: 5, y2: 5, stroke: colors.forecast, "stroke-width": 1.6, "stroke-dasharray": "4 3" }));
                } else if (style === "columns") {
                    key(this.t("legendAbove"), svg => el(svg, "rect", { x: 4, y: 1, width: 10, height: 8, rx: 1.5, fill: colors[above], stroke: hc ? ink : "none" }));
                    key(this.t("legendBelow"), svg => el(svg, "rect", twin ? { x: 4.75, y: 1.75, width: 8.5, height: 6.5, rx: 1.5, fill: surface, stroke: colors[below], "stroke-width": 1.5 } :
                        { x: 4, y: 1, width: 10, height: 8, rx: 1.5, fill: colors[below], stroke: hc ? ink : "none" }));
                } else {
                    key(this.t("legendForecast"), svg => el(svg, "circle", { cx: 9, cy: 5, r: 3.6, fill: surface, stroke: colors.forecast, "stroke-width": 1.8 }));
                    key(this.t("legendActual"), svg => el(svg, "circle", { cx: 9, cy: 5, r: 4, fill: hc ? ink : muted }));
                }
            }
            const plot = document.createElement("div"); plot.className = `fg-plot fg-plot-${style}`; content.appendChild(plot);
            // Card #1184 (G2): axis titles, outside the svg: the X title under the plot (the plot box is that much shorter),
            // the Y title in a column at the plot's left (the svg that much narrower). Each in its axis's font and colour.
            const axisTitle = (cls: string, text: string, fam: string | null, size: number, color: string | null) => {
                const el = document.createElement("div"); el.className = `fg-axis-title ${cls}`; el.textContent = text; el.title = text;
                if (fam) el.style.fontFamily = fam;
                el.style.fontSize = `${size}px`; if (color) el.style.color = color;
                return el;
            };
            const yTitleEl = plotted && chart.yShow && s.yAxis.showTitle.value === true ? axisTitle("fg-axis-title-y",
                style === "columns" ? this.t("gap") : `${actual.source.displayName} / ${forecast.source.displayName}`, chart.yFamily, chart.yFont ?? labelFont, chart.yColor) : null;
            const xTitleEl = plotted && chart.xShow && s.xAxis.showTitle.value === true ? axisTitle("fg-axis-title-x", category.source.displayName, chart.xFamily, chart.xFont ?? labelFont, chart.xColor) : null;
            const yTitleW = yTitleEl ? Math.ceil((chart.yFont ?? labelFont) * 1.5) : 0;
            if (xTitleEl) content.appendChild(xTitleEl);
            if (yTitleEl) { yTitleEl.style.width = `${yTitleW}px`; plot.style.paddingLeft = `${yTitleW}px`; plot.appendChild(yTitleEl); }
            const plotW = () => Math.max(0, plot.clientWidth - yTitleW);
            const font = bound(s.comparison.fontSize.value, 12, 9, 24);
            const density = Math.round(bound(s.comparison.labelDensity.value, 50, 0, 100));
            // Fix round 5, item 5: a short card sheds in order, never half-drawing: the title first, then the axis labels
            // (paint drops them), then the plot itself (a compact summary instead). Whatever is shed stays in the tooltip
            // and the accessible names.
            // Fix round 11, R4 (round 10 fix 4, re-applied): the title and the legend are chrome (priority 5) and give way to
            // everything else. The card is laid out without them first (summary form, header fit, plot or no plot); each
            // returns below only where the plot it leaves is complete and still shows everything the card shows without it.
            const needs = plotNeeds(style, font);
            // Card #1184 (G4): "Pins and a list": the numbered notes under the plot, as many whole lines as leave the plot its
            // full frame (at most 4; the rest counted), each note's full text in its own tooltip.
            let eventList: HTMLElement | null = null;
            if (events?.numbered) {
                const list = eventList = document.createElement("ol"); list.className = "fg-events";
                list.setAttribute("aria-label", this.t("eventsTitle"));
                const all = model.rows.map((r, k) => [periodLabel(r.index), notes[k]] as const).filter(([, t]) => !!t);
                const lineH = Math.ceil(labelFont * 1.35);
                const fit = Math.max(0, Math.min(4, all.length, Math.floor((plot.clientHeight - needs.any - 40) / lineH)));
                const shown = fit < all.length ? Math.max(0, fit - 1) : fit;
                all.slice(0, shown).forEach(([when, t], k) => {
                    const li = document.createElement("li"); li.className = "fg-event";
                    li.textContent = `${k + 1}. ${when}: ${t}`; li.title = li.textContent; list.appendChild(li);
                });
                if (shown < all.length && shown > 0) { const li = document.createElement("li"); li.className = "fg-event fg-event-more"; li.textContent = this.t("eventMore", count0(all.length - shown)); list.appendChild(li); }
                list.style.fontSize = `${labelFont}px`;
                if (shown > 0) content.insertBefore(list, plot.nextSibling); else eventList = null;
            }
            const titleProto = titleEl, legendProto = legendEl;
            let shedTitle = titleProto ? titleProto.textContent || "" : "";
            if (titleEl) { titleEl.remove(); titleEl = null; }
            legendEl?.remove();
            const rows: PaintedRow[] = model.rows.map(r => ({ ...r, label: periodLabel(r.index) }));
            // Card #1184 (G3): cross-highlight. Values stay the full figures; a period with neither value highlighted dims.
            const hlA = actual.highlights, hlF = forecast.highlights;
            this.hlDim = hlA || hlF ? rows.map(r => (hlA?.[r.index] ?? null) === null && (hlF?.[r.index] ?? null) === null) : null;
            // Fix round 10, fix 3: a Rows card uses the expanded summary (the Above forecast line) only where the plot it
            // leaves still draws every row whole with its headings, scale and Miss; elsewhere the compact summary, so the
            // extra line never costs a row, a heading or a row value (and a taller card never trades it back for one).
            // Fix round 11, R3: the same rule for Columns (the scorecard) and Lines (the Above forecast line): the expanded
            // summary only over a complete plot (plotComplete, which is rowsComplete for Rows); elsewhere the compact form.
            if (!compact && !plotComplete(style, rows, { width: plotW(), height: plot.clientHeight, font, axis, chart, percent: n => miss1(n), text: key => this.t(key),
                density, labelLast: s.comparison.labelLast.value !== false })) {
                compact = true; content.classList.add("fg-compact");
                buildSummary();
                if (notices) fold(notices);
            }
            // Fix round 7, finding 1: every header text is whole or absent at every size. When a header line runs past the
            // padded card, in order: each line stays on one line (ellipsis, full text in its tooltip); the smaller type
            // steps; the saved padding gives way (down to the bracket stroke); then lines are shed, lowest priority
            // first. A shed line stays in the summary's tooltip and screen-reader text; a notice whose marker cannot be
            // drawn whole stays in the summary's tooltip, its status region and the compact summary's name. No scrollbar.
            const shedLines: string[] = [];
            let shedNotices = false;
            const shedLine = (el: HTMLElement | null) => {
                if (!el) return false;
                shedLines.push(el.children.length ? Array.from(el.children).map(c => c.textContent || "").join(" ") : el.textContent || "");
                el.remove(); return true;
            };
            // The fit starts only where a header text is actually cut (past the card's edge, padding not counted), so a
            // render whose text already shows whole is left exactly as it was; once started, it fits inside the padding.
            const fitted = this.headerOverflow(content, [0, 0, 0, 0]);
            if (fitted) {
                content.classList.add("fg-fit-line");
                for (const el of Array.from(content.querySelectorAll<HTMLElement>(FIT_TEXT))) {
                    if (el.classList.contains("fg-bias")) el.title = `${el.textContent}\n${biasDef}`;
                    else if (!el.title && !el.closest("[title]")) el.title = el.textContent || "";
                }
                if (sub && notices?.classList.contains("fg-notices-folded")) sub.appendChild(notices);
                const steps: (() => boolean)[] = [
                    () => { content.classList.add("fg-fit-small"); return true; },
                    () => this.yieldPadding(content, pads),
                    () => { if (!titleEl) return false; shedTitle = titleEl.textContent || ""; titleEl.remove(); titleEl = null; return true; },
                    () => { const el = content.querySelector(".fg-legend"); el?.remove(); return !!el; },
                    () => { if (!notices || notices.classList.contains("fg-notices-folded")) return false; fold(notices); if (sub) sub.appendChild(notices); return true; },
                    ...[".fg-above", ".fg-scorecard > .fg-metric:last-child:not(.fg-bias)", ".fg-bias"].map(sel => () => shedLine(summary.querySelector<HTMLElement>(sel))),
                    () => { const el = content.querySelector(".fg-notice-marker"); if (!el) return false; el.remove(); shedNotices = true; return true; },
                    () => shedLine(summary.querySelector<HTMLElement>(".fg-lead-value, .fg-metric"))
                ];
                for (const step of steps) {
                    if (!this.headerOverflow(content, pads)) break;
                    step();
                }
            }
            // Fix round 9, A2: every summary figure not drawn (the compact card's Above forecast count, and any line the fit
            // shed) is named in the summary's tooltip and its screen-reader text, whether or not the plot is drawn.
            const unseen = [...(compact ? [this.t("aboveLine", count0(model.above), count0(model.paired))] : []), ...shedLines];
            const tip = [...unseen, ...(shedNotices ? noticeTexts : [])];
            if (tip.length) {
                summary.title = [...Array.from(summary.querySelectorAll<HTMLElement>(FIT_TEXT)).map(e => e.textContent || ""), ...tip].join("\n");
                if (unseen.length) span(summary, "fg-sr", unseen.join(". "));
            }
            const titled = (text: string) => shedTitle ? `${shedTitle}. ${text}` : text;
            const gapText = (n: number | null) => n === null ? unavailable : actualText(n);
            this.tooltipFor = row => [
                ...(shedTitle ? [{ displayName: this.t("titleShed"), value: shedTitle }] : []),
                { displayName: category.source.displayName, value: row.label },
                { displayName: actual.source.displayName, value: actualText(row.actual) },
                { displayName: forecast.source.displayName, value: forecastText(row.forecast) },
                { displayName: this.t("gap"), value: gapText(row.gap) },
                { displayName: this.t("ape"), value: pct2(row.ape) },
                // Card #1184 (G4): the period's event note, shift and staffing in its tooltip.
                ...(noteOf(row.index) ? [{ displayName: this.t("eventsTitle"), value: noteOf(row.index) as string }] : []),
                ...(textAt(shiftCol, row.index) ? [{ displayName: this.t("role_shift"), value: textAt(shiftCol, row.index) as string }] : [])
            ];
            const allow = this.host.hostCapabilities?.allowInteractions !== false;
            this.focusIndex = 0;
            const bind = (node: SVGElement, row: PaintedRow) => {
                const id = this.host.createSelectionIdBuilder().withCategory(category, row.index).createSelectionId();
                const i = this.marks.length;
                this.marks.push({ node, id, row });
                node.setAttribute("role", "button");
                node.setAttribute("data-i", String(i));
                node.setAttribute("tabindex", i === 0 ? "0" : "-1");
                node.setAttribute("aria-label", titled(`${row.label}: ${actual.source.displayName} ${actualText(row.actual)}; ${forecast.source.displayName} ${forecastText(row.forecast)}; ${this.t("gap")} ${gapText(row.gap)}; ${this.t("ape")} ${pct2(row.ape)}`));
                if (!allow) node.setAttribute("aria-disabled", "true");
            };
            if (plot.clientHeight < needs.any) {
                xTitleEl?.remove(); yTitleEl?.remove(); eventList?.remove(); plot.style.paddingLeft = "";
                // Too short for any plot: the summary line stands alone, and a compact element in the plot's place
                // carries the shed title and the series in its accessible name and its tooltip.
                plot.className = "fg-noplot";
                plot.setAttribute("role", "img"); plot.setAttribute("tabindex", "0");
                const items = [
                    ...(shedTitle ? [{ displayName: this.t("titleShed"), value: shedTitle }] : []),
                    { displayName: headLabel, value: headValue },
                    // Card #1184 (G2): the bias in the summary's own words ("Forecast ran low by 8.8%").
                    ...(showBias ? [{ displayName: this.t("bias"), value: model.bias === null ? biasPct(model.bias) :
                        this.t(model.bias > 0 ? "biasRanHigh" : model.bias < 0 ? "biasRanLow" : "biasOnTarget", pct1(absBias)) }] : []),
                    { displayName: this.t("above"), value: this.t("aboveOf", count0(model.above), count0(model.paired)) },
                    { displayName: this.t("periods"), value: count0(rows.length) },
                    // Fix round 7, finding 1: the notes ride in the compact summary's tooltip too.
                    ...(noticeTexts.length ? [{ displayName: noteCount(), value: noticeTexts.join("\n") }] : [])
                ];
                plot.setAttribute("aria-label", titled(this.t("plotHidden", count0(rows.length), headText(headLabel))));
                const show = (point?: [number, number]) => {
                    const box = plot.getBoundingClientRect();
                    this.host.tooltipService.show({ coordinates: point ?? [box.left + box.width / 2, box.top + box.height / 2], isTouchEvent: false, dataItems: items, identities: [] });
                    this.tooltipOpen = true;
                };
                const on = <K extends keyof HTMLElementEventMap>(name: K, fn: (e: HTMLElementEventMap[K]) => void) => {
                    plot.addEventListener(name, fn); this.cleanup.push(() => plot.removeEventListener(name, fn));
                };
                on("mouseenter", e => show([e.clientX, e.clientY])); on("focusin", () => show());
                on("mouseleave", () => this.hideTooltip()); on("focusout", () => this.hideTooltip());
                return;
            }
            // Fix round 12, R7: the Rows scroller's width, so the plan judges "3 rows in view" beside it.
            let scrollbar = 0;
            if (style === "rows") {
                const probe = document.createElement("div"); probe.className = "fg-rowbody";
                probe.style.cssText = "position:absolute;visibility:hidden;width:60px;height:20px;overflow-y:scroll";
                probe.appendChild(document.createElement("div")).style.height = "40px";
                plot.appendChild(probe); scrollbar = probe.offsetWidth - probe.clientWidth; probe.remove();
            }
            const paintOptions = (): PaintOptions => ({ chart, width: plotW(), height: plot.clientHeight, font, style, hc, ink, muted, textInk, textMuted, surface, grid, scrollbar,
                forecast: colors.forecast, actual: colors.actual, forecastText: asText("forecastColor", colors.forecast),
                labelLast: s.comparison.labelLast.value !== false, density, hollowBelow: twin,
                color: r => colors[sign(r)], shadeAlpha: r => authored(sign(r)) ? .3 : shade[sign(r)], textColor: r => textColors[sign(r)],
                axis, percent: n => miss1(n), text: key => this.t(key), bind });
            // Fix round 8, finding 1: Rows lacks `need` px to show Miss whole beside the category. The saved side padding
            // gives way first (split right and left, never under the 2 px bracket stroke) and the plot is painted again at
            // the wider width (again while it still lacks room: a scrollbar can appear at the new width); what is still
            // short moves Miss to its own line, or leaves it out (paint decides).
            const yieldFor = (draw: () => number) => {
                for (let need = draw(), k = 0; k < 4 && need > 0 && (pads[1] > 2 || pads[3] > 2); k++) {
                    const give = Math.min(need, pads[1] - 2 + pads[3] - 2);
                    const right = Math.min(pads[1] - 2, Math.ceil(give / 2)), left = Math.min(pads[3] - 2, give - right);
                    pads[1] -= right + Math.min(pads[1] - 2 - right, give - right - left); pads[3] -= left;
                    content.style.padding = pads.map(v => `${v}px`).join(" ");
                    need = draw();
                }
            };
            if ((titleProto || legendProto) && !fitted) {
                // Fix round 11, R4: what the plot shows is counted without painting (plotCounts), with no chrome and then with
                // each arrangement, best first: wrapped title and legend, wrapped title, one-line title (ellipsis, full text in
                // its tooltip) and legend, one-line title, legend alone. The first arrangement whose header fits whole, whose
                // plot is complete (Rows: its scale; Columns and Lines: the label band and room for the period axis) and whose
                // counts all match the counts without chrome is kept. Every count is a function of this size alone, so a card
                // shows the same at a size whether it was mounted there or resized to it.
                const prePads = pads.slice();
                const setPads = (v: number[]) => { pads.splice(0, 4, ...v); content.style.padding = pads.map(x => `${x}px`).join(" "); };
                const count = () => {
                    let got = { counts: [] as number[], complete: false, need: 0, scroll: false, cols: 0 };
                    yieldFor(() => (got = plotCounts(rows, { ...paintOptions(), scrollbar })).need);
                    setPads(prePads);
                    return got;
                };
                const baseGot = count(), base = baseGot.counts;
                // Fix round 12, R7: where the rows scroll even with no title and no legend, every row is reachable by
                // scrolling, so rows in view do not outrank the chrome: the title and the legend are drawn (the legend
                // first, it ranks above the title) as long as the heads, the scale and every row value stay and at least
                // 3 whole rows stay in view. Where the list is whole, they are drawn only where they cost no whole row and
                // no row value.
                const scrolling = style === "rows" && baseGot.scroll;
                // In priority order: the legend and the title wait for the heads and the scale (they rank above them).
                const chromeOrder = !scrolling || (base[1] > 0 && base[3] > 0);
                const place = (title: "wrap" | "line" | null, legend: boolean): HTMLElement | null => {
                    content.querySelector(".fg-title")?.remove(); content.querySelector(".fg-legend")?.remove();
                    let el: HTMLElement | null = null;
                    if (title && titleProto) {
                        el = titleProto;
                        el.classList.toggle("fg-title-line", title === "line");
                        if (title === "line") el.title = el.textContent || ""; else el.removeAttribute("title");
                        content.insertBefore(el, content.firstChild);
                    }
                    if (legend && legendProto) content.insertBefore(legendProto, plot);
                    return el;
                };
                // Fix round 13, L2: the legend leaves at most once per ladder. Its room is tested beside every element
                // that outranks it in that element's largest form, so a taller or wider card never takes it back for one:
                // the summary in its expanded form (where it is compact, the legend is tested with the expanded form's
                // extra height kept free), and in Columns and Lines the title wrapped (below). Over a scrolling Rows list the
                // summary is always compact (the expanded form needs every row whole), so the test there is unchanged.
                let summaryGrow = 0;
                if (legendProto && compact && !scrolling) {
                    // Measured by building the expanded summary in place, then putting the compact one back node for node.
                    const h0 = summary.getBoundingClientRect().height, kept = Array.from(summary.childNodes), keptClass = summary.className, keptSub = sub;
                    compact = false; content.classList.remove("fg-compact"); buildSummary();
                    summaryGrow = Math.max(0, summary.getBoundingClientRect().height - h0);
                    compact = true; content.classList.add("fg-compact");
                    summary.replaceChildren(...kept); summary.className = keptClass; sub = keptSub;
                }
                const holds = (title: "wrap" | "line" | null, legend: boolean) => {
                    place(title, legend);
                    if (legend && summaryGrow > 0) setPads([prePads[0], prePads[1], prePads[2] + summaryGrow, prePads[3]]);
                    if (plot.clientHeight < needs.any || this.headerOverflow(content, pads)) { setPads(prePads); return false; }
                    const got = count();
                    if (scrolling) return got.complete && got.scroll && got.counts[1] === base[1] && got.counts[3] === base[3] &&
                        got.cols === baseGot.cols && got.counts[0] >= Math.min(3, rows.length);
                    return got.complete && got.counts.length === base.length && got.counts.every((v, i) => v >= base[i]);
                };
                const tries: ["wrap" | "line" | null, boolean][] = [];
                if (style === "rows") {
                    // Rows: the legend ranks above the title, so the title is drawn only with the legend (where the card
                    // has one): it never takes the legend's place, and the two never swap as the card grows. Over a
                    // scrolling list the title is one line (full text in its tooltip): a title that wraps as the card grows
                    // would cost rows in view without anything arriving.
                    const forms = titleProto ? (scrolling ? ["line"] as const : ["wrap", "line"] as const) : [];
                    if (legendProto) { for (const t of forms) tries.push([t, true]); tries.push([null, true]); }
                    else for (const t of forms) tries.push([t, false]);
                } else if (titleProto) {
                    // Fix round 13, L2: the legend ranks below the title here, so it is drawn only beside the title's largest
                    // form (wrapped): beside a one-line title, or alone, it would give way when the title wraps or arrives.
                    if (legendProto) tries.push(["wrap", true]);
                    tries.push(["wrap", false], ["line", false]);
                } else if (legendProto) tries.push([null, true]);
                const pick = chromeOrder ? tries.find(([t, l]) => holds(t, l)) : undefined;
                const el = place(pick?.[0] ?? null, pick?.[1] ?? false);
                if (el) {
                    titleEl = el; shedTitle = "";
                    // A one-line title that is not shortened is the wrapped title exactly: no one-line class or tooltip.
                    if (pick?.[0] === "line" && el.scrollWidth <= el.clientWidth + .5) { el.classList.remove("fg-title-line"); el.removeAttribute("title"); }
                }
            }
            // Card #1190 (Neil 2026-12-11): a legend at Bottom sits under the main chart's period axis, above the staffing
            // strip, not under the strip. The arrangement above was chosen with the legend under the whole plot; here it
            // moves into the plot between the chart and the strip, and the plan keeps the room it took (legendRoom), so the
            // chart and the strip keep the sizes the arrangement was judged at. Where no strip is painted (none bound, Rows,
            // too short) the legend stays where it was: only legend Bottom with a strip drawn changes.
            const legendBottom = chart.strip ? content.querySelector<HTMLElement>(".fg-legend.fg-legend-bottom") : null;
            if (legendBottom) {
                const h0 = plot.clientHeight;
                legendBottom.remove();
                const gained = plot.clientHeight - h0;
                Object.assign(legendBottom.style, { order: "", margin: "0", boxSizing: "border-box", alignContent: "center" });
                plot.appendChild(legendBottom);
                const own = Math.ceil(legendBottom.getBoundingClientRect().height);
                legendBottom.remove();
                chart.legendRoom = Math.max(gained, own);
                legendBottom.style.height = `${chart.legendRoom}px`;
            }
            const paintAll = () => yieldFor(() => { plot.replaceChildren(...(yTitleEl ? [yTitleEl] : [])); this.marks = []; return paint(plot, rows, paintOptions()); });
            paintAll();
            if (legendBottom) {
                const stripSvg = plot.querySelector(".fg-strip");
                if (stripSvg) plot.insertBefore(legendBottom, stripSvg);
                else {
                    chart.legendRoom = 0;
                    Object.assign(legendBottom.style, { order: "1", margin: "", boxSizing: "", alignContent: "", height: "" });
                    content.insertBefore(legendBottom, plot);
                    paintAll();
                }
            }
            this.wire(plot);
            // "Flare colour only": one flare-coloured glow, as before. "All selected colours": each mark glows in its own colour
            // (an SVG blur of the plot itself), so the selected series colours are never tinted by the flare.
            if (theme.neon && !hc) plot.style.filter = theme.neonScope === "flare" ? neonFilter(theme.neonColor, theme.glow) : this.ownColourGlow(plot, theme.glow);
            this.applySelection();
        } catch (error) {
            failed = true;
            this.clear();
            this.host.eventService.renderingFailed(options, String(error));
            return;
        } finally {
            // The finally branch also covers every setup, licensing and numeric early return.
            if (!failed) this.host.eventService.renderingFinished(options);
        }
    }
    public getFormattingModel(): powerbi.visuals.FormattingModel {
        return this.service.buildFormattingModel(this.settings);
    }
    public destroy(): void {
        this.gate.dispose();
        this.destroyed = true; this.last = undefined; this.clear();
        this.root.removeEventListener("contextmenu", this.context);
        this.root.removeEventListener("keydown", this.key);
        this.root.removeEventListener("click", this.backgroundClick);
    }
}
