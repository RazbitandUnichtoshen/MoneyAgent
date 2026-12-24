import unittest
from moneyagent.task_hunt import normalize_candidate, render_candidates

class TaskHuntTests(unittest.TestCase):
    def test_accepts_only_allowlisted_https_task_pages(self):
        row = normalize_candidate({"title":"Open task","url":"https://www.utest.com/projects/abc","snippet":"Ongoing project"})
        self.assertEqual(row["platform"], "uTest")
        self.assertEqual(row["status"], "possibly_open")
        self.assertIsNone(normalize_candidate({"title":"bad","url":"https://evil.example/task"}))
        self.assertIsNone(normalize_candidate({"title":"bad","url":"http://utest.com/projects/1"}))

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
        denied = discover_task_candidates(FakeResearch("<h2>Open to people living in</h2><li>Kenya</li><h2>How to start</h2>"))
        self.assertEqual(denied, [])

    def test_report_discloses_search_limitations(self):
        report = render_candidates([])
        self.assertIn("не подтверждение доступности", report)
        self.assertIn("JavaScript", report)

if __name__ == "__main__":
    unittest.main()
