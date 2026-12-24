import unittest

from moneyagent.product_demand import validate_product_demand


class ProductDemandTests(unittest.TestCase):
    def setUp(self):
        self.signals = [
            {
                "source_url": "https://buyer.example/request/1",
                "title": "Need a spreadsheet template",
                "platform": "Board A",
                "buyer_need": "A reusable inventory spreadsheet",
                "budget": "€50",
                "posted_date": "2026-12-20",
                "status": "open",
                "buyer_intent_score": 4,
                "fit_score": 4,
                "confidence": 2,
            },
            {
                "source_url": "https://buyer.example/request/2",
                "title": "Need stock tracking sheet",
                "platform": "Board B",
                "buyer_need": "A stock tracking spreadsheet",
                "budget": "Unknown",
                "posted_date": "2026-12-21",
                "status": "open",
                "buyer_intent_score": 3,
                "fit_score": 4,
                "confidence": 1,
            },
        ]

    def test_accepts_two_independent_open_demand_signals(self):
        result = validate_product_demand(
            [row["source_url"] for row in self.signals], self.signals
        )
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["budget"], "€50")

    def test_requires_two_distinct_urls(self):
        with self.assertRaises(ValueError):
            validate_product_demand([self.signals[0]["source_url"]], self.signals)
        with self.assertRaises(ValueError):
            validate_product_demand(
                [self.signals[0]["source_url"], self.signals[0]["source_url"]],
                self.signals,
            )

    def test_rejects_unknown_or_closed_signal(self):
        with self.assertRaises(ValueError):
            validate_product_demand(
                [self.signals[0]["source_url"], "https://unknown.example/1"],
                self.signals,
            )
        closed = [dict(row) for row in self.signals]
        closed[1]["status"] = "closed"
        with self.assertRaises(ValueError):
            validate_product_demand(
                [row["source_url"] for row in closed], closed
            )

    def test_rejects_weak_or_unconfirmed_signal(self):
        weak = [dict(row) for row in self.signals]
        weak[1]["buyer_intent_score"] = 2
        with self.assertRaises(ValueError):
            validate_product_demand([row["source_url"] for row in weak], weak)
        weak[1]["buyer_intent_score"] = 3
        weak[1]["confidence"] = 0
        with self.assertRaises(ValueError):
            validate_product_demand([row["source_url"] for row in weak], weak)


if __name__ == "__main__":
    unittest.main()
