"""وكيل المتابعة: يفحص الأفكار المفتوحة (يُشغَّل كل ساعة) ويحدّث ويسجل النتائج.

القواعد: الدخول يتحقق عند لمس السعر، وإن لمست الشمعة الستوب والهدف معًا يُحسب الستوب أولًا
(تحفظ). تُلغى الفكرة إذا بلغ السعر الهدف الأول قبل الدخول أو انتهت صلاحيتها.
"""
import json
import sys
import time
from pathlib import Path

import config as cfg
import data
import smc
import tg
from post import fmt

SIGNALS = Path("signals.json")
RESULTS = Path("results.jsonl")
M15 = 15 * 60 * 1000


def load():
    try:
        return json.loads(SIGNALS.read_text())
    except Exception:
        return []


def save(sigs):
    SIGNALS.write_text(json.dumps(sigs, ensure_ascii=False, indent=1))


def new_signal(plan, symbol, msg_id, now_ms=None):
    now = now_ms or int(time.time() * 1000)
    return {"id": f"{symbol}-{now}", "symbol": symbol, "side": plan["side"],
            "entry": plan["entry"], "sl": plan["sl"], "tps": plan["tps"],
            "status": "pending", "created": now,
            "expires": now + cfg.VALID_HOURS * 3600 * 1000,
            "hit_tps": 0, "msg_id": msg_id, "warned": False}


def step(sig, candles, now_ms):
    """يحدّث الإشارة بالشموع ويرجع قائمة رسائل الأحداث."""
    ev = []
    buy = sig["side"] == "buy"
    for k in candles:
        if k["t"] < sig["created"] or sig["status"] == "closed":
            continue
        hi, lo = k["h"], k["l"]
        if sig["status"] == "pending":
            if k["t"] > sig["expires"]:
                break
            touched = lo <= sig["entry"] <= hi
            ran = (hi >= sig["tps"][0]) if buy else (lo <= sig["tps"][0])
            if not touched and ran:
                sig.update(status="closed", result="cancelled")
                ev.append("⚪ أُلغيت الفكرة: بلغ السعر الهدف الأول دون أن يلمس الدخول.")
                break
            if not touched:
                continue
            sig["status"] = "active"
            ev.append(f"✅ تفعّل الدخول عند {fmt(sig['entry'])}.")
        # active
        stop_hit = (lo <= sig["sl"]) if buy else (hi >= sig["sl"])
        if stop_hit:
            sig.update(status="closed", result="stop")
            extra = f" (بعد تحقق {sig['hit_tps']} من الأهداف)" if sig["hit_tps"] else ""
            ev.append(f"🛑 ضُرب الستوب عند {fmt(sig['sl'])}{extra}.")
            break
        while sig["hit_tps"] < len(sig["tps"]):
            tp = sig["tps"][sig["hit_tps"]]
            if (hi >= tp) if buy else (lo <= tp):
                sig["hit_tps"] += 1
                ev.append(f"🎯 تحقق الهدف {sig['hit_tps']} عند {fmt(tp)}.")
            else:
                break
        if sig["hit_tps"] == len(sig["tps"]):
            sig.update(status="closed", result="all_tps")
            ev.append("🏁 تحققت كل الأهداف.")
            break
    if sig["status"] == "pending" and now_ms > sig["expires"]:
        sig.update(status="closed", result="expired")
        ev.append("⏳ انتهت صلاحية الفكرة دون دخول.")
    return ev


def structure_warning(sig, c1):
    """تحذير إذا انقلب هيكل 1H ضد الفكرة بعد إنشائها."""
    events, _ = smc.structure(c1)
    against = "down" if sig["side"] == "buy" else "up"
    for idx, kind, d, lvl in events:
        if c1[idx]["t"] > sig["created"] and d == against:
            return f"⚠️ تغيّر الهيكل على 1H ({kind}) ضد الفكرة. راجع الستوب."
    return None


def log_result(sig):
    row = {k: sig[k] for k in ("id", "symbol", "side", "entry", "sl", "tps", "hit_tps", "result", "created")}
    row["closed"] = int(time.time() * 1000)
    with RESULTS.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def report():
    rows = [json.loads(x) for x in RESULTS.read_text().splitlines()] if RESULTS.exists() else []
    done = [r for r in rows if r["result"] in ("stop", "all_tps")]
    wins = [r for r in done if r["hit_tps"] > 0]
    text = (f"📊 سجل الأداء\nأفكار منتهية: {len(rows)} | منفذة: {len(done)}\n"
            f"حققت هدفًا على الأقل: {len(wins)} | ضُرب الستوب دون أهداف: {len(done) - len(wins)}\n"
            "النتائج تاريخية وليست ضمانًا للمستقبل.")
    tg.send(text)


def main():
    if "--report" in sys.argv:
        return report()
    sigs = load()
    now = int(time.time() * 1000)
    for sig in sigs:
        if sig["status"] not in ("pending", "active"):
            continue
        c15 = data.klines(sig["symbol"], "15m", 500, closed_only=False)
        ev = step(sig, c15, now)
        if sig["status"] != "closed" and not sig["warned"]:
            w = structure_warning(sig, data.klines(sig["symbol"], "1h", 300))
            if w:
                ev.append(w)
                sig["warned"] = True
        for text in ev:
            tg.send(f"{sig['symbol']}: {text}", reply_to=sig.get("msg_id"))
        if sig["status"] == "closed":
            log_result(sig)
    save(sigs)


if __name__ == "__main__":
    main()
