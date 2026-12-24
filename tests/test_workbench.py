import unittest
from datetime import date
from moneyagent.workbench import build_workbench, render_workbench


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.signal = {
            "source_url": "https://example.com/job/1", "title": "Product page audit",
            "platform": "Example", "buyer_need": "A buyer needs a product page audit.",
            "budget": "Unknown", "deadline": "Unknown", "posted_date": "2026-12-24",
            "status": "open", "priority_score": 80,
        }
        self.proposal = {
            "signal_url": self.signal["source_url"], "title": "Audit proposal",
            "price_amount": 120, "platform_fee_percent": 10,
        }
        self.sample = {"signal_url": self.signal["source_url"], "title": "Demo audit"}
        self.platform = {
            "name": "Example", "availability": "Available in supported regions",
            "fees": "10% after payment", "payout_threshold": "20 EUR",
            "payout_timing": "Weekly", "source_urls": "https://example.com/fees",
        }

    def test_complete_open_lead_ranks_as_ready(self):
        rows = build_workbench([self.signal], [self.proposal], [self.sample], [self.platform],
                                today=date(2026, 12, 24))
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["readiness_score"], 99)
        self.assertTrue(row["platform_verified"])
        self.assertTrue(row["price_verified"])
        self.assertTrue(row["fee_verified"])
        self.assertFalse(any("не подготовлено" in action for action in row["actions"]))

    def test_missing_components_produce_specific_owner_actions(self):
        rows = build_workbench([self.signal], [], [], [], today=date(2026, 12, 24))
        actions = " ".join(rows[0]["actions"])
        self.assertIn("черновик предложения", actions)
        self.assertIn("демонстрационный образец", actions)
        self.assertIn("комиссии", actions)

    def test_closed_and_stale_leads_are_downgraded(self):
        closed = dict(self.signal, status="closed")
        stale = dict(self.signal, source_url="https://example.com/job/2",
                      posted_date="2026-08-01")
        rows = build_workbench([stale, closed], [], [], [], today=date(2026, 12, 24))
        by_url = {row["signal"]["source_url"]: row for row in rows}
        self.assertEqual(by_url[closed["source_url"]]["readiness_score"], 0)
        self.assertLess(by_url[stale["source_url"]]["readiness_score"], 40)
        self.assertIn("не откликаться", " ".join(by_url[closed["source_url"]]["actions"]))

    def test_unknown_status_caps_readiness_and_requires_manual_check(self):
        unknown = dict(self.signal, status="unknown")
        row = build_workbench([unknown], [self.proposal], [self.sample], [self.platform],
                              today=date(2026, 12, 24))[0]
        self.assertLessEqual(row["readiness_score"], 65)
        self.assertIn("подтвердить", " ".join(row["actions"]))

    def test_report_is_standalone_and_discloses_limits(self):
        rows = build_workbench([self.signal], [], [], [], today=date(2026, 12, 24))
        report = render_workbench(rows)
        self.assertIn("Product page audit", report)
        self.assertIn("не отправляется автоматически", report)


if __name__ == "__main__":
    unittest.main()
