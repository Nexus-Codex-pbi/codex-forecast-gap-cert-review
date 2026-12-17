// Number, percent and date formatting for one render. Every Intl formatter is built once per
// distinct option set and reused for all rows (fix round 1, F10): Number.toLocaleString builds a
// fresh formatter on each call, which cost several hundred milliseconds at 1,000 rows.
import { formatModelNumber, formatModelNumberInUnits, formatModelNumberInUnitsCompact } from "./shared/numberFormat";

export type NumberFn = (n: number) => string;

/** Item 9: one negative convention, the real minus sign U+2212, wherever a hyphen-minus precedes a number. */
export const MINUS = "\u2212";
export function uminus(s: string): string { return s.replace(/-(?=[\p{Nd}$£€¥.,])/gu, MINUS); }

export class Formatters {
    private cache = new Map<string, Intl.NumberFormat>();
    private dates = new Map<string, Intl.DateTimeFormat>();
    private rounding = new Map<number, Intl.NumberFormat>();
    public readonly locale: string | undefined;
    constructor(locale: string | undefined) {
        let valid: string | undefined = locale;
        try { new Intl.NumberFormat(locale); } catch { valid = undefined; }
        this.locale = valid;
    }
    public nf(min: number, max: number, grouping = true, sign: "auto" | "exceptZero" = "auto"): Intl.NumberFormat {
        const key = `${min}|${max}|${grouping}|${sign}`;
        let format = this.cache.get(key);
        if (!format) {
            format = new Intl.NumberFormat(this.locale, { minimumFractionDigits: min, maximumFractionDigits: Math.max(min, max), useGrouping: grouping, signDisplay: sign });
            this.cache.set(key, format);
        }
        return format;
    }
    /** Fix round 3, item 1: true when `x` prints as zero with at most `digits` fraction digits. Decided on the
     *  number Intl itself rounds to (a Latin-digit, ungrouped formatter read back with Number), never by
     *  searching the localised text for ASCII digits, which Arabic-Indic, Persian or Bengali digits defeat. */
    public roundsToZero(x: number, digits: number): boolean {
        if (x === 0) return true;
        if (!Number.isFinite(x)) return false;
        const d = Math.max(0, Math.min(20, Math.floor(digits)));
        // Fix round 6, item 4: a value of at least 10^-d rounds to at least 10^-d, never to zero; only smaller values need
        // Intl's own rounding (this was two Intl calls per gap label at 1,000 rows).
        if (Math.abs(x) >= Math.pow(10, -d)) return false;
        let format = this.rounding.get(d);
        if (!format) { format = new Intl.NumberFormat("en-US", { maximumFractionDigits: d, useGrouping: false }); this.rounding.set(d, format); }
        return Number(format.format(Math.abs(x))) === 0;
    }
    /** Fix round 4: fixed-point digits with zero padding (minimumIntegerDigits), cached like nf. */
    public fixed(minInt: number, min: number, max: number, grouping: boolean, locale = this.locale): Intl.NumberFormat {
        const key = `fixed|${minInt}|${min}|${max}|${grouping}|${locale}`;
        let format = this.cache.get(key);
        if (!format) {
            format = new Intl.NumberFormat(locale, { minimumIntegerDigits: Math.max(1, Math.min(21, minInt)), minimumFractionDigits: min,
                maximumFractionDigits: Math.max(min, max), useGrouping: grouping });
            this.cache.set(key, format);
        }
        return format;
    }
    /** The locale's decimal separator. */
    public get decimal(): string {
        return this.fixed(1, 1, 1, false).formatToParts(1.5).find(p => p.type === "decimal")?.value ?? ".";
    }
    public df(options: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
        const key = JSON.stringify(options);
        let format = this.dates.get(key);
        if (!format) { format = new Intl.DateTimeFormat(this.locale, options); this.dates.set(key, format); }
        return format;
    }
}

// ---- custom numeric format strings (fix round 4, item 1) ----
// A token-aware reading of the .NET-style custom format a Power BI measure carries
// (https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-custom-format-strings): quoted and
// backslash-escaped text is literal and never scales; `%` multiplies by 100 and `‰` by 1,000 only when
// unquoted; a comma between digit placeholders groups, commas straight after the last integer placeholder
// divide by 1,000 each; `[$€-407]` prints its symbol; up to three sections (positive; negative; zero), a
// negative or zero section printing its own text with no minus sign. A form this reader does not support
// (conditions such as `[>100]`, fractions `?/?`, text `@`, literals inside the fraction) falls back to the
// general number form `#,0.###`: never a wrong magnitude.
interface ExpSpec { plus: boolean; zeros: number; ch: string }
interface Tok { k: "0" | "#" | "." | "," | ";" | "lit" | "exp"; v: string; shift?: number; exp?: ExpSpec }
interface Slot { d?: "0" | "#"; lit?: string }
export interface Section {
    pre: string; post: string; digits: boolean; empty: boolean;
    intZeros: number; group: boolean; shift: number;
    /** Fix round 6, item 10: integer placeholders before an exponent ("##0.0E+0" has 3: engineering, the exponent a
     *  multiple of 3). 1 for a plain mantissa. */
    intPlaces: number; intHash: boolean;
    fracMin: number; fracMax: number; exp: ExpSpec | null; mask: Slot[] | null;
}
export interface TextOptions {
    /** Fraction digits [min, max] instead of the section's own. */
    digits?: [number, number];
    divisor?: number; unit?: string; signed?: boolean;
    /** plain: a nonzero value that rounds to zero prints the zero form. exact: more precision instead (tooltips,
     *  accessible names). less: a "<" form at the format's precision (labels). tick: exponent instead. */
    mode?: "plain" | "exact" | "less" | "tick";
    expDigits?: number; forceExp?: boolean;
    /** Fix round 5, item 2: mantissa digits (min = max) for an exponent, explicit or forced; axis ticks choose it. */
    mantissa?: number;
    /** Desktop fix round 1 (owner ruling 2026-11-22): text inside the plot (axis ticks, gap labels, data labels). A
     *  currency value under display units prints through formatModelNumberInUnitsCompact ("+$12.5K", "($18K)", "$500K");
     *  tooltips, cards and accessible names never set it (formatModelNumberInUnits, 2 decimals). */
    compact?: boolean;
}
// Fix round 13, L3: the general number form has no thousands separator (the shared formatter's no-format form; the
// owner's rule: a separator only where the format has a grouping comma). Axis ticks and display-unit labels read it.
const GENERAL = "0.###";
// Named formats (https://learn.microsoft.com/en-us/dax/format-function-dax): General Number has no thousands separator;
// Standard groups with two decimals; Fixed has two decimals and no separator. Fix round 5, item 3: Currency is resolved
// per render by currencyFormat (it was the general number form, which printed no currency at all).
const NAMED: Record<string, string> = { "general": GENERAL, "general number": "0.###", "standard": "#,0.00", "fixed": "0.00",
    "percent": "0.00%", "scientific": "0.00E+00" };
