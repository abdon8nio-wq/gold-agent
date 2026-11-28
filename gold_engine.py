"""محرك الذهب: انحياز H1، هيكل وسيولة M15، سحب سيولة + CHoCH + إعادة اختبار على M5."""
from datetime import datetime, timedelta, timezone
from statistics import median

import gold_config as gc
import smc
from ta import atr, ema, swings


def utc(t_ms):
    return datetime.fromtimestamp(t_ms / 1000, tz=timezone.utc)


def tr_list(c):
    return [max(c[i]["h"] - c[i]["l"], abs(c[i]["h"] - c[i - 1]["c"]), abs(c[i]["l"] - c[i - 1]["c"]))
            for i in range(1, len(c))]


def h1_bias(h1):
    closes = [x["c"] for x in h1]
    e50, e200 = ema(closes, 50)[-1], ema(closes, 200)[-1]
    _, sb = smc.structure(h1, 3)
    p = closes[-1]
    info = {"e50": e50, "e200": e200, "structure": sb}
    if e50 > e200 and p > e200 and sb != "down":
        return "Bullish", info
    if e50 < e200 and p < e200 and sb != "up":
        return "Bearish", info
    return "Neutral", info


def _rng(c, start, end):
    seg = [x for x in c if start <= utc(x["t"]) < end]
    return (max(x["h"] for x in seg), min(x["l"] for x in seg)) if seg else (None, None)


def key_levels(h1, m15, now):
    d0 = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    days = sorted({utc(x["t"]).date() for x in h1 if utc(x["t"]).date() < d0.date()})
    pdh = pdl = None
    if days:
        s = datetime(days[-1].year, days[-1].month, days[-1].day, tzinfo=timezone.utc)
        pdh, pdl = _rng(h1, s, s + timedelta(days=1))
    ah, al = _rng(m15, d0, d0 + timedelta(hours=7))
    lh, ll = _rng(m15, d0 + timedelta(hours=7), d0 + timedelta(hours=16))
    dh, dl = _rng(m15, d0, now + timedelta(minutes=1))
    return {"pdh": pdh, "pdl": pdl, "asian_h": ah, "asian_l": al,
            "london_h": lh, "london_l": ll, "day_h": dh, "day_l": dl}


def pools(m15, lv):
    out = []

    def add(name, price, side, major=True):
        if price:
            out.append({"name": name, "price": price, "side": side, "major": major})
    add("PDH", lv["pdh"], "high")
    add("PDL", lv["pdl"], "low")
    add("Asian High", lv["asian_h"], "high")
    add("Asian Low", lv["asian_l"], "low")
    add("London High", lv["london_h"], "high")
    add("London Low", lv["london_l"], "low")
    add("Session High", lv["day_h"], "high")
    add("Session Low", lv["day_l"], "low")
    if len(m15) > 30:
        liq = smc.liquidity(m15, 3)
        for p in liq["eq_highs"]:
            add("Equal Highs (M15)", p, "high")
        for p in liq["eq_lows"]:
            add("Equal Lows (M15)", p, "low")
        for _, k, p in swings(m15[-120:], 3)[-10:]:
            add("M15 Swing High" if k == "H" else "M15 Swing Low", p, "high" if k == "H" else "low", False)
    return out


def find_sweeps(m5, pl, side, lookback):
    """كل عمليات سحب السيولة الحديثة (الأحدث أولًا): فتيل يتجاوز المستوى ثم إغلاق داخل النطاق."""
    found = {}
    for i in range(max(len(m5) - lookback, 0), len(m5)):
        k = m5[i]
        for p in pl:
            if p["side"] != side:
                continue
            lvl = p["price"]
            hit = None
            if side == "low":
                if k["l"] < lvl < k["c"]:
                    hit = i
                elif k["l"] < lvl and k["c"] <= lvl and i + 1 < len(m5) and m5[i + 1]["c"] > lvl:
                    hit = i + 1
            else:
                if k["h"] > lvl > k["c"]:
                    hit = i
                elif k["h"] > lvl and k["c"] >= lvl and i + 1 < len(m5) and m5[i + 1]["c"] < lvl:
                    hit = i + 1
            if hit is None:
                continue
            cand = {"idx": hit, "start": i, "pool": p}
            old = found.get(hit)
            if old is None or (p["major"] and not old["pool"]["major"]):
                found[hit] = cand
    return sorted(found.values(), key=lambda c: -c["idx"])


