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

    def test_himalayas_report_contains_only_live_verified_jobs(self):
        open_job = {
            "id": "example-company/open-role",
            "url": "https://himalayas.app/companies/example-company/jobs/open-role",
            "title": "Open Contractor",
        }
        closed_job = {
            "id": "example-company/closed-role",
            "url": "https://himalayas.app/companies/example-company/jobs/closed-role",
            "title": "Closed Contractor",
        }
        fresh = dict(open_job, title="Fresh verified Contractor")
        with patch("moneyagent.source_registry.OpenRadarClient") as radar, \
             patch("moneyagent.source_registry.HimalayasClient") as himalayas, \
             patch("moneyagent.source_registry.FreeHireClient") as freehire, \
             patch("moneyagent.source_registry.render_himalayas_report", return_value="# report") as render, \
             patch("moneyagent.source_registry.render_openradar_report", return_value="# radar"), \
             patch("moneyagent.source_registry.render_freehire_report", return_value="# freehire"):
            radar.return_value.search_gigs.return_value = []
            himalayas.return_value.search_contracts.return_value = [open_job, closed_job]
            himalayas.return_value.verify_job.side_effect = [
                {"status": "open", "job": fresh, "note": "Open"},
                {"status": "closed", "job": None, "note": "Closed"},
            ]
            freehire.return_value.search.return_value = []
            manager = SourceManager(self.root, self.store, self.config)
            result = manager.refresh()
        self.assertEqual(result["himalayas"]["items"], [fresh])
        self.assertEqual(result["himalayas"]["rejected"][0]["status"], "closed")
        rendered_jobs, = render.call_args.args[:1]
        self.assertEqual(rendered_jobs, [fresh])
        self.assertEqual(render.call_args.kwargs["rejected"][0]["title"], "Closed Contractor")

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


    def test_taskmarket_is_opt_in_and_writes_separate_report(self):
        self.config.taskmarket_auto_refresh = True
        with patch("moneyagent.source_registry.TaskmarketClient") as market:
            with patch("moneyagent.source_registry.render_taskmarket_report", return_value="# taskmarket"):
                market.return_value.search.return_value = [{"id": "sample"}]
                manager = SourceManager(self.root, self.store, self.config)
                result = manager.refresh()
        self.assertEqual(result["taskmarket"]["items"], [{"id": "sample"}])
        self.assertTrue((self.root / "reports" / "TASKMARKET_TASKS.md").exists())
        rows = {row["name"]: row for row in self.store.source_registry()}
        self.assertTrue(rows["taskmarket"]["last_success_at"])
        self.assertEqual(rows["taskmarket"]["items_last_run"], 1)


if __name__ == "__main__":
    unittest.main()
