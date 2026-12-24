import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from moneyagent.store import Store
from moneyagent.source_registry import SourceManager


class SourceManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root / "agent.sqlite3")
        self.store.initialize()
        self.config = SimpleNamespace(
            timeout=1,
            openradar_auto_refresh=True,
            himalayas_auto_refresh=True,
            freehire_auto_refresh=True,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_refreshes_each_source_and_seeds_first_openradar_snapshot(self):
        gig = {"id": "g1", "url": "https://example.com/gig/1", "title": "First gig"}
        with patch("moneyagent.source_registry.OpenRadarClient") as radar, \
             patch("moneyagent.source_registry.HimalayasClient") as himalayas, \
             patch("moneyagent.source_registry.FreeHireClient") as freehire, \
             patch("moneyagent.source_registry.render_openradar_report", return_value="# radar"), \
             patch("moneyagent.source_registry.render_himalayas_report", return_value="# himalayas"), \
             patch("moneyagent.source_registry.render_freehire_report", return_value="# freehire"):
            radar.return_value.search_gigs.return_value = [gig]
            himalayas.return_value.search_contracts.return_value = []
            freehire.return_value.search.return_value = []
            manager = SourceManager(self.root, self.store, self.config)
            result = manager.refresh()

        self.assertEqual(result["openradar"]["items"], [gig])
        self.assertEqual(result["openradar"]["new_items"], [])
        self.assertTrue((self.root / "reports" / "OPENRADAR_GIGS.md").exists())
        self.assertTrue((self.root / "reports" / "HIMALAYAS_CONTRACTS.md").exists())
        self.assertTrue((self.root / "reports" / "FREEHIRE_REMOTE_JOBS.md").exists())
        rows = {row["name"]: row for row in self.store.source_registry()}
        self.assertTrue(rows["openradar"]["last_success_at"])
        self.assertEqual(rows["openradar"]["items_last_run"], 1)

    def test_one_source_failure_does_not_stop_other_sources(self):
        with patch("moneyagent.source_registry.OpenRadarClient") as radar, \
             patch("moneyagent.source_registry.HimalayasClient") as himalayas, \
             patch("moneyagent.source_registry.FreeHireClient") as freehire, \
             patch("moneyagent.source_registry.render_himalayas_report", return_value="# himalayas"), \
             patch("moneyagent.source_registry.render_freehire_report", return_value="# freehire"):
            radar.return_value.search_gigs.side_effect = RuntimeError("offline")
            himalayas.return_value.search_contracts.return_value = []
            freehire.return_value.search.return_value = []
            manager = SourceManager(self.root, self.store, self.config)
            manager.refresh()

        rows = {row["name"]: row for row in self.store.source_registry()}
        self.assertEqual(rows["openradar"]["last_error"], "RuntimeError")
        self.assertTrue(rows["himalayas"]["last_success_at"])
        self.assertTrue(rows["freehire"]["last_success_at"])

    def test_disabled_source_is_registered_but_not_called(self):
        self.config.openradar_auto_refresh = False
        self.config.himalayas_auto_refresh = False
        self.config.freehire_auto_refresh = False
        with patch("moneyagent.source_registry.OpenRadarClient") as radar, \
             patch("moneyagent.source_registry.HimalayasClient") as himalayas, \
             patch("moneyagent.source_registry.FreeHireClient") as freehire:
            manager = SourceManager(self.root, self.store, self.config)
            manager.refresh()
        radar.assert_not_called()
        himalayas.assert_not_called()
        freehire.assert_not_called()
        rows = {row["name"]: row for row in self.store.source_registry()}
        self.assertEqual(rows["openradar"]["enabled"], 0)


if __name__ == "__main__":
    unittest.main()
