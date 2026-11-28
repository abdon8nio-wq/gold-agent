"""وكيل البيانات: الشموع والأسعار من Binance (بيانات عامة) والعرض من CoinGecko."""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

BINANCE = "https://data-api.binance.vision/api/v3"
CG = "https://api.coingecko.com/api/v3"
SUPPLY_CACHE = Path("supply_cache.json")


def _get(url, params=None, headers=None):
    for i in range(3):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=30)
            if r.status_code == 429:
                time.sleep(5 * (i + 1))
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            print("خطأ:", url, e)
            time.sleep(2)
    return None


def klines(symbol, interval, limit=500, closed_only=True):
    data = _get(f"{BINANCE}/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    if not data:
        return []
    out = [{"t": k[0], "o": float(k[1]), "h": float(k[2]), "l": float(k[3]),
            "c": float(k[4]), "v": float(k[5])} for k in data]
    return out[:-1] if closed_only else out


def price(symbol):
    d = _get(f"{BINANCE}/ticker/price", {"symbol": symbol})
    try:
        return float(d["price"])
    except (TypeError, KeyError, ValueError):
        return None


def supply(base):
    """العرض الأقصى والكلي والمتداول (يُحفظ يوميًا لتوفير الحصة المجانية)."""
    try:
        cache = json.loads(SUPPLY_CACHE.read_text())
    except Exception:
        cache = {}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if cache.get(base, {}).get("day") == today:
        return cache[base]
    key = os.environ.get("COINGECKO_KEY")
    headers = {"x-cg-demo-api-key": key} if key else None
    d = _get(f"{CG}/coins/markets", {"vs_currency": "usd", "symbols": base.lower(),
                                     "order": "market_cap_desc", "per_page": 1, "page": 1}, headers)
    if not d:
        return cache.get(base, {})
    row = d[0]
    cache[base] = {"day": today, "max": row.get("max_supply"),
                   "total": row.get("total_supply"), "circ": row.get("circulating_supply")}
    SUPPLY_CACHE.write_text(json.dumps(cache))
    return cache[base]
