import unittest
from moneyagent.task_hunt import normalize_candidate, render_candidates

class TaskHuntTests(unittest.TestCase):
    def test_accepts_only_allowlisted_https_task_pages(self):
        row = normalize_candidate({"title":"Open task","url":"https://www.utest.com/projects/abc","snippet":"Ongoing project"})
        self.assertEqual(row["platform"], "uTest")
        self.assertEqual(row["status"], "possibly_open")
        self.assertIsNone(normalize_candidate({"title":"bad","url":"https://evil.example/task"}))
        self.assertIsNone(normalize_candidate({"title":"bad","url":"http://utest.com/projects/1"}))
        self.assertIsNone(normalize_candidate({"title":"wrong source","url":"https://www.oneforma.com/projects/"}))

    def test_marks_archived_listings_closed(self):
        row = normalize_candidate({"title":"Archived test","url":"https://utest.com/projects/abc","snippet":"No longer recruiting"})
        self.assertEqual(row["status"], "closed")

    def test_never_invents_pay_or_deadline(self):
        row = normalize_candidate({"title":"Task","url":"https://adwadatasolutions.com/contribute/poland","snippet":"Open"})
        self.assertEqual(row["pay"], "Не указана в доступном публичном фрагменте")
        self.assertEqual(row["deadline"], "Неизвестно")

    def test_adwa_individual_page_requires_poland_in_eligibility_block(self):
        class FakeResearch:
            def __init__(self, html): self.html = html
            def _get(self, url): return self.html
            def research(self, query, limit=3): return []
        from moneyagent.task_hunt import discover_task_candidates
        html = "<h1>Record short selfie videos in English</h1><h2>Open to people living in</h2><li>Poland</li><h2>How to start</h2><p>Paid per approved task</p>"
        rows = discover_task_candidates(FakeResearch(html))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["platform"], "Adwa")
        self.assertIn("exact amount not public", rows[0]["pay"])
        self.assertEqual(rows[0]["profile_requirements"]["country"], "Poland")
        self.assertEqual(rows[0]["payout_timing"].startswith("Within 3 working days"), True)
        denied = discover_task_candidates(FakeResearch("<h2>Open to people living in</h2><li>Kenya</li><h2>How to start</h2>"))
        self.assertEqual(denied, [])

    def test_additional_sources_require_page_evidence(self):
        from moneyagent.task_hunt import _discover_additional_pages
        class FakeResearch:
            pages = {
                "https://www.oneforma.com/projects/": "<h1>30 Open Projects</h1><p>Delivery Text Message Collection available in Poland</p><p>Local Maps Search Evaluator Poland 10 hr per week paid per hour</p>",
                "https://freelancer.ypai.ai/jobs/openings/data-contributor-pl": "<h1>Data Collection Contributor</h1><p>Applications open Remote Poland PLN 44-95 per hour Paid after approved work</p>",
                "https://jobs.lever.co/rws/9af75c17-9cfc-47db-9d4e-317235ef5a61": "<h1>Search Engine Evaluator - Polish (Poland)</h1><p>Gmail 11 USD per hour 5 hours per week</p>",
            }
            def _get(self, url): return self.pages[url]
        rows = _discover_additional_pages(FakeResearch())
        self.assertEqual(len(rows), 4)
        self.assertIn("talent_pool_application", [row["opportunity_type"] for row in rows])
        self.assertIn("contract_role", [row["opportunity_type"] for row in rows])
        yp = next(row for row in rows if row["platform"] == "YPAI")
        self.assertIn("not guaranteed", yp["requirements"])
        self.assertIn("Poland", yp["region"])
        rws = next(row for row in rows if row["platform"] == "RWS TrainAI")
        self.assertEqual(rws["profile_requirements"]["english_min"], "intermediate")
        maps = next(row for row in rows if row["title"] == "Local Maps Search Evaluator")
        self.assertEqual(maps["profile_requirements"]["local_years_min"], 5)

    def test_additional_sources_do_not_infer_when_country_or_pay_missing(self):
        from moneyagent.task_hunt import _discover_additional_pages
        class FakeResearch:
            def _get(self, url):
                if "oneforma" in url:
                    return "<h1>30 Open Projects</h1><p>Delivery Text Message Collection</p>"
                if "ypai" in url:
                    return "<p>Applications open Remote Poland Paid after approved work</p>"
                return "<p>Search Engine Evaluator - Polish (Poland) Gmail</p>"
        self.assertEqual(_discover_additional_pages(FakeResearch()), [])

    def test_report_discloses_search_limitations(self):
        report = render_candidates([])
        self.assertIn("не подтверждение доступности", report)
        self.assertIn("JavaScript", report)

if __name__ == "__main__":
    unittest.main()
