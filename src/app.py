"""Arabic RTL web UI + JSON API for the inventory/POS core.

Run:  python3 src/app.py            (http://127.0.0.1:8765)
      python3 src/app.py --port 9000 --db shop.db
Standard library only — works offline on any shop computer.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from store import InsufficientStock, Store

PAGE = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>نظام المخزون والمبيعات</title>
<style>
body{font-family:system-ui,'Segoe UI',Tahoma,sans-serif;margin:0;background:#0f172a;color:#e2e8f0}
header{background:#14532d;padding:16px 20px}h1{margin:0;font-size:22px}
main{max-width:980px;margin:auto;padding:16px;display:grid;gap:16px}
section{background:#1e293b;border-radius:12px;padding:16px}
input,button{padding:9px 12px;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#e2e8f0}
button{background:#16a34a;border:0;cursor:pointer;font-weight:700}
table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #334155;text-align:right}
.low{color:#fbbf24;font-weight:700}.row{display:flex;gap:8px;flex-wrap:wrap}
#msg{white-space:pre-wrap;color:#86efac}
</style></head><body>
<header><h1>🏪 نظام المخزون والمبيعات</h1></header><main>
<section><h2>إضافة منتج</h2><div class="row">
<input id="pname" placeholder="اسم المنتج"><input id="pprice" type="number" placeholder="السعر">
<input id="pstock" type="number" placeholder="المخزون"><input id="pbarcode" placeholder="الباركود (اختياري)">
<button onclick="addProduct()">إضافة</button></div></section>
<section><h2>المنتجات</h2><div class="row">
<input id="search" placeholder="بحث بالاسم أو الباركود" oninput="loadProducts()"></div>
<table><thead><tr><th>المنتج</th><th>السعر</th><th>المخزون</th><th>بيع</th></tr></thead>
<tbody id="products"></tbody></table></section>
<section><h2>تقرير اليوم</h2><div id="report">…</div></section>
<section><div id="msg"></div></section>
</main><script>
const $=id=>document.getElementById(id);
async function api(path,opts){const r=await fetch(path,opts);const d=await r.json();
 if(!r.ok)throw new Error(d.error||r.status);return d}
async function loadProducts(){const q=encodeURIComponent($('search').value);
 const items=await api('/api/products?search='+q);
 $('products').innerHTML=items.map(p=>`<tr><td>${p.name}</td><td>${p.price}</td>
 <td class="${p.stock<=p.min_stock?'low':''}">${p.stock}${p.stock<=p.min_stock?' ⚠️':''}</td>
 <td><button onclick="sell(${p.id})">بيع ١</button></td></tr>`).join('')||'<tr><td colspan=4>لا منتجات بعد</td></tr>'}
async function addProduct(){try{await api('/api/products',{method:'POST',
 headers:{'Content-Type':'application/json'},body:JSON.stringify({name:$('pname').value,
 price:+$('pprice').value,stock:+$('pstock').value||0,barcode:$('pbarcode').value})});
 $('msg').textContent='تمت إضافة المنتج ✅';loadProducts();loadReport()}
 catch(e){$('msg').textContent='خطأ: '+e.message}}
async function sell(id){try{const inv=await api('/api/sell',{method:'POST',
 headers:{'Content-Type':'application/json'},
 body:JSON.stringify({items:[{product_id:id,qty:1}]})});
 $('msg').textContent=`فاتورة ${inv.number} — الإجمالي ${inv.total} ✅`;
 loadProducts();loadReport()}catch(e){$('msg').textContent='خطأ: '+e.message}}
async function loadReport(){const r=await api('/api/report');
 $('report').textContent=`فواتير اليوم: ${r.invoices} | الإيراد: ${r.revenue} | `+
 `قيمة المخزون بالتكلفة: ${r.stock_value_at_cost} | منتجات منخفضة: ${r.low_stock_count}`}
loadProducts();loadReport();
</script></body></html>"""


def make_handler(store: Store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep console clean
            pass

        def _send(self, code, body, content_type="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json(self, code, payload):
            self._send(code, json.dumps(payload, ensure_ascii=False))

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/":
                self._send(200, PAGE, "text/html; charset=utf-8")
            elif url.path == "/api/products":
                search = parse_qs(url.query).get("search", [""])[0]
                self._json(200, store.list_products(search))
            elif url.path == "/api/report":
                self._json(200, store.daily_report())
            elif url.path == "/api/low-stock":
                self._json(200, store.low_stock())
            else:
                self._json(404, {"error": "غير موجود"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
                if self.path == "/api/products":
                    product = store.add_product(
                        payload.get("name"), payload.get("price", 0),
                        stock=payload.get("stock", 0), cost=payload.get("cost", 0),
                        barcode=payload.get("barcode") or None,
                        min_stock=payload.get("min_stock", 5))
                    self._json(201, product)
                elif self.path == "/api/sell":
                    invoice = store.sell(
                        payload.get("items", []),
                        customer=payload.get("customer", "زبون نقدي"),
                        discount=payload.get("discount", 0),
                        tax_rate=payload.get("tax_rate", 0))
                    self._json(201, invoice)
                elif self.path == "/api/restock":
                    self._json(200, store.restock(
                        payload["product_id"], payload["qty"]))
                else:
                    self._json(404, {"error": "غير موجود"})
            except InsufficientStock as exc:
                self._json(409, {"error": str(exc)})
            except (ValueError, KeyError, TypeError) as exc:
                self._json(400, {"error": str(exc)})

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Arabic inventory & POS")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default=str(Path(__file__).parent.parent / "store.db"))
    args = parser.parse_args()
    store = Store(args.db)
    server = HTTPServer(("127.0.0.1", args.port), make_handler(store))
    print(f"يعمل على http://127.0.0.1:{args.port}  (Ctrl+C للإيقاف)")
    server.serve_forever()


if __name__ == "__main__":
    main()
