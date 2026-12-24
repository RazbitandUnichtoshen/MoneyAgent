import tempfile
import unittest
from pathlib import Path

from moneyagent.funnel import update_stage, sync_leads
from moneyagent.payout_analytics import record_payment
from moneyagent.adaptive_allocation import build_platform_allocation, render_platform_allocation


class AdaptiveAllocationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "agent.sqlite"

    def tearDown(self):
        self.temp.cleanup()

    def _record(self, platform, suffix, stages):
        url = f"https://{platform.lower().replace(' ', '')}.example/jobs/{suffix}"
        for stage in stages:
            update_stage(self.db, url, stage, title=f"{platform} task", platform=platform)
        return url

    def test_candidate_platforms_start_equal_and_keep_exploration(self):
        data = build_platform_allocation(self.db, ["Adwa", "uTest", "Clickworker"])
        rows = data["platforms"]
        self.assertEqual(len(rows), 3)
        self.assertEqual({row["recommended_share"] for row in rows}, {21.6, 21.7})
        self.assertEqual(data["exploration_share"], 35)
        self.assertAlmostEqual(sum(row["recommended_share"] for row in rows), 65.0)

    def test_paid_platform_gets_more_effort_than_repeated_losses(self):
        for i in range(5):
            self._record("Adwa", f"good-{i}", ["discovered", "sent_manually", "replied", "won", "paid"])
            self._record("uTest", f"bad-{i}", ["discovered", "sent_manually", "lost"])
        data = build_platform_allocation(self.db)
        by_name = {row["platform"]: row for row in data["platforms"]}
        self.assertGreater(by_name["Adwa"]["recommended_share"], by_name["uTest"]["recommended_share"])
        self.assertEqual(by_name["Adwa"]["paid"], 5)
        self.assertEqual(by_name["uTest"]["lost"], 5)

    def test_small_sample_is_shrunk_toward_neutral(self):
        self._record("Adwa", "one", ["discovered", "sent_manually", "paid"])
        data = build_platform_allocation(self.db)
        row = data["platforms"][0]
        self.assertEqual(row["priority_score"], 56)
        self.assertEqual(row["evidence_strength"], "low")

    def test_sync_imports_platform_from_buyer_signal(self):
        sync_leads(self.db, [{
            "source_url": "https://utest.com/projects/1",
            "title": "Test project", "platform": "uTest",
        }], [])
        row = build_platform_allocation(self.db)["platforms"][0]
        self.assertEqual(row["platform"], "uTest")
        self.assertEqual(row["leads"], 1)

    def test_payment_revenue_is_separated_by_currency(self):
        url = self._record("Adwa", "paid", ["discovered", "sent_manually", "won"])
        record_payment(self.db, "Adwa", 100, 5, "PLN", url)
        record_payment(self.db, "Adwa", 10, 1, "USD", url)
        row = build_platform_allocation(self.db)["platforms"][0]
        self.assertEqual(row["payments"], 2)
        self.assertEqual(row["net_by_currency"], {"PLN": 95.0, "USD": 9.0})

    def test_report_disclaims_prediction_and_shows_allocation(self):
        report = render_platform_allocation(build_platform_allocation(self.db, ["Adwa"]))
        self.assertIn("Распределение исследовательских усилий", report)
        self.assertIn("не прогноз дохода", report)
        self.assertIn("Adwa", report)
        self.assertIn("Новые площадки (исследование)", report)


if __name__ == "__main__":
    unittest.main()
