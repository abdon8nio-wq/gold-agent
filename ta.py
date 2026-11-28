"""أدوات فنية أساسية: EMA وATR والقمم والقيعان."""


def ema(vals, n):
    k = 2 / (n + 1)
    out, e = [], None
    for v in vals:
        e = v if e is None else v * k + e * (1 - k)
        out.append(e)
    return out


def atr(c, n=14):
    trs = [max(c[i]["h"] - c[i]["l"],
               abs(c[i]["h"] - c[i - 1]["c"]),
               abs(c[i]["l"] - c[i - 1]["c"])) for i in range(1, len(c))]
    if not trs:
        return 0.0
    a = sum(trs[:n]) / min(n, len(trs))
    for t in trs[n:]:
        a = (a * (n - 1) + t) / n
    return a


def swings(c, n=3):
    """قمم وقيعان مؤكدة: (index, 'H' أو 'L', price)."""
    out = []
    for i in range(n, len(c) - n):
        win = c[i - n:i + n + 1]
        if c[i]["h"] == max(x["h"] for x in win):
            out.append((i, "H", c[i]["h"]))
        elif c[i]["l"] == min(x["l"] for x in win):
            out.append((i, "L", c[i]["l"]))
    return out


def trend(c):
    closes = [x["c"] for x in c]
    return "up" if ema(closes, 50)[-1] >= ema(closes, 100)[-1] else "down"
