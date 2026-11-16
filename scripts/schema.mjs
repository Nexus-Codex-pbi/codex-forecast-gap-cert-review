import { readFileSync, writeFileSync } from "node:fs";
const obj = file => JSON.parse(readFileSync(`../_shared/formatting/${file}.json`));
const fill = { fill: { solid: { color: true } } }, num = { numeric: true }, bool = { bool: true };
const property = (displayName, type) => ({ displayName, type });
const enumeration = pairs => ({ enumeration: pairs.map(([value, displayName]) => ({ value, displayName })) });
const objects = {
    ...obj("codexThemeObject"), ...obj("backgroundObject"), ...obj("titleObject"),
    comparison: { displayName: "Comparison", properties: {
        style: property("Style", enumeration([["lines", "Shaded gap lines"], ["columns", "Gap columns"], ["rows", "Dumbbell month rows"]])),
        polarity: property("Actual above forecast is", enumeration([["good", "Good"], ["bad", "Bad"], ["neutral", "Neutral"]])),
        showBias: property("Show bias", bool), showLegend: property("Show legend", bool),
        labelLast: property("Label last actual", bool), fontSize: property("Label font size", num),
        displayUnits: property("Display units", enumeration([["auto", "Auto"], ["none", "None"], ["thousands", "Thousands"], ["millions", "Millions"], ["billions", "Billions"]])),
        actualColor: property("Actual", fill), forecastColor: property("Forecast", fill),
        positiveColor: property("Positive", fill), negativeColor: property("Negative", fill), neutralColor: property("Neutral", fill)
    }},
    contentPadding: { displayName: "Content padding", properties: Object.fromEntries(["top", "right", "bottom", "left"].map(n => [n, property(n[0].toUpperCase() + n.slice(1), num)])) },
    licence: { displayName: "Licence", properties: { key: property("Suite key", { text: true }) } }
};
objects.codexTheme.properties.keepReportColours = property("Keep report colours", bool);
objects.background.properties.show = property("Show background", bool);
const resources = {
    period: "Period", actual: "Actual", forecast: "Forecast",
    setup: "Add Period, Actual and Forecast to compare values.",
    missingPeriod: "Add a Period field.", missingActual: "Add an Actual measure.", missingForecast: "Add a Forecast measure.",
    ambiguous: "Use exactly one field in each role.",
    empty: "No periods received.", noPairs: "No complete numeric Actual / Forecast pairs.",
    rowCap: "Showing the first {0} periods received; more data is available. Filter the report to see the rest.",
    skipped: "{0} incomplete pairs excluded", zeroActual: "{0} zero actuals excluded from MAPE",
    overflow: "Some calculations exceed the supported numeric range.",
    negativeBias: "Actuals sum below zero: bias divides by the size of that total, so positive still means the forecast ran high.",
    mape: "MAPE", bias: "Bias", biasLine: "Bias {0}, {1}", biasLabel: "Bias, {0}",
    ranHigh: "forecast ran high", ranLow: "forecast ran low", onTarget: "forecast on target",
    biasDefinition: "Bias = (sum of forecast - sum of actual) / |sum of actual|, over complete pairs. Positive means the forecast ran high; negative means it ran low.",
    above: "Above forecast", aboveOf: "{0} of {1}", aboveLine: "{0} of {1} above forecast",
    gap: "Gap", ape: "Absolute percentage error", miss: "Miss", unavailable: "Unavailable",
    legendActual: "Actual", legendForecast: "Forecast", legendAbove: "Actual above forecast", legendBelow: "Actual below forecast",
    accessible: "Forecast versus actual by period", fractionUnit: "(fraction)",
    unitK: "K", unitM: "M", unitBn: "bn",
    titleSettings_titleFont: "Font", titleSettings_titleAlign: "Alignment",
    codexTheme_mode_auto: "Automatic", codexTheme_mode_dark: "Dark", codexTheme_mode_light: "Light",
    codexTheme_neonScope_flare: "Flare colour only", codexTheme_neonScope_all: "All selected colours"
};
for (const [name, object] of Object.entries(objects)) {
    resources[name] = object.displayName; object.displayNameKey = name;
    for (const [key, p] of Object.entries(object.properties)) {
        const id = `${name}_${key}`; resources[id] = p.displayName; p.displayNameKey = id;
        for (const item of p.type.enumeration || []) {
            resources[`${id}_${item.value}`] = item.displayName;
            item.displayNameKey = `${id}_${item.value}`;
        }
    }
}
const capabilities = {
    dataRoles: ["period", "actual", "forecast"].map(name => ({ name, displayName: resources[name], displayNameKey: name, kind: name === "period" ? "Grouping" : "Measure" })),
    dataViewMappings: [{ conditions: [{ period: { max: 1 }, actual: { max: 1 }, forecast: { max: 1 } }], categorical: {
        categories: { for: { in: "period" }, dataReductionAlgorithm: { window: { count: 1000 } } },
        values: { select: [{ bind: { to: "actual" } }, { bind: { to: "forecast" } }] }
    } }],
    objects, privileges: [], supportsHighlight: false, supportsKeyboardFocus: true,
    supportsLandingPage: true, supportsEmptyDataView: true, supportsMultiVisualSelection: true,
    tooltips: { supportedTypes: { default: true } }, sorting: { default: {} }
};
writeFileSync("capabilities.json", JSON.stringify(capabilities, null, 2) + "\n");
writeFileSync("stringResources/en-US/resources.resjson", JSON.stringify(resources, null, 2) + "\n");
