import json
from urllib.error import HTTPError
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from moneyagent.openradar import OpenRadarClient, normalize_gig, render_report


def sample_gig(**changes):
    item = {
        "id": "radar-123",
        "type": "gig",
        "title": "Build a small Python automation",
        "text": "Need a script to automate a spreadsheet workflow.",
        "canonicalUrl": "https://client.example/orders/123",
        "score": 82,
        "verdict": "strong",
        "budget": 250,
        "currency": "EUR",
        "paymentPeriod": "fixed",
        "publishedAt": "2026-12-24T08:00:00Z",
        "isRemote": True,
        "workplaceType": "remote",
        "skills": ["Python", "Excel"],
        "sourceRef": {"platform": "Example Board"},
    }
    item.update(changes)
    return item


class FakeHeaders:
    def get_content_type(self):
        return "application/json"


class FakeResponse:
    def __init__(self, payload):
        self.body = json.dumps(payload).encode()
        self.headers = FakeHeaders()

    def __enter__(self): return self
    def __exit__(self, *args): return False
    def geturl(self): return "https://openradar.fun/api/leads"
    def read(self, size=-1): return self.body[:size]


class FakeOpener:
    def __init__(self, payload):
        self.payload = payload
        self.request = None
    def open(self, request, timeout):
        self.request = request
        return FakeResponse(self.payload)


class OpenRadarTests(unittest.TestCase):
    def test_normalizes_only_public_remote_gigs(self):
        with patch("moneyagent.openradar._validate_public_url", side_effect=lambda url: url):
            item = normalize_gig(sample_gig())
        self.assertEqual(item["source_type"], "openradar_gig")
        self.assertEqual(item["platform"], "Example Board")
        self.assertEqual(item["budget"], 250)
        self.assertEqual(item["url"], "https://client.example/orders/123")

    def test_rejects_jobs_non_remote_and_private_urls(self):
        with patch("moneyagent.openradar._validate_public_url", side_effect=lambda url: url):
            with self.assertRaises(ValueError):
                normalize_gig(sample_gig(type="job"))
            with self.assertRaises(ValueError):
                normalize_gig(sample_gig(isRemote=False, workplaceType="onsite"))
        with patch("moneyagent.openradar._validate_public_url", side_effect=ValueError("private")):
            with self.assertRaises(ValueError):
                normalize_gig(sample_gig(canonicalUrl="http://127.0.0.1/x"))

    def test_rejects_low_quality_score_even_if_api_returns_it(self):
        with patch("moneyagent.openradar._validate_public_url", side_effect=lambda url: url):
            with self.assertRaises(ValueError):
                normalize_gig(sample_gig(score=20))

    def test_verify_gig_requires_live_gate_and_refreshes_current_card(self):
        payload = sample_gig(gates=[{"name": "live", "pass": True, "note": "Source still lists it"}])
        opener = FakeOpener(payload)
        with patch("moneyagent.openradar._validate_public_url", side_effect=lambda url: url):
            result = OpenRadarClient(opener=opener).verify_gig(
                "radar-123", expected_url="https://client.example/orders/123"
            )
        self.assertEqual(result["status"], "active")
        self.assertEqual(result["item"]["title"], payload["title"])
        self.assertTrue(urlparse(opener.request.full_url).path.endswith("/radar-123"))

    def test_verify_gig_marks_explicit_failed_live_gate_closed(self):
        payload = sample_gig(gates=[{"name": "live", "pass": False, "note": "Source removed it"}])
        with patch("moneyagent.openradar._validate_public_url", side_effect=lambda url: url):
            result = OpenRadarClient(opener=FakeOpener(payload)).verify_gig("radar-123")
        self.assertEqual(result["status"], "closed")
        self.assertIsNone(result["item"])

    def test_verify_gig_does_not_guess_when_live_gate_is_missing(self):
        with patch("moneyagent.openradar._validate_public_url", side_effect=lambda url: url):
            result = OpenRadarClient(opener=FakeOpener(sample_gig())).verify_gig("radar-123")
        self.assertEqual(result["status"], "unknown")

    def test_verify_gig_treats_404_as_not_found_not_proven_closed(self):
        class MissingOpener:
            def open(self, request, timeout):
                raise HTTPError(request.full_url, 404, "Not found", {}, None)
        with patch("moneyagent.openradar._validate_public_url", side_effect=lambda url: url):
            result = OpenRadarClient(opener=MissingOpener()).verify_gig("radar-123")
        self.assertEqual(result["status"], "not_found")
        self.assertIn("недоступна", result["note"])

    def test_search_uses_gig_remote_quality_filters_and_deduplicates(self):
        opener = FakeOpener([sample_gig(), sample_gig(), sample_gig(type="job")])
        with patch("moneyagent.openradar._validate_public_url", side_effect=lambda url: url):
            rows = OpenRadarClient(opener=opener).search_gigs(99)
        query = parse_qs(urlparse(opener.request.full_url).query)
        self.assertEqual(len(rows), 1)
        self.assertEqual(query["type"], ["gig"])
        self.assertEqual(query["workplace"], ["remote"])
        self.assertEqual(query["min_score"], ["45"])
        self.assertEqual(query["limit"], ["30"])
        self.assertIn("mlm", query["exclude_flags"][0])

    def test_report_attributes_openradar_and_discloses_guest_limits(self):
        with patch("moneyagent.openradar._validate_public_url", side_effect=lambda url: url):
            item = normalize_gig(sample_gig())
        report = render_report([item])
        self.assertIn("CC BY 4.0", report)
        self.assertIn("без контактных данных", report)
        self.assertIn("Build a small Python automation", report)


if __name__ == "__main__":
    unittest.main()
