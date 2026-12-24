import unittest

from moneyagent.platforms import validate_platform


class PlatformValidationTests(unittest.TestCase):
    def valid_item(self):
        return {
            "name": "Example Platform",
            "url": "https://example.com",
            "availability": "Доступность не подтверждена",
            "registration": "Регистрация нужна",
            "fees": "Комиссия неизвестна",
            "payout_threshold": "Неизвестно",
            "payout_timing": "Неизвестно",
            "restrictions": "Проверить правила",
            "source_urls": ["https://example.com/fees"],
            "checked_date": "2026-12-24",
        }

    def test_valid_platform_is_normalized(self):
        item = validate_platform(self.valid_item())
        self.assertEqual(item["name"], "Example Platform")
        self.assertEqual(item["source_urls"], ["https://example.com/fees"])

    def test_rejects_missing_evidence(self):
        item = self.valid_item()
        item["source_urls"] = []
        with self.assertRaises(ValueError):
            validate_platform(item)

    def test_rejects_non_http_platform_url(self):
        item = self.valid_item()
        item["url"] = "file:///etc/passwd"
        with self.assertRaises(ValueError):
            validate_platform(item)

    def test_rejects_invalid_checked_date(self):
        item = self.valid_item()
        item["checked_date"] = "yesterday"
        with self.assertRaises(ValueError):
            validate_platform(item)

    def test_unknown_terms_are_allowed_but_not_empty(self):
        item = self.valid_item()
        item["fees"] = "Неизвестно"
        self.assertEqual(validate_platform(item)["fees"], "Неизвестно")
        item["fees"] = ""
        with self.assertRaises(ValueError):
            validate_platform(item)


if __name__ == "__main__":
    unittest.main()
