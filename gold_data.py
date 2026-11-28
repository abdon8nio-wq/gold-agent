"""بيانات XAUUSD: شموع M5 وM15 وH1 المغلقة فقط، من مصدر قابل للتبديل."""
import os
import time
from datetime import datetime, timezone

import requests

import gold_config as gc

TF_MIN = {"M5": 5, "M15": 15, "H1": 60}


class DataError(Exception):
    pass


def _get(url, params=None, headers=None):
    last = None
    for i in range(3):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=30)
            if r.status_code == 429:
                last = "429"
                time.sleep(8 * (i + 1))
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            last = str(e)
            time.sleep(2)
    raise DataError(f"{url}: {last}")


def _ts(s):
    s = s.replace("Z", "")[:19].replace("T", " ")
    return int(datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() * 1000)


def _twelvedata(tf, n):
    key = os.environ.get("TWELVEDATA_KEY")
    if not key:
        raise DataError("TWELVEDATA_KEY غير مضبوط")
    d = _get("https://api.twelvedata.com/time_series",
             {"symbol": "XAU/USD", "interval": {"M5": "5min", "M15": "15min", "H1": "1h"}[tf],
              "outputsize": n, "order": "asc", "timezone": "UTC", "apikey": key})
    if d.get("status") == "error" or "values" not in d:
        raise DataError(d.get("message", "خطأ من Twelve Data"))
    return [{"t": _ts(v["datetime"]), "o": float(v["open"]), "h": float(v["high"]),
             "l": float(v["low"]), "c": float(v["close"])} for v in d["values"]]


def _oanda(tf, n):
    token = os.environ.get("OANDA_TOKEN")
    if not token:
        raise DataError("OANDA_TOKEN غير مضبوط")
    host = "api-fxtrade" if os.environ.get("OANDA_LIVE") == "1" else "api-fxpractice"
    d = _get(f"https://{host}.oanda.com/v3/instruments/XAU_USD/candles",
             {"granularity": tf, "count": n, "price": "M"},
             {"Authorization": f"Bearer {token}"})
    return [{"t": _ts(c["time"]), "o": float(c["mid"]["o"]), "h": float(c["mid"]["h"]),
             "l": float(c["mid"]["l"]), "c": float(c["mid"]["c"])}
            for c in d.get("candles", []) if c.get("complete")]


def _paxg(tf, n):
    d = _get("https://data-api.binance.vision/api/v3/klines",
             {"symbol": "PAXGUSDT", "interval": {"M5": "5m", "M15": "15m", "H1": "1h"}[tf], "limit": n})
    return [{"t": int(k[0]), "o": float(k[1]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4])} for k in d]


def _mt5(tf, n):
    """يعمل على ويندوز مع تطبيق MetaTrader 5 مفتوح؛ أدق تطابق مع وسيطك. لم يُختبر هنا."""
    try:
        import MetaTrader5 as mt5
    except ImportError as e:
        raise DataError("حزمة MetaTrader5 غير مثبتة") from e
    if not mt5.initialize():
        raise DataError("تعذر تشغيل MT5")
    sym = os.environ.get("MT5_SYMBOL", "XAUUSD")
    off = int(os.environ.get("MT5_UTC_OFFSET_HOURS", "0")) * 3600
    frame = {"M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15, "H1": mt5.TIMEFRAME_H1}[tf]
    rates = mt5.copy_rates_from_pos(sym, frame, 0, n)
    if rates is None:
        raise DataError("لا بيانات من MT5 للرمز " + sym)
    return [{"t": int((int(r["time"]) - off) * 1000), "o": float(r["open"]), "h": float(r["high"]),
             "l": float(r["low"]), "c": float(r["close"])} for r in rates]


PROVIDERS = {"twelvedata": _twelvedata, "oanda": _oanda, "paxg": _paxg, "mt5": _mt5}


def get(tf, n=500, provider=None, now=None):
    """شموع مغلقة فقط، بترتيب زمني تصاعدي."""
    provider = provider or gc.PROVIDER
    if provider not in PROVIDERS:
        raise DataError("مصدر غير معروف: " + provider)
    now_ms = int((now or datetime.now(timezone.utc)).timestamp() * 1000)
    c = [x for x in PROVIDERS[provider](tf, n) if x["t"] + TF_MIN[tf] * 60000 <= now_ms]
    c.sort(key=lambda x: x["t"])
    if len(c) < 50:
        raise DataError(f"عدد شموع {tf} غير كافٍ ({len(c)})")
    return c


def age_min(m5, now):
    return (now.timestamp() * 1000 - (m5[-1]["t"] + 5 * 60000)) / 60000


def crosscheck(m5, now):
    """يرجع (ok, diff, label). فشل المصدر الثاني لا يمنع التداول لكنه يُذكر."""
    if not gc.CROSSCHECK or gc.CROSSCHECK == gc.PROVIDER:
        return True, None, "بدون مصدر ثانٍ"
    try:
        c2 = get("M5", 60, provider=gc.CROSSCHECK, now=now)
    except DataError as e:
        return True, None, f"المصدر الثاني غير متاح ({gc.CROSSCHECK})"
    if abs(c2[-1]["t"] - m5[-1]["t"]) > 10 * 60000:
        return True, None, f"المصدر الثاني متأخر ({gc.CROSSCHECK})"
    diff = abs(c2[-1]["c"] - m5[-1]["c"]) / m5[-1]["c"]
    return diff <= gc.MAX_PRICE_DIFF, diff, f"{gc.CROSSCHECK}: فرق {diff * 100:.2f}%"
