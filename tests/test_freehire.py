import io
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from moneyagent.freehire import FreeHireClient, normalize_job, render_report


def sample_job(**changes):
    item = {
        "public_slug": "remote-python-contract-123",
        "title": "Python Automation Contractor",
        "company": "Example GmbH",
        "location": "Remote",
        "employment_type": "freelance,contract",
        "regions": ["eu"],
        "countries": ["DE", "PL"],
        "posted_at": "2026-12-24T08:00:00Z",
        "last_seen_at": "2026-12-24T09:00:00Z",
        "salary": {"min": 30, "max": 50, "currency": "EUR", "period": "hour"},
        "description": "Automate a reporting workflow.",
        "source": "Example ATS",
        "reality": "fresh",
    }
    item.update(changes)
    return item


class FakeHeaders:
    def get_content_type(self):
        return "application/json"


class FakeResponse:
    def __init__(self, payload):
        self.body = json.dumps(payload).encode("utf-8")
        self.headers = FakeHeaders()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def geturl(self):
        return "https://freehire.me/api/v1/jobs/search"

    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]


class FakeOpener:
    def __init__(self, payload):
        self.payload = payload
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        return FakeResponse(self.payload)


class FreeHireTests(unittest.TestCase):
    def test_normalizes_public_job_card_and_constructs_safe_card_url(self):
        job = normalize_job(sample_job())
        self.assertEqual(job["employment_type"], ["contract", "freelance"])
        self.assertEqual(job["url"], "https://freehire.me/jobs/remote-python-contract-123")
        self.assertEqual(job["salary"]["currency"], "EUR")
        self.assertEqual(job["status"], "open")

    def test_rejects_bad_slug_and_non_freelance_employment(self):
        with self.assertRaises(ValueError):
            normalize_job(sample_job(public_slug="../private"))
        with self.assertRaises(ValueError):
            normalize_job(sample_job(employment_type="full_time"))

    def test_search_uses_bounded_remote_eu_freelance_contract_filters(self):
        opener = FakeOpener({"data": [sample_job()], "meta": {"total": 1}})
        with patch("moneyagent.freehire._validate_public_url", side_effect=lambda url: url):
            jobs = FreeHireClient(opener=opener).search(limit=99)
        query = parse_qs(urlparse(opener.request.full_url).query)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(query["work_mode"], ["remote"])
        self.assertEqual(query["employment_type"], ["freelance,contract"])
        self.assertEqual(query["regions"], ["eu"])
        self.assertEqual(query["open_within_days"], ["30"])
        self.assertEqual(query["limit"], ["30"])
        self.assertEqual(query["sort"], ["posted_at"])
        self.assertLessEqual(opener.timeout, 30)

    def test_rejects_ignored_filters_instead_of_trusting_broad_results(self):
        opener = FakeOpener({
            "data": [sample_job()],
            "meta": {"ignored_params": [{"param": "employment_type"}]},
        })
        with patch("moneyagent.freehire._validate_public_url", side_effect=lambda url: url):
            with self.assertRaisesRegex(ValueError, "employment_type"):
                FreeHireClient(opener=opener).search()

    def test_deduplicates_jobs_and_skips_malformed_records(self):
        opener = FakeOpener({
            "data": [sample_job(), sample_job(), {"title": "No slug"}],
            "meta": {},
        })
        with patch("moneyagent.freehire._validate_public_url", side_effect=lambda url: url):
            jobs = FreeHireClient(opener=opener).search()
        self.assertEqual(len(jobs), 1)

    def test_report_distinguishes_vacancies_from_buyer_orders(self):
        report = render_report([normalize_job(sample_job())])
        self.assertIn("не обязательно разовые заказы клиентов", report)
        self.assertIn("Python Automation Contractor", report)
        self.assertIn("не отправлял отклики", report)


if __name__ == "__main__":
    unittest.main()
