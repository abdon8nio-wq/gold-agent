"""اختبار وكيل الذهب ببيانات اصطناعية: python tests/test_gold.py"""
import math
import os
import re
import sys
import tempfile
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(tempfile.mkdtemp())          # حتى لا تُكتب ملفات الحالة في المشروع

import gold_agent as A
import gold_config as gc
import gold_data as G
import gold_engine as E
import gold_news as N
import gold_trades as T

NOW = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)     # الاثنين 12:00 بتوقيت القاهرة
MS5 = 300000


def candles(points, t_end, step, wick=0.35):
    out, prev = [], points[0]
    t0 = t_end - len(points) * step
    for i, c in enumerate(points):
        o = prev
        out.append({"t": t0 + i * step, "o": o, "h": max(o, c) + wick, "l": min(o, c) - wick, "c": c})
        prev = c
    return out


def agg(c5, k):
    out = []
    for i in range(0, len(c5) - k + 1, k):
        g = c5[i:i + k]
        out.append({"t": g[0]["t"], "o": g[0]["o"], "h": max(x["h"] for x in g),
                    "l": min(x["l"] for x in g), "c": g[-1]["c"]})
    return out


def base_path(n):
    return [3300 + 0.07 * i + 6 * math.sin(i / 9) + 3 * math.sin(i / 3.1) for i in range(n)]


def build(tail_fn=None, n=6000, tail_len=36, fix=None):
    """يبني سلاسل M5 وM15 وH1 متسقة. tail_fn(al) يرجع مسار آخر tail_len شمعة نسبةً لقاع آسيا."""
    end_ms = int(NOW.timestamp() * 1000)
    path = base_path(n)
    c5 = candles(path, end_ms, MS5)
    if tail_fn:
        al = E.key_levels(agg(c5, 12), agg(c5[:-tail_len], 3), NOW)["asian_l"]
        tail = tail_fn(al, path[-tail_len - 1])
        path = path[:len(path) - len(tail)] + tail
        c5 = candles(path, end_ms, MS5)
        if fix:
            fix(c5, al)
    return agg(c5, 12), agg(c5, 3), c5


def buy_tail(al, p0):
    p = []
    top = al + 14
    for i in range(12):                                   # تراجع تدريجي إلى منطقة الخصم
        p.append(top - (top - (al + 3)) * (i + 1) / 12 + (0.5 if i % 2 else -0.5))
    p.append(al + 1.0)                                    # شمعة السحب (يُعدَّل فتيلها لاحقًا)
    p += [al + 1.2, al + 1.5, al + 1.1, al + 1.6, al + 1.3, al + 1.5]
    p += [al + 3.6, al + 4.6, al + 6.0, al + 7.0, al + 8.0, al + 7.4, al + 8.2, al + 7.2, al + 6.2,
          al + 5.4, al + 4.6, al + 4.0, al + 3.4, al + 3.0, al + 2.8]
    return p


def buy_fix(c5, al):
    c5[-22]["l"] = al - 0.4          # فتيل السحب تحت قاع آسيا


