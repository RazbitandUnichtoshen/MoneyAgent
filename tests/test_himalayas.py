import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from moneyagent.himalayas import HimalayasClient, normalize_job, render_report


def sample_job(**changes):
    item = {
        "guid": "example-company/python-contractor",
        "title": "Python Automation Contractor",
        "companyName": "Example GmbH",
        "companySlug": "example-company",
        "employmentType": "Contractor",
        "locationRestrictions": ["Poland"],
        "timezoneRestrictions": [1, 2, 3],
        "minSalary": 30,
        "maxSalary": 50,
        "currency": "EUR",
        "salaryPeriod": "hourly",
        "pubDate": 1798100000,
        "expiryDate": 1799000000,
        "excerpt": "Automate reporting workflows.",
        "description": "<p>Build a report.</p><script>bad()</script>",
        "applicationLink": "https://himalayas.app/companies/example-company/jobs/python-contractor",
    }
    item.update(changes)
    return item


class FakeHeaders:
    def get_content_type(self): return "application/json"


class FakeResponse:
    def __init__(self, payload):
        self.body = json.dumps(payload).encode()
        self.headers = FakeHeaders()
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def geturl(self): return "https://himalayas.app/jobs/api/search"
    def read(self, size=-1): return self.body[:size]


class FakeOpener:
    def __init__(self, payload):
        self.payload = payload
        self.request = None
    def open(self, request, timeout):
        self.request = request
        return FakeResponse(self.payload)


class HimalayasTests(unittest.TestCase):
    def test_normalizes_contractor_and_sanitizes_description(self):
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            job = normalize_job(sample_job())
        self.assertEqual(job["employment_type"], "Contractor")
        self.assertEqual(job["company"], "Example GmbH")
        self.assertIn("Build a report", job["description"])
        self.assertNotIn("bad()", job["description"])

    def test_rejects_full_time_and_country_mismatch(self):
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            with self.assertRaises(ValueError):
                normalize_job(sample_job(employmentType="Full Time"))
            with self.assertRaises(ValueError):
                normalize_job(sample_job(locationRestrictions=["United States"]))

    def test_search_filters_poland_contract_roles_and_deduplicates(self):
        opener = FakeOpener({"jobs": [sample_job(), sample_job()]})
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            jobs = HimalayasClient(opener=opener).search_contracts(limit=99)
        query = parse_qs(urlparse(opener.request.full_url).query)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(query["country"], ["PL"])
        self.assertEqual(query["employment_type"], ["Contractor,Temporary"])
        self.assertEqual(query["sort"], ["recent"])

    def test_report_mentions_himalayas_and_local_manual_review(self):
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            job = normalize_job(sample_job())
        report = render_report([job])
        self.assertIn("himalayas.app", report)
        self.assertIn("Contractor", report)
        self.assertIn("Перед откликом проверь актуальность", report)


if __name__ == "__main__":
    unittest.main()
