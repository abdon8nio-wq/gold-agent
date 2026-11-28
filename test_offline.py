"""اختبار بدون إنترنت ببيانات اصطناعية: python tests/test_offline.py"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gann
import post
import recommend
import smc
import tracker
from ta import atr


def synth(n, seed, drift=0.0004, vol=0.012, start=70.0):
    random.seed(seed)
    p, out = start, []
    for i in range(n):
        o = p
        p = max(1.0, p * (1 + random.gauss(drift, vol)))
        h = max(o, p) * (1 + abs(random.gauss(0, vol / 3)))
        l = min(o, p) * (1 - abs(random.gauss(0, vol / 3)))
        out.append({"t": 1_700_000_000_000 + i * 3_600_000, "o": o, "h": h, "l": l, "c": p, "v": 1000})
    return out


def to4h(c1):
    out = []
    for i in range(0, len(c1) - 3, 4):
        g = c1[i:i + 4]
        out.append({"t": g[0]["t"], "o": g[0]["o"], "h": max(x["h"] for x in g),
                    "l": min(x["l"] for x in g), "c": g[-1]["c"], "v": 1})
    return out


def pipeline(seed, drift):
    full = synth(2500, seed, drift, 0.006)
    c1 = full[-500:]
    c4 = to4h(full)[-500:]
    price = c1[-1]["c"]
    s4, s1 = smc.analyze(c4, price), smc.analyze(c1, price)
    g = gann.analyze(c4, price)
    plan, why, info = recommend.make_plan(c4, c1, s4, s1, g, price)
    pk = {"base": "SOL", "price": price, "supply": {"max": 1e9, "total": 99e6, "circ": 1e6},
          "s4": s4, "s1": s1, "g": g, "plan": plan, "why": why, "trend4": info["trend4"]}
    return pk, plan, why


def test_pipeline():
    n_plans = 0
    for seed in range(40):
        for drift in (0.0006, -0.0006, 0.0):
            pk, plan, why = pipeline(seed, drift)
            text = post.build(pk)
            assert len(text) < 4096
            if plan:
                n_plans += 1
                s = 1 if plan["side"] == "buy" else -1
                assert s * (plan["entry"] - plan["sl"]) > 0, "الستوب في الجهة الخاطئة"
                assert all(s * (t - plan["entry"]) > 0 for t in plan["tps"]), "هدف في الجهة الخاطئة"
                assert plan["rr"] >= 2.0 - 1e-9
    print(f"خط الأنابيب سليم على 120 حالة؛ عدد التوصيات الناتجة: {n_plans}")
    for seed in range(40):
        pk, plan, _ = pipeline(seed, 0.0006)
        if plan:
            print(post.build(pk))
            break
    else:
        pk, plan, _ = pipeline(0, 0.0006)
        print(post.build(pk))


def K(t, h, l):
    return {"t": t, "o": (h + l) / 2, "c": (h + l) / 2, "h": h, "l": l, "v": 1}


def test_tracker():
    base = 1_000_000_000
    mk = lambda side, tps, sl: {"id": "x", "symbol": "T", "side": side, "entry": 100.0, "sl": sl, "tps": tps,
                                "status": "pending", "created": base, "expires": base + 10**9,
                                "hit_tps": 0, "msg_id": None, "warned": False}
    # شراء: دخول ثم هدف 1 ثم ستوب
    s = mk("buy", [105, 110, 115], 95)
    ev = tracker.step(s, [K(base + 1, 103, 101), K(base + 2, 102, 99.5), K(base + 3, 106, 101),
                          K(base + 4, 103, 94)], base + 10)
    assert s["status"] == "closed" and s["result"] == "stop" and s["hit_tps"] == 1, (s, ev)
    # شراء: كل الأهداف
    s = mk("buy", [105, 110, 115], 95)
    tracker.step(s, [K(base + 1, 101, 99), K(base + 2, 116, 101)], base + 10)
    assert s["result"] == "all_tps" and s["hit_tps"] == 3
    # شراء: إلغاء (الهدف قبل الدخول)
    s = mk("buy", [105, 110, 115], 95)
    tracker.step(s, [K(base + 1, 106, 102)], base + 10)
    assert s["result"] == "cancelled"
    # بيع: دخول ثم ستوب مباشرة
    s = mk("sell", [95, 90, 85], 105)
    tracker.step(s, [K(base + 1, 100.5, 98), K(base + 2, 106, 100)], base + 10)
    assert s["result"] == "stop" and s["hit_tps"] == 0
    # بيع: هدفان ثم لا شيء
    s = mk("sell", [95, 90, 85], 105)
    tracker.step(s, [K(base + 1, 101, 99), K(base + 2, 100, 89)], base + 10)
    assert s["status"] == "active" and s["hit_tps"] == 2
    # انتهاء الصلاحية
    s = mk("buy", [105, 110, 115], 95)
    s["expires"] = base + 5
    tracker.step(s, [K(base + 1, 120, 110)] if False else [], base + 100)
    assert s["result"] == "expired"
    print("اختبارات المتابعة سليمة")


if __name__ == "__main__":
    test_pipeline()
    test_tracker()
