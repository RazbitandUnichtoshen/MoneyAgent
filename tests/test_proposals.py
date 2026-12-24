import unittest
from datetime import date

from moneyagent.proposals import validate_proposal, render_proposal


class ProposalValidationTests(unittest.TestCase):
    def setUp(self):
        self.item = {
            "signal_url": "https://example.com/jobs/1",
            "title": "Offer: product page redesign",
            "scope": "Redesign one product page using supplied brand assets.",
            "deliverables": ["One desktop layout", "One mobile layout"],
            "hours_min": 3, "hours_max": 5,
            "price_amount": 120, "currency": "EUR",
            "pricing_basis": "Two fetched public comparable price pages support this range.",
            "platform_fee_percent": 10,
            "assumptions": "Text and images are supplied by the buyer.",
            "exclusions": "Copywriting and custom photography are excluded.",
            "client_questions": ["Which platform is the shop using?"],
            "proposal_text": "I can prepare the specified layouts after reviewing the assets.",
            "confidence": 2,
            "source_urls": ["https://example.com/prices"],
        }
        self.known = {"https://example.com/jobs/1"}
        self.fetched = {"https://example.com/jobs/1", "https://example.com/prices"}

    def test_valid_proposal_calculates_net_after_known_fee(self):
        result = validate_proposal(self.item, self.known, self.fetched)
        self.assertEqual(result["estimated_net"], 108)
        self.assertEqual(result["hourly_gross_min"], 24)
        self.assertEqual(result["hourly_net_min"], 21.6)
        self.assertEqual(result["checked_date"], date.today().isoformat())
        self.assertIn("Черновик отклика", render_proposal(result))

    def test_price_without_comparable_source_is_rejected(self):
        item = dict(self.item, source_urls=[])
        with self.assertRaises(ValueError):
            validate_proposal(item, self.known, self.fetched)

    def test_unfetched_price_source_is_rejected(self):
        item = dict(self.item, source_urls=["https://example.com/fake-prices"])
        with self.assertRaises(ValueError):
            validate_proposal(item, self.known, self.fetched)

    def test_unknown_price_and_fee_are_allowed_without_sources(self):
        item = dict(self.item, price_amount=None, platform_fee_percent=None,
                    source_urls=[], pricing_basis="Цена неизвестна: нет проверенных сопоставимых цен.")
        result = validate_proposal(item, self.known, self.fetched)
        self.assertIsNone(result["estimated_net"])

    def test_rejects_unlinked_signal_and_invalid_hours(self):
        with self.assertRaises(ValueError):
            validate_proposal(self.item, set(), self.fetched)
        item = dict(self.item, hours_min=8, hours_max=2)
        with self.assertRaises(ValueError):
            validate_proposal(item, self.known, self.fetched)

    def test_rejects_non_finite_economic_inputs(self):
        for key in ("hours_min", "price_amount", "platform_fee_percent"):
            item = dict(self.item, **{key: float("nan")})
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_proposal(item, self.known, self.fetched)

    def test_rejects_unverified_fee(self):
        item = dict(self.item, platform_fee_percent=120)
        with self.assertRaises(ValueError):
            validate_proposal(item, self.known, self.fetched)


if __name__ == "__main__":
    unittest.main()
