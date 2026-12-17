"""Independent arithmetic oracle: Python Fraction over the received binary64 values.

Bias = 100 * (sum F - sum A) / |sum A|: positive always means the forecast ran high (fix round 1, F3)."""
import json
import math
import sys
from fractions import Fraction as F

TAGS = {"@@MIN": math.ulp(0.0), "@@MAX": sys.float_info.max, "@@-MAX": -sys.float_info.max,
        "@@NaN": float("nan"), "@@Inf": float("inf")}
def decode(v):
    return TAGS.get(v, v) if isinstance(v, str) else v
def numeric(v):
    return type(v) in (float, int) and math.isfinite(v)
def represent(q):
    try:
        v = float(q)
        return v if math.isfinite(v) else None
    except OverflowError:
        return None
def reference(pairs):
    rows, errors, asum, fsum, aabs, dabs = [], [], F(0), F(0), F(0), F(0)
    above = paired = skipped = zero = overflow = 0
    for index, pair in enumerate(pairs):
        a, f = map(decode, pair)
        row = dict(index=index, actual=a if numeric(a) else None, forecast=f if numeric(f) else None, gap=None, ape=None)
        rows.append(row)
        if not (numeric(a) and numeric(f)):
            skipped += 1
            continue
        a, f = F(float(a)), F(float(f))
        paired += 1
        above += a > f
        asum += a
        aabs += abs(a)
        dabs += abs(a-f)
        fsum += f
        row["gap"] = represent(a-f)
        overflow += row["gap"] is None
        if a == 0:
            zero += 1
        else:
            error = abs((a-f)/a)*100
            row["ape"] = represent(error)
            errors.append(error)
            overflow += row["ape"] is None
    mape = None
    # Deliberate refusal: an unrepresentable individual APE makes the aggregate unavailable.
    if errors and all(represent(e) is not None for e in errors):
        mape = represent(sum(errors)/len(errors))
    return dict(rows=rows, mape=mape, wape=represent(dabs/aabs*100) if aabs else None, bias=represent((fsum-asum)/abs(asum)*100) if asum else None,
                above=above, negativeSum=asum < 0, zeroSum=paired > 0 and asum == 0, unstable=asum != 0 and abs(asum) * 10 < aabs, paired=paired, skipped=skipped, zeroActual=zero, overflow=overflow)
if __name__ == "__main__":
    print(json.dumps([reference(c["pairs"]) for c in json.load(sys.stdin)], allow_nan=False))
