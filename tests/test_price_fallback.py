"""Price failure must not fail a purchase — it must fall back, loudly."""
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.prices import get_price
from app.services import execute_purchase
from app.store import Store


class TestPriceFallback(unittest.TestCase):
    def test_unreachable_live_price_falls_back_and_purchase_still_works(self):
        os.environ["PRICE_URL"] = "http://127.0.0.1:1/nope"
        try:
            s = Store(":memory:")
            price, source, stale, note = get_price(s)
            self.assertEqual(price, Decimal("14285.71"))
            self.assertEqual(source, "fallback")
            self.assertTrue(stale)
            status, r = execute_purchase(s, "u1", Decimal("10.00"), "k-fallback", "tr1", "api")
            self.assertEqual(status, "ok")
            self.assertEqual(r["grams"], "0.0007")  # same as the Task 1 proof
            self.assertEqual(r["price_source"], "fallback")
        finally:
            os.environ["PRICE_URL"] = ""

    def test_last_known_price_beats_hardcoded_fallback(self):
        os.environ["PRICE_URL"] = ""
        s = Store(":memory:")
        s.record_price(Decimal("15000.00"), "live")
        price, source, stale, _ = get_price(s)
        self.assertEqual((price, source), (Decimal("15000.00"), "last_known"))
        self.assertTrue(stale)


if __name__ == "__main__":
    unittest.main()
