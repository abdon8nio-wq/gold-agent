"""وكيل التحليل الزمني: زوايا غان ودورات الشموع.

المقياس: نربّع المدى (أعلى - أدنى) على عدد الشموع، فيكون خط 1×1 قطرًا بين الزاويتين.
هذا اختيار مقياس آلي، وتتغير الزوايا بتغيّر المقياس. تُستخدم كفلتر تأكيد فقط.
"""
from ta import swings, trend

ANGLES = [("1×8", 1 / 8), ("1×4", 1 / 4), ("1×2", 1 / 2), ("1×1", 1.0),
          ("2×1", 2.0), ("4×1", 4.0), ("8×1", 8.0)]
CYCLES = (30, 45, 60, 90, 120, 144, 180, 270, 360)


def analyze(c, price=None, lookback=250):
    seg = c[-lookback:]
    up = trend(c) == "up"
    hi, lo = max(x["h"] for x in seg), min(x["l"] for x in seg)
    unit = (hi - lo) / len(seg)
    sw = swings(seg, 5)
    if up:
        cand = [s for s in sw if s[1] == "L"]
        ai, ap = (min(cand, key=lambda s: s[2])[0::2] if cand
                  else (min(range(len(seg)), key=lambda i: seg[i]["l"]), lo))
    else:
        cand = [s for s in sw if s[1] == "H"]
        ai, ap = (max(cand, key=lambda s: s[2])[0::2] if cand
                  else (max(range(len(seg)), key=lambda i: seg[i]["h"]), hi))
    bars = len(seg) - 1 - ai
    price = price if price is not None else c[-1]["c"]
    sign = 1 if up else -1
    lines = {n: ap + sign * r * unit * bars for n, r in ANGLES}
    lines = {n: v for n, v in lines.items() if v > 0}
    l11 = lines.get("1×1", ap)
    if up:
        bias = "up" if price >= l11 else "down"
    else:
        bias = "down" if price <= l11 else "up"
    below = [(v, n) for n, v in lines.items() if v <= price]
    above = [(v, n) for n, v in lines.items() if v > price]
    cyc = min(CYCLES, key=lambda x: abs(bars - x))
    return {
        "anchor": "low" if up else "high", "anchor_price": ap, "bars": bars,
        "unit": unit, "bias": bias, "line11": l11, "lines": lines,
        "support": max(below) if below else None,
        "resistance": min(above) if above else None,
        "cycle": cyc, "cycle_delta": cyc - bars, "in_window": abs(cyc - bars) <= 3,
    }
