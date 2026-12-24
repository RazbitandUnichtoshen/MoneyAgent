import tempfile
import unittest
from pathlib import Path
from moneyagent.store import Store

class TaskCandidateStoreTests(unittest.TestCase):
    def test_candidates_upsert_and_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "db.sqlite")
            store.initialize()
            item = {"platform":"Adwa","title":"Record a video","url":"https://adwadatasolutions.com/contribute/poland","status":"possibly_open"}
            self.assertEqual(store.save_task_candidates([item]), 1)
            updated = dict(item, status="closed")
            self.assertEqual(store.save_task_candidates([updated]), 1)
            rows = store.task_candidates()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["status"], "closed")

if __name__ == "__main__":
    unittest.main()
