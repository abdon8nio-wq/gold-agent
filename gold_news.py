"""التقويم الاقتصادي: أخبار الدولار عالية التأثير من خلاصة ForexFactory العامة (Fair Economy)."""
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import gold_config as gc

FEED = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
CACHE = Path("gold_news_cache.json")


def parse(rows):
    out = []
    for r in rows:
        try:
            if r.get("country") != "USD" or r.get("impact") != "High":
                continue
            dt = datetime.fromisoformat(r["date"]).astimezone(timezone.utc)
            out.append({"title": str(r.get("title", "")), "dt": dt})
        except (KeyError, ValueError, TypeError):
            continue
    return sorted(out, key=lambda e: e["dt"])


def load():
    """يرجع قائمة الأحداث، أو None إذا تعذر التحقق من التقويم."""
    try:
        cache = json.loads(CACHE.read_text())
    except Exception:
        cache = {}
    age = time.time() - cache.get("fetched", 0)
    if cache.get("rows") is not None and age < 3600:
        return parse(cache["rows"])
    try:
        r = requests.get(FEED, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        rows = r.json()
        CACHE.write_text(json.dumps({"fetched": time.time(), "rows": rows}))
        return parse(rows)
    except (requests.RequestException, ValueError):
        if cache.get("rows") is not None and age < 12 * 3600:
            return parse(cache["rows"])
        return None


def is_big(title):
    t = title.lower()
    return any(k in t for k in gc.BIG_NEWS)


def state(events, now):
    if events is None:
        return {"verified": False, "blocked": False, "event": None, "risk": "HIGH", "today": []}
    blocked, soon = None, None
    for e in events:
        big = is_big(e["title"])
        before = timedelta(minutes=gc.NEWS_BEFORE_BIG if big else gc.NEWS_BEFORE)
        after = timedelta(minutes=gc.NEWS_AFTER_BIG if big else gc.NEWS_AFTER)
        if e["dt"] - before <= now <= e["dt"] + after:
            blocked = e
        if now <= e["dt"] <= now + timedelta(hours=3) and (soon is None or e["dt"] < soon["dt"]):
            soon = e
    cairo_day = now.astimezone(gc.CAIRO).date()
    today = [e for e in events if e["dt"].astimezone(gc.CAIRO).date() == cairo_day]
    if blocked or (soon and soon["dt"] - now <= timedelta(minutes=60)):
        risk = "HIGH"
    elif soon:
        risk = "MEDIUM"
    else:
        risk = "LOW"
    return {"verified": True, "blocked": blocked is not None, "event": blocked or soon,
            "risk": risk, "today": today}
