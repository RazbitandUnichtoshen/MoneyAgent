import tempfile
import unittest
from pathlib import Path
from moneyagent.payout_analytics import (
    calculate_payout, record_payment, payment_rows, payment_summary,
)

class PayoutAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "money.sqlite"

    def tearDown(self):
        self.temp.cleanup()

    def test_estimate_after_fee_and_threshold(self):
        result = calculate_payout(100, 10, 80)
        self.assertEqual((result["fee"], result["net"]), (10, 90))
        self.assertTrue(result["withdrawable"])

    def test_estimate_reports_threshold_shortfall(self):
        result = calculate_payout(50, 10, 100)
        self.assertFalse(result["withdrawable"])
        self.assertEqual(result["shortfall"], 55)

    def test_rejects_invalid_values(self):
        for args in [(0, 5, 0), (10, 101, 0), (10, 5, -1), (float("nan"), 5, 0)]:
            with self.assertRaises(ValueError):
                calculate_payout(*args)

    def test_records_actual_payment_and_summarizes(self):
        record_payment(self.db, "Platform A", 100, 10, "EUR")
        record_payment(self.db, "Platform A", 50, 5, "EUR")
        record_payment(self.db, "Platform B", 20, 0, "USD")
        rows = payment_rows(self.db)
        self.assertEqual(len(rows), 3)
        summary = payment_summary(self.db)
        a = next(x for x in summary if x["platform"] == "Platform A")
        self.assertEqual((a["gross"], a["fees"], a["net"], a["payments"]),
                         (150, 15, 135, 2))

    def test_rejects_bad_payment(self):
        with self.assertRaises(ValueError):
            record_payment(self.db, "A", 10, 11, "EUR")
        with self.assertRaises(ValueError):
            record_payment(self.db, "A", 10, 0, "", source_url="file:///bad")

if __name__ == "__main__":
    unittest.main()