# ---------- اختبارات ----------
def test_accounting():
    def mk(side, entry, sl, tp1, tp2):
        return {"no": 1, "side": side, "state": "active", "created": 0, "cursor": 0, "entry": entry, "zone": [entry, entry],
                "sl": sl, "sl_orig": sl, "tp1": tp1, "tp2": tp2, "tp3": None, "risk": abs(entry - sl),
                "tp1_hit": False, "realized": 0.0, "grade": "A", "entered": 1, "last_hb": 0}
    K = lambda t, h, l: {"t": t, "o": (h + l) / 2, "c": (h + l) / 2, "h": h, "l": l}
    tr = mk("buy", 100, 98, 102, 104)
    T.manage(tr, [K(1, 101, 99.5), K(2, 97.5, 96)])
    assert tr["closed"] == "STOP LOSS" and abs(tr["total_r"] + 1) < 1e-9, tr
    tr = mk("buy", 100, 98, 102, 104)
    T.manage(tr, [K(1, 102.5, 101), K(2, 103, 99.5)])                # TP1 ثم تعادل
    assert tr["closed"] == "TP1 THEN BREAKEVEN" and abs(tr["total_r"] - 0.5) < 1e-9, tr
    tr = mk("buy", 100, 98, 102, 104)
    T.manage(tr, [K(1, 102.5, 101), K(2, 104.5, 102)])              # TP1 ثم TP2
    assert tr["closed"] == "TP2" and abs(tr["total_r"] - 1.5) < 1e-9, tr
    tr = mk("sell", 100, 102, 98, 96)
    T.manage(tr, [K(1, 99.5, 97.5), K(2, 98, 95.5)])
    assert tr["closed"] == "TP2" and abs(tr["total_r"] - 1.5) < 1e-9, tr
    tr = mk("sell", 100, 102, 98, 96)
    T.manage(tr, [K(1, 102.5, 100)])                                  # ستوب مباشر
    assert tr["closed"] == "STOP LOSS" and abs(tr["total_r"] + 1) < 1e-9
    # أمر معلّق: يُلغى إذا بلغ TP1 قبل الدخول
    tr = mk("buy", 100, 98, 102, 104); tr["state"] = "pending"; tr["entered"] = None; tr["created"] = 0
    T.manage(tr, [K(1, 103, 101)])
    assert tr["closed"] == "CANCELLED"
    # إغلاق سوقي بعد TP1
    tr = mk("buy", 100, 98, 102, 104)
    T.manage(tr, [K(1, 102.5, 101)])
    r = T.market_close(tr, 101, "SESSION END CLOSE")
    assert abs(r - (0.5 * 1 + 0.5 * 0.5)) < 1e-9, r
    # حد الخسارة اليومي: ثلاث خسائر = -3R
    st = T.load_state("2026-11-30")
    for _ in range(3):
        t = mk("buy", 100, 98, 102, 104); t["closed"], t["total_r"] = "STOP LOSS", -1.0
        T.finalize(st, t, "2026-11-30")
    assert st["stopped"] and abs(st["daily_r"] + 3) < 1e-9
    assert os.path.exists("gold_trades.csv")
    print("المحاسبة سليمة")


def test_news():
    rows = [{"title": "Core PCE Price Index m/m", "country": "USD", "impact": "High", "date": "2026-11-30T10:30:00+00:00"},
            {"title": "ISM Manufacturing", "country": "USD", "impact": "Medium", "date": "2026-11-30T15:00:00+00:00"},
            {"title": "CPI y/y", "country": "EUR", "impact": "High", "date": "2026-11-30T10:30:00+00:00"},
            {"title": "Unemployment Claims", "country": "USD", "impact": "High", "date": "2026-11-30T13:30:00+00:00"}]
    ev = N.parse(rows)
    assert len(ev) == 2
    from datetime import timedelta
    s = N.state(ev, datetime(2026, 11, 30, 9, 45, tzinfo=timezone.utc))        # قبل PCE بـ 45 دقيقة: حظر موسّع
    assert s["blocked"] and s["risk"] == "HIGH"
    s = N.state(ev, datetime(2026, 11, 30, 11, 10, tzinfo=timezone.utc))       # بعد 40 دقيقة: ما زال محظورًا (45)
    assert s["blocked"]
    s = N.state(ev, datetime(2026, 11, 30, 11, 20, tzinfo=timezone.utc))
    assert not s["blocked"]
    s = N.state(ev, datetime(2026, 11, 30, 12, 50, tzinfo=timezone.utc))       # قبل الطلبات بـ 40 دقيقة: ليس حظرًا
    assert not s["blocked"] and s["risk"] == "HIGH"
    assert N.state(None, NOW)["verified"] is False
    print("فلتر الأخبار سليم")


def test_setup_found():
    h1, m15, m5 = build(buy_tail, fix=buy_fix)
    # تأكد من أن آخر شموع M5 متسقة مع الخطة، وأن قاع آسيا اختُرق بفتيل
    al = E.key_levels(h1, m15, NOW)["asian_l"]
    res = E.evaluate(h1, m15, m5, NOW)
    print("الحالة:", res["status"], "|", res["reason"], "| انحياز H1:", res["bias"])
    return h1, m15, m5, res


def test_random_invariants():
    n_setups = 0
    for seed in range(60):
        import random
        random.seed(seed)
        p, path = 3500.0, []
        for i in range(3000):
            p *= 1 + random.gauss(0.00003 * (1 if seed % 2 else -1), 0.0006)
            path.append(p)
        end_ms = int(NOW.timestamp() * 1000)
        c5 = candles(path, end_ms, MS5, wick=0.5)
        res = E.evaluate(agg(c5, 12), agg(c5, 3), c5, NOW)
        s = res["setup"]
        if s:
            n_setups += 1
            d = 1 if s["side"] == "buy" else -1
            assert d * (s["entry"] - s["sl"]) > 0
            assert d * (s["tp1"] - s["entry"]) > 0 and d * (s["tp2"] - s["tp1"]) > 0
            assert s["r2"] >= gc.MIN_RR - 1e-9 and s["grade"] in ("A+", "A", "B", "C")
    print(f"ثوابت المحرك سليمة على 60 حالة عشوائية (فرص مكتشفة: {n_setups})")


