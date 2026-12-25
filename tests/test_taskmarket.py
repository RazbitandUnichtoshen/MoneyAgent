import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from moneyagent.taskmarket import TaskmarketClient, normalize_task, render_report


def sample(**changes):
    item = {
        "id": "0x" + "a" * 64, "description": "Write a parser with tests",
        "mode": "bounty", "status": "open", "chainId": 4217, "reward": "12500000",
        "netReward": "12500000", "platformFeeBps": 0, "submissionCount": 2,
        "submissionVisibility": "winner_only", "tags": ["python"],
    }
    item.update(changes)
    return item


class Headers:
    def get_content_type(self):
        return "application/json"


class Response:
    def __init__(self, payload):
        self.body = json.dumps(payload).encode()
        self.headers = Headers()
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def geturl(self):
        return "https://api.taskmarket.dev/api/tasks"
    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]


class Opener:
    def __init__(self, payload):
        self.payload = payload
    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        return Response(self.payload)


class TaskmarketTests(unittest.TestCase):
    def test_six_decimal_reward_and_unknown_net(self):
        row = normalize_task(sample(netReward=None, platformFeeBps=None))
        self.assertEqual(row["reward"], "12.5")
        self.assertEqual(row["currency"], "OUSD")
        self.assertIsNone(row["net_reward"])
        self.assertIsNone(row["platform_fee_bps"])

    def test_rejects_closed_and_invalid_ids(self):
        with self.assertRaises(ValueError):
            normalize_task(sample(status="completed"))
        with self.assertRaises(ValueError):
            normalize_task(sample(mode="claim"))
        with self.assertRaises(ValueError):
            normalize_task(sample(id="bad"))

    def test_bounded_read_only_bounty_query(self):
        opener = Opener({"tasks": [sample()]})
        with patch("moneyagent.taskmarket._validate_public_url", side_effect=lambda url: url):
            rows = TaskmarketClient(opener=opener).search(99)
        query = parse_qs(urlparse(opener.request.full_url).query)
        self.assertEqual(len(rows), 1)
        self.assertEqual(query["status"], ["open"])
        self.assertEqual(query["mode"], ["bounty"])
        self.assertEqual(query["limit"], ["30"])
        self.assertEqual(opener.request.get_method(), "GET")

    def test_deduplicates_and_skips_malformed_records(self):
        opener = Opener({"tasks": [sample(), sample(), {"id": "bad"}]})
        with patch("moneyagent.taskmarket._validate_public_url", side_effect=lambda url: url):
            rows = TaskmarketClient(opener=opener).search()
        self.assertEqual(len(rows), 1)

    def test_report_does_not_invent_net_reward(self):
        report = render_report([normalize_task(sample(netReward=None))])
        self.assertIn("Чистая награда API: неизвестна", report)
        self.assertIn("Вероятность победы и стоимость выполнения не оценивались", report)


if __name__ == "__main__":
    unittest.main()
