/*
 * Power BI model format string -> the text of a date. Pure: no DOM, no host.
 *
 * PROVENANCE: promoted unchanged (code body byte-identical) from
 * codex-kpidrivertree src/dateFormat.ts at 4a9db59 (shipped there by 0ffec0e, F11),
 * 2026-12-11 for Slicer Bar #1192 (Status chip). Only this header changed.
 * pbiDistributionComparison carries a different, older copy; it is NOT this file.
 *
 * Power BI hands a date column to a visual as a JavaScript Date at local midnight, so the
 * calendar day is read with the LOCAL getters (getFullYear, getMonth, getDate), never the ISO
 * instant (which is the previous day east of UTC). The column's format string follows the .NET
 * custom date and time tokens (d dd ddd dddd, M MM MMM MMMM, y yy yyyy, h hh H HH, m mm, s ss,
 * t tt, quoted literals, backslash escapes), plus the one-letter standard formats and Power BI's
 * named formats. Month and day names and the AM / PM marker come from Intl in the host locale.
 */

const NAMED: Record<string, string> = {
    "general date": "G", "long date": "D", "short date": "d", "long time": "T", "short time": "t",
};

function intl(locale: string, o: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
    try { return new Intl.DateTimeFormat(locale, o); } catch { return new Intl.DateTimeFormat(undefined, o); }
}

const pad = (n: number, w: number) => String(n).padStart(w, "0");

function standard(d: Date, f: string, locale: string): string | null {
    const o: Record<string, Intl.DateTimeFormatOptions> = {
        d: { dateStyle: "short" }, D: { dateStyle: "full" }, f: { dateStyle: "full", timeStyle: "short" },
        F: { dateStyle: "full", timeStyle: "medium" }, g: { dateStyle: "short", timeStyle: "short" },
        G: { dateStyle: "short", timeStyle: "medium" }, t: { timeStyle: "short" }, T: { timeStyle: "medium" },
        M: { month: "long", day: "numeric" }, m: { month: "long", day: "numeric" },
        Y: { month: "long", year: "numeric" }, y: { month: "long", year: "numeric" },
    };
    return o[f] ? intl(locale, o[f]).format(d) : null;
}

function dayPeriod(d: Date, locale: string): string {
    const part = intl(locale, { hour: "numeric", hour12: true }).formatToParts(d).find(p => p.type === "dayPeriod");
    return part ? part.value : (d.getHours() < 12 ? "AM" : "PM");
}

/** The text of a date in a .NET-style format string, on its local calendar day. */
export function formatDate(d: Date, format: string | undefined | null, locale: string): string {
    if (!Number.isFinite(d.getTime())) return "";
    let f = (format || "").trim();
    if (NAMED[f.toLowerCase()]) f = NAMED[f.toLowerCase()];
    if (!f) {
        const midnight = d.getHours() === 0 && d.getMinutes() === 0 && d.getSeconds() === 0 && d.getMilliseconds() === 0;
        return intl(locale, midnight ? { dateStyle: "medium" } : { dateStyle: "medium", timeStyle: "short" }).format(d);
    }
    if (f.length === 1) { const s = standard(d, f, locale); if (s !== null) return s; }
    let out = "";
    let i = 0;
    while (i < f.length) {
        const ch = f[i];
        if (ch === "'" || ch === "\"") {
            const end = f.indexOf(ch, i + 1);
            out += end < 0 ? f.slice(i + 1) : f.slice(i + 1, end);
            i = end < 0 ? f.length : end + 1;
            continue;
        }
        if (ch === "\\") { out += f[i + 1] ?? ""; i += 2; continue; }
        let n = 1;
        while (f[i + n] === ch) n++;
        const h = d.getHours();
        switch (ch) {
            case "d":
                out += n === 1 ? String(d.getDate()) : n === 2 ? pad(d.getDate(), 2)
                    : intl(locale, { weekday: n === 3 ? "short" : "long" }).format(d);
                break;
            case "M":
                out += n === 1 ? String(d.getMonth() + 1) : n === 2 ? pad(d.getMonth() + 1, 2)
                    : intl(locale, { month: n === 3 ? "short" : "long" }).format(d);
                break;
            case "y": {
                const y = d.getFullYear();
                out += n === 1 ? String(y % 100) : n === 2 ? pad(y % 100, 2) : pad(y, n);
                break;
            }
            case "h": out += n === 1 ? String(h % 12 || 12) : pad(h % 12 || 12, 2); break;
            case "H": out += n === 1 ? String(h) : pad(h, 2); break;
            case "m": out += n === 1 ? String(d.getMinutes()) : pad(d.getMinutes(), 2); break;
            case "s": out += n === 1 ? String(d.getSeconds()) : pad(d.getSeconds(), 2); break;
            case "f": out += pad(d.getMilliseconds(), 3).slice(0, Math.min(3, n)).padEnd(n, "0"); break;
            case "t": { const p = dayPeriod(d, locale); out += n === 1 ? p.charAt(0) : p; break; }
            default: out += ch.repeat(n);
        }
        i += n;
    }
    return out;
}
