import unittest

from moneyagent.product_review import review_product_files, validate_listing_draft


class ProductReviewTests(unittest.TestCase):
    def test_detects_invalid_json_and_placeholders(self):
        findings = review_product_files([
            {"name": "data.json", "content": "{not json}"},
            {"name": "guide.md", "content": "# Guide\\n\\nTODO: add final instructions here."},
        ])
        self.assertGreaterEqual(sum(item["level"] == "blocker" for item in findings), 2)

    def test_detects_inconsistent_csv_columns(self):
        findings = review_product_files([
            {"name": "table.csv", "content": "a,b\\n1,2\\n3"},
        ])
        self.assertTrue(any("разное число столбцов" in item["message"] for item in findings))

    def test_detects_active_html(self):
        findings = review_product_files([
            {"name": "page.html", "content": "<html><script>alert(1)</script><img src=x onerror=alert(1)></html>"},
        ])
        self.assertGreaterEqual(sum(item["level"] == "blocker" for item in findings), 2)

    def test_validates_listing_and_source_evidence(self):
        listing = {
            "title": "Набор шаблонов",
            "short_description": "Шаблоны для планирования публикаций.",
            "description": "Полное описание состава и способа использования набора.",
            "category": "Цифровые шаблоны",
            "tags": ["планирование", "контент"],
            "price_guidance": "Неизвестно — нет проверенных сопоставимых цен.",
            "platform": "Площадка не выбрана",
            "requirements_checklist": ["Проверить комиссии", "Проверить региональную доступность"],
            "source_urls": ["https://example.com/fees"],
        }
        result = validate_listing_draft(listing, {"https://example.com/fees"})
        self.assertEqual(result["tags"], ["планирование", "контент"])
        with self.assertRaises(ValueError):
            validate_listing_draft(listing, set())


if __name__ == "__main__":
    unittest.main()
