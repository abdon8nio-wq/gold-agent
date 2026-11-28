"""المنسّق: يشغّل الوكلاء بالترتيب ويرسل المنشور للمراجعة.

الاستخدام:  python analyze.py [SOLUSDT ...] [--force]
--force: يرسل التحليل حتى لو كانت النتيجة «انتظار» أو توجد فكرة مفتوحة.
"""
import sys

import config as cfg
import data
import gann
import post
import recommend
import smc
import tg
import tracker
from ta import trend


def build_pack(symbol):
    c4 = data.klines(symbol, cfg.HTF, 500)
    c1 = data.klines(symbol, cfg.LTF, 500)
    if len(c4) < 150 or len(c1) < 150:
        print("بيانات غير كافية:", symbol)
        return None
    price = data.price(symbol) or c1[-1]["c"]
    base = symbol[:-4] if symbol.endswith("USDT") else symbol
    s4, s1 = smc.analyze(c4, price), smc.analyze(c1, price)
    g = gann.analyze(c4, price)
    plan, why, info = recommend.make_plan(c4, c1, s4, s1, g, price)
    return {"symbol": symbol, "base": base, "price": price, "supply": data.supply(base),
            "s4": s4, "s1": s1, "g": g, "plan": plan, "why": why, "trend4": trend(c4)}


def main():
    force = "--force" in sys.argv
    syms = [a.upper() for a in sys.argv[1:] if not a.startswith("--")] or cfg.WATCHLIST
    sigs = tracker.load()
    for sym in syms:
        is_open = any(s["symbol"] == sym and s["status"] in ("pending", "active") for s in sigs)
        if is_open and not force:
            print("فكرة مفتوحة:", sym)
            continue
        pk = build_pack(sym)
        if not pk:
            continue
        if not pk["plan"] and not force:
            print(sym, "انتظار:", pk["why"])
            continue
        mid = tg.send(post.build(pk))
        if pk["plan"] and not is_open:
            sigs.append(tracker.new_signal(pk["plan"], sym, mid))
    tracker.save(sigs)


if __name__ == "__main__":
    main()
