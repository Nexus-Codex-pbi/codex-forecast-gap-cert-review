import powerbi from "powerbi-visuals-api";
import { formattingSettings as f } from "powerbi-visuals-utils-formattingmodel";
import { CodexThemeSettings } from "./shared/codexThemeSettings";
import { BackgroundSettings } from "./shared/backgroundSettings";
import { TitleSettings } from "./shared/titleSettings";
import { LicenceSettings } from "./shared/licenceSettings";
import { BorderSettings } from "./shared/borderSettings";
import { CardSignatureSettings } from "./shared/cardSignatureSettings";
import { PaneCard, groupFromCard } from "./paneLayout";
import { SummaryCard, LinesCard, XAxisCard, YAxisCard, GridlinesCard, LegendCard, DataLabelsCard, EventsCard, ShiftBandsCard, StaffingCard } from "./chartSettings";
const toggle = (name: string, displayName: string, value: boolean) => new f.ToggleSwitch({ name, displayName, value });
const numeric = (name: string, displayName: string, value: number, min: number, max: number) => new f.NumUpDown({
    name, displayName, value, options: {
        minValue: { type: powerbi.visuals.ValidatorType.Min, value: min },
        maxValue: { type: powerbi.visuals.ValidatorType.Max, value: max }
    }
});
const color = (name: string, displayName: string, value: string) => new f.ColorPicker({
    name, displayName, value: { value }, instanceKind: powerbi.VisualEnumerationInstanceKinds.ConstantOrRule
});
class Comparison extends f.SimpleCard {
    name = "comparison"; displayName = "Comparison";
    style = new f.ItemDropdown({ name: "style", displayName: "Style", items: [
        { value: "lines", displayName: "Shaded gap lines" },
        { value: "columns", displayName: "Gap columns" },
        { value: "rows", displayName: "Dumbbell month rows" }
    ], value: { value: "lines", displayName: "Shaded gap lines" } });
    polarity = new f.ItemDropdown({ name: "polarity", displayName: "Actual above forecast is", items: [
        { value: "good", displayName: "Good" }, { value: "bad", displayName: "Bad" }, { value: "neutral", displayName: "Neutral" }
    ], value: { value: "good", displayName: "Good" } });
    showBias = toggle("showBias", "Show bias", true);
    showLegend = toggle("showLegend", "Show legend", true);
    labelLast = toggle("labelLast", "Label last actual", true);
    fontSize = numeric("fontSize", "Label font size", 12, 9, 24);
    // Item 6 (fix round 4): how many gap labels to show. Axis labels thin automatically, as native axes do.
    labelDensity = new f.Slider({ name: "labelDensity", displayName: "Label density",
        description: "Lines and Columns: how many gap labels to show, from 0 (none) to 100 (as many as fit). Larger gaps are labelled first; labels never overlap each other, the marks or the axes. Rows always shows every gap in its Gap column.",
        descriptionKey: "comparison_labelDensity_Desc", value: 50, options: {
            minValue: { type: powerbi.visuals.ValidatorType.Min, value: 0 },
            maxValue: { type: powerbi.visuals.ValidatorType.Max, value: 100 },
            unitSymbol: "%"
        } });
    // Card #1184 (G2): Top band (1.0.0.1) or beside each gap.
    labelPosition = new f.ItemDropdown({ name: "labelPosition", displayName: "Gap label position", items: [
        { value: "top", displayName: "Top band" }, { value: "along", displayName: "Along the lines" }
    ], value: { value: "top", displayName: "Top band" } });
    displayUnits = new f.ItemDropdown({ name: "displayUnits", displayName: "Display units", items: [
        { value: "auto", displayName: "Auto" }, { value: "none", displayName: "None" },
        { value: "thousands", displayName: "Thousands" }, { value: "millions", displayName: "Millions" },
        { value: "billions", displayName: "Billions" }
    ], value: { value: "auto", displayName: "Auto" } });
    actualColor = color("actualColor", "Actual", "#242433");
    forecastColor = color("forecastColor", "Forecast", "#8056cf");
    positiveColor = color("positiveColor", "Positive", "#217a40");
    negativeColor = color("negativeColor", "Negative", "#b52a65");
    neutralColor = color("neutralColor", "Neutral", "#a36309");
    // Format parity 2026-12-03 (Neil: no text colour that cannot be adjusted). Unset, each keeps the theme-derived ink it
    // always had (visual.ts `ink` / `muted`); set, it is painted as set under Automatic and contrast-guarded under a
    // forced Codex Theme mode, as the title colour is. High contrast still wins. The swatch defaults are the light-theme inks.
    textColor = color("textColor", "Text", "#242433");
    secondaryTextColor = color("secondaryTextColor", "Secondary text", "#61616f");
    slices = [this.style, this.polarity, this.showBias, this.showLegend, this.labelLast, this.fontSize, this.labelDensity, this.labelPosition, this.displayUnits,
        this.actualColor, this.forecastColor, this.positiveColor, this.negativeColor, this.neutralColor, this.textColor, this.secondaryTextColor];
}
class Background extends BackgroundSettings {
    show = toggle("show", "Show background", true);
    constructor() { super(); this.slices.unshift(this.show); }
}
class Padding extends f.SimpleCard {
    name = "contentPadding"; displayName = "Content padding";
    top = numeric("top", "Top", 12, 0, 80);
    right = numeric("right", "Right", 12, 0, 80);
    bottom = numeric("bottom", "Bottom", 12, 0, 80);
    left = numeric("left", "Left", 12, 0, 80);
    slices = [this.top, this.right, this.bottom, this.left];
}
export class Settings extends f.Model {
    comparison = new Comparison();
    // Fix round 14, F4 (owner, 2026-11-21): the certified Codex Theme card, its six properties and nothing added.
    codexTheme = new CodexThemeSettings();
    background = new Background();
    titleSettings = new TitleSettings();
    contentPadding = new Padding();
    // Format parity 2026-12-03: the suite's Border and Corner Accents cards. Border is off by default (nothing drawn, as
    // before). Corner Accents stays on by default: this visual has always drawn its corner brackets on every render, so
    // saved reports keep them; the card can now turn them off or recolour them.
    visualBorder = new BorderSettings();
    cardSignature = new CardSignatureSettings();
    licence = new LicenceSettings();
    // Card #1184 (G2): new objects, additions only.
    summary = new SummaryCard();
    lines = new LinesCard();
    xAxis = new XAxisCard();
    yAxis = new YAxisCard();
    gridlines = new GridlinesCard();
    // Card #1184 (G3): native parity. Legend on/off stays Comparison > Show legend; data label size stays Label font size.
    legend = new LegendCard();
    dataLabels = new DataLabelsCard();
    // Card #1184 (G4): the optional roles' cards (each draws nothing until its field is bound; the strip is off by default).
    events = new EventsCard();
    shiftBands = new ShiftBandsCard();
    staffing = new StaffingCard();
    /** The cards that own capabilities objects, in their 1.0.0.1 order. Every slice of each is bound to that card's
     *  object (paneLayout.ts), whichever pane card shows it. */
    objectCards: f.SimpleCard[] = [this.comparison, this.codexTheme, this.background, this.titleSettings, this.contentPadding, this.cardSignature, this.visualBorder, this.licence,
        this.summary, this.lines, this.xAxis, this.yAxis, this.gridlines, this.legend, this.dataLabels, this.events, this.shiftBands, this.staffing];
    // Card #1184 (G1): Appearance (Theme first), Chart settings, then the Licence card last. Built in the constructor,
    // after the display-name keys are set. Pane only: every slice stays on its own capabilities object.
    appearance!: PaneCard;
    chartSettings!: PaneCard;
    cards: (f.SimpleCard | f.CompositeCard)[] = [];
    constructor() {
        super();
        for (const card of this.objectCards) {
            card.displayNameKey = card.name;
            const visit = (item: object) => {
                if (!item || typeof item !== "object") return;
                const node = item as { name?: string; displayName?: string; displayNameKey?: string };
                if (node.name && node.displayName) node.displayNameKey = `${card.name}_${node.name}`;
                for (const [key, value] of Object.entries(item)) {
                    if (key === "items" && Array.isArray(value)) value.forEach(v => { v.displayNameKey = `${card.name}_${node.name}_${v.value}`; });
                    else if (value && typeof value === "object" && key !== "value") {
                        if (Array.isArray(value)) value.forEach(visit); else visit(value);
                    }
                }
            };
            card.slices.forEach(visit);
            if (card.topLevelSlice && !card.slices.includes(card.topLevelSlice)) visit(card.topLevelSlice);
        }
        this.appearance = new PaneCard("appearance", "Appearance", [
            groupFromCard(this.codexTheme, { name: "appearanceTheme", displayName: "Theme", displayNameKey: "appearanceTheme" }),
            groupFromCard(this.titleSettings, { name: "appearanceTitle", toggle: this.titleSettings.showTitle }),
            groupFromCard(this.background, { name: "appearanceBackground", toggle: this.background.show }),
            groupFromCard(this.visualBorder, { name: "appearanceBorder" }),
            groupFromCard(this.cardSignature, { name: "appearanceCornerAccents" }),
            groupFromCard(this.contentPadding, { name: "appearancePadding", displayName: "Padding", displayNameKey: "appearancePadding" })
        ]);
        this.chartSettings = new PaneCard("chartSettings", "Chart settings", [
            groupFromCard(this.comparison, { name: "chartComparison" }),
            groupFromCard(this.summary, { name: "chartSummary" }),
            groupFromCard(this.lines, { name: "chartLines" }),
            groupFromCard(this.xAxis, { name: "chartXAxis" }),
            groupFromCard(this.yAxis, { name: "chartYAxis" }),
            groupFromCard(this.gridlines, { name: "chartGridlines" }),
            groupFromCard(this.legend, { name: "chartLegend" }),
            groupFromCard(this.dataLabels, { name: "chartDataLabels" }),
            groupFromCard(this.events, { name: "chartEvents" }),
            groupFromCard(this.shiftBands, { name: "chartShiftBands" }),
            groupFromCard(this.staffing, { name: "chartStaffing" })
        ]);
        // The licence card is its own object's card, shown as-is (licence.key), last.
        this.cards = [this.appearance, this.chartSettings, this.licence];
    }
}
export function bound(value: unknown, fallback: number, min: number, max: number): number {
    return typeof value === "number" && Number.isFinite(value) ? Math.max(min, Math.min(max, value)) : fallback;
}
