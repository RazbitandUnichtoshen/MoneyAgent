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

    def test_report_discloses_search_limitations(self):
        report = render_candidates([])
        self.assertIn("не подтверждение доступности", report)
        self.assertIn("JavaScript", report)

if __name__ == "__main__":
    unittest.main()
