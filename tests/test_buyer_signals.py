import unittest

from moneyagent.buyer_signals import validate_buyer_signal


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


if __name__ == "__main__":
    unittest.main()
