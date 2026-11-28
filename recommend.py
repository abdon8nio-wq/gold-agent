"""وكيل التوصية وإدارة المخاطر: يجمع الإشارات ويحدد الدخول والستوب والأهداف."""
import config as cfg
from ta import atr, swings, trend


def make_plan(c4, c1, s4, s1, g, price):
    """يرجع (plan أو None، سبب الانتظار، تفاصيل)."""
    t4 = trend(c4)
    votes = {"up": 0, "down": 0}
    for v in (t4, s4["bias"], g["bias"]):
        if v:
            votes[v] += 1
    info = {"trend4": t4, "votes": votes}
    if votes["up"] == votes["down"]:
        return None, "لا اتجاه واضح بين المؤشرات", info
    d = "up" if votes["up"] > votes["down"] else "down"
    s = 1 if d == "up" else -1
    info["dir"] = d

    pd4 = s4["pd"]["zone"] if s4["pd"] else None
    checks = [
        ("اتجاه EMA على 4H", t4 == d),
        ("هيكل SMC على 4H", s4["bias"] == d),
        ("هيكل SMC على 1H", s1["bias"] == d),
        ("زاوية 1×1 (غان)", g["bias"] == d),
        ("المنطقة " + ("Discount" if d == "up" else "Premium"),
         pd4 == ("Discount" if d == "up" else "Premium")),
    ]
    score = sum(1 for _, ok in checks if ok)
    info.update({"checks": checks, "score": score})
    if s4["bias"] != d:
        return None, "هيكل SMC على 4H لا يوافق الاتجاه", info
    if score < cfg.MIN_SCORE:
        return None, f"التوافق {score}/5 أقل من الحد {cfg.MIN_SCORE}", info

    a1, a4 = atr(c1), atr(c4)
    zones = [z for z in (s1["obs"] + s1["fvgs"] + s4["obs"] + s4["fvgs"]) if z["dir"] == d]
    best = None
    for z in zones:
        inside = z["lo"] <= price <= z["hi"]
        if inside:
            dist = 0.0
        elif s == 1 and z["hi"] < price:
            dist = price - z["hi"]
        elif s == -1 and z["lo"] > price:
            dist = z["lo"] - price
        else:
            continue
        if dist / price > cfg.MAX_ENTRY_DISTANCE:
            continue
        if best is None or dist < best[0]:
            best = (dist, z, inside)
    if not best:
        return None, "لا توجد منطقة دخول (OB/FVG) قريبة غير مستهلكة", info
    _, z, inside = best
    entry = price if inside else (z["lo"] + z["hi"]) / 2
    sl = z["lo"] - cfg.SL_ATR_BUFFER * a1 if s == 1 else z["hi"] + cfg.SL_ATR_BUFFER * a1
    risk = abs(entry - sl)
    if risk <= 0 or risk / entry > cfg.MAX_RISK:
        return None, "الستوب بعيد جدًا عن الدخول", info

    levels = [p for i, k, p in swings(c4[-200:], 3) if k == ("H" if s == 1 else "L")]
    levels += s4["liq"]["eq_highs" if s == 1 else "eq_lows"]
    levels += [v for v in g["lines"].values()]
    if s4["pd"]:
        levels.append(s4["pd"]["hi"] if s == 1 else s4["pd"]["lo"])
    levels = sorted((l for l in set(levels) if s * (l - entry) > 0), key=lambda l: s * l)
    tps = []
    for l in levels:
        if abs(l - entry) / risk < cfg.MIN_RR or abs(l - entry) > cfg.MAX_TP_ATR * a4:
            continue
        if not tps or abs(l - tps[-1]) >= 0.5 * a4:
            tps.append(l)
        if len(tps) == 3:
            break
    if not tps:
        return None, f"لا هدف هيكلي بنسبة R:R لا تقل عن {cfg.MIN_RR}", info
    plan = {
        "side": "buy" if s == 1 else "sell", "entry": entry, "sl": sl, "tps": tps,
        "rr": abs(tps[0] - entry) / risk, "score": score, "checks": checks,
        "zone": {"kind": z["kind"], "lo": z["lo"], "hi": z["hi"]},
        "market": inside,
    }
    return plan, "", info
