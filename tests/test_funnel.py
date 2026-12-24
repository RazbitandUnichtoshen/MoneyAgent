import tempfile
import unittest
from pathlib import Path

from moneyagent.funnel import (
    STAGES, funnel_history, list_funnel, sync_leads, update_stage,
)


class FunnelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "agent.sqlite"
        self.url = "https://example.com/orders/42"

    def tearDown(self):
        self.temp.cleanup()

    def test_sync_adds_discovered_leads(self):
        count = sync_leads(self.db, [{"source_url": self.url, "title": "Audit"}], [])
        self.assertEqual(count, 1)
        row = list_funnel(self.db)[0]
        self.assertEqual(row["stage"], "discovered")
        self.assertEqual(row["event_count"], 1)

    def test_platform_is_imported_and_owner_can_set_it(self):
        sync_leads(self.db, [{"source_url": self.url, "title": "Audit", "platform": "Adwa"}], [])
        self.assertEqual(list_funnel(self.db)[0]["platform"], "Adwa")
        update_stage(self.db, self.url, "sent_manually", platform="uTest")
        self.assertEqual(list_funnel(self.db)[0]["platform"], "uTest")

    def test_sync_backfills_platform_without_overwriting_stage(self):
        sync_leads(self.db, [{"source_url": self.url, "title": "Audit"}], [])
        update_stage(self.db, self.url, "sent_manually")
        sync_leads(self.db, [{"source_url": self.url, "title": "Audit", "platform": "Adwa"}], [])
        row = list_funnel(self.db)[0]
        self.assertEqual(row["stage"], "sent_manually")
        self.assertEqual(row["platform"], "Adwa")

    def test_sync_marks_existing_proposal(self):
        sync_leads(self.db, [{"source_url": self.url, "title": "Audit"}],
                   [{"signal_url": self.url}])
        self.assertEqual(list_funnel(self.db)[0]["stage"], "proposal_prepared")

    def test_sync_never_overwrites_owner_progress(self):
        sync_leads(self.db, [{"source_url": self.url, "title": "Audit"}], [])
        update_stage(self.db, self.url, "sent_manually", note="Sent by owner")
        sync_leads(self.db, [{"source_url": self.url, "title": "Updated"}], [])
        row = list_funnel(self.db)[0]
        self.assertEqual(row["stage"], "sent_manually")
        self.assertEqual(row["title"], "Audit")

    def test_history_is_append_only(self):
        update_stage(self.db, self.url, "screened")
        update_stage(self.db, self.url, "proposal_prepared")
        history = funnel_history(self.db, self.url)
        self.assertEqual([x["stage"] for x in history],
                         ["screened", "proposal_prepared"])

    def test_rejects_unknown_stage(self):
        with self.assertRaises(ValueError):
            update_stage(self.db, self.url, "auto_sent")

    def test_rejects_non_http_url(self):
        with self.assertRaises(ValueError):
            update_stage(self.db, "file:///etc/passwd", "screened")

    def test_all_stages_have_labels(self):
        from moneyagent.funnel import LABELS
        self.assertEqual(set(STAGES), set(LABELS))


if __name__ == "__main__":
    unittest.main()
