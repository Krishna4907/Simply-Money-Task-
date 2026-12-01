"""Money tests. The rounding test is the one the assignment calls for:
it MUST fail if someone introduces a rounding error in the purchase
calculation (e.g. switching ROUND_DOWN to ROUND_HALF_UP, or float)."""
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.money import grams_for, parse_money, validate_purchase_amount


class TestMoney(unittest.TestCase):
    def test_task1_proof_price(self):
        # Rs 10.00 at Rs 14,285.71/g is exactly the Task 1 purchase.
        self.assertEqual(grams_for(Decimal("10.00"), Decimal("14285.71")), Decimal("0.0007"))

    def test_rounding_down_not_half_up(self):
        # 1 / 16000 = 0.0000625 g. ROUND_DOWN -> 0.0000.
        # ROUND_HALF_UP would give 0.0001 — over-crediting gold.
        # If this test fails, the rounding rule has been broken.
        self.assertEqual(grams_for(Decimal("1.00"), Decimal("16000")), Decimal("0.0000"))
        # 333.33 at fallback price: 0.023333... -> 0.0233, never 0.0234.
        self.assertEqual(grams_for(Decimal("333.33"), Decimal("14285.71")), Decimal("0.0233"))

    def test_grams_never_exceed_what_was_paid_for(self):
        for amount in ["10.00", "333.33", "500.00", "5000.00", "49999.99"]:
            grams = grams_for(Decimal(amount), Decimal("14285.71"))
            self.assertLessEqual(grams * Decimal("14285.71"), Decimal(amount))
            self.assertEqual(grams.as_tuple().exponent, -4)

    def test_parse_money_rejects_float_and_3dp(self):
        self.assertIsNone(parse_money(10.5))          # float: caller bug, refuse
        self.assertIsNone(parse_money("10.005"))       # >2dp: refuse, don't round
        self.assertEqual(parse_money("333.33"), Decimal("333.33"))
        self.assertEqual(parse_money("1,000"), Decimal("1000.00"))
        self.assertEqual(parse_money("-5000"), Decimal("-5000.00"))

    def test_purchase_limits(self):
        self.assertIsNone(validate_purchase_amount(Decimal("10.00")))
        self.assertIsNone(validate_purchase_amount(Decimal("50000.00")))
        self.assertIsNotNone(validate_purchase_amount(Decimal("0.50")))
        self.assertIsNotNone(validate_purchase_amount(Decimal("-5000")))
        self.assertIsNotNone(validate_purchase_amount(Decimal("100000000000")))


if __name__ == "__main__":
    unittest.main()
