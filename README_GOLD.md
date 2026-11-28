# وكيل الذهب XAUUSD (تجربة 14 يومًا)

## ما يفعله
- كل 5 دقائق (09:00 إلى 18:00 بتوقيت القاهرة، الاثنين إلى الجمعة) يجلب شموع H1 وM15 وM5 المغلقة.
- H1: انحياز (EMA50/EMA200 + هيكل). M15: هيكل وسيولة وPremium/Discount. M5: سحب سيولة ثم CHoCH/BOS ثم إعادة اختبار FVG/OB.
- لا يرسل إلا A وA+ (نظام نقاط ثابت). B يُراقَب ولا يُرسل.
- لا صفقات: قبل أخبار الدولار القوية بـ 30 دقيقة وبعدها بـ 15 (60 و45 لأحداث FOMC وNFP وCPI وPCE)، أو مع بيانات قديمة أو غير متطابقة، أو بعد خسارة يومية 1.5%.
- قوالب الرسائل: TRADE ALERT وTRADE UPDATE وCURRENT STATUS كما كتبتها، مع Data Timestamp وSource.
- السجل: gold_trades.csv (Trade # وDate وDirection وEntry وSL وTP وResult وR وDaily وCumulative).

## قواعد المحاسبة (ثابتة)
- 1R = 0.5% من رأس المال. 50% يُغلق عند TP1 ثم يُنقل الستوب إلى الدخول، و50% عند TP2.
- إذا لمست شمعة واحدة الستوب والهدف معًا يُحتسب الستوب أولًا.
- نهاية الجلسة: تُغلق أي صفقة نشطة بسعر السوق وتُلغى المعلّقة.
- إغلاق هيكلي: كسر M5 ضد الصفقة وهي في خسارة.

## مصادر البيانات (GOLD_PROVIDER)
| المصدر | ملاحظة |
|---|---|
| twelvedata (الافتراضي) | مفتاح مجاني (800 طلب/يوم، 8/دقيقة). تأكد أن XAU/USD متاح في خطتك وأنه لحظي، فجرّب الطلب أدناه. |
| oanda | حساب Practice مجاني + Token (OANDA_TOKEN). أسعار لحظية XAU_USD. |
| mt5 | أدق تطابق مع وسيطك: يعمل على ويندوز مع MT5 مفتوح (MT5_SYMBOL وMT5_UTC_OFFSET_HOURS). لم يُختبر. |
| paxg | عملة PAXG على Binance (بديل تقريبي)، تُستخدم كمصدر ثانٍ للمقارنة (GOLD_CROSSCHECK). |

اختبار Twelve Data (استبدل KEY):
https://api.twelvedata.com/time_series?symbol=XAU/USD&interval=5min&outputsize=3&apikey=KEY

## الإعداد على GitHub
1. Secrets: TELEGRAM_BOT_TOKEN وTELEGRAM_CHAT_ID وTWELVEDATA_KEY (أو OANDA_TOKEN).
2. (اختياري) Variables: GOLD_PROVIDER.
3. Actions ثم gold ثم Run workflow مع status لإرسال CURRENT STATUS.

## تشغيل على جهازك (أدق توقيتًا من GitHub)
pip install requests
set TELEGRAM_BOT_TOKEN=... & set TELEGRAM_CHAT_ID=... & set TWELVEDATA_KEY=...
python gold_agent.py --loop

## تحذيرات
- جدولة GitHub قد تتأخر عدة دقائق، فلا تناسب سكالب M5 الحساس. للدقة شغّله على جهازك.
- اختُبر المحرك والمحاسبة ببيانات اصطناعية فقط. لم يُختبر على بيانات حية.
- عينة 14 يومًا صغيرة، فلا تعتمد على نتيجتها وحدها.