// The host culture's region decides the currency (a visual is not told the model's culture). Fix round 6, item 5: only a
// region the host locale itself names counts ("en-GB" is pounds); a locale with no region ("en") is not completed to a
// guessed one. A region missing here, or none at all, is the controlled unsupported path: the general number form, and
// `currencyKnown` false so the visual says so. An author who wants one currency for every viewer writes the symbol into
// the format string ("$"#,0.00 or [$€-407]), which never depends on the viewer.
const REGION_CURRENCY: Record<string, string> = { US: "USD", GB: "GBP", AU: "AUD", NZ: "NZD", CA: "CAD", IE: "EUR", IN: "INR", ZA: "ZAR",
    SG: "SGD", HK: "HKD", PH: "PHP", MY: "MYR", NG: "NGN", KE: "KES", PK: "PKR", JM: "JMD", MT: "EUR", BE: "EUR", DE: "EUR", NL: "EUR",
    FR: "EUR", ES: "EUR", IT: "EUR", AT: "EUR", FI: "EUR", PT: "EUR", CH: "CHF", SE: "SEK", DK: "DKK", NO: "NOK", JP: "JPY", AE: "AED" };
/** Named Currency as a custom format in the host culture's currency: its symbol where the culture puts it, grouped,
 *  `digits` decimals (`"$"#,0.00` in en-US and en-AU, `"£"#,0.00` in en-GB); null when the host locale names no region
 *  we know (fix round 6, item 5: the region is the one the locale states, never one inferred by maximize()). */
export function currencyFormat(locale: string | undefined, digits = 2): string | null {
    let region: string | undefined;
    try { region = locale ? new Intl.Locale(locale).region : undefined; } catch { region = undefined; }
    const code = region ? REGION_CURRENCY[region.toUpperCase()] : undefined;
    if (!code) return null;
    const parts = new Intl.NumberFormat(locale, { style: "currency", currency: code, currencyDisplay: "narrowSymbol" }).formatToParts(1);
    const at = parts.findIndex(q => q.type === "currency"), number = parts.findIndex(q => q.type === "integer");
    if (at < 0 || number < 0) return null;
    const quote = (s: string) => `"${s.replace(/"/g, "")}"`;
    const symbol = parts[at].value, space = parts.some(q => q.type === "literal" && /\s/.test(q.value)) ? " " : "";
    const body = "#,0" + (digits > 0 ? "." + "0".repeat(digits) : "");
    return at < number ? `${quote(symbol + space)}${body}` : `${body}${quote(space + symbol)}`;
}
/** Fix round 6, item 1: a .NET standard numeric format string (one letter, optional precision digits; e.g. C, c2, N0, P1,
 *  F2, E3, G, D6, X4) read as the named rendering it stands for, instead of printing its letters as literal text
 *  (https://learn.microsoft.com/en-us/dotnet/standard/base-types/standard-numeric-format-strings). Returns a custom
 *  format, or the hex flag for X (printed by the shared formatter); null when `raw` is not a standard format string.
 *  Currency: null format + currency flag when the host locale names no region we know. Defaults per .NET: C/N/F/P two
 *  decimals, E six, D no padding. */
export interface StandardFormat { format: string | null; hex?: boolean; currency?: boolean }
export function standardFormat(raw: string, locale: string | undefined): StandardFormat | null {
    const m = /^([CcDdEeFfGgNnPpXx])(\d{1,2})?$/.exec(raw.trim());
    if (!m) return null;
    const letter = m[1].toUpperCase(), given = m[2] !== undefined, n = given ? Math.min(20, Number(m[2])) : -1;
    const frac = (d: number) => d > 0 ? "." + "0".repeat(d) : "";
    switch (letter) {
        // v1.0.0.10 (Neil 2026-12-16, "no symbol"): a bare C prints as Desktop 2.159 measured ("-431.00", the shared
        // c-prints-number rule), so it names no currency and never raises the currency notice. C0..C20 are unchanged.
        case "C": return given ? { format: currencyFormat(locale, n), currency: true } : { format: "0.00" };
        case "D": return { format: "0".repeat(Math.max(1, given ? n : 1)) };
        case "E": return { format: `0${frac(given ? n : 6)}${m[1]}+000` };
        case "F": return { format: `0${frac(given ? n : 2)}` };
        // General: the shortest round-trip form, no grouping (.NET G); precision digits are not significant-digit
        // counts here (the axis and labels choose their own digits), so Gn reads as G.
        case "G": return { format: "0.###############" };
        case "N": return { format: `#,0${frac(given ? n : 2)}` };
        case "P": return { format: `#,0${frac(given ? n : 2)}%` };
        default: return { format: null, hex: true };
    }
}
const COLOUR_TAG =/^(black|blue|cyan|green|magenta|red|white|yellow|color\s*\d+)$/i;
class Unsupported extends Error {}

