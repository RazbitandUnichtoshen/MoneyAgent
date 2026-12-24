import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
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
    def test_rejects_timezone_restrictions_without_poland_standard_offset(self):
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            with self.assertRaises(ValueError):
                normalize_job(sample_job(timezoneRestrictions=[-5, 2]))
            worldwide = normalize_job(sample_job(timezoneRestrictions=[]))
        self.assertEqual(worldwide["timezone_restrictions"], [])

    def test_rejects_malformed_country_and_timezone_restrictions(self):
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            with self.assertRaises(ValueError):
                normalize_job(sample_job(locationRestrictions=None))
            with self.assertRaises(ValueError):
                normalize_job(sample_job(timezoneRestrictions=None))

    def test_normalizes_expiry_date_to_utc_iso(self):
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            job = normalize_job(sample_job())
        self.assertTrue(job["expiry_date"].endswith("+00:00"))

    def test_verify_job_uses_documented_single_job_api_and_refreshes_record(self):
        payload = {"job": sample_job(description="<p>Fresh description</p>")}
        opener = FakeOpener(payload)
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            result = HimalayasClient(opener=opener).verify_job(normalize_job(sample_job()))
        self.assertEqual(result["status"], "open")
        self.assertIn("Fresh description", result["job"]["description"])
        self.assertIn("/jobs/api/companies/example-company/jobs/python-contractor",
                      opener.request.full_url)

    def test_verify_job_marks_http_410_closed(self):
        class ClosedOpener:
            def open(self, request, timeout):
                raise HTTPError(request.full_url, 410, "Gone", {}, None)
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            result = HimalayasClient(opener=ClosedOpener()).verify_job(normalize_job(sample_job()))
        self.assertEqual(result["status"], "closed")

    def test_verify_job_treats_http_404_as_not_found(self):
        class MissingOpener:
            def open(self, request, timeout):
                raise HTTPError(request.full_url, 404, "Not found", {}, None)
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            result = HimalayasClient(opener=MissingOpener()).verify_job(normalize_job(sample_job()))
        self.assertEqual(result["status"], "not_found")

    def test_verify_job_rejects_non_himalayas_links(self):
        job = normalize_job(sample_job())
        job["url"] = "https://evil.example/companies/example-company/jobs/python-contractor"
        with patch("moneyagent.himalayas._validate_public_url", side_effect=lambda url: url):
            with self.assertRaises(ValueError):
                HimalayasClient(opener=FakeOpener({"job": sample_job()})).verify_job(job)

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
