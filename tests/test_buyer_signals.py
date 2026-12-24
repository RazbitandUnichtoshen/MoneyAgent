import unittest

from datetime import date, timedelta

from moneyagent.buyer_signals import validate_buyer_signal, buyer_signal_priority


class BuyerSignalValidationTests(unittest.TestCase):
    def setUp(self):
        self.signal = {
            "title": "Редизайн сайта для малого магазина",
            "platform": "Public project board",
            "buyer_need": "Владелец ищет исполнителя для обновления сайта магазина.",
            "signal_type": "job_post",
            "budget": "Неизвестно",
            "deadline": "Неизвестно",
            "posted_date": "2026-12-24",
            "status": "open",
            "buyer_intent_score": 5,
            "fit_score": 4,
            "confidence": 2,
            "rationale": "Есть конкретная задача от потенциального заказчика, а не реклама услуги.",
            "next_step": "Проверить, открыт ли проект, требования и условия площадки.",
            "source_url": "https://example.com/jobs/123",
        }

    def test_accepts_signal_only_from_fetched_source(self):
        result = validate_buyer_signal(self.signal, {"https://example.com/jobs/123"})
        self.assertEqual(result["source_url"], self.signal["source_url"])
        self.assertEqual(result["buyer_intent_score"], 5)

    def test_rejects_unfetched_url(self):
        with self.assertRaises(ValueError):
            validate_buyer_signal(self.signal, set())

    def test_rejects_invalid_status_scores_and_dates(self):
        for key, value in (("status", "maybe"), ("fit_score", 8), ("confidence", 4), ("posted_date", "yesterday")):
            invalid = dict(self.signal)
            invalid[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_buyer_signal(invalid, {self.signal["source_url"]})

    def test_rejects_unknown_signal_type(self):
        invalid = dict(self.signal)
        invalid["signal_type"] = "spam"
        with self.assertRaises(ValueError):
            validate_buyer_signal(invalid, {self.signal["source_url"]})



    def test_priority_rewards_fresh_open_and_penalizes_stale_or_closed(self):
        today = date(2026, 12, 24)
        base = dict(self.signal, posted_date=today.isoformat(), status="open")
        fresh = buyer_signal_priority(base, today=today)
        stale = buyer_signal_priority(dict(base, posted_date=(today - timedelta(days=120)).isoformat()), today=today)
        closed = buyer_signal_priority(dict(base, status="closed"), today=today)
        self.assertGreater(fresh, stale)
        self.assertEqual(closed, 0)

    def test_priority_is_bounded_and_unknown_dates_are_conservative(self):
        today = date(2026, 12, 24)
        high = buyer_signal_priority(dict(self.signal, buyer_intent_score=5, fit_score=5,
                                          confidence=3, status="open",
                                          posted_date=today.isoformat()), today=today)
        unknown = buyer_signal_priority(dict(self.signal, posted_date="Неизвестно",
                                              status="unknown"), today=today)
        self.assertLessEqual(high, 100)
        self.assertGreaterEqual(unknown, 0)
        self.assertLess(unknown, high)


if __name__ == "__main__":
    unittest.main()