function tokenize(format: string): Tok[] {
    const out: Tok[] = [];
    for (let i = 0; i < format.length; i++) {
        const c = format[i];
        if (c === '"' || c === "'") {
            const end = format.indexOf(c, i + 1), stop = end < 0 ? format.length : end;
            out.push({ k: "lit", v: format.slice(i + 1, stop) }); i = stop;
        } else if (c === "\\") {
            if (i + 1 < format.length) out.push({ k: "lit", v: format[++i] });
        } else if (c === "[") {
            const end = format.indexOf("]", i + 1);
            if (end < 0) throw new Unsupported("unclosed [");
            const tag = format.slice(i + 1, end); i = end;
            if (tag.startsWith("$")) { const symbol = tag.slice(1).split("-")[0]; if (symbol) out.push({ k: "lit", v: symbol }); }
            else if (!COLOUR_TAG.test(tag.trim())) throw new Unsupported(`[${tag}]`);
        } else if (c === "0" || c === "#" || c === "." || c === "," || c === ";") out.push({ k: c, v: c });
        else if (c === "%") out.push({ k: "lit", v: c, shift: 2 });
        else if (c === "‰") out.push({ k: "lit", v: c, shift: 3 });
        else if ((c === "E" || c === "e") && (format[i + 1] === "+" || format[i + 1] === "-") && format[i + 2] === "0") {
            let j = i + 2;
            while (format[j] === "0") j++;
            out.push({ k: "exp", v: format.slice(i, j), exp: { plus: format[i + 1] === "+", zeros: j - i - 2, ch: c } }); i = j - 1;
        } else if (c === "_") { i++; out.push({ k: "lit", v: " " }); }
        else if (c === "*") i++;
        else if (c === "?" || c === "/" || c === "@") throw new Unsupported(c);
        else out.push({ k: "lit", v: c });
    }
    return out;
}

function section(toks: Tok[]): Section {
    const isDigit = (t: Tok) => t.k === "0" || t.k === "#";
    const all = toks.map((_, i) => i);
    const dot = toks.findIndex(t => t.k === "."), expI = toks.findIndex(t => t.k === "exp");
    const intEnd = dot >= 0 ? dot : expI >= 0 ? expI : toks.length, fracEnd = expI >= 0 ? expI : toks.length;
    const ints = all.filter(i => i < intEnd && isDigit(toks[i]));
    const fracs = dot >= 0 ? all.filter(i => i > dot && i < fracEnd && isDigit(toks[i])) : [];
    const base = { empty: toks.length === 0, intZeros: 0, group: false, shift: 0, fracMin: 0, fracMax: 0, exp: null, mask: null, intPlaces: 1, intHash: false };
    if (!ints.length && !fracs.length) return { ...base, pre: toks.map(t => t.v).join(""), post: "", digits: false };
    const start = Math.min(ints.length ? ints[0] : Infinity, dot >= 0 ? dot : Infinity);
    const end = Math.max(ints.length ? ints[ints.length - 1] : -1, dot, fracs.length ? fracs[fracs.length - 1] : -1, expI);
    const lastInt = ints.length ? ints[ints.length - 1] : -1;
    let scaling = 0;
    for (let i = lastInt + 1; lastInt >= 0 && toks[i]?.k === ","; i++) scaling++;
    const lits = (from: number, to: number) => toks.slice(from, to).filter(t => t.k === "lit").map(t => t.v).join("");
    let mask: Slot[] | null = null;
    for (let i = start + 1; i < end; i++) {
        if (toks[i].k !== "lit") continue;
        if (ints.length && i > ints[0] && i < lastInt) {
            mask = toks.slice(ints[0], lastInt + 1).filter(t => t.k !== ",").map(t => isDigit(t) ? { d: t.k as "0" | "#" } : { lit: t.v });
        } else throw new Unsupported("literal inside the number");
    }
    const firstZero = ints.findIndex(i => toks[i].k === "0");
    let fracMin = 0;
    fracs.forEach((i, k) => { if (toks[i].k === "0") fracMin = k + 1; });
    return {
        ...base, pre: lits(0, start), post: lits(end + 1, toks.length), digits: true,
        intZeros: firstZero < 0 ? 0 : ints.length - firstZero,
        group: toks.some((t, i) => t.k === "," && ints.length > 1 && i > ints[0] && i < lastInt),
        shift: toks.reduce((s, t) => s + (t.shift || 0), 0) - 3 * scaling,
        fracMin, fracMax: fracs.length, exp: expI >= 0 ? toks[expI].exp || null : null, mask,
        intPlaces: Math.max(1, ints.length), intHash: ints.some(i => toks[i].k === "#")
    };
}

function parse(format: string): Section[] | null {
    try {
        const toks = tokenize(format), sections: Tok[][] = [[]];
        for (const t of toks) { if (t.k === ";") sections.push([]); else sections[sections.length - 1].push(t); }
        return sections.slice(0, 3).map(section);
    } catch (e) {
        if (e instanceof Unsupported) return null;
        throw e;
    }
}

