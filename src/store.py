"""Core inventory & sales logic — SQLite, standard library only.

Arabic-first point-of-sale core for small shops and pharmacies:
products, stock movements, sales invoices with tax/discount,
low-stock alerts and daily sales reports. No external dependencies.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path


class InsufficientStock(Exception):
    """Raised when a sale asks for more units than are in stock."""


class Store:
    def __init__(self, db_path: str | Path = "store.db"):
        # Shared with the threaded web server; guarded by self.lock in app use.
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def _migrate(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                barcode TEXT UNIQUE,
                price REAL NOT NULL CHECK (price >= 0),
                cost REAL NOT NULL DEFAULT 0 CHECK (cost >= 0),
                stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
                min_stock INTEGER NOT NULL DEFAULT 5 CHECK (min_stock >= 0),
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                number TEXT UNIQUE NOT NULL,
                customer TEXT NOT NULL DEFAULT 'زبون نقدي',
                subtotal REAL NOT NULL,
                discount REAL NOT NULL DEFAULT 0,
                tax_rate REAL NOT NULL DEFAULT 0,
                tax REAL NOT NULL DEFAULT 0,
                total REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS invoice_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_id INTEGER NOT NULL REFERENCES invoices(id),
                product_id INTEGER NOT NULL REFERENCES products(id),
                qty INTEGER NOT NULL CHECK (qty > 0),
                unit_price REAL NOT NULL,
                line_total REAL NOT NULL
            );
            """
        )
        self.conn.commit()

    # ---------- products ----------
    def add_product(self, name, price, stock=0, cost=0, barcode=None, min_stock=5):
        if not name or not str(name).strip():
            raise ValueError("اسم المنتج مطلوب")
        cur = self.conn.execute(
            "INSERT INTO products (name, barcode, price, cost, stock, min_stock)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (str(name).strip(), barcode or None, float(price), float(cost),
             int(stock), int(min_stock)),
        )
        self.conn.commit()
        return self.get_product(cur.lastrowid)

    def get_product(self, product_id):
        row = self.conn.execute(
            "SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return dict(row) if row else None

    def list_products(self, search=""):
        if search:
            rows = self.conn.execute(
                "SELECT * FROM products WHERE name LIKE ? OR barcode LIKE ?"
                " ORDER BY name", (f"%{search}%", f"%{search}%")).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM products ORDER BY name").fetchall()
        return [dict(r) for r in rows]

    def restock(self, product_id, qty):
        if int(qty) <= 0:
            raise ValueError("الكمية يجب أن تكون أكبر من صفر")
        cur = self.conn.execute(
            "UPDATE products SET stock = stock + ? WHERE id = ?",
            (int(qty), product_id))
        if cur.rowcount == 0:
            raise KeyError(f"منتج غير موجود: {product_id}")
        self.conn.commit()
        return self.get_product(product_id)

    def low_stock(self):
        rows = self.conn.execute(
            "SELECT * FROM products WHERE stock <= min_stock ORDER BY stock"
        ).fetchall()
        return [dict(r) for r in rows]

    # ---------- sales ----------
    def sell(self, items, customer="زبون نقدي", discount=0.0, tax_rate=0.0):
        """items: [{product_id, qty}]. Atomic: stock check + decrement + invoice."""
        if not items:
            raise ValueError("الفاتورة فارغة")
        discount, tax_rate = float(discount), float(tax_rate)
        if discount < 0 or tax_rate < 0:
            raise ValueError("الخصم والضريبة لا يكونان سالبين")
        lines, subtotal = [], 0.0
        with self.conn:  # transaction: all or nothing
            for item in items:
                product = self.get_product(item["product_id"])
                if product is None:
                    raise KeyError(f"منتج غير موجود: {item['product_id']}")
                qty = int(item["qty"])
                if qty <= 0:
                    raise ValueError("الكمية يجب أن تكون أكبر من صفر")
                if qty > product["stock"]:
                    raise InsufficientStock(
                        f"المخزون غير كافٍ لمنتج «{product['name']}»: "
                        f"المتوفر {product['stock']} والمطلوب {qty}")
                line_total = round(product["price"] * qty, 2)
                subtotal += line_total
                lines.append((product, qty, line_total))
            subtotal = round(subtotal, 2)
            if discount > subtotal:
                raise ValueError("الخصم أكبر من إجمالي الفاتورة")
            tax = round((subtotal - discount) * tax_rate, 2)
            total = round(subtotal - discount + tax, 2)
            number = f"INV-{datetime.now():%Y%m%d}-" + str(
                self.conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0] + 1
            ).zfill(4)
            cur = self.conn.execute(
                "INSERT INTO invoices (number, customer, subtotal, discount,"
                " tax_rate, tax, total) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (number, customer, subtotal, discount, tax_rate, tax, total))
            invoice_id = cur.lastrowid
            for product, qty, line_total in lines:
                self.conn.execute(
                    "UPDATE products SET stock = stock - ? WHERE id = ?",
                    (qty, product["id"]))
                self.conn.execute(
                    "INSERT INTO invoice_items (invoice_id, product_id, qty,"
                    " unit_price, line_total) VALUES (?, ?, ?, ?, ?)",
                    (invoice_id, product["id"], qty, product["price"], line_total))
        return self.get_invoice(invoice_id)

    def get_invoice(self, invoice_id):
        row = self.conn.execute(
            "SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
        if row is None:
            return None
        invoice = dict(row)
        invoice["items"] = [dict(r) for r in self.conn.execute(
            "SELECT i.qty, i.unit_price, i.line_total, p.name"
            " FROM invoice_items i JOIN products p ON p.id = i.product_id"
            " WHERE i.invoice_id = ?", (invoice_id,)).fetchall()]
        return invoice

    # ---------- reports ----------
    def daily_report(self, day: str | None = None):
        day = day or date.today().isoformat()
        row = self.conn.execute(
            "SELECT COUNT(*) AS invoices, COALESCE(SUM(total),0) AS revenue,"
            " COALESCE(SUM(discount),0) AS discounts,"
            " COALESCE(SUM(tax),0) AS tax FROM invoices"
            " WHERE date(created_at) = ?", (day,)).fetchone()
        top = [dict(r) for r in self.conn.execute(
            "SELECT p.name, SUM(i.qty) AS qty, SUM(i.line_total) AS amount"
            " FROM invoice_items i"
            " JOIN products p ON p.id = i.product_id"
            " JOIN invoices v ON v.id = i.invoice_id"
            " WHERE date(v.created_at) = ?"
            " GROUP BY p.id ORDER BY qty DESC LIMIT 5", (day,)).fetchall()]
        stock_value = self.conn.execute(
            "SELECT COALESCE(SUM(stock * cost),0) FROM products").fetchone()[0]
        return {"day": day, **dict(row), "top_products": top,
                "stock_value_at_cost": round(stock_value, 2),
                "low_stock_count": len(self.low_stock())}

    def close(self):
        self.conn.close()
