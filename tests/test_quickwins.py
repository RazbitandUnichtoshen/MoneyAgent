import unittest
from moneyagent.quickwins import ROUTES, rank_routes, render_quickwins, score_route
class QuickWinsTests(unittest.TestCase):
    def test_routes_have_sources_and_requirements(self):
        for route in ROUTES:
            self.assertTrue(route["url"].startswith("https://"))
            self.assertTrue(route["requirements"])
            self.assertTrue(route["payout"])
            self.assertTrue(route["risk"])
    def test_score_is_bounded_and_deterministic(self):
        for route in ROUTES:
            self.assertGreaterEqual(score_route(route), 0)
            self.assertLessEqual(score_route(route), 100)
            self.assertEqual(score_route(route), score_route(route))
    def test_ranked_descending(self):
        rows = rank_routes()
        self.assertEqual(rows, sorted(rows, key=lambda x: (x["score"], x["time_score"], x["payout_score"]), reverse=True))
        self.assertEqual(len(rows), len(ROUTES))
    def test_report_contains_caveats_and_all_routes(self):
        report = render_quickwins()
        self.assertIn("не прогноз дохода", report)
        for route in ROUTES:
            self.assertIn(route["name"], report)
            self.assertIn(route["url"], report)
if __name__ == "__main__":
    unittest.main()