/** One measure's format string, parsed once per render. */
export class NumberFormat {
    public readonly sections: Section[];
    /** False when the string uses a form this reader does not support; the general form is used instead. */
    public readonly supported: boolean;
    /** False only for named Currency in a culture whose currency is unknown (shown as the general number form). */
    public readonly currencyKnown: boolean = true;
    /** Fix round 6, item 1: X / Xn is a hex format (fix round 14, F3: printed by the shared formatter; this flag keeps
     *  display units off and labels the hex axis's integer ticks only). */
    public readonly hex: boolean = false;
    private general: Section | null = null;
    /** Fix round 13, L3: the format string handed to the shared formatter (null: no format, the general number form) and
     *  the locale it reads, canonical so that "en-gb" names the same region as "en-GB" (see shared()). */
    private readonly raw: string | null;
    private readonly sharedLocale: string | undefined;
    private readonly currency: boolean;
    constructor(format: string | null | undefined, private F: Formatters) {
        // Fix round 13, L3: a name is read as the shared formatter reads it, with spaces around it only ("\tPercent" is a
        // pattern of literal text, as Microsoft's formatter prints it), and a standard string with no space at all.
        const key = (format || "").replace(/^ +| +$/g, "").toLowerCase();
        let named: string | null | undefined = NAMED[key];
        if (key === "currency") { named = currencyFormat(F.locale); this.currencyKnown = named !== null; named = named ?? GENERAL; }
        const standard = named === undefined && /^[a-z]\d{0,2}$/i.test(format || "") ? standardFormat(format || "", F.locale) : null;
        if (standard) {
            if (standard.hex) { this.hex = standard.hex; named = GENERAL; }
            else { if (standard.currency) this.currencyKnown = standard.format !== null; named = standard.format ?? GENERAL; }
        }
        // Layer (a): General and General Number are the general number form (no format); the other DAX names expand to
        // the pattern DAX defines for them (README: named formats), and named Currency to the host region's currency
        // pattern. A currency this visual cannot name prints the general number form, with the notice (README).
        this.raw = !format || key === "general" || key === "general number" || !this.currencyKnown ? null
            : named !== undefined && named !== null && !standard ? named : format;
        let loc = F.locale;
        try { loc = F.locale ? Intl.getCanonicalLocales(F.locale)[0] : F.locale; } catch { loc = F.locale; }
        this.sharedLocale = loc;
        // Owner rule 2026-11-22: a currency format (a currency sign or locale-tag symbol in the positive section, as the
        // shared formatter reads it) prints 2 decimals under display units.
        this.currency = !!this.raw && !this.hex && /[$¢-¥₠-⃏]/.test(this.raw.split(";")[0]);
        // Fix round 14, F3: layer (g) is removed. An Excel locale tag ("[$€-407]0.00") and a fraction ("# ?/?") print what
        // the shared formatter prints, as every other format does ("[$€-447]2.50" and "43 ?/?" at 42.5); the oracle holds
        // no row for either form, so what Power BI prints for them is settled in the shared file for the whole suite, and
        // only Desktop can confirm it (README, Fix Round 14).
        const parsed = parse(named ?? (format || GENERAL));
        this.supported = !!parsed;
        this.sections = parsed || (parse(GENERAL) as Section[]);
    }
    public get positive(): Section { return this.sections[0]; }
    /** Display units apply only to a plain number: no percent, per-mille, scaling commas, exponent or text-only section. */
    public get unitsAllowed(): boolean { const s = this.positive; return s.digits && s.shift === 0 && !s.exp && !this.hex; }
    /** The power of ten the positive section multiplies by (2 for %, 3 for ‰, -3 per scaling comma). */
    public get shift(): number { return this.positive.shift; }

