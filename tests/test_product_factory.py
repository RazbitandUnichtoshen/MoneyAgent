import tempfile
import unittest
from pathlib import Path

from moneyagent.product_factory import build_product, validate_product_files


class ProductFactoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_builds_reviewable_product_bundle(self):
        demand = [{
            "title": "Need a calendar template", "platform": "Board A",
            "buyer_need": "Reusable calendar", "budget": "€20",
            "posted_date": "2026-12-20", "buyer_intent_score": 4,
            "fit_score": 4, "source_url": "https://buyer.example/request/1",
        }]
        result = build_product(self.root, 7, "20261224-120000", "Шаблоны контента", [
            {"name": "README.md", "content": "# Набор шаблонов\n\nОписание продукта."},
            {"name": "calendar.csv", "content": "date,topic\n2027-01-01,Example"},
        ], demand_evidence=demand)
        folder = self.root / result["path"]
        self.assertEqual(result["file_count"], 2)
        self.assertTrue((folder / "README.md").exists())
        self.assertTrue((folder / "calendar.csv").exists())
        self.assertTrue((folder / "PRODUCT_INFO.md").exists())
        self.assertTrue((folder / "DEMAND_EVIDENCE.md").exists())
        self.assertIn("buyer.example/request/1", (folder / "DEMAND_EVIDENCE.md").read_text(encoding="utf-8"))
        self.assertTrue((folder / "QUALITY_REPORT.md").exists())
        self.assertIn("не публиковалось", (folder / "PRODUCT_INFO.md").read_text(encoding="utf-8"))

    def test_rejects_path_traversal_and_nested_paths(self):
        for name in ("../escape.txt", "folder/file.md", "C:escape.txt"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_product_files([{"name": name, "content": "text"}])

    def test_rejects_duplicate_names_case_insensitively(self):
        with self.assertRaises(ValueError):
            validate_product_files([
                {"name": "Guide.md", "content": "one"},
                {"name": "guide.MD", "content": "two"},
            ])

    def test_rejects_unsupported_or_empty_files(self):
        for item in (
            {"name": "run.py", "content": "print('x')"},
            {"name": "empty.txt", "content": "  "},
        ):
            with self.subTest(item=item), self.assertRaises(ValueError):
                validate_product_files([item])

    def test_enforces_file_count_and_size_limits(self):
        with self.assertRaises(ValueError):
            validate_product_files([])
        with self.assertRaises(ValueError):
            validate_product_files([{"name": "large.txt", "content": "x" * 30001}])
        with self.assertRaises(ValueError):
            validate_product_files([
                {"name": f"{index}.txt", "content": "x" * 9000}
                for index in range(12)
            ])

    def test_does_not_overwrite_existing_bundle(self):
        args = (self.root, 1, "same-stamp", "Product", [{"name": "a.txt", "content": "body"}])
        build_product(*args)
        with self.assertRaises(FileExistsError):
            build_product(*args)


if __name__ == "__main__":
    unittest.main()