def test_messages_and_flow(setup_pack):
    h1, m15, m5, res = setup_pack
    sent = []
    A.tg.send = lambda text, reply_to=None: sent.append(text)
    gc.CROSSCHECK = ""
    G.get = lambda tf, n=500, provider=None, now=None: {"H1": h1, "M15": m15, "M5": m5}[tf]
    N.load = lambda: []
    st = A.run(["--status"], now=NOW)
    assert any("CURRENT STATUS" in t for t in sent), "لم تُرسل رسالة الحالة"
    if res["setup"] and res["setup"]["grade"] in ("A+", "A"):
        assert any("XAUUSD TRADE ALERT" in t for t in sent)
        assert st["open"] is not None
    bad = re.compile("[\u0660-\u0669\u06f0-\u06f9]")
    for t in sent:
        assert not bad.search(t), "أرقام عربية-هندية في الرسالة"
        assert "Data Timestamp" in t or "SUMMARY" in t or "UPDATE" in t or "LIVE DATA" in t
    print(f"الرسائل والتدفق سليمة ({len(sent)} رسائل)")
    for t in sent[:2]:
        print("-" * 40)
        print(t)


def test_trade_lifecycle(setup_pack):
    """بعد التنبيه: تحقق TP1 ثم TP2 يُسجَّل +1.5R تقريبًا، ثم حد الخسارة اليومي."""
    h1, m15, m5, res = setup_pack
    s = res["setup"]
    assert s and s["grade"] in ("A+", "A")
    for f in ("gold_state.json", "gold_trades.csv"):
        if os.path.exists(f):
            os.remove(f)
    sent = []
    A.tg.send = lambda text, reply_to=None: sent.append(text)
    gc.CROSSCHECK = ""
    N.load = lambda: []
    G.get = lambda tf, n=500, provider=None, now=None: {"H1": h1, "M15": m15, "M5": m5}[tf]
    st = A.run([], now=NOW)
    assert st["open"] and st["open"]["state"] == "active"
    last = m5[-1]
    nxt = [{"t": last["t"] + MS5, "o": last["c"], "h": s["tp1"] + 0.2, "l": s["entry"] + 0.5, "c": s["tp1"] - 0.3},
           {"t": last["t"] + 2 * MS5, "o": s["tp1"] - 0.3, "h": s["tp2"] + 0.3, "l": s["tp1"] - 0.5, "c": s["tp2"]}]
    m5b = m5 + nxt
    G.get = lambda tf, n=500, provider=None, now=None: {"H1": h1, "M15": m15, "M5": m5b}[tf]
    from datetime import timedelta
    st = A.run([], now=NOW + timedelta(minutes=10))
    assert st["open"] is None and len(st["trades_today"]) == 1, st
    row = st["trades_today"][0]
    expected = 0.5 * s["r1"] + 0.5 * s["r2"]
    assert abs(row["r"] - expected) < 1e-6 and row["result"] == "TP2", (row, expected)
    txt = "\n".join(sent)
    assert "PARTIAL CLOSE" in txt and "TRADE UPDATE" in txt
    csv = open("gold_trades.csv").read().splitlines()
    assert len(csv) == 2 and csv[1].split(",")[7] == "TP2"
    print(f"دورة الصفقة سليمة: TP1+TP2 = {row['r']:+.2f}R | التراكمي {row['cum_pct']:+.2f}%")
    # ملخص اليوم
    st = A.run(["--summary"], now=NOW + timedelta(hours=7))
    assert any("DAILY SUMMARY" in t for t in sent)


def test_unverified():
    sent = []
    A.tg.send = lambda text, reply_to=None: sent.append(text)
    def boom(*a, **k):
        raise G.DataError("اختبار")
    G.get = boom
    A.run([], now=NOW)
    assert any("LIVE DATA NOT VERIFIED" in t for t in sent)
    print("حالة البيانات غير المؤكدة سليمة")


if __name__ == "__main__":
    test_accounting()
    test_news()
    test_random_invariants()
    pack = test_setup_found()
    test_messages_and_flow(pack)
    test_trade_lifecycle(pack)
    test_unverified()