    /** The section that prints `n`, and whether it is an explicit zero section. */
    private sectionFor(n: number): [Section, boolean] {
        const [pos, negative, zeroSection] = this.sections;
        if (n === 0 || Number.isNaN(n)) return zeroSection && !zeroSection.empty ? [zeroSection, true] : [pos, false];
        return [n < 0 && !!negative && !negative.empty ? negative : pos, false];
    }
    /** Fix round 5, item 3: false when `n` would print a section's literal text with no digits (a literal-only format
     *  such as "Confidential"); an explicit zero section's text ("No activity") still states zero. */
    public statesNumber(n: number): boolean {
        const [s, zero] = this.sectionFor(n);
        return s.digits || zero;
    }
    /** Zero in the locale's plain digits ("0"), for an exponent axis's zero tick. */
    public zeroPlain(): string { return this.F.nf(0, 0).format(0); }
    public text(n: number, o: TextOptions = {}): string {
        const mode = o.mode ?? "plain";
        // Fix round 13, L3: a number in the measure's own format (no display units, no axis digits) prints exactly what the
        // shared formatter prints (src/shared/numberFormat.ts, checked pair by pair against Microsoft's formatter), with
        // Forecast Gap's own layers on top: a sign it adds is U+2212 (item 9), a signed label carries "+", and a nonzero
        // value that the format would print as zero keeps this file's "<" form (labels) or more digits (tooltips).
        // Fix round 14, F3: a hex format (X, Xn) prints only through the shared formatter, which reads "X" / "x" itself.
        if (this.hex || o.digits === undefined && o.divisor === undefined && !o.unit && !o.forceExp && o.mantissa === undefined && mode !== "tick" &&
            !(mode !== "plain" && this.roundsAway(n))) return this.shared(n, o.signed === true);
        // Owner rule 2026-11-22: a currency value under display units (labels and gap labels, mode "less"; axis ticks use
        // "plain" and keep their step digits) prints
        // through the shared formatter with 2 decimals ("$1.23M"); a value that would print no nonzero digit keeps the
        // "<" form below.
        // Desktop fix round 1 (owner ruling 2026-11-22): in-plot text (compact) takes the compact form, axis ticks included
        // where that form states every tick (step digits of at most 2, the most the compact form prints).
        const compactTick = o.compact === true && mode === "plain" && (o.digits?.[1] ?? 0) <= 2;
        if (this.currency && (o.divisor ?? 1) > 1 && (mode === "less" || compactTick) && !o.forceExp && o.mantissa === undefined) {
            const t = this.unitsText(n, o.divisor as number, o.unit || "", o.signed === true, mode, o.compact === true);
            if (t !== null) return t;
        }
        const [pos, negative, zeroSection] = this.sections;
        const useNeg = n < 0 && !!negative && !negative.empty;
        const s = useNeg ? negative : pos;
        const zero = zeroSection && !zeroSection.empty ? zeroSection : null;
        if (n === 0 || Number.isNaN(n)) return this.zeroText(zero || pos, o);
        // Fix round 5, item 3 (Codex review 5 ruling): a section with no digit placeholders prints its own literal text,
        // with no invented sign; a sign the author wrote inside the literal stays.
        if (!s.digits) return s.pre;
        const lead = n < 0 && !useNeg ? MINUS : o.signed && n > 0 ? "+" : "";
        const a = Math.abs(n);
        const shift = s.shift - Math.round(Math.log10(o.divisor || 1));
        const [min, max] = this.range(s, o);
        const lg = Math.log10(a) + shift;
        // Fix round 6, item 10: an exponent states the magnitude itself, so it never carries display units: no divisor,
        // no unit suffix (a huge currency printed "+$8.000e+290bn").
        if (s.exp || o.forceExp || !(lg < 15)) return lead + this.wrap(s, this.expBody(s, a, s.shift, min, max, o), { ...o, unit: "" });
        const v = a * Math.pow(10, shift);
        if (this.F.roundsToZero(v, max)) {
            if (mode === "less") return lead + this.wrap(s, "<" + this.fixed(s, Math.pow(10, -max), max, max), o);
            if (mode === "tick") return lead + this.wrap(s, this.expBody(s, a, shift, min, max, { ...o, expDigits: o.expDigits ?? 1 }), o);
            if (mode === "exact") {
                const need = Math.ceil(-lg) + 2;
                return lead + this.wrap(s, need <= 20 ? this.fixed(s, v, min, need) : this.expBody(s, a, shift, min, max, o), o);
            }
            return this.zeroText(zero || pos, o);
        }
        return lead + this.wrap(s, this.fixed(s, v, min, max), o);
    }
    /** Fix round 13, L3: the shared formatter's text for `n`, kept per instance; a mark's value prints in its label,
     *  accessible name and tooltip, and a negative value's text is compared with its magnitude's. Zero is not kept (the
     *  Map would merge 0 and -0). Fix round 14, F2: the visual keeps an instance across updates while its format and
     *  locale stay the same, so the map is bounded (cleared past 50,000 values; one update holds at most about 3,000). */
    private readonly memo = new Map<number, string>();
    private sharedText(n: number): string {
        if (n === 0) return formatModelNumber(n, this.raw, this.sharedLocale);
        let t = this.memo.get(n);
        if (t === undefined) {
            t = formatModelNumber(n, this.raw, this.sharedLocale);
            if (this.memo.size >= 50000) this.memo.clear();
            this.memo.set(n, t);
        }
        return t;
    }
    /** Fix round 14, F2: the finished text per value and sign mode, kept like the shared text (same bound, zero not kept):
     *  the sign layers below re-read the sections and ran three regular expressions per value on every update. */
    private readonly finished = [new Map<number, string>(), new Map<number, string>()];
    private shared(n: number, signed: boolean): string {
        if (n === 0) return this.sharedFresh(n, signed);
        const kept = this.finished[signed ? 1 : 0];
        let t = kept.get(n);
        if (t === undefined) {
            t = this.sharedFresh(n, signed);
            if (kept.size >= 50000) kept.clear();
            kept.set(n, t);
        }
        return t;
    }
    /** Owner rule 2026-11-22: a currency format under display units, as formatModelNumberInUnits prints it, with this
     *  visual's sign layers (an added minus is U+2212; a signed positive carries "+"). Null where the text would state no
     *  nonzero digit for a nonzero value outside plain mode, so the caller's "<" form applies. */
    private unitsText(n: number, divisor: number, unit: string, signed: boolean, mode: string, compact = false): string | null {
        if (!Number.isFinite(n)) return null;
        const [s] = this.sectionFor(n);
        if (!s.digits) return null;
        const print = compact ? formatModelNumberInUnitsCompact : formatModelNumberInUnits;
        let t = print(n, this.raw, divisor, unit, this.sharedLocale);
        if (n !== 0 && mode !== "plain") {
            let digits = t;
            for (const p of this.literalPieces()) if (p) digits = digits.split(p).join("");
            if (!/[1-9]/.test(digits)) return null;
        }
        if (n < 0) {
            const p = print(-n, this.raw, divisor, unit, this.sharedLocale);
            let i = 0;
            while (i < p.length && t[i] === p[i]) i++;
            if (t[i] === "-" && t.slice(0, i) + t.slice(i + 1) === p) t = t.slice(0, i) + MINUS + t.slice(i + 1);
        }
        if (signed && n > 0) t = "+" + t;
        return t;
    }
    /** Fix round 13, L3: the shared formatter's text with this visual's sign layer (see text). */
    private sharedFresh(n: number, signed: boolean): string {
        let t = this.sharedText(n);
        if (!Number.isFinite(n)) return t;
        // Layer (f): a section with neither digits nor text (";" or "";) prints nothing. Power BI prints nothing there
        // (the oracle records "" for ";", ";;", "";" and "";;0 at -12, 12, -0.5, -1234.5); the shared formatter prints
        // the number, so this file keeps its own reading.
        const [s0] = this.sectionFor(n);
        if (this.raw && !s0.digits && !s0.pre && !s0.post) return "";
        // Layer (b), item 9: a minus sign the formatter adds is U+2212; a hyphen the author wrote stays. The added sign is
        // found exactly: the text of -n is the text of |n| with one "-" inserted.
        if (n < 0) {
            const p = this.sharedText(-n);
            let i = 0;
            while (i < p.length && t[i] === p[i]) i++;
            if (t[i] === "-" && t.slice(0, i) + t.slice(i + 1) === p) t = t.slice(0, i) + MINUS + t.slice(i + 1);
            // Where the sign takes a padding digit's place (D6: 51.75 prints "051.75", -51.75 prints "-51.75", as the
            // oracle records), the texts differ by more than the sign: when the format itself has no hyphen (an exponent's
            // aside), the first hyphen outside an exponent is the added sign.
            else if (!/-/.test((this.raw || "").replace(/[Ee]-/g, ""))) t = t.replace(/(^|[^Ee])-/, "$1" + MINUS);
        }
        // An exponent's own sign is U+2212 too, unless the format's literal text could itself read "E-<digit>".
        if (!this.literalExpMinus) t = t.replace(/([Ee])-(?=\d)/g, "$1" + MINUS);
        // Layer (c): a signed label (gap labels) carries "+" before a positive number its section states in digits.
        const [s] = this.sectionFor(n);
        if (signed && n > 0 && s.digits) t = "+" + t;
        return t;
    }
    /** The quoted and escaped literal text of the format handed to the shared formatter (read once per instance), and
     *  whether it could itself read "E-<digit>". */
    private pieces: string[] | null = null;
    private get literalExpMinus(): boolean { return /[Ee]-\d/.test(this.literalPieces().join(" ")); }
    private literalPieces(): string[] {
        if (this.pieces) return this.pieces;
        const f = this.raw || "", out: string[] = [];
        this.pieces = out;
        for (let i = 0; i < f.length; i++) {
            const c = f[i];
            if (c === "\\") { out.push(f[i + 1] ?? ""); i++; }
            else if (c === '"' || c === "'") { const e = f.indexOf(c, i + 1); out.push(f.slice(i + 1, e < 0 ? f.length : e)); i = e < 0 ? f.length : e; }
        }
        return out;
    }
    /** Fix round 13, L3, layer (d): true where the shared formatter prints a nonzero value with no nonzero digit (its
     *  literal text aside), the case a label prints as "<" and a tooltip prints with more digits, so no value that is not
     *  zero reads as zero. A section with no digits (literal text only) prints its text. */
    private roundsAway(n: number): boolean {
        if (n === 0 || !Number.isFinite(n) || !this.raw || this.hex) return false;
        const [s] = this.sectionFor(n);
        if (!s.digits) return false;
        let t = this.sharedText(n);
        for (const p of this.literalPieces()) if (p) t = t.split(p).join("");
        return !/[1-9]/.test(t);
    }
    private range(s: Section, o: TextOptions): [number, number] {
        const [min, max] = o.digits ?? [s.fracMin, s.fracMax];
        const lo = Math.max(0, Math.min(20, Math.floor(min)));
        return [lo, Math.max(lo, Math.min(20, Math.floor(max)))];
    }
    private zeroText(s: Section, o: TextOptions): string {
        if (!s.digits) return s.pre;
        const [min, max] = this.range(s, o);
        return this.wrap(s, s.exp ? this.expBody(s, 0, 0, min, max, o) : this.fixed(s, 0, min, max), s.exp ? { ...o, unit: "" } : o);
    }
    private wrap(s: Section, body: string, o: TextOptions): string { return `${s.pre}${body}${o.unit || ""}${s.post}`; }
    /** Fixed-point digits (v >= 0, already scaled), honouring zero padding, grouping and an integer mask. */
    private fixed(s: Section, v: number, min: number, max: number): string {
        if (!s.mask) return this.F.fixed(Math.max(1, s.intZeros), min, max, s.group).format(v);
        const [int, frac = ""] = this.F.fixed(1, min, max, false, "en-US").format(v).split(".");
        const digits = int === "0" ? [] : Array.from(int);
        let out = "";
        for (let i = s.mask.length - 1; i >= 0; i--) {
            const slot = s.mask[i];
            if (slot.lit !== undefined) { out = slot.lit + out; continue; }
            const next = digits.pop();
            out = (next ?? (slot.d === "0" ? "0" : "")) + out;
            if (i === s.mask.findIndex(m => m.d) && digits.length) out = digits.splice(0).join("") + out;
        }
        return frac ? `${out}${this.F.decimal}${frac}` : out;
    }
    /** Mantissa and exponent from a's own decimal exponent plus `shift`, so a finite value never overflows. */
    private expBody(s: Section, a: number, shift: number, min: number, max: number, o: TextOptions): string {
        const spec = s.exp;
        // Fix round 5, item 2: an explicit exponent mask honours the axis's mantissa digits too (it used to take the
        // fixed-point decimals of the tick step, so tick 25 printed 3E+01).
        const p = o.mantissa !== undefined ? Math.max(0, Math.min(20, Math.floor(o.mantissa))) : spec ? max : Math.max(0, Math.min(20, o.expDigits ?? 3));
        let [m, exponent] = expParts(a, shift, p);
        // Fix round 13, L3 (replaces fix round 6, item 10's engineering masks): Power BI's formatter keeps one significant
        // integer digit in the mantissa whatever the integer placeholders, and pads it with zeros to the mask's zero
        // placeholders ("##0.0E+0": 12345 -> 1.2E+4; "00.0E+0": 99.5 -> 01.0E+2; the shared oracle's rows), so an axis
        // reads like the tooltip beside it.
        const k = spec ? Math.max(1, s.intZeros) : 1;
        const mantissa = this.F.fixed(k, o.mantissa !== undefined ? p : spec ? min : p, p, false).format(Number(m));
        // Fix round 6, item 8: one exponent letter, the uppercase E Scientific prints.
        if (!spec) return `${mantissa}E${exponent < 0 ? MINUS : "+"}${Math.abs(exponent)}`;
        return `${mantissa}${spec.ch}${exponent < 0 ? MINUS : spec.plus ? "+" : ""}${String(Math.abs(exponent)).padStart(spec.zeros, "0")}`;
    }
}

