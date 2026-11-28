"""إعدادات وكيل الذهب XAUUSD. عدّلها بحذر: النظام ثابت طوال التجربة."""
import os
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")
SESSION_START = (9, 0)        # بتوقيت القاهرة
SESSION_END = (18, 0)

PROVIDER = os.environ.get("GOLD_PROVIDER", "twelvedata")      # twelvedata | oanda | mt5 | paxg
CROSSCHECK = os.environ.get("GOLD_CROSSCHECK", "paxg")        # مصدر ثانٍ للمقارنة، أو "" لتعطيله
MAX_PRICE_DIFF = 0.006        # أقصى فرق بين المصدرين (0.6%) قبل إعلان أن البيانات غير مؤكدة
STALE_MIN = 14                # أقصى عمر (دقائق) لآخر شمعة M5 مغلقة

RISK_PCT = 0.5                # مخاطرة الصفقة (% من رأس المال) = 1R
DAILY_LOSS_PCT = 1.5          # حد الخسارة اليومي = -3R
MIN_RR = 2.0                  # أقل نسبة عائد إلى مخاطرة حتى TP2
SWEEP_LOOKBACK = 36           # نافذة البحث عن سحب السيولة (شموع M5 = 3 ساعات)
MSS_MAX_AGE = 24              # أقصى عمر لكسر الهيكل (شموع M5 = ساعتان)
PENDING_EXPIRY_MIN = 60       # صلاحية أمر الدخول المعلّق
HEARTBEAT_MIN = 30            # تحديث دوري أثناء الصفقة

NEWS_BEFORE, NEWS_AFTER = 30, 15            # حظر الصفقات حول الأخبار القوية (دقائق)
NEWS_BEFORE_BIG, NEWS_AFTER_BIG = 60, 45    # حظر موسّع لأحداث FOMC وNFP وCPI وPCE
BIG_NEWS = ("fomc", "federal funds", "non-farm", "cpi", "pce", "powell")
