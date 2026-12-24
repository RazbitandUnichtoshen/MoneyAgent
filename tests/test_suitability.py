import tempfile
import unittest
from pathlib import Path

from moneyagent.suitability import (
    DEFAULT_PROFILE, load_profile, save_profile, score_candidate, render_profile,
)


class SuitabilityTests(unittest.TestCase):
    def test_default_profile_uses_only_known_basics(self):
        self.assertEqual(DEFAULT_PROFILE["country"], "Poland")
        self.assertEqual(DEFAULT_PROFILE["smartphone"], True)
        self.assertEqual(DEFAULT_PROFILE["computer"], True)
        self.assertIsNone(DEFAULT_PROFILE["age_18_plus"])
        self.assertEqual(DEFAULT_PROFILE["english_level"], "unknown")

    def test_profile_round_trip_and_partial_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "user_profile.json"
            profile = save_profile(path, {"english_level": "advanced", "hours_per_week": 12,
                                          "payout_methods": ["PayPal", "Wise"]})
            profile = save_profile(path, {"age_18_plus": True})
            self.assertEqual(profile["english_level"], "advanced")
            self.assertEqual(profile["hours_per_week"], 12)
            self.assertEqual(profile["payout_methods"], ["paypal", "wise"])
            self.assertTrue(load_profile(path)["age_18_plus"])

    def test_profile_can_explicitly_clear_optional_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            save_profile(path, {"age_18_plus": True, "hours_per_week": 12, "local_years": 5})
            profile = save_profile(path, {}, clear_fields=("age_18_plus", "hours_per_week", "local_years"))
            self.assertIsNone(profile["age_18_plus"])
            self.assertIsNone(profile["hours_per_week"])
            self.assertIsNone(profile["local_years"])

    def test_profile_rejects_impossible_hours_and_local_years(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            with self.assertRaises(ValueError):
                save_profile(path, {"hours_per_week": 200})
            with self.assertRaises(ValueError):
                save_profile(path, {"local_years": -1})

    def test_known_mismatch_is_visible_and_fit_score_zero(self):
        candidate = {
            "status": "possibly_open", "pay": "PLN 50/hour", "opportunity_type": "contract_role",
            "profile_requirements": {"country": "Poland", "english_min": "intermediate"},
            "payout_timing": "Weekly",
        }
        profile = dict(DEFAULT_PROFILE, english_level="basic")
        scored = score_candidate(candidate, profile)
        self.assertEqual(scored["fit_score"], 50)
        self.assertTrue(scored["known_mismatch"])
        self.assertEqual(scored["first_payment_score"], 0)
        self.assertEqual(scored["profile_coverage"], 40)

    def test_unknown_requirements_are_not_counted_as_matches(self):
        candidate = {
            "status": "candidate", "pay": "Не указана", "opportunity_type": "contract_role",
            "profile_requirements": {"age_18_plus": True, "english_min": "intermediate",
                                     "hours_per_week_min": 10},
        }
        scored = score_candidate(candidate, dict(DEFAULT_PROFILE))
        self.assertIsNone(scored["fit_score"])
        self.assertEqual(scored["profile_coverage"], 0)
        self.assertEqual(scored["first_payment_score"], 13)
        self.assertTrue(any("не указано" in item for item in scored["score_explanation"]))

    def test_first_payment_score_prefers_direct_task_with_known_fast_payout(self):
        base = {"profile_requirements": {"country": "Poland"}, "status": "possibly_open"}
        direct = score_candidate(dict(base, pay="Paid per approved task", opportunity_type="microtask",
                                      payout_timing="Within 3 working days after request"),
                                 dict(DEFAULT_PROFILE))
        pool = score_candidate(dict(base, pay="PLN 44-95/hour", opportunity_type="talent_pool_application",
                                     status="applications_open_not_work_guaranteed",
                                     payout_timing="After approved work"),
                               dict(DEFAULT_PROFILE))
        self.assertEqual(direct["first_payment_score"], 100)
        self.assertEqual(pool["first_payment_score"], 73)
        self.assertGreater(direct["first_payment_score"], pool["first_payment_score"])

    def test_profile_report_does_not_expose_extra_data(self):
        rendered = render_profile(dict(DEFAULT_PROFILE))
        self.assertIn("Страна: Poland", rendered)
        self.assertIn("Английский: unknown", rendered)
        self.assertIn("не указано", rendered)


if __name__ == "__main__":
    unittest.main()
