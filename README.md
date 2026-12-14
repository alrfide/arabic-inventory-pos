# نظام المخزون والمبيعات العربي — Arabic Inventory & POS

نظام خفيف للمحلات والصيدليات الصغيرة يعمل محلياً بالكامل دون إنترنت:
واجهة عربية RTL، قاعدة بيانات SQLite، فواتير بيع مرقّمة، تنبيه نقص
المخزون، وتقرير مبيعات يومي. **بلا أي مكتبات خارجية** — Python القياسي فقط.

## المميزات
- منتجات بالباركود والسعر والتكلفة وحد أدنى للمخزون، وبحث فوري
- بيع ذري (transaction): فحص المخزون والخصم وإنشاء الفاتورة معاً أو لا شيء
- خصم وضريبة لكل فاتورة، وترقيم تلقائي `INV-YYYYMMDD-0001`
- تنبيه المنتجات المنخفضة وإعادة التموين
- تقرير يومي: عدد الفواتير، الإيراد، الأكثر مبيعاً، قيمة المخزون بالتكلفة
- واجهة ويب عربية + JSON API (`/api/products`, `/api/sell`, `/api/report`)
- ٧ اختبارات آلية (`python3 tests/test_store.py`)

## التشغيل
```bash
python3 src/app.py            # http://127.0.0.1:8765
python3 src/app.py --port 9000 --db shop.db
```
البيانات تحفظ في ملف SQLite واحد يسهل نسخه احتياطياً.

## حدود صريحة
مصمم لمحل واحد وجهاز واحد (خادم محلي أحادي). تعدد الفروع والمستخدمين
والصلاحيات توسعة مدفوعة فوق هذا الأساس، لا وعد مخفي في الكود.

---

# Arabic Inventory & POS (English)

A lightweight, fully offline inventory and point-of-sale system for small
shops and pharmacies: Arabic RTL web UI, SQLite database, numbered sales
invoices, low-stock alerts and a daily sales report. **Zero dependencies** —
Python standard library only.

Features: barcode products with price/cost/min-stock, instant search,
atomic sales (stock check + decrement + invoice in one transaction),
per-invoice discount and tax, automatic invoice numbering, restocking,
daily report (invoices, revenue, top sellers, stock value at cost), a JSON
API, and 7 automated tests (`python3 tests/test_store.py`).

Run: `python3 src/app.py` then open http://127.0.0.1:8765

Honest limits: built for one shop on one machine (local single server).
Multi-branch, multi-user and permissions are a paid extension on top of
this base, not a hidden promise in the code.

MIT License — Abdulaleem Al-Rofaid
