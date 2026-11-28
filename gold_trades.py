"""إدارة الصفقة والمحاسبة بوحدة R وسجل التجربة. القواعد ثابتة ولا تُجمَّل النتائج."""
import json
from pathlib import Path

import gold_config as gc

STATE = Path("gold_state.json")
LOG = Path("gold_trades.csv")
HEADER = "trade_no,date,direction,entry,sl,tp1,tp2,result,r_multiple,daily_pl_pct,cumulative_pl_pct\n"
FRESH = {"day": "", "daily_r": 0.0, "stopped": False, "trade_no": 0, "cum_r": 0.0, "open": None,
         "status_day": "", "summary_day": "", "unverified_ts": 0, "used_sweeps": [], "trades_today": []}


def load_state(today):
    try:
        s = json.loads(STATE.read_text())
    except Exception:
        s = {}
    for k, v in FRESH.items():
        s.setdefault(k, v if not isinstance(v, list) else list(v))
    if s["day"] != today:
        s.update(day=today, daily_r=0.0, stopped=False, trades_today=[])
    return s


def save_state(s):
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1))


def rr(tr, price):
    d = 1 if tr["side"] == "buy" else -1
    return d * (price - tr["entry"]) / tr["risk"]


def remaining(tr):
    return 0.5 if tr["tp1_hit"] else 1.0


def open_trade(state, setup, last_t, now_ms):
    state["trade_no"] += 1
    tr = {"no": state["trade_no"], "side": setup["side"], "state": "active" if setup["inside"] else "pending",
          "created": now_ms, "cursor": last_t, "entry": setup["entry"], "zone": list(setup["zone"][:2]),
          "sl": setup["sl"], "sl_orig": setup["sl"], "tp1": setup["tp1"], "tp2": setup["tp2"],
          "tp3": setup["tp3"], "risk": setup["risk"], "tp1_hit": False, "realized": 0.0,
          "grade": setup["grade"], "entered": now_ms if setup["inside"] else None, "last_hb": now_ms}
    state["open"] = tr
    state["used_sweeps"] = (state["used_sweeps"] + [setup["sweep_t"]])[-20:]
    return tr


def manage(tr, m5):
    """يعالج الشموع الجديدة. يرجع قائمة أحداث. عند التعارض في الشمعة الواحدة يُحتسب الستوب أولًا."""
    ev = []
    buy = tr["side"] == "buy"
    for k in m5:
        if k["t"] <= tr["cursor"]:
            continue
        tr["cursor"] = k["t"]
        if tr["state"] == "pending":
            if k["t"] >= tr["created"] + gc.PENDING_EXPIRY_MIN * 60000:
                tr["closed"] = "EXPIRED"
                ev.append({"type": "cancel", "price": k["c"], "text": "انتهت صلاحية أمر الدخول دون تفعيل."})
                break
            touched = k["l"] <= tr["entry"] if buy else k["h"] >= tr["entry"]
            if not touched:
                invalid = k["c"] < tr["sl"] if buy else k["c"] > tr["sl"]
                ran = k["h"] >= tr["tp1"] if buy else k["l"] <= tr["tp1"]
                if invalid or ran:
                    tr["closed"] = "CANCELLED"
                    ev.append({"type": "cancel", "price": k["c"],
                               "text": "أُلغيت الفكرة: " + ("كُسر مستوى الإلغاء قبل الدخول." if invalid
                                                            else "بلغ السعر TP1 دون أن يلمس الدخول.")})
                    break
                continue
            tr["state"], tr["entered"] = "active", k["t"]
            ev.append({"type": "entered", "price": tr["entry"], "text": f"تفعّل الدخول عند {tr['entry']:.2f}."})
        sl_hit = k["l"] <= tr["sl"] if buy else k["h"] >= tr["sl"]
        if sl_hit:
            total = tr["realized"] + remaining(tr) * rr(tr, tr["sl"])
            tr["closed"] = "TP1 THEN BREAKEVEN" if tr["tp1_hit"] else "STOP LOSS"
            tr["total_r"] = total
            ev.append({"type": "sl", "price": tr["sl"],
                       "text": ("ضُرب الستوب عند التعادل بعد TP1." if tr["tp1_hit"]
                                else f"ضُرب الستوب عند {tr['sl']:.2f}.")})
            break
        if not tr["tp1_hit"] and (k["h"] >= tr["tp1"] if buy else k["l"] <= tr["tp1"]):
            tr["tp1_hit"] = True
            tr["realized"] += 0.5 * rr(tr, tr["tp1"])
            tr["sl"] = tr["entry"]
            ev.append({"type": "tp1", "price": tr["tp1"], "text": f"تحقق TP1 عند {tr['tp1']:.2f}."})
            if k["l"] <= tr["entry"] if buy else k["h"] >= tr["entry"]:
                tr["closed"], tr["total_r"] = "TP1 THEN BREAKEVEN", tr["realized"]
                ev.append({"type": "sl", "price": tr["entry"], "text": "عاد السعر إلى نقطة الدخول (تعادل)."})
                break
        if tr["tp1_hit"] and (k["h"] >= tr["tp2"] if buy else k["l"] <= tr["tp2"]):
            tr["realized"] += 0.5 * rr(tr, tr["tp2"])
            tr["closed"], tr["total_r"] = "TP2", tr["realized"]
            ev.append({"type": "tp2", "price": tr["tp2"], "text": f"تحقق TP2 عند {tr['tp2']:.2f}."})
            break
    return ev


def market_close(tr, price, label):
    if tr["state"] == "pending":
        tr["closed"] = "CANCELLED"
        return 0.0
    tr["closed"] = label
    tr["total_r"] = tr["realized"] + remaining(tr) * rr(tr, price)
    return tr["total_r"]


def finalize(state, tr, date_str):
    """يسجل النتيجة. الصفقات الملغاة أو المنتهية دون دخول لا تُحتسب."""
    state["open"] = None
    if tr["closed"] in ("CANCELLED", "EXPIRED") or tr["state"] == "pending":
        return None
    r = tr["total_r"]
    state["daily_r"] += r
    state["cum_r"] += r
    if state["daily_r"] <= -(gc.DAILY_LOSS_PCT / gc.RISK_PCT) + 1e-9:
        state["stopped"] = True
    row = {"no": tr["no"], "date": date_str, "dir": tr["side"].upper(), "entry": tr["entry"],
           "sl": tr["sl_orig"], "tp1": tr["tp1"], "tp2": tr["tp2"], "result": tr["closed"], "r": r,
           "daily_pct": state["daily_r"] * gc.RISK_PCT, "cum_pct": state["cum_r"] * gc.RISK_PCT}
    if not LOG.exists():
        LOG.write_text(HEADER)
    with LOG.open("a") as f:
        f.write(f"{row['no']},{row['date']},{row['dir']},{row['entry']:.2f},{row['sl']:.2f},{row['tp1']:.2f},"
                f"{row['tp2']:.2f},{row['result']},{row['r']:.2f},{row['daily_pct']:.2f},{row['cum_pct']:.2f}\n")
    state["trades_today"].append(row)
    return row
