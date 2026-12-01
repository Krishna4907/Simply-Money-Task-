import os
import sys
import unittest
from datetime import date, timedelta
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["PRICE_URL"] = ""  # force fallback price in every test

from app.services import advance_due, create_sip, execute_purchase, run_due_sips, set_sip_status
from app.store import Store


def fresh_store():
    return Store(":memory:")


class TestPurchases(unittest.TestCase):
    def test_valid_purchase_333_33(self):
        s = fresh_store()
        status, r = execute_purchase(s, "u1", Decimal("333.33"), "k1", "tr1", "api")
        self.assertEqual(status, "ok")
        self.assertEqual(r["grams"], "0.0233")
        spent, grams = s.balances("u1")
        self.assertEqual((spent, grams), (Decimal("333.33"), Decimal("0.0233")))

    def test_rejects_negative_huge_and_below_minimum(self):
        s = fresh_store()
        for amount in ["-5000", "100000000000", "0.50", "0.00"]:
            status, r = execute_purchase(s, "u1", Decimal(amount), f"k-{amount}", "tr1", "api")
            self.assertEqual(status, "error", amount)
        spent, grams = s.balances("u1")
        self.assertEqual((spent, grams), (Decimal("0.00"), Decimal("0.0000")))

    def test_same_purchase_twice_same_key_charges_once(self):
        s = fresh_store()
        st1, r1 = execute_purchase(s, "u1", Decimal("500.00"), "same-key", "tr1", "api")
        st2, r2 = execute_purchase(s, "u1", Decimal("500.00"), "same-key", "tr2", "api")
        self.assertEqual((st1, st2), ("ok", "replayed"))
        self.assertEqual(r1["purchase_id"], r2["purchase_id"])
        self.assertTrue(r2["replayed"])
        spent, _ = s.balances("u1")
        self.assertEqual(spent, Decimal("500.00"))

    def test_same_payload_no_key_charges_once_new_key_charges_again(self):
        s = fresh_store()
        st1, _ = execute_purchase(s, "u1", Decimal("500.00"), None, "tr1", "api")
        st2, _ = execute_purchase(s, "u1", Decimal("500.00"), None, "tr2", "api")
        self.assertEqual(st2, "replayed")  # derived key from identical payload
        st3, _ = execute_purchase(s, "u1", Decimal("500.00"), "a-different-key", "tr3", "api")
        self.assertEqual(st3, "ok")  # a new key is a genuinely new purchase
        spent, _ = s.balances("u1")
        self.assertEqual(spent, Decimal("1000.00"))


class TestSipDates(unittest.TestCase):
    def test_monthly_from_31st_clamps_never_skips(self):
        self.assertEqual(advance_due("monthly", 31, date(2026, 1, 31)), date(2026, 2, 28))
        self.assertEqual(advance_due("monthly", 31, date(2026, 2, 28)), date(2026, 3, 31))
        self.assertEqual(advance_due("monthly", 31, date(2026, 3, 31)), date(2026, 4, 30))
        self.assertEqual(advance_due("monthly", 31, date(2024, 1, 31)), date(2024, 2, 29))  # leap year

    def test_daily_and_weekly(self):
        self.assertEqual(advance_due("daily", 15, date(2026, 11, 30)), date(2026, 12, 1))
        self.assertEqual(advance_due("weekly", 15, date(2026, 11, 30)), date(2026, 12, 7))


class TestSips(unittest.TestCase):
    def test_daily_sip_three_instalments_no_double_charge(self):
        s = fresh_store()
        today = date.today()
        status, r = create_sip(s, "u1", Decimal("100.00"), "daily", today, "sip-k1", "tr1")
        self.assertEqual(status, "ok")
        # Creation already executed the first (due today) instalment.
        self.assertEqual(len(r["first_instalments_executed"]), 1)
        # Running due again today executes nothing.
        self.assertEqual(run_due_sips(s, as_of=today), [])
        # Two more days -> exactly two more instalments.
        executed = run_due_sips(s, as_of=today + timedelta(days=2))
        self.assertEqual(len(executed), 2)
        # Re-running the same window executes nothing again.
        self.assertEqual(run_due_sips(s, as_of=today + timedelta(days=2)), [])
        spent, grams = s.balances("u1")
        self.assertEqual(spent, Decimal("300.00"))
        self.assertEqual(grams, Decimal("0.0210"))  # 3 x 0.0070

    def test_sip_starting_yesterday_executes_first_instalment_at_creation(self):
        s = fresh_store()
        yesterday = date.today() - timedelta(days=1)
        status, r = create_sip(s, "u1", Decimal("1000.00"), "weekly", yesterday, "sip-k2", "tr1")
        self.assertEqual(status, "ok")
        self.assertEqual(len(r["first_instalments_executed"]), 1)
        spent, _ = s.balances("u1")
        self.assertEqual(spent, Decimal("1000.00"))

    def test_same_sip_creation_twice_creates_one_sip(self):
        s = fresh_store()
        st1, r1 = create_sip(s, "u1", Decimal("500.00"), "monthly", date.today(), "dup-sip", "tr1")
        st2, r2 = create_sip(s, "u1", Decimal("500.00"), "monthly", date.today(), "dup-sip", "tr2")
        self.assertEqual(st2, "replayed")
        self.assertEqual(r1["sip_id"], r2["sip_id"])
        rows = s.query("SELECT * FROM sips WHERE user_id=?", ("u1",))
        self.assertEqual(len(rows), 1)

    def test_pause_stops_and_resume_skips_paused_period(self):
        s = fresh_store()
        today = date.today()
        _, r = create_sip(s, "u1", Decimal("100.00"), "daily", today, "sip-k3", "tr1")
        sid = r["sip_id"]
        set_sip_status(s, "u1", sid, "paused", "tr2")
        self.assertEqual(run_due_sips(s, as_of=today + timedelta(days=3)), [])
        spent, _ = s.balances("u1")
        self.assertEqual(spent, Decimal("100.00"))  # only the creation-day instalment
        # Simulate 2 days passing while paused: next_due is now in the past.
        s.execute("UPDATE sips SET next_due_date=? WHERE id=?",
                  ((today - timedelta(days=2)).isoformat(), sid))
        status, resumed = set_sip_status(s, "u1", sid, "active", "tr3")
        self.assertEqual(status, "ok")
        # Resuming does NOT backfill the 2 paused days, and it does
        # not re-charge today either (today's instalment already ran
        # at creation). Running due today executes nothing new.
        executed = run_due_sips(s, as_of=today)
        self.assertEqual(executed, [])
        spent, _ = s.balances("u1")
        self.assertEqual(spent, Decimal("100.00"))
        # The next instalment is tomorrow, not a missed paused date.
        row = s.query_one("SELECT next_due_date FROM sips WHERE id=?", (sid,))
        self.assertEqual(row["next_due_date"], (today + timedelta(days=1)).isoformat())

    def test_cancel_is_terminal(self):
        s = fresh_store()
        _, r = create_sip(s, "u1", Decimal("100.00"), "daily", date.today(), "sip-k4", "tr1")
        set_sip_status(s, "u1", r["sip_id"], "cancelled", "tr2")
        status, _ = set_sip_status(s, "u1", r["sip_id"], "active", "tr3")
        self.assertEqual(status, "error")
        self.assertEqual(run_due_sips(s, as_of=date.today() + timedelta(days=5)), [])


if __name__ == "__main__":
    unittest.main()
