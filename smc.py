"""وكيل SMC: الهيكل (BOS/CHoCH) وOrder Blocks وFVG والسيولة وPremium/Discount."""
from ta import swings


def structure(c, n=3):
    sw = swings(c, n)
    events, bias = [], None
    last_h = last_l = None
    si = 0
    for i in range(len(c)):
        while si < len(sw) and sw[si][0] + n <= i:
            idx, kind, p = sw[si]
            if kind == "H":
                last_h = (idx, p)
            else:
                last_l = (idx, p)
            si += 1
        close = c[i]["c"]
        if last_h and close > last_h[1]:
            events.append((i, "CHoCH" if bias == "down" else "BOS", "up", last_h[1]))
            bias, last_h = "up", None
        elif last_l and close < last_l[1]:
            events.append((i, "CHoCH" if bias == "up" else "BOS", "down", last_l[1]))
            bias, last_l = "down", None
    return events, bias


def fvgs(c, lookback=120):
    out = []
    for i in range(max(2, len(c) - lookback), len(c)):
        a, d = c[i - 2], c[i]
        if d["l"] > a["h"]:
            lo, hi = a["h"], d["l"]
            if not any(x["c"] < lo for x in c[i + 1:]):
                out.append({"dir": "up", "lo": lo, "hi": hi, "idx": i, "kind": "FVG"})
        elif d["h"] < a["l"]:
            lo, hi = d["h"], a["l"]
            if not any(x["c"] > hi for x in c[i + 1:]):
                out.append({"dir": "down", "lo": lo, "hi": hi, "idx": i, "kind": "FVG"})
    return out


def order_blocks(c, events, last=6):
    out = []
    for k, _, d, _ in events[-last:]:
        seg = range(max(0, k - 30), k)
        if len(seg) == 0:
            continue
        if d == "up":
            m = min(seg, key=lambda j: c[j]["l"])
            j = next((x for x in range(m, max(-1, m - 4), -1) if c[x]["c"] < c[x]["o"]), m)
            mit = any(x["c"] < c[j]["l"] for x in c[k + 1:])
        else:
            m = max(seg, key=lambda j: c[j]["h"])
            j = next((x for x in range(m, max(-1, m - 4), -1) if c[x]["c"] > c[x]["o"]), m)
            mit = any(x["c"] > c[j]["h"] for x in c[k + 1:])
        out.append({"dir": d, "lo": c[j]["l"], "hi": c[j]["h"], "idx": j,
                    "mitigated": mit, "kind": "OB"})
    return out


def liquidity(c, n=3, tol=0.0015):
    sw = swings(c, n)[-14:]

    def eq(prices):
        out = []
        for p in prices:
            grp = [q for q in prices if abs(q - p) / p <= tol]
            if len(grp) >= 2:
                lvl = sum(grp) / len(grp)
                if all(abs(lvl - o) / o > tol for o in out):
                    out.append(lvl)
        return out

    highs = [p for _, k, p in sw if k == "H"]
    lows = [p for _, k, p in sw if k == "L"]
    sweeps, tail = [], c[-6:]
    base = swings(c[:-6], n)[-8:] if len(c) > 30 else []
    for _, kind, p in base:
        for x in tail:
            if kind == "H" and x["h"] > p and x["c"] < p:
                sweeps.append(("سحب سيولة القمم", p))
                break
            if kind == "L" and x["l"] < p and x["c"] > p:
                sweeps.append(("سحب سيولة القيعان", p))
                break
    return {"eq_highs": eq(highs), "eq_lows": eq(lows), "sweeps": sweeps}


def pd_zone(c, price, lookback=100):
    seg = c[-lookback:]
    hi, lo = max(x["h"] for x in seg), min(x["l"] for x in seg)
    if hi <= lo:
        return None
    pct = min(max((price - lo) / (hi - lo), 0.0), 1.0)
    return {"hi": hi, "lo": lo, "pct": pct, "zone": "Discount" if pct < 0.5 else "Premium"}


def analyze(c, price):
    events, bias = structure(c)
    return {
        "bias": bias,
        "events": events,
        "last_event": events[-1] if events else None,
        "obs": [o for o in order_blocks(c, events) if not o["mitigated"]],
        "fvgs": fvgs(c),
        "liq": liquidity(c),
        "pd": pd_zone(c, price),
    }