/** Mantissa (Latin digits, `p` decimals) and decimal exponent of a * 10^shift, from a's own exponent so a finite value
 *  never overflows. The one source of exponent digits: expBody prints these and tickTexts checks these. */
function expParts(a: number, shift: number, p: number): [string, number] {
    if (a === 0) return ["0", 0];
    const [m, e] = a.toExponential(p).split("e");
    return [m, Number(e) + shift];
}
/** True when the mantissa printed at `p` digits, times ten to its exponent, is the tick to 12 significant digits
 *  (niceTicks' precision). Reads back the same digits expBody prints (expParts), not a separate computation. */
function expStates(t: number, p: number): boolean {
    if (t === 0) return true;
    const [m, e] = expParts(Math.abs(t), 0, p);
    return Math.abs(Number(`${m}e${e}`) - Math.abs(t)) <= Math.abs(t) * 1e-12;
}
/** Item 2 (fix round 4): labels for a whole tick set. Fixed point at the step's own decimals (never fewer than the
 *  format's), so every label states its tick exactly; when that needs more than 20 decimals, or a tick is too large
 *  for fixed point, an exponent with the fewest mantissa digits that still states every tick exactly. Distinct
 *  ticks never share a label: any label still shared is dropped.
 *  Fix round 5: an explicit exponent mask (0E+00, Scientific) always takes the exponent path, its mantissa digits
 *  growing from the mask's own until every tick is stated exactly (item 2); a tick whose section prints only literal
 *  text ("Confidential") has no label (item 3). */
