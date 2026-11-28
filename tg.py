"""وكيل النشر: إرسال إلى تلجرام. بدون مفاتيح يطبع فقط (وضع تجريبي)."""
import os

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT = os.environ.get("TELEGRAM_CHAT_ID")
DRY = not (TOKEN and CHAT)


def send(text, reply_to=None):
    """يرجع رقم الرسالة (أو None)."""
    if DRY:
        print(text)
        print("-" * 30)
        return None
    payload = {"chat_id": CHAT, "text": text[:4096], "parse_mode": "HTML",
               "disable_web_page_preview": True}
    if reply_to:
        payload["reply_to_message_id"] = reply_to
        payload["allow_sending_without_reply"] = True
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", json=payload, timeout=30)
    if not r.ok:
        print(r.text)
        return None
    return r.json()["result"]["message_id"]
