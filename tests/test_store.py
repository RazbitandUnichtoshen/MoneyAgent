import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from moneyagent.store import Store


class ExperimentJournalTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp_dir.name) / "test.sqlite3")
        self.store.initialize()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_add_and_list_experiment(self):
        experiment_id = self.store.add_experiment("Проверить спрос", "Изучить открытые площадки")
        row = self.store.experiments()[0]
        self.assertEqual(row["id"], experiment_id)
        self.assertEqual(row["hypothesis"], "Проверить спрос")
        self.assertEqual(row["status"], "proposed")

    def test_experiment_outcomes_adjust_linked_opportunity_score(self):
        item = {
            "name": "Монтаж коротких видео", "summary": "Услуга для авторов",
            "demand": 4, "competition": 4, "time_to_revenue": 4,
            "cost": 5, "risk": 4, "score": 85, "confidence": 2,
            "evidence_count": 3, "next_test": "Проверить спрос",
        }
        self.store.save_opportunity(item)
        opportunity_id = self.store.opportunities()[0]["id"]
        first = self.store.add_experiment("Тест предложения", "Сделать демонстрационный пример", opportunity_id)
        second = self.store.add_experiment("Проверить альтернативный сегмент", opportunity_id=opportunity_id)
        self.store.update_experiment(first, status="won", result="Получен оплаченный заказ")
        rows = self.store.opportunities()
        self.assertEqual(rows[0]["score"], 85)
        self.assertEqual(rows[0]["effective_score"], 90)
        self.assertEqual(rows[0]["experiment_wins"], 1)
        self.assertEqual(rows[0]["experiment_losses"], 0)

        self.store.update_experiment(second, status="lost", result="Нет отклика после теста")
        rows = self.store.opportunities()
        self.assertEqual(rows[0]["effective_score"], 85)
        self.assertEqual(rows[0]["experiment_count"], 2)
        listed = self.store.experiments()
        self.assertEqual(listed[0]["opportunity_name"], "Монтаж коротких видео")

    def test_experiment_rejects_unknown_opportunity(self):
        with self.assertRaises(ValueError):
            self.store.add_experiment("Тест без направления", opportunity_id=999)

    def test_update_result_and_lesson(self):
        experiment_id = self.store.add_experiment("Гипотеза")
        self.store.update_experiment(experiment_id, status="running", result="Есть ответы", lesson="Есть интерес")
        row = self.store.experiments()[0]
        self.assertEqual(row["status"], "running")
        self.assertEqual(row["result"], "Есть ответы")
        self.assertEqual(row["lesson"], "Есть интерес")

    def test_opportunities_are_saved_ranked_and_updated(self):
        low = {
            "name": "Перевод субтитров", "summary": "Перевод коротких роликов",
            "demand": 2, "competition": 2, "time_to_revenue": 2,
            "cost": 5, "risk": 4, "score": 57, "confidence": 1,
            "evidence_count": 1, "next_test": "Проверить спрос",
        }
        high = {
            "name": "Монтаж коротких видео", "summary": "Монтаж для авторов",
            "demand": 4, "competition": 4, "time_to_revenue": 4,
            "cost": 5, "risk": 4, "score": 85, "confidence": 2,
            "evidence_count": 3, "next_test": "Сравнить площадки",
        }
        self.store.save_opportunity(low, source_task_id=1)
        self.store.save_opportunity(high, source_task_id=2)
        rows = self.store.opportunities()
        self.assertEqual(rows[0]["name"], "Монтаж коротких видео")
        low["score"] = 70
        low["summary"] = "Обновлённое описание"
        self.store.save_opportunity(low, source_task_id=3)
        rows = self.store.opportunities()
        self.assertEqual(len(rows), 2)
        updated = next(row for row in rows if row["name"] == "Перевод субтитров")
        self.assertEqual(updated["score"], 70)
        self.assertEqual(updated["summary"], "Обновлённое описание")

    def test_buyer_signals_are_saved_updated_and_ranked(self):
        first = {
            "source_url": "https://example.com/job/1",
            "title": "Open paid design request", "platform": "Example",
            "buyer_need": "A buyer needs a product page design.",
            "signal_type": "job_post", "budget": "Unknown", "deadline": "Unknown",
            "posted_date": "2026-12-24", "status": "open",
            "buyer_intent_score": 5, "fit_score": 4, "confidence": 2,
            "rationale": "Specific buyer request.", "next_step": "Check terms.",
        }
        second = dict(first)
        second["source_url"] = "https://example.com/job/2"
        second["title"] = "Closed translation request"
        second["status"] = "closed"
        second["buyer_intent_score"] = 2
        self.store.save_buyer_signal(second, source_task_id=2)
        self.store.save_buyer_signal(first, source_task_id=1)
        first["budget"] = "100 EUR"
        self.store.save_buyer_signal(first, source_task_id=3)
        rows = self.store.buyer_signals()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["source_url"], first["source_url"])
        self.assertEqual(rows[0]["budget"], "100 EUR")
        self.assertEqual(rows[0]["source_task_id"], 3)

    def test_proposals_are_saved_and_updated_by_signal_url(self):
        item = {
            "signal_url": "https://example.com/job/55",
            "title": "Initial proposal", "hours_min": 2.0, "hours_max": 4.0,
            "price_amount": None, "currency": "EUR", "platform_fee_percent": None,
            "estimated_net": None, "hourly_gross_min": None, "hourly_gross_max": None,
            "hourly_net_min": None, "hourly_net_max": None,
            "confidence": 1, "deliverables": ["Draft"],
            "client_questions": [], "source_urls": [], "checked_date": "2026-12-24",
        }
        self.store.save_proposal(item)
        item["title"] = "Updated proposal"
        self.store.save_proposal(item)
        rows = self.store.proposals()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Updated proposal")
        self.assertEqual(rows[0]["signal_url"], item["signal_url"])

    def test_auto_task_tracking_and_state(self):
        self.store.add_task("Проверить нишу", origin="auto")
        self.assertEqual(self.store.auto_tasks_today(), 1)
        self.store.set_state("last_auto_plan_at", "2026-12-24T00:00:00+00:00")
        self.assertEqual(self.store.get_state("last_auto_plan_at"), "2026-12-24T00:00:00+00:00")

    def test_failed_task_retries_twice_then_stops(self):
        task_id = self.store.add_task("Проверить задачу")
        for expected_attempt in (1, 2):
            self.store.fail(task_id, "Временная ошибка")
            row = self.store.recent(1)[0]
            self.assertEqual(row["status"], "pending")
            with self.store.connect() as db:
                attempts = db.execute("SELECT attempts FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
            self.assertEqual(attempts, expected_attempt)
        self.store.fail(task_id, "Повторная ошибка")
        row = self.store.recent(1)[0]
        self.assertEqual(row["status"], "error")
        with self.store.connect() as db:
            attempts = db.execute("SELECT attempts FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
        self.assertEqual(attempts, 3)

    def test_rejects_unknown_status(self):
        experiment_id = self.store.add_experiment("Гипотеза")
        with self.assertRaises(ValueError):
            self.store.update_experiment(experiment_id, status="unknown")

    def test_claiming_prevents_second_run_from_taking_same_task(self):
        task_id = self.store.add_task("Задача для единственного запуска")
        first = self.store.claim_pending(3)
        second = self.store.claim_pending(3)
        self.assertEqual([row["id"] for row in first], [task_id])
        self.assertEqual(second, [])
        self.assertEqual(self.store.status_counts()["processing"], 1)

    def test_parallel_claims_reserve_each_task_only_once(self):
        from concurrent.futures import ThreadPoolExecutor

        for index in range(8):
            self.store.add_task("Параллельная задача " + str(index))
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.store.claim_pending, 4)
            second = pool.submit(self.store.claim_pending, 4)
            claimed = first.result() + second.result()
        ids = [row["id"] for row in claimed]
        self.assertEqual(len(ids), 8)
        self.assertEqual(len(set(ids)), 8)

    def test_stale_claim_is_recovered_and_attempt_is_counted(self):
        task_id = self.store.add_task("Задача с аварийным завершением")
        self.store.claim_pending(1)
        old_time = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with self.store.connect() as db:
            db.execute("UPDATE tasks SET updated_at=? WHERE id=?", (old_time, task_id))
        self.assertEqual(self.store.recover_stale_tasks(stale_minutes=45), 1)
        row = self.store.recent(1)[0]
        self.assertEqual(row["status"], "pending")
        with self.store.connect() as db:
            attempts = db.execute("SELECT attempts FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
        self.assertEqual(attempts, 1)

    def test_third_interruption_moves_task_to_error(self):
        task_id = self.store.add_task("Задача, которая трижды зависает")
        for expected in (1, 2, 3):
            self.store.claim_pending(1)
            old_time = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
            with self.store.connect() as db:
                db.execute("UPDATE tasks SET updated_at=? WHERE id=?", (old_time, task_id))
            self.store.recover_stale_tasks(stale_minutes=45)
            row = self.store.recent(1)[0]
            self.assertEqual(row["status"], "error" if expected == 3 else "pending")



    def test_buyer_signal_verification_updates_status_and_preserves_history(self):
        signal = {
            "source_url": "https://example.com/gig/1", "title": "Open order",
            "platform": "OpenRadar", "buyer_need": "A buyer needs a script.",
            "signal_type": "service_request", "budget": "Unknown", "deadline": "Unknown",
            "posted_date": "2026-12-24", "status": "open", "buyer_intent_score": 5,
            "fit_score": 5, "confidence": 2, "rationale": "Specific task.",
            "next_step": "Verify source.",
        }
        self.store.save_buyer_signal(signal)
        self.store.update_buyer_signal_verification(signal["source_url"], "closed", "Live gate failed")
        row = self.store.buyer_signals()[0]
        self.assertEqual(row["status"], "closed")
        self.assertEqual(row["verification_status"], "closed")
        self.assertEqual(row["verification_note"], "Live gate failed")
        self.assertTrue(row["last_verified_at"])
        signal["status"] = "open"
        self.store.save_buyer_signal(signal)
        self.assertEqual(self.store.buyer_signals()[0]["status"], "closed")

    def test_buyer_signals_are_ranked_by_freshness_and_priority(self):
        today = datetime.now(timezone.utc).date()
        common = {
            "platform": "Example", "buyer_need": "Нужна услуга", "signal_type": "job_post",
            "budget": "Неизвестно", "deadline": "Неизвестно", "status": "open",
            "buyer_intent_score": 5, "fit_score": 5, "confidence": 3,
            "rationale": "Конкретный запрос", "next_step": "Проверить условия",
        }
        fresh = dict(common, title="Свежий заказ", posted_date=today.isoformat(),
                     source_url="https://example.com/fresh")
        stale = dict(common, title="Старый заказ",
                     posted_date=(today - timedelta(days=150)).isoformat(),
                     source_url="https://example.com/stale")
        self.store.save_buyer_signal(stale)
        self.store.save_buyer_signal(fresh)
        rows = self.store.buyer_signals()
        self.assertEqual(rows[0]["title"], "Свежий заказ")
        self.assertGreater(rows[0]["priority_score"], rows[1]["priority_score"])

    def test_platforms_are_saved_and_updated(self):
        item = {
            "name": "Example Platform", "url": "https://example.com",
            "availability": "Global", "registration": "Account required",
            "fees": "Unknown", "payout_threshold": "Unknown",
            "payout_timing": "Unknown", "restrictions": "Check rules",
            "source_urls": ["https://example.com/fees"],
            "checked_date": "2026-12-24",
        }
        self.store.save_platform(item)
        item["fees"] = "10% after completed payment"
        self.store.save_platform(item)
        rows = self.store.platforms()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["fees"], "10% after completed payment")
        self.assertEqual(rows[0]["source_urls"], "https://example.com/fees")


class StoreMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "legacy.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_adds_new_columns_without_losing_existing_tasks(self):
        import sqlite3

        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    result TEXT
                )
            """)
            db.execute(
                "INSERT INTO tasks(title, status, created_at, updated_at, result) VALUES(?,?,?,?,?)",
                ("Старая задача", "pending", "2026-01-01", "2026-01-01", None),
            )

        store = Store(self.db_path)
        store.initialize()

        with store.connect() as db:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(tasks)")}
            row = db.execute("SELECT * FROM tasks WHERE id=1").fetchone()

        self.assertIn("origin", columns)
        self.assertIn("attempts", columns)
        self.assertEqual(row["title"], "Старая задача")
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["origin"], "manual")
        self.assertEqual(row["attempts"], 0)

    def test_migrates_existing_buyer_signals_with_verification_columns(self):
        import sqlite3
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                CREATE TABLE buyer_signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, source_url TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL, platform TEXT NOT NULL, buyer_need TEXT NOT NULL,
                    signal_type TEXT NOT NULL, budget TEXT NOT NULL, deadline TEXT NOT NULL,
                    posted_date TEXT NOT NULL, status TEXT NOT NULL,
                    buyer_intent_score INTEGER NOT NULL, fit_score INTEGER NOT NULL,
                    confidence INTEGER NOT NULL, rationale TEXT NOT NULL,
                    next_step TEXT NOT NULL, source_task_id INTEGER,
                    checked_date TEXT NOT NULL, updated_at TEXT NOT NULL
                )
            """)
            db.execute("""
                INSERT INTO buyer_signals VALUES(
                    1,'https://example.com/old','Old order','Example','Need work',
                    'job_post','Unknown','Unknown','2026-01-01','open',4,4,1,
                    'Reason','Check',NULL,'2026-01-01','2026-01-01'
                )
            """)
        store = Store(self.db_path)
        store.initialize()
        row = store.buyer_signals()[0]
        self.assertEqual(row["title"], "Old order")
        self.assertEqual(row["verification_status"], "unverified")
        self.assertIsNone(row["last_verified_at"])

    def test_migrates_existing_experiment_table(self):
        import sqlite3

        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                CREATE TABLE experiments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    hypothesis TEXT NOT NULL, plan TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'proposed',
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    result TEXT NOT NULL DEFAULT '', lesson TEXT NOT NULL DEFAULT ''
                )
            """)
            db.execute(
                "INSERT INTO experiments(hypothesis,created_at,updated_at) VALUES(?,?,?)",
                ("Старая гипотеза", "2026-01-01", "2026-01-01"),
            )
        store = Store(self.db_path)
        store.initialize()
        with store.connect() as db:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(experiments)")}
            row = db.execute("SELECT * FROM experiments WHERE id=1").fetchone()
        self.assertIn("opportunity_id", columns)
        self.assertEqual(row["hypothesis"], "Старая гипотеза")
        self.assertIsNone(row["opportunity_id"])

    def test_initialize_is_safe_to_run_more_than_once(self):
        store = Store(self.db_path)
        store.initialize()
        store.initialize()
        with store.connect() as db:
            columns = [row["name"] for row in db.execute("PRAGMA table_info(tasks)")]
        self.assertEqual(columns.count("origin"), 1)
        self.assertEqual(columns.count("attempts"), 1)




    def test_source_registry_tracks_independent_status_and_cooldown(self):
        store = Store(self.db_path)
        store.initialize()
        store.register_source("openradar", "buyer_gigs", 3600, True)
        self.assertTrue(store.source_due("openradar"))
        store.start_source_run("openradar")
        store.finish_source_run("openradar", True, item_count=7)
        row = next(item for item in store.source_registry() if item["name"] == "openradar")
        self.assertEqual(row["items_last_run"], 7)
        self.assertTrue(row["last_success_at"])
        self.assertFalse(store.source_due("openradar"))

    def test_source_errors_are_recorded_without_blocking_other_sources(self):
        store = Store(self.db_path)
        store.initialize()
        store.register_source("openradar", "buyer_gigs", 3600, True)
        store.register_source("himalayas", "contract_vacancies", 7200, True)
        store.start_source_run("openradar")
        store.finish_source_run("openradar", False, error="RuntimeError")
        store.start_source_run("himalayas")
        store.finish_source_run("himalayas", True, item_count=2)
        rows = {item["name"]: item for item in store.source_registry()}
        self.assertEqual(rows["openradar"]["last_error"], "RuntimeError")
        self.assertEqual(rows["himalayas"]["items_last_run"], 2)

    def test_source_item_first_snapshot_is_seeded_then_new_items_are_returned(self):
        store = Store(self.db_path)
        store.initialize()
        first = {"id": "a", "url": "https://example.com/a", "title": "Old listing"}
        second = {"id": "b", "url": "https://example.com/b", "title": "New listing"}
        self.assertEqual(store.remember_source_items("openradar", [first]), [])
        self.assertEqual(store.source_item("openradar", first["url"])["title"], "Old listing")
        fresh = store.remember_source_items("openradar", [first, second])
        self.assertEqual([item["id"] for item in fresh], ["b"])

    def test_source_tasks_preserve_source_item_url(self):
        store = Store(self.db_path)
        store.initialize()
        url = "https://example.com/gig/1"
        task_id = store.add_task("Проверить заказ", origin="source", source_item_url=url)
        task = store.claim_pending(1)[0]
        self.assertEqual(task["id"], task_id)
        self.assertEqual(task["origin"], "source")
        self.assertEqual(task["source_item_url"], url)

    def test_migrates_existing_tasks_with_source_item_url(self):
        import sqlite3
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, result TEXT
                )
            """)
            db.execute(
                "INSERT INTO tasks(title,created_at,updated_at) VALUES(?,?,?)",
                ("Старая задача", "2026-01-01", "2026-01-01"),
            )
        store = Store(self.db_path)
        store.initialize()
        with store.connect() as db:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(tasks)")}
            row = db.execute("SELECT * FROM tasks WHERE id=1").fetchone()
        self.assertIn("source_item_url", columns)
        self.assertEqual(row["title"], "Старая задача")
        self.assertIsNone(row["source_item_url"])

    def test_run_history_persists_counts_reasons_and_error(self):
        store = Store(self.db_path)
        store.initialize()
        started = store.now()
        run_id = store.record_run(
            "taskmarket", started, "partial", 7, 2, 5,
            {"rejection_reasons": {"deadline_passed": 3, "identity_unknown": 2}},
            "temporary public API error",
        )
        rows = store.recent_runs("taskmarket", 10)
        self.assertEqual(rows[0]["id"], run_id)
        self.assertEqual(rows[0]["items_found"], 7)
        self.assertEqual(rows[0]["items_eligible"], 2)
        self.assertEqual(rows[0]["items_rejected"], 5)
        self.assertEqual(rows[0]["summary"]["rejection_reasons"]["deadline_passed"], 3)
        self.assertEqual(rows[0]["error"], "temporary public API error")

    def test_run_history_rejects_unknown_status_and_bounds_limit(self):
        store = Store(self.db_path)
        store.initialize()
        with self.assertRaises(ValueError):
            store.record_run("taskmarket", store.now(), "maybe")
        for _ in range(3):
            store.record_run("taskmarket", store.now(), "success")
        self.assertEqual(len(store.recent_runs("taskmarket", 0)), 1)


if __name__ == "__main__":
    unittest.main()
