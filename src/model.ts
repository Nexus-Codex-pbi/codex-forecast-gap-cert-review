export interface InputRow { actual: unknown; forecast: unknown }
export interface GapRow {
    index: number; actual: number | null; forecast: number | null;
    gap: number | null; ape: number | null;
}
export interface GapModel {
    rows: GapRow[]; mape: number | null; bias: number | null;
    /** Card #1184 (G2): WAPE = sum |A - F| / sum |A| over complete pairs, in percent; null where sum |A| is 0. */
    wape: number | null;
    above: number; paired: number; skipped: number; zeroActual: number; overflow: number;
    /** Sum of paired actuals is below zero: the bias notice applies. */
    negativeSum: boolean;
    /** Paired actuals sum to exactly zero: bias is unavailable (item 9). */
    zeroSum: boolean;
    /** |sum of actuals| is under 10% of the sum of |actuals|: bias is unstable (item 9). */
    unstable: boolean;
}
const buffer = new ArrayBuffer(8);
const bits = new DataView(buffer);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

// Exact dyadic superaccumulator: integer units of the smallest binary64 subnormal.
// Opposite large values cannot destroy a small residual or overflow an intermediate sum.
export function units(value: number): bigint {
    bits.setFloat64(0, value);
    const hi = bits.getUint32(0), lo = bits.getUint32(4);
    const exp = (hi >>> 20) & 2047;
    const mantissa = BigInt(hi & 0xfffff) * 4294967296n + BigInt(lo);
    const magnitude = exp ? (mantissa + 4503599627370496n) << BigInt(exp - 1) : mantissa;
    return hi >>> 31 ? -magnitude : magnitude;
}
export function ratio(n: bigint, d: bigint): number | null {
    if (d === 0n) return null;
    const negative = (n < 0n) !== (d < 0n);
    n = n < 0n ? -n : n; d = d < 0n ? -d : d;
    if (!n) return 0;
    const ns = Math.max(0, n.toString(2).length - 54);
    const ds = Math.max(0, d.toString(2).length - 54);
    const exponent = ns - ds;
    const first = Math.max(-1022, Math.min(1023, exponent));
    const value = Number(n >> BigInt(ns)) / Number(d >> BigInt(ds)) *
        Math.pow(2, first) * Math.pow(2, exponent - first);
    return Number.isFinite(value) ? (negative ? -value : value) : null;
}
export function compute(input: InputRow[]): GapModel {
    let aSum = 0n, aAbs = 0n, fSum = 0n, dAbs = 0n, apeSum = 0n, apeCount = 0, apeOverflow = false;
    const model: GapModel = { rows: [], mape: null, bias: null, wape: null, above: 0, paired: 0, skipped: 0, zeroActual: 0, overflow: 0, negativeSum: false, zeroSum: false, unstable: false };
    for (let index = 0; index < input.length; index++) {
        const a = input[index].actual, f = input[index].forecast;
        const row: GapRow = { index, actual: finite(a) ? a : null, forecast: finite(f) ? f : null, gap: null, ape: null };
        model.rows.push(row);
        if (!finite(a) || !finite(f)) { model.skipped++; continue; }
        model.paired++; if (a > f) model.above++;
        const au = units(a), fu = units(f), delta = au - fu;
        aSum += au; aAbs += au < 0n ? -au : au; fSum += fu; dAbs += delta < 0n ? -delta : delta;
        row.gap = Number.isFinite(a - f) ? a - f : null;
        if (row.gap === null) model.overflow++;
        if (a === 0) { model.zeroActual++; continue; }
        row.ape = ratio((delta < 0n ? -delta : delta) * 100n, au < 0n ? -au : au);
        apeCount++;
        if (row.ape === null) { apeOverflow = true; model.overflow++; }
        else apeSum += units(row.ape);
    }
    model.mape = apeCount && !apeOverflow ? ratio(apeSum, BigInt(apeCount) << 1074n) : null;
    model.wape = aAbs === 0n ? null : ratio(dAbs * 100n, aAbs);
    // Bias = (sum F - sum A) / |sum A|: positive always means the forecast ran high, whatever the
    // sign of the actual total (fix round 1, F3).
    model.bias = ratio((fSum - aSum) * 100n, aSum < 0n ? -aSum : aSum);
    // Fix round 9, A3: a nonzero bias whose ratio underflows binary64 keeps its direction from the exact numerator: the
    // smallest subnormal of that sign, which every surface prints as "+<0.1%" / "−<0.1%" with ran high / ran low.
    if (model.bias === 0 && fSum !== aSum) model.bias = fSum > aSum ? Number.MIN_VALUE : -Number.MIN_VALUE;
    model.negativeSum = aSum < 0n;
    model.zeroSum = model.paired > 0 && aSum === 0n;
    model.unstable = aSum !== 0n && (aSum < 0n ? -aSum : aSum) * 10n < aAbs;
    return model;
}
