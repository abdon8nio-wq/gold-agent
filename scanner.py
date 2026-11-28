"""رصد العملات الجديدة + فلترة أمنية + إرسال إلى تلجرام (نسخة أولى مجانية)."""
import html
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

GT = "https://api.geckoterminal.com/api/v2"
GOPLUS = "https://api.gopluslabs.io/api/v1/token_security"
CHAINS = {"eth": "1", "bsc": "56", "base": "8453", "arbitrum": "42161", "polygon_pos": "137"}
NAMES = {"eth": "Ethereum", "bsc": "BNB Chain", "base": "Base",
         "arbitrum": "Arbitrum", "polygon_pos": "Polygon"}

# ===== إعدادات الفلترة (عدّلها كما تريد) =====
MIN_LIQ = 30_000      # أقل سيولة بالدولار
MIN_VOL = 20_000      # أقل حجم تداول 24 ساعة
MAX_AGE_H = 48        # أقصى عمر للمجمع بالساعات
MAX_TAX = 0.10        # أقصى ضريبة شراء أو بيع (10%)
MIN_SCORE = 6         # أقل درجة أمان للنشر من 10
MAX_POSTS = 5         # أقصى عدد منشورات في التشغيل الواحد

SEEN = Path("seen.json")
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT = os.environ.get("TELEGRAM_CHAT_ID")
DRY = not (TOKEN and CHAT)   # بدون مفاتيح: يطبع فقط ولا يرسل


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def get(url, **kw):
    for i in range(3):
        try:
            r = requests.get(url, timeout=30, **kw)
            if r.status_code == 429:
                time.sleep(10 * (i + 1))
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            print("خطأ:", url, e)
            time.sleep(3)
    return None


def load_seen():
    try:
        return json.loads(SEEN.read_text())
    except Exception:
        return []


def save_seen(seen):
    SEEN.write_text(json.dumps(seen[-5000:]))


def fetch_pools(net):
    data = get(f"{GT}/networks/{net}/new_pools", params={"page": 1})
    out = []
    now = datetime.now(timezone.utc)
    for p in (data or {}).get("data", []):
        try:
            a = p["attributes"]
            tid = p["relationships"]["base_token"]["data"]["id"]
            created = datetime.fromisoformat(a["pool_created_at"].replace("Z", "+00:00"))
            out.append({
                "net": net,
                "token": tid.split("_", 1)[1],
                "pool": a["address"],
                "name": a["name"],
                "liq": num(a.get("reserve_in_usd")),
                "vol": num((a.get("volume_usd") or {}).get("h24")),
                "fdv": num(a.get("fdv_usd")),
                "age": (now - created).total_seconds() / 3600,
            })
        except (KeyError, ValueError, IndexError):
            continue
    return out


def evaluate(sec):
    """يرجع (الدرجة، الملاحظات، هل سقط نهائيًا)."""
    if not sec:
        return None, [], False
    if sec.get("is_honeypot") == "1" or sec.get("cannot_sell_all") == "1":
        return 0, ["🚫 عقد فخ (Honeypot)"], True
    if max(num(sec.get("buy_tax")), num(sec.get("sell_tax"))) > MAX_TAX:
        return 0, ["🚫 ضريبة شراء أو بيع مرتفعة"], True

    score, notes = 10, []
    if sec.get("is_open_source") != "1":
        score -= 3
        notes.append("⚠️ الكود غير موثّق")
    if sec.get("is_mintable") == "1":
        score -= 2
        notes.append("⚠️ يمكن للمالك إصدار كميات جديدة")
    if sec.get("hidden_owner") == "1" or sec.get("can_take_back_ownership") == "1":
        score -= 2
        notes.append("⚠️ صلاحيات مالك مخفية")
    if sec.get("is_proxy") == "1":
        score -= 1
        notes.append("⚠️ عقد قابل للتحديث (Proxy)")
    if sec.get("is_blacklisted") == "1":
        score -= 1
        notes.append("⚠️ يحتوي على قائمة حظر")

    locked = sum(num(h.get("percent")) for h in (sec.get("lp_holders") or [])
                 if str(h.get("is_locked")) == "1")
    if locked < 0.5:
        score -= 2
        notes.append("⚠️ السيولة غير مقفلة بالكامل")
    else:
        notes.append(f"✅ السيولة مقفلة بنسبة {locked * 100:.0f}%")

    if num(sec.get("holder_count")) < 100:
        score -= 1
        notes.append("⚠️ عدد الحائزين قليل")
    top10 = sum(num(h.get("percent")) for h in (sec.get("holders") or [])[:10]
                if str(h.get("is_locked")) != "1")
    if top10 > 0.5:
        score -= 2
        notes.append(f"⚠️ أكبر 10 محافظ تملك {top10 * 100:.0f}%")
    return max(score, 0), notes, False


def build_message(p, score, notes):
    fdv = f"${p['fdv']:,.0f}" if p["fdv"] else "غير متوفرة"
    return (
        f"🆕 <b>{html.escape(p['name'])}</b> — {NAMES.get(p['net'], p['net'])}\n\n"
        f"💧 السيولة: ${p['liq']:,.0f}\n"
        f"📊 حجم التداول (24 ساعة): ${p['vol']:,.0f}\n"
        f"💰 القيمة السوقية المخففة: {fdv}\n"
        f"⏱ عمر المجمع: {p['age']:.1f} ساعة\n"
        f"🛡 درجة الأمان: {score}/10\n"
        + "\n".join(notes) +
        f"\n\n📜 العقد: <code>{p['token']}</code>\n"
        f"🔗 https://www.geckoterminal.com/{p['net']}/pools/{p['pool']}\n\n"
        "⚠️ هذا رصد وتحليل أولي وليس نصيحة مالية. العملات الجديدة عالية المخاطر، "
        "فلا تستثمر إلا ما تتحمل خسارته."
    )


def send(text):
    if DRY:
        print(text)
        print("-" * 30)
        return True
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={"chat_id": CHAT, "text": text, "parse_mode": "HTML",
              "disable_web_page_preview": True},
        timeout=30,
    )
    if not r.ok:
        print(r.text)
    return r.ok


def main():
    seen = load_seen()
    seen_set = set(seen)
    posted = 0
    for net, chain_id in CHAINS.items():
        for p in fetch_pools(net):
            if posted >= MAX_POSTS:
                break
            key = f"{net}:{p['token'].lower()}"
            if key in seen_set:
                continue
            if p["age"] > MAX_AGE_H or p["liq"] < MIN_LIQ or p["vol"] < MIN_VOL:
                continue
            data = get(f"{GOPLUS}/{chain_id}", params={"contract_addresses": p["token"]})
            sec = ((data or {}).get("result") or {}).get(p["token"].lower())
            score, notes, failed = evaluate(sec)
            if score is None:      # لم يُفهرس بعد في GoPlus: نعيد المحاولة لاحقًا
                continue
            seen.append(key)
            seen_set.add(key)
            if failed or score < MIN_SCORE:
                continue
            if send(build_message(p, score, notes)):
                posted += 1
            time.sleep(1)
        time.sleep(2)
    save_seen(seen)
    print(f"تم. عدد المنشورات: {posted}")


if __name__ == "__main__":
    main()