def _zones(m5, sweep_idx, mss_idx, buy):
    zones = []
    for i in range(max(sweep_idx + 1, 2), len(m5)):
        a, d = m5[i - 2], m5[i]
        if i - 2 < sweep_idx - 1:
            continue
        if buy and d["l"] > a["h"]:
            if not any(x["c"] < a["h"] for x in m5[i + 1:]):
                zones.append(("FVG", a["h"], d["l"]))
        if not buy and d["h"] < a["l"]:
            if not any(x["c"] > a["l"] for x in m5[i + 1:]):
                zones.append(("FVG", d["h"], a["l"]))
    for j in range(mss_idx - 1, sweep_idx - 1, -1):
        k = m5[j]
        if (buy and k["c"] < k["o"]) or (not buy and k["c"] > k["o"]):
            zones.append(("OB", k["l"], k["h"]))
            break
    return zones


def _status(res, status, reason):
    res["status"], res["reason"] = status, reason
    return res


def evaluate(h1, m15, m5, now):
    price = m5[-1]["c"]
    bias, binfo = h1_bias(h1)
    m15_events, m15_bias = smc.structure(m15, 3)
    pdz = smc.pd_zone(m15, price, 60)
    a5, a15 = atr(m5[-200:]), atr(m15[-200:])
    lv_full = key_levels(h1, m15, now)
    res = {"status": "NO SETUP", "reason": "", "bias": bias, "bias_info": binfo, "price": price,
           "m15_bias": m15_bias, "m15_last": m15_events[-1] if m15_events else None, "pd": pdz,
           "levels": lv_full, "atr5": a5, "atr15": a15, "setup": None}
    if bias == "Neutral":
        return _status(res, "NO SETUP", "انحياز H1 محايد")
    trs = tr_list(m5[-200:])
    if trs and sum(trs[-6:]) / 6 > 4 * median(trs):
        return _status(res, "NO SETUP", "تقلب غير طبيعي حاليًا")
    buy = bias == "Bullish"
    side = "low" if buy else "high"
    cut = m5[-gc.SWEEP_LOOKBACK]["t"]
    hist15 = [x for x in m15 if x["t"] < cut]
    pl = pools(hist15, key_levels(h1, hist15, now))
    sweeps = find_sweeps(m5, pl, side, gc.SWEEP_LOOKBACK)
    if not sweeps:
        return _status(res, "WAITING FOR LIQUIDITY", "لا يوجد سحب سيولة حديث")
    dev = "LONG SETUP DEVELOPING" if buy else "SHORT SETUP DEVELOPING"
    events, _ = smc.structure(m5, 2)
    want = "up" if buy else "down"
    chosen, why_not = None, None
    for sw in sweeps:
        mss_ = next((e for e in events if e[0] >= sw["idx"] and e[2] == want), None)
        if not mss_:
            why_not = why_not or f"تم سحب {sw['pool']['name']}؛ بانتظار CHoCH/BOS على M5"
            continue
        if mss_[0] < len(m5) - gc.MSS_MAX_AGE:
            why_not = why_not or "كسر الهيكل قديم، لا مطاردة"
            continue
        seg_ = m5[sw["start"]:mss_[0] + 1]
        ext_ = min(x["l"] for x in seg_) if buy else max(x["h"] for x in seg_)
        later = m5[mss_[0] + 1:]
        if later and ((min(x["l"] for x in later) < ext_) if buy else (max(x["h"] for x in later) > ext_)):
            why_not = why_not or "كُسر مستوى السحب بعد التأكيد"
            continue
        chosen = (sw, mss_, ext_)
        break
    if not chosen:
        return _status(res, dev if why_not and why_not.startswith("تم سحب") else "WAITING FOR LIQUIDITY", why_not)
    sweep, mss, extreme = chosen
    leg = (max(x["h"] for x in m5[sweep["start"]:]) - extreme) if buy else (extreme - min(x["l"] for x in m5[sweep["start"]:]))
    mult = leg / a5 if a5 else 0
    if mult < 1.0:
        return _status(res, dev, "اندفاع ضعيف بعد السحب")
    zones = [z for z in _zones(m5, sweep["start"], mss[0], buy)
             if (buy and price >= z[1]) or (not buy and price <= z[2])]
    if not zones:
        return _status(res, dev, "لا توجد منطقة دخول (FVG/OB) قابلة للإعادة اختبار")
    kind, lo, hi = (max(zones, key=lambda z: z[2]) if buy else min(zones, key=lambda z: z[1]))
    inside = lo <= price <= hi
    entry = price if inside else (lo + hi) / 2
    sl = extreme - 0.3 * a5 if buy else extreme + 0.3 * a5
    risk = abs(entry - sl)
    if (buy and entry <= sl) or (not buy and entry >= sl):
        return _status(res, dev, "الدخول خلف الستوب")
    if risk < 0.8 * a5 or risk > 2.5 * a15:
        return _status(res, dev, "حجم الستوب غير منطقي مقارنة بالتقلب")
    dist = (price - hi) if buy else (lo - price)
    if not inside and dist > 3 * risk:
        return _status(res, dev, "السعر بعيد عن منطقة الدخول، لا مطاردة")

    tp_levels = [p["price"] for p in pools(m15, lv_full) if p["side"] == ("high" if buy else "low")]
    if pdz:
        tp_levels.append(pdz["hi"] if buy else pdz["lo"])
    s = 1 if buy else -1
    levels = sorted({round(p, 2) for p in tp_levels if s * (p - entry) > 0}, key=lambda p: s * p)
    rr = lambda p: abs(p - entry) / risk
    tp1 = next((p for p in levels if rr(p) >= 1.0), None)
    tp2 = next((p for p in levels if tp1 and s * (p - tp1) >= 0.5 * a5 and rr(p) >= gc.MIN_RR), None)
    tp3 = next((p for p in levels if tp2 and s * (p - tp2) >= 0.5 * a5 and rr(p) >= 3.0), None)
    if not tp1 or not tp2:
        return _status(res, dev, f"لا أهداف سيولة بنسبة R:R لا تقل عن {gc.MIN_RR} حتى TP2")

    aligned = (m15_bias == "up") if buy else (m15_bias == "down")
    pct = pdz["pct"] if pdz else 0.5
    deep = pct <= 0.35 if buy else pct >= 0.65
    correct = pct < 0.5 if buy else pct > 0.5
    score = 2 + (2 if aligned else (1 if deep else 0)) + (1 if correct else 0) + (1 if deep else 0)
    score += (2 if sweep["pool"]["major"] else 1) + (2 if mult >= 1.5 else 1) + (1 if rr(tp2) >= 3 else 0)
    grade = "A+" if score >= 9 else "A" if score >= 7 else "B" if score >= 5 else "C"
    d = "Discount" if pct < 0.5 else "Premium"
    reasons = [
        f"انحياز H1 {bias}: EMA50 {'فوق' if buy else 'تحت'} EMA200 والسعر {'فوقها' if buy else 'تحتها'} مع هيكل غير معاكس.",
        f"سحب سيولة {sweep['pool']['name']} عند {sweep['pool']['price']:.2f} ثم إغلاق داخل النطاق "
        f"({'قاع' if buy else 'قمة'} السحب {extreme:.2f}).",
        f"{mss[1]} {'صاعد' if buy else 'هابط'} على M5 باندفاع {mult:.1f} ATR، والعودة إلى {kind} داخل {d} على M15 ({pct * 100:.0f}%).",
    ]
    res["setup"] = {
        "side": "buy" if buy else "sell", "entry": entry, "zone": (lo, hi, kind), "inside": inside,
        "sl": sl, "extreme": extreme, "tp1": tp1, "tp2": tp2, "tp3": tp3, "risk": risk,
        "r1": rr(tp1), "r2": rr(tp2), "r3": rr(tp3) if tp3 else None, "grade": grade, "score": score,
        "sweep_t": m5[sweep["idx"]]["t"], "sweep_name": sweep["pool"]["name"], "mss_kind": mss[1],
        "setup_name": ("Trend + Pullback + Liquidity Sweep + " if aligned else "Liquidity Sweep + ")
                      + f"M5 {mss[1]} + Retest",
        "reasons": reasons, "pd_pct": pct,
    }
    return _status(res, dev if grade in ("B", "C") else "SETUP READY",
                   f"تقييم الفرصة {grade}")
