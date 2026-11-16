import powerbi from "powerbi-visuals-api";
import "./../style/visual.less";
import { FormattingSettingsService } from "powerbi-visuals-utils-formattingmodel";
import { Settings, bound } from "./settings";
import { compute, GapRow } from "./model";
import { paint, PaintedRow } from "./renderers";
import { LicenseGate } from "./shared/licensing";
import { resolveCodexTheme, neonFilter } from "./shared/codexThemeSettings";
import { toRgba, surfaceTone } from "./shared/colorHelpers";
import { formatModelNumber } from "./shared/numberFormat";
import { makeCornerBrackets, CardSignatureHandle } from "./shared/cardSignature";
import IVisual = powerbi.extensibility.visual.IVisual;
import IVisualHost = powerbi.extensibility.visual.IVisualHost;
import VisualUpdateOptions = powerbi.extensibility.visual.VisualUpdateOptions;
import VisualConstructorOptions = powerbi.extensibility.visual.VisualConstructorOptions;
import ISelectionId = powerbi.visuals.ISelectionId;

export class Visual implements IVisual {
    private root: HTMLElement;
    private host: IVisualHost;
    private settings = new Settings();
    private service: FormattingSettingsService;
    private gate: LicenseGate;
    private selection: powerbi.extensibility.ISelectionManager;
    private loc: powerbi.extensibility.ILocalizationManager;
    private last?: VisualUpdateOptions;
    private destroyed = false;
    private tooltipOpen = false;
    private cleanup: (() => void)[] = [];
    private marks: { node: SVGElement; id: ISelectionId }[] = [];
    private signature?: CardSignatureHandle;
    private context = (event: MouseEvent) => {
        event.preventDefault();
        const item = this.marks.find(m => m.node.contains(event.target as Node));
        this.selection.showContextMenu(item?.id || {}, { x: event.clientX, y: event.clientY });
    };
    private key = (event: KeyboardEvent) => {
        if (event.key !== "Escape") return;
        if (this.tooltipOpen) this.hideTooltip();
        else if (this.selection.getSelectionIds().length) this.selection.clear().then(() => this.applySelection());
        else return;
        event.preventDefault(); event.stopPropagation();
    };
    private backgroundClick = (event: MouseEvent) => {
        if (this.host.hostCapabilities?.allowInteractions === false || event.ctrlKey || event.metaKey || this.marks.some(m => m.node.contains(event.target as Node))) return;
        this.selection.clear().then(() => this.applySelection());
    };
    constructor(options: VisualConstructorOptions) {
        this.root = options.element; this.host = options.host;
        this.root.classList.add("forecast-gap");
        this.loc = this.host.createLocalizationManager();
        this.service = new FormattingSettingsService(this.loc);
        this.selection = this.host.createSelectionManager();
        this.selection.registerOnSelectCallback?.(() => this.applySelection());
        this.root.addEventListener("contextmenu", this.context);
        this.root.addEventListener("keydown", this.key);
        this.root.addEventListener("click", this.backgroundClick);
        this.gate = new LicenseGate(this.host, () => { if (!this.destroyed && this.last) this.update(this.last); }, "forecast-gap");
    }
    private t(key: string): string { return this.loc.getDisplayName(key); }
    private hideTooltip(): void {
        if (this.tooltipOpen) this.host.tooltipService.hide({ immediately: true, isTouchEvent: false });
        this.tooltipOpen = false;
    }
    private clear(): void {
        this.hideTooltip();
        this.cleanup.splice(0).forEach(fn => fn());
        this.signature?.destroy(); this.signature = undefined;
        this.root.replaceChildren(); this.marks = [];
    }
    private applySelection(): void {
        if (this.destroyed) return;
        const selected = this.selection.getSelectionIds();
        for (const mark of this.marks) {
            const active = selected.some(id => (id as ISelectionId).equals(mark.id));
            mark.node.setAttribute("aria-pressed", String(active));
            mark.node.style.opacity = selected.length && !active ? ".35" : "1";
        }
    }
    public update(options: VisualUpdateOptions): void {
        if (this.destroyed) return;
        this.last = options;
        this.host.eventService.renderingStarted(options);
        let failed = false;
        try {
            this.clear();
            this.root.style.width = `${Math.max(0, options.viewport.width)}px`;
            this.root.style.height = `${Math.max(0, options.viewport.height)}px`;
            if (this.gate.blockedThisFrame(options.dataViews)) { this.root.style.background = "transparent"; return; }
            const dv = options.dataViews?.[0];
            this.settings = dv ? this.service.populateFormattingSettingsModel(Settings, dv) : new Settings();
            const s = this.settings, palette = this.host.colorPalette, hc = palette.isHighContrast;
            s.codexTheme.reveal();
            const bg = s.background.backgroundColor.value.value;
            const theme = resolveCodexTheme(s.codexTheme, { hcActive: hc, autoBgHex: bg, autoTheme: surfaceTone(bg),
                autoTransparencyPct: bound(s.background.transparency.value, 0, 0, 100), behindHex: palette.background?.value || "#ffffff" });
            const dark = theme.theme === "dark", ink = hc ? palette.foreground.value : dark ? "#f2f2f7" : "#242433";
            const surface = hc ? palette.background.value : theme.surfaceHex;
            this.root.style.background = hc ? surface : s.background.show.value ? toRgba(theme.bgHex, theme.transparencyPct) : "transparent";
            this.root.style.color = ink;
            this.root.style.setProperty("--fg-ink", ink);
            this.root.style.setProperty("--fg-surface", surface);
            this.root.style.setProperty("--fg-scroll", hc ? ink : dark ? "#797986" : "#707080");
            this.signature = makeCornerBrackets(this.root, hc ? ink : theme.neon ? theme.neonColor : dark ? "#bea4ed" : "#8056cf",
                { size: 20, thickness: 2, cardRadius: 0, glowMix: 0, highContrast: hc });
            const content = document.createElement("div"); content.className = "fg-content"; this.root.appendChild(content);
            const pad = s.contentPadding;
            content.style.padding = [pad.top, pad.right, pad.bottom, pad.left].map(v => `${bound(v.value, 12, 0, 80) + 2}px`).join(" ");
            const title = s.titleSettings;
            if (title.showTitle.value && title.titleText.value) {
                const el = document.createElement("div"); el.className = "fg-title"; el.textContent = title.titleText.value;
                Object.assign(el.style, { fontFamily: title.titleFontFamily.value, fontSize: `${bound(title.titleFontSize.value, 14, 9, 36)}px`,
                    fontWeight: title.titleBold.value ? "700" : "400", fontStyle: title.titleItalic.value ? "italic" : "normal",
                    textDecoration: title.titleUnderline.value ? "underline" : "none", textAlign: title.titleAlign.value,
                    color: hc ? ink : dv?.metadata.objects?.titleSettings?.titleColor && s.codexTheme.keepReportColours.value ? title.titleColor.value.value : ink });
                content.appendChild(el);
            }
            const notice = (key: string, suffix = "") => {
                const el = document.createElement("div"); el.className = "fg-notice"; el.setAttribute("role", "status");
                el.textContent = this.t(key) + suffix; content.appendChild(el);
            };
            if (!dv) { notice("setup"); return; }
            const categories = dv.categorical?.categories?.filter(c => c.source.roles?.period) || [];
            const actuals = dv.categorical?.values?.filter(c => c.source.roles?.actual) || [];
            const forecasts = dv.categorical?.values?.filter(c => c.source.roles?.forecast) || [];
            if (categories.length > 1 || actuals.length > 1 || forecasts.length > 1) { notice("ambiguous"); return; }
            let missing = false;
            for (const [length, message] of [[categories.length, "missingPeriod"], [actuals.length, "missingActual"], [forecasts.length, "missingForecast"]] as [number, string][]) {
                if (!length) { notice(message); missing = true; }
            }
            if (missing) return;
            const category = categories[0], actual = actuals[0], forecast = forecasts[0];
            if (!category.values.length) { notice("empty"); return; }
            const count = Math.min(1000, category.values.length);
            const model = compute(Array.from({ length: count }, (_, i) => ({ actual: actual.values[i], forecast: forecast.values[i] })));
            if (dv.metadata.segment) notice("subset");
            if (category.values.length >= 1000) notice("rowCap");
            if (model.skipped) notice("skipped", `: ${model.skipped}`);
            if (model.zeroActual) notice("zeroActual", `: ${model.zeroActual}`);
            if (model.overflow) notice("overflow");
            if (model.rows.some(r => r.actual !== null && r.actual < 0)) notice("negativeBias");
            if (!model.paired) { notice("noPairs"); return; }
            const percent = (n: number | null) => n === null ? this.t("unavailable") : `${n.toLocaleString(this.host.locale, { maximumFractionDigits: 2 })}%`;
            const format = (n: number | null, fmt = actual.source.format) => {
                if (n === null) return this.t("unavailable");
                if (Math.abs(n) >= 1e12 || (n !== 0 && Math.abs(n) < 1e-4)) return n.toExponential(3) + (fmt?.includes("%") ? ` ${this.t("fractionUnit")}` : "");
                return formatModelNumber(n, fmt, this.host.locale);
            };
            const header = document.createElement("div"); header.className = "fg-summary"; content.appendChild(header);
            const metric = (key: string, value: string) => {
                const el = document.createElement("div"); el.className = "fg-metric";
                const label = document.createElement("span"); label.textContent = this.t(key);
                const number = document.createElement("strong"); number.textContent = value;
                el.append(label, number); header.appendChild(el);
            };
            metric("mape", percent(model.mape));
            if (s.comparison.showBias.value) metric("bias", percent(model.bias));
            metric("above", `${model.above} / ${model.paired}`);
            const explicit = dv.metadata.objects?.comparison;
            const resolve = (key: "actualColor" | "forecastColor" | "positiveColor" | "negativeColor" | "neutralColor", fallback: string) =>
                hc ? ink : explicit?.[key] && s.codexTheme.keepReportColours.value ? s.comparison[key].value.value : fallback;
            const colors = { actual: resolve("actualColor", ink), forecast: resolve("forecastColor", dark ? "#bea4ed" : "#8056cf"),
                positive: resolve("positiveColor", dark ? "#a3dd55" : "#217a40"), negative: resolve("negativeColor", dark ? "#f67da7" : "#b52a65"),
                neutral: resolve("neutralColor", dark ? "#edc65d" : "#a36309") };
            const polarity = s.comparison.polarity.value?.value ?? "good";
            const color = (r: GapRow) => r.actual === null || r.forecast === null || r.actual === r.forecast || polarity === "neutral" ? colors.neutral :
                ((r.actual > r.forecast) !== (polarity === "bad")) ? colors.positive : colors.negative;
            const style = ["lines", "columns", "rows"].includes(String(s.comparison.style.value?.value)) ? String(s.comparison.style.value?.value) : "lines";
            if (s.comparison.showLegend.value) {
                const legend = document.createElement("div"); legend.className = "fg-legend";
                const keys = style === "columns" ? ["legendGap"] : style === "rows" ? ["legendDot", "legendRing"] : ["legendActual", "legendForecast"];
                keys.forEach(key => { const item = document.createElement("span"); item.textContent = this.t(key); legend.appendChild(item); });
                content.appendChild(legend);
            }
            const plot = document.createElement("div"); plot.className = "fg-plot"; content.appendChild(plot);
            const font = bound(s.comparison.fontSize.value, 12, 9, 24);
            const rows: PaintedRow[] = model.rows.map(r => ({ ...r, label: category.values[r.index] instanceof Date ?
                (category.values[r.index] as Date).toLocaleDateString(this.host.locale) : String(category.values[r.index] ?? this.t("unavailable")) }));
            const bind = (node: SVGElement, row: PaintedRow) => {
                const id = this.host.createSelectionIdBuilder().withCategory(category, row.index).createSelectionId();
                this.marks.push({ node, id });
                const dataItems = [
                    { displayName: category.source.displayName, value: row.label },
                    { displayName: actual.source.displayName, value: format(row.actual) },
                    { displayName: forecast.source.displayName, value: format(row.forecast, forecast.source.format) },
                    { displayName: this.t("gap"), value: format(row.gap) },
                    { displayName: this.t("ape"), value: percent(row.ape) }
                ];
                node.setAttribute("role", "button"); node.setAttribute("tabindex", "0");
                node.setAttribute("aria-label", dataItems.map(item => `${item.displayName}: ${item.value}`).join("; "));
                const show = (event: Event) => {
                    const box = node.getBoundingClientRect();
                    const point = event instanceof MouseEvent ? [event.clientX, event.clientY] : [box.left + box.width / 2, box.top + box.height / 2];
                    this.host.tooltipService.show({ coordinates: point, isTouchEvent: false, dataItems, identities: [id] }); this.tooltipOpen = true;
                };
                const click = (event: MouseEvent | KeyboardEvent) => {
                    if (this.host.hostCapabilities?.allowInteractions === false) return;
                    event.stopPropagation();
                    this.selection.select(id, event.ctrlKey || event.metaKey).then(() => this.applySelection());
                };
                const keyboard = (event: KeyboardEvent) => {
                    if (event.key === "Enter" || event.key === " ") { event.preventDefault(); click(event); }
                };
                const listen = (name: string, listener: EventListener) => {
                    node.addEventListener(name, listener); this.cleanup.push(() => node.removeEventListener(name, listener));
                };
                listen("click", click as EventListener); listen("keydown", keyboard as EventListener);
                listen("mouseenter", show); listen("focus", show);
                listen("mouseleave", () => this.hideTooltip()); listen("blur", () => this.hideTooltip());
            };
            paint(plot, rows, { width: plot.clientWidth, height: plot.clientHeight, font, style, hc, ink, surface,
                forecast: colors.forecast, actual: colors.actual, grid: hc ? ink : dark ? "#51515d" : "#ceced8",
                labelLast: s.comparison.labelLast.value, color, number: (n, pct) => pct ? percent(n) : format(n), text: key => this.t(key), bind });
            if (theme.neon && !hc) plot.style.filter = neonFilter(theme.neonColor, theme.glow);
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
