"""وكيل الذهب XAUUSD: يعمل كل 5 دقائق، ويرسل تنبيهات A وA+ فقط إلى تلجرام.

الاستخدام:
  python gold_agent.py                 تشغيل واحد (للجدولة على GitHub Actions)
  python gold_agent.py --status        إرسال CURRENT STATUS (يعادل START GOLD AI)
  python gold_agent.py --summary       إرسال ملخص اليوم
  python gold_agent.py --loop          حلقة مستمرة كل 5 دقائق (للتشغيل على جهازك)
  python gold_agent.py --force-session تجاهل ساعات الجلسة (للاختبار فقط)
"""
import html
import sys
import time
from datetime import datetime, timezone

import gold_config as gc
import gold_data as G
import gold_engine as E
import gold_news as N
import gold_trades as T
import smc
import tg


def fp(x):
    return f"{x:,.2f}"


def send(text):
    return tg.send(html.escape(text, quote=False))


def session_name(now):
    h = now.hour
    return ("Asian" if h < 7 else "London" if h < 12 else "London/New York overlap" if h < 16
            else "New York" if h < 21 else "Off-hours")


def header(now, m5, source):
    close = datetime.fromtimestamp((m5[-1]["t"] + 300000) / 1000, tz=timezone.utc)
    return (f"Data Timestamp: {close:%Y-%m-%d %H:%M} UTC ({close.astimezone(gc.CAIRO):%H:%M} Cairo)\n"
            f"Current XAUUSD Price: {fp(m5[-1]['c'])}\nData Source: {source}\n")


def structure_text(m5):
    events, _ = smc.structure(m5, 2)
    if not events:
        return "M5: no clear structure event"
    i, kind, d, _ = events[-1]
    return f"M5 {kind} {'bullish' if d == 'up' else 'bearish'} ({len(m5) - 1 - i} candles ago)"


def alert_text(hdr, s, res, ns, now):
    buy = s["side"] == "buy"
    lo, hi, kind = s["zone"]
    tp3 = f"{fp(s['tp3'])} ({s['r3']:.1f}R)" if s["tp3"] else "none"
    action = "ENTER" if s["inside"] else "WAIT FOR ENTRY"
    inv = (f"إغلاق M5 {'تحت' if buy else 'فوق'} {fp(s['sl'])} يلغي الصفقة"
           + f"، أو كسر {'قاع' if buy else 'قمة'} السحب {fp(s['extreme'])}.")
    return (hdr + "\n🚨 XAUUSD TRADE ALERT\n\n"
            f"Time: {now.astimezone(gc.CAIRO):%H:%M} Cairo\nCurrent Price: {fp(res['price'])}\n"
            f"Direction: {'BUY' if buy else 'SELL'}\n"
            f"Entry Zone: {fp(lo)} - {fp(hi)} ({kind}) | Planned entry: {fp(s['entry'])}\n"
            f"Stop Loss: {fp(s['sl'])}\n"
            f"Take Profit 1: {fp(s['tp1'])} ({s['r1']:.1f}R)\n"
            f"Take Profit 2: {fp(s['tp2'])} ({s['r2']:.1f}R)\nOptional TP3: {tp3}\n"
            f"Risk/Reward: 1:{s['r2']:.1f} (to TP2) | Risk per trade: {gc.RISK_PCT}%\n"
            f"Market Bias: {res['bias']}\nSetup: {s['setup_name']}\n"
            "Why This Trade:\n" + "\n".join(f"{i + 1}. {r}" for i, r in enumerate(s["reasons"]))
            + f"\nInvalidation: {inv}\nNews Risk: {ns['risk']}\nTrade Quality: {s['grade']}\nACTION: {action}")


def update_text(tr, price, status, action, reason, m5):
    unreal = T.rr(tr, price) * T.remaining(tr) if tr["state"] == "active" else 0.0
    r = tr["realized"] + unreal
    return ("🔄 XAUUSD TRADE UPDATE\n\n"
            f"Trade #: {tr['no']} ({tr['side'].upper()}, quality {tr['grade']})\nCurrent Price: {fp(price)}\n"
            f"Trade Status: {status}\nPnL in R: {r:+.2f}R\nMarket Structure: {structure_text(m5)}\n"
            f"ACTION: {action}\nReason: {reason}")


