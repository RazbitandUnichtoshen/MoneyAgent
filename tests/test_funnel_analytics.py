import tempfile
import unittest
from pathlib import Path
import sqlite3

from moneyagent.funnel import initialize_funnel, update_stage
from moneyagent.payout_analytics import record_payment
from moneyagent.funnel_analytics import build_funnel_analytics, render_funnel_analytics


class FunnelAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "agent.sqlite"

    def tearDown(self):
        self.temp.cleanup()

    def _seed(self, url, title, events):
        initialize_funnel(self.db)
        with sqlite3.connect(self.db) as db:
            db.execute(
                "INSERT INTO earning_funnel(source_url,title,stage,note,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                (url, title, events[-1][0], "", events[0][1], events[-1][1]),
            )
            for stage, stamp in events:
                db.execute(
                    "INSERT INTO earning_funnel_events(source_url,stage,note,created_at) VALUES(?,?,?,?)",
                    (url, stage, "", stamp),
                )

    def test_counts_stage_reach_and_conversion(self):
        self._seed("https://example.com/a", "A", [
            ("discovered", "2026-01-01T00:00:00+00:00"),
            ("sent_manually", "2026-01-02T00:00:00+00:00"),
            ("replied", "2026-01-03T00:00:00+00:00"),
            ("won", "2026-01-04T00:00:00+00:00"),
        ])
        self._seed("https://example.com/b", "B", [
            ("discovered", "2026-01-01T00:00:00+00:00"),
            ("sent_manually", "2026-01-02T00:00:00+00:00"),
        ])
        data = build_funnel_analytics(self.db)
        self.assertEqual(data["lead_count"], 2)
        self.assertEqual(data["reached_stages"]["sent_manually"], 2)
        self.assertEqual(data["conversion_rates"]["reply_from_sent"]["percent"], 50.0)
        self.assertEqual(data["conversion_rates"]["won_from_sent"]["percent"], 50.0)
        self.assertEqual(data["conversion_rates"]["paid_from_won"]["percent"], 0.0)

    def test_real_payment_link_counts_as_paid_and_sums_by_currency(self):
        url = "https://example.com/a"
        self._seed(url, "A", [
            ("discovered", "2026-01-01T00:00:00+00:00"),
            ("sent_manually", "2026-01-02T00:00:00+00:00"),
            ("won", "2026-01-03T00:00:00+00:00"),
        ])
        record_payment(self.db, "Adwa", 100, 5, "PLN", url,
                       paid_at="2026-01-05T00:00:00+00:00")
        data = build_funnel_analytics(self.db)
        self.assertEqual(data["reached_stages"]["paid"], 1)
        self.assertEqual(data["conversion_rates"]["paid_from_won"]["percent"], 100.0)
        self.assertEqual(data["median_days_to_paid"], 4.0)
        self.assertEqual(data["payment_totals_by_currency"]["PLN"]["net"], 95.0)
        self.assertEqual(data["linked_paid_leads"], 1)

    def test_unlinked_payment_is_not_assigned_to_a_lead(self):
        record_payment(self.db, "uTest", 20, 0, "USD")
        data = build_funnel_analytics(self.db)
        self.assertEqual(data["payment_count"], 1)
        self.assertEqual(data["unlinked_payments"], 1)
        self.assertEqual(data["reached_stages"]["paid"], 0)

    def test_zero_denominators_are_unknown_not_zero_percent(self):
        data = build_funnel_analytics(self.db)
        self.assertIsNone(data["conversion_rates"]["reply_from_sent"]["percent"])
        self.assertIn("Мало наблюдений", data["sample_warning"])

    def test_report_contains_caveats_and_actual_results(self):
        self._seed("https://example.com/a", "A", [
            ("discovered", "2026-01-01T00:00:00+00:00"),
            ("sent_manually", "2026-01-02T00:00:00+00:00"),
        ])
        report = render_funnel_analytics(build_funnel_analytics(self.db))
        self.assertIn("Конверсии по истории этапов", report)
        self.assertIn("не делай выводов о вероятности успеха", report)
        self.assertIn("1", report)


if __name__ == "__main__":
    unittest.main()