export function tickTexts(nf: NumberFormat, ticks: number[], step: number, u: Units, minDigits: number): string[] {
    // Fix round 6, item 1: a hex axis labels its integer ticks only (a fractional tick has no hex form).
    if (nf.hex) return dedupe(ticks.map(t => Number.isInteger(t) ? nf.text(t) : ""));
    const scale = Math.pow(10, nf.shift) / u.divisor;
    const d = Math.max(decimalsFor(step * scale), minDigits);
    // Desktop fix round 1: tick labels are in-plot text (compact; see TextOptions.compact).
    const base = { divisor: u.divisor, unit: u.suffix, mode: "plain" as const, compact: true };
    const huge = ticks.some(t => t !== 0 && Math.log10(Math.abs(t)) + nf.shift - Math.log10(u.divisor) >= 15);
    const explicit = nf.sections.some(s => !!s.exp);
    let labels = ticks.map(t => nf.text(t, { ...base, digits: [d, d] }));
    if (explicit || d > 20 || huge || !unique(ticks, labels)) {
        // Fix round 5, item 8: when no mantissa length makes the labels distinct (a sign-less negative section such as
        // "0;0" prints 50 and -50 alike in any notation), the search no longer leaves its 16-digit last try: fixed
        // point stays when it states every tick, else the shortest exponent that does; shared labels are dropped below.
        const fixed = labels, from = explicit ? Math.min(20, nf.positive.exp ? nf.positive.fracMin : 0) : 1;
        let exact: string[] | null = null, found = false;
        for (let k = from; k <= 16; k++) {
            labels = ticks.map(t => nf.text(t, { ...base, digits: [d, d], forceExp: !explicit && t !== 0, mantissa: k }));
            const states = ticks.every(t => expStates(t, k));
            if (states && unique(ticks, labels)) { found = true; break; }
            if (states && !exact) exact = labels;
        }
        if (!found) labels = !explicit && d <= 20 && !huge ? fixed : exact ?? labels;
        // Fix round 6, item 8: one notation per axis. On a forced exponent axis zero prints "0", not the fixed-point
        // zero ("0.00") beside "5.0E-10" labels; an explicit mask keeps its own zero form (it is already an exponent).
        if (labels !== fixed && !explicit) labels = labels.map((l, i) => ticks[i] === 0 && nf.statesNumber(0) ? nf.zeroPlain() : l);
    }
    labels = labels.map((l, i) => nf.statesNumber(ticks[i]) ? l : "");
    return dedupe(labels);
}
function dedupe(labels: string[]): string[] {
    const count = new Map<string, number>();
    labels.forEach(l => count.set(l, (count.get(l) || 0) + 1));
    return labels.map(l => l && (count.get(l) || 0) > 1 ? "" : l);
}
function unique(ticks: number[], labels: string[]): boolean {
    const seen = new Map<string, number>();
    return labels.every((l, i) => { const t = seen.get(l); if (t !== undefined && t !== ticks[i]) return false; seen.set(l, ticks[i]); return true; });
}

/** formatModelNumber's role, through the token-aware reader above. */
export function modelNumber(format: string | null | undefined, F: Formatters): NumberFn {
    const nf = new NumberFormat(format, F);
    return n => nf.text(n);
}

/** Decimal places needed to print a tick step exactly (0..20; 21 = more than 20). Fix round 6, item 8: the test is
 *  relative and a step never "fits" in digits that print it as zero; the old absolute 1e-9 tolerance said a 5e-10 step
 *  needed 0 decimals, so axes below about 1e-9 switched to an exponent although the stated threshold is 20 decimals. */
export function decimalsFor(step: number): number {
    if (!(step > 0) || !Number.isFinite(step)) return 0;
    for (let d = 0; d <= 20; d++) {
        const x = step * Math.pow(10, d), r = Math.round(x);
        if (r >= 1 && Math.abs(x - r) < 1e-9 * x) return d;
    }
    return 21;
}