def status_text(hdr, res, ns, now):
    lv = res["levels"]
    f = lambda x: fp(x) if x else "n/a"
    pd = res["pd"]
    pdtxt = f"{pd['pct'] * 100:.0f}% ({pd['zone']})" if pd else "n/a"
    last = res["m15_last"]
    m15 = (f"{'Bullish' if res['m15_bias'] == 'up' else 'Bearish' if res['m15_bias'] == 'down' else 'Neutral'}"
           + (f" ({last[1]} {'up' if last[2] == 'up' else 'down'})" if last else ""))
    info = res["bias_info"]
    ev = ("\n".join(f"- {e['dt'].astimezone(gc.CAIRO):%H:%M} Cairo: {e['title']}" for e in ns["today"])
          if ns["verified"] and ns["today"] else
          "No high-impact USD events today" if ns["verified"] else "NEWS FEED NOT VERIFIED")
    shown, reason = res["status"], res["reason"]
    if shown == "SETUP READY":
        shown = "LONG SETUP DEVELOPING" if res["setup"]["side"] == "buy" else "SHORT SETUP DEVELOPING"
        reason = f"الفرصة مكتملة بجودة {res['setup']['grade']} (التنبيه يصل منفصلًا إذا استوفت كل الشروط)"
    cond = ("Volatile (abnormal)" if "تقلب" in res["reason"] else
            "Neutral / ranging" if res["bias"] == "Neutral" else f"Trending ({res['bias']})")
    return (hdr + "\n📊 GOLD AI - CURRENT STATUS\n\n"
            f"H1 Bias: {res['bias']} (EMA50 {f(info['e50'])} vs EMA200 {f(info['e200'])})\n"
            f"M15 Structure: {m15} | Range position: {pdtxt}\n"
            f"Important Liquidity Levels:\nPDH {f(lv['pdh'])} | PDL {f(lv['pdl'])}\n"
            f"Asian H/L {f(lv['asian_h'])} / {f(lv['asian_l'])}\n"
            f"London H/L {f(lv['london_h'])} / {f(lv['london_l'])}\n"
            f"Session H/L {f(lv['day_h'])} / {f(lv['day_l'])}\n"
            f"Today's Economic Events:\n{ev}\nCurrent Session: {session_name(now)}\n"
            f"Current Market Condition: {cond} | ATR M5 {res['atr5']:.2f} | ATR M15 {res['atr15']:.2f}\n\n"
            f"CURRENT STATUS: {shown}\nReason: {reason}")


def summary_text(state, today):
    rows = state["trades_today"]
    lines = [f"#{r['no']} {r['dir']} entry {fp(r['entry'])} -> {r['result']} | {r['r']:+.2f}R" for r in rows]
    return (f"📈 GOLD AI - DAILY SUMMARY {today}\n\n"
            + ("\n".join(lines) if lines else "No trades today (NO TRADE is a valid decision).")
            + f"\n\nDaily P/L: {state['daily_r']:+.2f}R ({state['daily_r'] * gc.RISK_PCT:+.2f}%)\n"
            f"Cumulative P/L: {state['cum_r']:+.2f}R ({state['cum_r'] * gc.RISK_PCT:+.2f}%)\n"
            f"Trades logged so far: {state['trade_no']}")


def unverified(state, reason, now):
    ts = now.timestamp()
    if ts - state["unverified_ts"] >= 3600:
        send(f"LIVE DATA NOT VERIFIED - NO TRADE\nالسبب: {reason}")
        state["unverified_ts"] = ts


