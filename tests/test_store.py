"""Run: python3 tests/test_store.py"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from store import InsufficientStock, Store  # noqa: E402


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "test.db")
        self.paracetamol = self.store.add_product(
            "باراسيتامول 500mg", price=300, cost=200, stock=50, barcode="123")
        self.vitamin = self.store.add_product(
            "فيتامين C", price=1200, cost=800, stock=3, min_stock=5)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_add_and_search_product(self):
        found = self.store.list_products("بارا")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["barcode"], "123")
        self.assertEqual(self.store.list_products("123")[0]["name"],
                         "باراسيتامول 500mg")

    def test_sale_decrements_stock_and_numbers_invoice(self):
        invoice = self.store.sell(
            [{"product_id": self.paracetamol["id"], "qty": 2}])
        self.assertEqual(invoice["total"], 600)
        self.assertTrue(invoice["number"].startswith("INV-"))
        self.assertEqual(
            self.store.get_product(self.paracetamol["id"])["stock"], 48)

    def test_discount_and_tax_math(self):
        invoice = self.store.sell(
            [{"product_id": self.vitamin["id"], "qty": 1}],
            discount=200, tax_rate=0.15)
        self.assertEqual(invoice["subtotal"], 1200)
        self.assertEqual(invoice["tax"], 150)   # (1200-200) * 15%
        self.assertEqual(invoice["total"], 1150)

    def test_insufficient_stock_rejected_atomically(self):
        with self.assertRaises(InsufficientStock):
            self.store.sell([
                {"product_id": self.paracetamol["id"], "qty": 1},
                {"product_id": self.vitamin["id"], "qty": 99},
            ])
        # Nothing was deducted and no invoice was created.
        self.assertEqual(
            self.store.get_product(self.paracetamol["id"])["stock"], 50)
        self.assertEqual(self.store.daily_report()["invoices"], 0)

    def test_low_stock_alert_and_restock(self):
        low = [p["name"] for p in self.store.low_stock()]
        self.assertIn("فيتامين C", low)
        self.store.restock(self.vitamin["id"], 20)
        self.assertNotIn("فيتامين C",
                         [p["name"] for p in self.store.low_stock()])

    def test_daily_report_aggregates(self):
        self.store.sell([{"product_id": self.paracetamol["id"], "qty": 4}])
        self.store.sell([{"product_id": self.vitamin["id"], "qty": 1}],
                        discount=200)
        report = self.store.daily_report()
        self.assertEqual(report["invoices"], 2)
        self.assertEqual(report["revenue"], 2200)
        self.assertEqual(report["top_products"][0]["name"], "باراسيتامول 500mg")
        self.assertGreater(report["stock_value_at_cost"], 0)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            self.store.add_product("", 100)
        with self.assertRaises(ValueError):
            self.store.sell([])
        with self.assertRaises(ValueError):
            self.store.sell([{"product_id": self.paracetamol["id"], "qty": 1}],
                            discount=99999)


if __name__ == "__main__":
    unittest.main(verbosity=2)
