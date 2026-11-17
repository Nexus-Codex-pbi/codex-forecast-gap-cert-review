// Number, percent and date formatting for one render. Every Intl formatter is built once per
// distinct option set and reused for all rows (fix round 1, F10): Number.toLocaleString builds a
// fresh formatter on each call, which cost several hundred milliseconds at 1,000 rows.
import { fractionDigitsFor, numericSections } from "./shared/numberFormat";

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
        let format = this.rounding.get(d);
        if (!format) { format = new Intl.NumberFormat("en-US", { maximumFractionDigits: d, useGrouping: false }); this.rounding.set(d, format); }
        return Number(format.format(Math.abs(x))) === 0;
    }
    public df(options: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
        const key = JSON.stringify(options);
        let format = this.dates.get(key);
        if (!format) { format = new Intl.DateTimeFormat(this.locale, options); this.dates.set(key, format); }
        return format;
    }
}

const CURRENCY = /^([^#0]*)([#0][,#0]*(?:\.[0#]+)?)/;
function currencySymbol(format: string): string {
    const m = format.match(CURRENCY);
    return m && m[1] && /[$£€¥]/.test(m[1]) ? m[1].trim() : "";
}

/** formatModelNumber (shared/numberFormat.ts) with its formatters built once. Same branches:
 *  sections, accounting negatives, backslash literals, percent, currency, decimal. */
export function modelNumber(format: string | null | undefined, F: Formatters): NumberFn {
    if (!format) { const nf = F.nf(0, 3); return n => nf.format(n); }
    const sections = numericSections(format);
    if (sections.length > 1) {
        const negative = sections[1]?.trim();
        const paren = negative?.startsWith("(") && negative.endsWith(")") ? modelNumber(negative.slice(1, -1), F) : null;
        const zero = sections.length >= 3 && sections[2].trim() ? modelNumber(sections[2], F) : null;
        const positive = modelNumber(sections[0], F);
        const whole = single(format, F);
        return n => {
            if (n < 0) {
                if (paren) return zeroAt(negative.slice(1, -1), F, n) ? positive(0) : `(${paren(Math.abs(n))})`;
                return whole(n);
            }
            if (n === 0 && zero) return zero(0);
            return positive(n);
        };
    }
    return single(format, F);
}
/** Item 5 (fix round 3): |n| x 100 in exponent form, built from n's own decimal exponent (+2), so a finite
 *  value near Number.MAX_VALUE never overflows to "Infinity%". */
function percentExponent(n: number, digits: number): string {
    const [mantissa, e] = Math.abs(n).toExponential(Math.max(0, Math.min(20, digits))).split("e");
    const exponent = Number(e) + 2;
    return uminus(`${mantissa}e${exponent >= 0 ? "+" : ""}${exponent}`);
}
/** True when `n` prints as zero under `format`'s fraction digits (percent scaled by 100 first). */
function zeroAt(format: string, F: Formatters, n: number): boolean {
    const f = format.replace(/\\(.)/g, "$1"), { min, max } = fractionDigitsFor(f);
    return F.roundsToZero(f.indexOf("%") >= 0 ? n * 100 : n, Math.max(min, max));
}
function single(format: string, F: Formatters): NumberFn {
    if (format.indexOf("\\") >= 0) format = format.replace(/\\(.)/g, "$1");
    const { min, max } = fractionDigitsFor(format);
    if (format.indexOf("%") >= 0) {
        const nf = F.nf(min, max, false), d = Math.max(min, max);
        return n => {
            const v = n * 100;
            if (!Number.isFinite(v) || Math.abs(v) >= 1e15) return `${n < 0 ? "-" : ""}${percentExponent(n, Math.max(1, d))}%`;
            return `${nf.format(F.roundsToZero(v, d) ? 0 : v)}%`;
        };
    }
    const symbol = currencySymbol(format);
    const nf = F.nf(min, max), digits = Math.max(min, max);
    if (symbol) return n => `${n < 0 && !F.roundsToZero(n, digits) ? "-" : ""}${symbol}${nf.format(Math.abs(n))}`;
    // A negative that rounds to zero prints as zero, never "-0.0".
    return n => nf.format(F.roundsToZero(n, digits) ? 0 : n);
}

/** Decimal places needed to print a tick step exactly (0..6). */
export function decimalsFor(step: number): number {
    if (!(step > 0) || !Number.isFinite(step)) return 0;
    for (let d = 0; d <= 6; d++) if (Math.abs(step * Math.pow(10, d) - Math.round(step * Math.pow(10, d))) < 1e-9 * Math.max(1, step * Math.pow(10, d))) return d;
    return 6;
}

export interface Units { divisor: number; suffix: string }
/** Display units: Auto picks K at 10,000, M at 1,000,000 and bn at 1,000,000,000 (largest tick). */
export function chooseUnits(setting: string, maxAbs: number, percent: boolean, text: (key: string) => string): Units {
    if (percent || setting === "none") return { divisor: 1, suffix: "" };
    const pick = setting === "thousands" ? 1e3 : setting === "millions" ? 1e6 : setting === "billions" ? 1e9 :
        maxAbs >= 1e9 ? 1e9 : maxAbs >= 1e6 ? 1e6 : maxAbs >= 1e4 ? 1e3 : 1;
    return { divisor: pick, suffix: pick === 1e3 ? text("unitK") : pick === 1e6 ? text("unitM") : pick === 1e9 ? text("unitBn") : "" };
}

/** A number in display units with a fixed digit range, keeping the source format's currency symbol
 *  and percent scaling. Never truncated: callers drop a label that does not fit. */
export function scaledNumber(format: string | null | undefined, F: Formatters, units: Units, min: number, max: number, signed = false, tiny = false): NumberFn {
    const fmt = (format || "").replace(/\\(.)/g, "$1");
    const percent = fmt.indexOf("%") >= 0;
    const symbol = currencySymbol(numericSections(fmt || "0")[0] || "");
    const nf = F.nf(min, max), digits = Math.max(min, max);
    return n => {
        const v = percent ? n * 100 : n / units.divisor;
        const zero = F.roundsToZero(v, digits);
        // Item 2: with `tiny` (axis ticks), a nonzero tick that would print as zero uses an exponent instead.
        const exp = !Number.isFinite(v) || Math.abs(v) >= 1e15 || (tiny && v !== 0 && zero);
        const sign = v === 0 || (zero && !exp) ? "" : n < 0 ? MINUS : signed && n > 0 ? "+" : "";
        // Item 5: a percent exponent is derived from n itself; n * 100 can overflow for finite n.
        const body = !exp ? nf.format(Math.abs(v)) : percent ? percentExponent(n, 1) : uminus(Math.abs(v).toExponential(1));
        return `${sign}${symbol}${body}${percent ? "%" : units.suffix}`;
    };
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
        if (a >= 1e6) return `${signed && n > 0 ? "+" : ""}${uminus(n.toExponential(2).replace("e+", "e"))}%`;
        if (a < floor) return signed ? `${n > 0 ? "+" : MINUS}${floorText}` : floorText;
        return `${uminus(nf.format(n))}%`;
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