export interface Units { divisor: number; suffix: string }
/** Display units: Auto picks K at 10,000, M at 1,000,000 and bn at 1,000,000,000 (largest tick). */
export function chooseUnits(setting: string, maxAbs: number, percent: boolean, text: (key: string) => string): Units {
    if (percent || setting === "none") return { divisor: 1, suffix: "" };
    const pick = setting === "thousands" ? 1e3 : setting === "millions" ? 1e6 : setting === "billions" ? 1e9 :
        maxAbs >= 1e9 ? 1e9 : maxAbs >= 1e6 ? 1e6 : maxAbs >= 1e4 ? 1e3 : 1;
    return { divisor: pick, suffix: pick === 1e3 ? text("unitK") : pick === 1e6 ? text("unitM") : pick === 1e9 ? text("unitBn") : "" };
}

/** A number in display units with a fixed digit range, in the measure's own format (sections, literals, scaling).
 *  Never truncated: callers drop a label that does not fit. `tiny` (axis ticks): a nonzero value that would print
 *  as zero uses an exponent instead. */
export function scaledNumber(format: string | null | undefined, F: Formatters, units: Units, min: number, max: number, signed = false, tiny = false): NumberFn {
    const nf = new NumberFormat(format, F);
    return n => nf.text(n, { digits: [min, max], divisor: units.divisor, unit: units.suffix, signed, mode: tiny ? "tick" : "plain", expDigits: 1 });
}

/** Percent of a ratio already in percent units (MAPE, bias, APE). Never "-0%"; tiny non-zero values
 *  print "<0.1%" (signed: "+<0.1%" / "−<0.1%", item 9); values from 1,000,000% use an exponent instead of
 *  a 300-digit string (F8). Negatives use U+2212. Any |n| >= 10^-digits rounds to at least 10^-digits, so
 *  no "-0" can reach the formatter's output (the old strip was unreachable; fix2-unit fuzzes it). */
export function percentFn(F: Formatters, digits: number, unavailable: string, signed = false): (n: number | null) => string {
    const nf = F.nf(0, digits, true, signed ? "exceptZero" : "auto");
    const floor = Math.pow(10, -digits);
    const floorText = `<${F.nf(digits, digits).format(floor)}%`;
    return n => {
        if (n === null || !Number.isFinite(n)) return unavailable;
        const a = Math.abs(n);
        if (a === 0) return `${F.nf(0, 0).format(0)}%`;
        if (a >= 1e6) return `${signed && n > 0 ? "+" : ""}${uminus(n.toExponential(2).replace("e+", "E").replace("e-", "E-"))}%`;
        if (a < floor) return signed ? `${n > 0 ? "+" : MINUS}${floorText}` : floorText;
        return `${uminus(nf.format(n))}%`;
    };
}

/** Desktop fix round 1, fix 5 (coordinator ruling, owner veto open): the Rows Miss column always prints one decimal
 *  ("6.0%" beside "10.6%"; percentFn's 0-1 digits printed "6%"), through the shared formatter with "0.0%" so the
 *  locale's decimal separator is the one Power BI prints. percentFn's guards stay: a nonzero value under 0.1 prints its
 *  "<0.1%" form and a value from 1,000,000% its exponent form. `n` is already in percent units (APE). */
export function percentOneDecimal(F: Formatters, unavailable: string): (n: number | null) => string {
    const guard = percentFn(F, 1, unavailable);
    let locale = F.locale;
    try { locale = F.locale ? Intl.getCanonicalLocales(F.locale)[0] : F.locale; } catch { locale = F.locale; }
    return n => {
        if (n === null || !Number.isFinite(n)) return unavailable;
        const a = Math.abs(n);
        if ((a !== 0 && a < .1) || a >= 1e6) return guard(n);
        return uminus(formatModelNumber(n / 100, "0.0%", locale));
    };
}

const DATE_TOKENS = /yyyy|yy|MMMM|MMM|MM|M|dddd|ddd|dd|d|HH|H|hh|h|mm|ss|tt|"[^"]*"|'[^']*'|\\./g;
/** A Date printed with the column's .NET-style format string (MMM yyyy, dd/MM/yyyy, ...). Named
 *  formats map to Intl styles; no format falls back to the locale's short date. */
export function dateFn(format: string | null | undefined, F: Formatters): (d: Date) => string {
    const named: Record<string, Intl.DateTimeFormatOptions> = {
        "long date": { dateStyle: "long" }, "short date": { dateStyle: "short" },
        "general date": { dateStyle: "short", timeStyle: "short" }, "long time": { timeStyle: "medium" }, "short time": { timeStyle: "short" }
    };
    const key = (format || "").trim().toLowerCase();
    if (!format || named[key] || !/[yMdHhms]/.test(format)) {
        const df = F.df(named[key] || { year: "numeric", month: "numeric", day: "numeric" });
        return d => df.format(d);
    }
    const monthLong = F.df({ month: "long" }), monthShort = F.df({ month: "short" });
    const dayLong = F.df({ weekday: "long" }), dayShort = F.df({ weekday: "short" });
    const pad = (n: number, w = 2) => String(n).padStart(w, "0");
    return d => format.replace(DATE_TOKENS, token => {
        switch (token) {
            case "yyyy": return pad(d.getFullYear(), 4);
            case "yy": return pad(d.getFullYear() % 100);
            case "MMMM": return monthLong.format(d);
            case "MMM": return monthShort.format(d);
            case "MM": return pad(d.getMonth() + 1);
            case "M": return String(d.getMonth() + 1);
            case "dddd": return dayLong.format(d);
            case "ddd": return dayShort.format(d);
            case "dd": return pad(d.getDate());
            case "d": return String(d.getDate());
            case "HH": return pad(d.getHours());
            case "H": return String(d.getHours());
            case "hh": return pad(d.getHours() % 12 || 12);
            case "h": return String(d.getHours() % 12 || 12);
            case "mm": return pad(d.getMinutes());
            case "ss": return pad(d.getSeconds());
            case "tt": return d.getHours() < 12 ? "AM" : "PM";
            default: return token.startsWith("\\") ? token.slice(1) : token.slice(1, -1);
        }
    });
}
