import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from urllib.error import HTTPError
from email.message import Message
from moneyagent.makefun import MakeFunClient, normalize_competition, render_report

NOW = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)

def sample(**changes):
    item = {
        "id": "competition-1", "slug": "python-automation-1", "title": "Python automation challenge",
        "status": "open", "visibility": "public", "demo": False, "resultsOut": False,
        "deadline": "2027-01-10T00:00:00Z", "publishedAt": "2026-12-28T10:00:00Z",
        "potUsd": "250.00", "paidPlaces": 5, "entryFeeUsd": "0.00", "entryFeesUsd": "0.00",
        "category": "Code", "skills": ["Python"], "description": "Build automation.",
        "escrowLifecycle": {"state": "open", "settled": False, "rewardOwed": True},
        "escrowLock": {"amount_base_units": "250000000", "held_base_units": "250000000"},
        "sponsor": {"name": "Example"},
    }
    item.update(changes)
    return item

class Headers:
    def get_content_type(self): return "application/json"
class Response:
    def __init__(self, payload): self.body, self.headers = json.dumps(payload).encode(), Headers()
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def geturl(self): return "https://make.fun/api/competitions?status=open"
    def read(self, size=-1): return self.body[:size]
class Opener:
    def __init__(self, payload): self.payload, self.request, self.timeout = payload, None, None
    def open(self, request, timeout):
        self.request, self.timeout = request, timeout
        return Response(self.payload)

class MakeFunTests(unittest.TestCase):
    def test_requires_future_public_funded_open_competition(self):
        row = normalize_competition(sample(entryFeeUsd="1.00", entryFeesUsd="1.50"), now=NOW)
        self.assertEqual(row["entry_fee_usd"], "1.00")
        self.assertEqual(row["entry_fees_total_usd"], "1.50")
        row = normalize_competition(sample(), now=NOW)
        self.assertEqual(row["pot_usd"], "250.00")
        self.assertEqual(row["url"], "https://make.fun/bounty/python-automation-1")
        self.assertEqual(row["held_base_units"], "250000000")

    def test_classifies_zero_entry_fee_as_free(self):
        row = normalize_competition(sample(entryFeeUsd="0.00"), now=NOW)
        self.assertEqual(row["entry_fee_status"], "free")
        self.assertEqual(row["entry_fee_usd"], "0.00")

    def test_classifies_positive_entry_fee_as_paid(self):
        row = normalize_competition(sample(entryFeeUsd="1.25"), now=NOW)
        self.assertEqual(row["entry_fee_status"], "paid")
        self.assertEqual(row["entry_fee_usd"], "1.25")

    def test_unknown_or_invalid_entry_fee_is_not_assumed_free(self):
        for value in (None, "not-a-number", "-1", "NaN", "Infinity", True):
            with self.subTest(value=value):
                row = normalize_competition(sample(entryFeeUsd=value), now=NOW)
                self.assertEqual(row["entry_fee_status"], "unknown")
                self.assertEqual(row["entry_fee_usd"], "unknown")

    def test_escrow_may_grow_above_initial_lock_from_entry_fees(self):
        item = sample(escrowLock={"amount_base_units": "5000000", "held_base_units": "6500000"})
        self.assertEqual(normalize_competition(item, now=NOW)["held_base_units"], "6500000")

    def test_reward_owed_false_does_not_override_open_funded_escrow(self):
        item = sample(escrowLifecycle={"state": "open", "settled": False, "rewardOwed": False})
        self.assertEqual(normalize_competition(item, now=NOW)["escrow_state"], "open")

    def test_rejects_stale_results_demo_and_unfunded_escrow(self):
        cases = [
            ({"deadline": "2026-12-28T00:00:00Z"}, "deadline_expired"),
            ({"resultsOut": True}, "results_already_published"),
            ({"demo": True}, "demo_competition"),
            ({"escrowLock": {"amount_base_units": "100", "held_base_units": "0"}}, "escrow_funding_unverified"),
            ({"escrowLifecycle": {"state": "closed"}}, "escrow_not_open"),
        ]
        for changes, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                normalize_competition(sample(**changes), now=NOW)

    def test_search_is_bounded_anonymous_get_and_reports_rejections(self):
        opener = Opener({"items": [sample(), sample(), sample(deadline="2026-01-01T00:00:00Z")]})
        with patch("moneyagent.makefun._validate_public_url", side_effect=lambda url: url):
            client = MakeFunClient(opener=opener, clock=lambda: NOW)
            rows = client.search(99)
        query = parse_qs(urlparse(opener.request.full_url).query)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(client.rejected), 1)
        self.assertEqual(query["status"], ["open"])
        self.assertEqual(query["demo"], ["exclude"])
        self.assertEqual(query["limit"], ["30"])
        self.assertEqual(opener.request.get_method(), "GET")
        self.assertLessEqual(opener.timeout, 30)

    def test_rate_limit_error_preserves_retry_after_without_retrying(self):
        headers = Message()
        headers["Retry-After"] = "37"

        class LimitedOpener:
            def open(self, request, timeout):
                raise HTTPError(request.full_url, 429, "Too Many Requests", headers, None)

        with patch("moneyagent.makefun._validate_public_url", side_effect=lambda url: url):
            client = MakeFunClient(opener=LimitedOpener(), clock=lambda: NOW)
            with self.assertRaisesRegex(RuntimeError, "retry after 37 seconds"):
                client.search()

    def test_report_explains_competition_risk_and_read_only_boundary(self):
        report = render_report([normalize_competition(sample(), now=NOW)], [{"title": "Old", "reason": "deadline_expired"}])
        self.assertIn("не гарантированная оплата", report)
        self.assertIn("deadline_expired", report)
        self.assertIn("кошелёк не создавался", report)

if __name__ == "__main__":
    unittest.main()
