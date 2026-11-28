"""وكيل الكتابة: يصوغ المنشور بالقالب المعتمد."""
import html
import json
from pathlib import Path

import config as cfg

AR = {"up": "صاعد", "down": "هابط", None: "غير واضح"}


def fmt(p):
    if p is None:
        return "—"
    if p >= 1000:
        return f"{p:,.1f}"
    if p >= 1:
        return f"{p:,.3f}".rstrip("0").rstrip(".")
    return f"{p:.6g}"


def short(n):
    if not n:
        return "غير محدد"
    for d, s in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= d:
            return f"{n / d:.2f}".rstrip("0").rstrip(".") + s
    return f"{n:,.0f}"


def news_block(base):
    try:
        notes = json.loads(Path("news_notes.json").read_text())
    except Exception:
        notes = {}
    n = notes.get(base)
    if not n:
        return "• لم تُضف مراجعة الأخبار بعد (مسودة تحتاج مراجعة قبل النشر)"
    lines = ["• " + html.escape(b) for b in n.get("bullets", [])]
    lines.append(f"• التقييم: {html.escape(n.get('rating', '—'))} "
                 f"(آخر تحديث: {html.escape(n.get('updated', '—'))})")
    return "\n".join(lines)


def build(pk):
    base, price, sp = pk["base"], pk["price"], pk["supply"] or {}
    s4, s1, g, plan = pk["s4"], pk["s1"], pk["g"], pk["plan"]
    L = [f"📊 <b>{base}/USDT</b> — Binance",
         f"💰 السعر: ${fmt(price)}",
         f"📦 العرض الأقصى: {short(sp.get('max'))} | الكلي: {short(sp.get('total'))} | "
         f"المتداول: {short(sp.get('circ'))}"]
    if sp.get("max") and sp.get("circ") and sp["circ"] / sp["max"] < 0.10:
        L.append("🚨 تنبيه: المتداول أقل من 10% من الأقصى (خطر فك قفل)")
    L += ["", "📰 <b>التحليل الأساسي</b>", news_block(base), "",
          "📈 <b>التحليل الفني (SMC)</b>"]

    def ev(s):
        e = s["last_event"]
        return f"{e[1]} {AR[e[2]]}" if e else "لا حدث"
    L.append(f"• الاتجاه 4H (EMA): {AR[pk['trend4']]}")
    L.append(f"• الهيكل: 4H {AR[s4['bias']]} ({ev(s4)}) | 1H {AR[s1['bias']]} ({ev(s1)})")
    if s4["pd"]:
        L.append(f"• المنطقة: {s4['pd']['zone']} ({s4['pd']['pct'] * 100:.0f}% من مدى آخر 100 شمعة)")
    if plan:
        z = plan["zone"]
        L.append(f"• منطقة الدخول ({z['kind']}): {fmt(z['lo'])} – {fmt(z['hi'])}")
    liq = s4["liq"]
    if liq["eq_highs"]:
        L.append("• قمم متساوية (سيولة): " + "، ".join(fmt(x) for x in liq["eq_highs"][:3]))
    if liq["eq_lows"]:
        L.append("• قيعان متساوية (سيولة): " + "، ".join(fmt(x) for x in liq["eq_lows"][:3]))
    for name, lvl in s1["liq"]["sweeps"][:2]:
        L.append(f"• {name} عند {fmt(lvl)} (1H)")

    L += ["", "⏱ <b>التحليل الزمني (زوايا غان)</b>"]
    kind = "قاع" if g["anchor"] == "low" else "قمة"
    L.append(f"• المرساة: {kind} {fmt(g['anchor_price'])} قبل {g['bars']} شمعة (4H)")
    pos = "فوق" if price >= g["line11"] else "تحت"
    L.append(f"• السعر {pos} خط 1×1 ({fmt(g['line11'])}) → {AR[g['bias']]}")
    if g["support"]:
        L.append(f"• أقرب دعم زاوي: {g['support'][1]} عند {fmt(g['support'][0])}")
    if g["resistance"]:
        L.append(f"• أقرب مقاومة زاوية: {g['resistance'][1]} عند {fmt(g['resistance'][0])}")
    d = g["cycle_delta"]
    when = f"بعد {d} شمعة" if d > 0 else f"منذ {-d} شمعة" if d < 0 else "الآن"
    L.append(f"• أقرب دورة: {g['cycle']} شمعة ({when})" + (" ✅ ضمن نافذة الانعكاس" if g["in_window"] else ""))
    L.append("• ملاحظة: غان فلتر تأكيد فقط وغير مثبت علميًا")

    L.append("")
    if plan:
        buy = plan["side"] == "buy"
        L.append(f"🎯 <b>التوصية: {'شراء' if buy else 'بيع'}</b>")
        L.append(f"الدخول: {fmt(plan['entry'])}" + (" (سوق)" if plan["market"] else " (أمر معلّق)")
                 + f" | الستوب: {fmt(plan['sl'])}")
        L.append("الأهداف: " + " | ".join(f"{i + 1}) {fmt(t)}" for i, t in enumerate(plan["tps"])))
        L.append(f"R:R للهدف الأول: {plan['rr']:.1f} | التوافق: {plan['score']}/5")
        L.append("✔ " + " | ✔ ".join(n for n, ok in plan["checks"] if ok))
        L.append(f"⏳ صلاحية الفكرة: {cfg.VALID_HOURS} ساعة")
        L.append("🔄 المتابعة: كل ساعة")
    else:
        L.append(f"🎯 <b>التوصية: انتظار</b> — {html.escape(pk['why'])}")
    L += ["", "⚠️ تحليل وليس نصيحة مالية. الدخول والستوب والأهداف سيناريو احتمالي وليس ضمانًا، "
          "فلا تخاطر إلا بما تتحمل خسارته."]
    return "\n".join(L)