def run(args, now=None):
    now = now or datetime.now(timezone.utc)
    now_ms = int(now.timestamp() * 1000)
    cairo = now.astimezone(gc.CAIRO)
    today = cairo.date().isoformat()
    state = T.load_state(today)
    hm = (cairo.hour, cairo.minute)
    weekday = cairo.weekday() < 5
    force = "--force-session" in args
    in_session = (weekday and gc.SESSION_START <= hm < gc.SESSION_END) or force
    after_end = weekday and hm >= gc.SESSION_END and not force
    want_status, want_summary = "--status" in args, "--summary" in args

    if not (in_session or after_end or want_status or want_summary):
        return state
    if want_summary or (after_end and state["open"] is None):
        if want_summary or state["summary_day"] != today:
            send(summary_text(state, today))
            state["summary_day"] = today
        T.save_state(state)
        return state

    try:
        h1, m15, m5 = G.get("H1", 400, now=now), G.get("M15", 400, now=now), G.get("M5", 500, now=now)
    except G.DataError as e:
        unverified(state, str(e), now)
        T.save_state(state)
        return state
    age = G.age_min(m5, now)
    ok2, diff, xlabel = G.crosscheck(m5, now)
    source = f"{gc.PROVIDER} XAU/USD closed candles | {xlabel}"
    hdr = header(now, m5, source)
    if age > gc.STALE_MIN:
        unverified(state, f"آخر شمعة M5 مغلقة عمرها {age:.0f} دقيقة", now)
        T.save_state(state)
        return state
    if not ok2:
        unverified(state, f"فرق السعر بين المصدرين {diff * 100:.2f}% أكبر من الحد", now)
        T.save_state(state)
        return state

    price = m5[-1]["c"]
    ns = N.state(N.load(), now)

    tr = state["open"]
    if tr:
        ev = T.manage(tr, m5)
        action_map = {"entered": ("ACTIVE", "HOLD"), "tp1": ("ACTIVE", "PARTIAL CLOSE (50%) + MOVE SL TO BE"),
                      "tp2": ("CLOSED", "CLOSE TRADE"), "sl": ("CLOSED", "CLOSE TRADE"),
                      "cancel": ("CANCELLED", "NO TRADE")}
        for e in ev:
            st, act = action_map[e["type"]]
            send(update_text(tr, e["price"], st, act, e["text"], m5))
        if not tr.get("closed"):
            if after_end or not in_session:
                T.market_close(tr, price, "SESSION END CLOSE")
                send(update_text(tr, price, "CLOSED", "CLOSE TRADE", "نهاية الجلسة: لا نترك الصفقة مفتوحة.", m5))
            elif tr["state"] == "active":
                events, _ = smc.structure(m5, 2)
                against = "down" if tr["side"] == "buy" else "up"
                broke = any(m5[i]["t"] > (tr["entered"] or 0) and d == against for i, _, d, _ in events[-3:])
                if broke and T.rr(tr, price) < 0:
                    T.market_close(tr, price, "STRUCTURE CLOSE")
                    send(update_text(tr, price, "CLOSED", "CLOSE TRADE",
                                     "كُسر هيكل M5 ضد الصفقة وهي في خسارة؛ الخطة لم تعد صالحة.", m5))
            if not tr.get("closed") and now_ms - tr["last_hb"] >= gc.HEARTBEAT_MIN * 60000:
                tr["last_hb"] = now_ms
                if tr["state"] == "active":
                    send(update_text(tr, price, "ACTIVE", "HOLD" if not tr["tp1_hit"] else "LET TP HIT",
                                     "الهيكل سليم والخطة قائمة.", m5))
                else:
                    send(update_text(tr, price, "PENDING", "WAIT FOR ENTRY", "بانتظار عودة السعر لمنطقة الدخول.", m5))
        if tr.get("closed"):
            row = T.finalize(state, tr, today)
            if state["stopped"] and row:
                send("STOP TRADING FOR TODAY\nبلغت الخسارة اليومية الحد المسموح "
                     f"({gc.DAILY_LOSS_PCT}%). لا صفقات جديدة حتى جلسة الغد.")

    res = None
    if want_status or (in_session and (state["status_day"] != today or
                                       (state["open"] is None and not state["stopped"]))):
        res = E.evaluate(h1, m15, m5, now)
    if res and (want_status or state["status_day"] != today):
        send(status_text(hdr, res, ns, now))
        state["status_day"] = today
    if res and state["open"] is None and not state["stopped"] and in_session:
        s = res["setup"]
        if s and s["grade"] in ("A+", "A") and s["sweep_t"] not in state["used_sweeps"]:
            if not ns["verified"]:
                print("تقويم الأخبار غير مؤكد: لا صفقات جديدة")
            elif ns["blocked"]:
                print("نافذة حظر الأخبار: لا صفقات جديدة")
            elif ns["risk"] == "HIGH" and s["grade"] != "A+":
                print("خطر أخبار مرتفع: يُسمح بـ A+ فقط")
            else:
                send(alert_text(hdr, s, res, ns, now))
                T.open_trade(state, s, m5[-1]["t"], now_ms)
        elif s:
            print("فرصة أدنى من A: تُراقب ولا تُرسل", s["grade"])
        else:
            print(res["status"], "-", res["reason"])
    T.save_state(state)
    return state


def main():
    args = sys.argv[1:]
    if "--loop" in args:
        while True:
            try:
                run([a for a in args if a != "--loop"])
            except Exception as e:
                print("خطأ:", e)
            time.sleep(300 - (time.time() % 300) + 20)
    run(args)


if __name__ == "__main__":
    main()
