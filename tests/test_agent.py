import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from moneyagent.agent import MoneyAgent
from moneyagent.store import Store


class FakeLLM:
    def __init__(self, answer):
        self.answer = answer
        self.calls = 0
        self.last_system = ""
        self.last_prompt = ""

    def ask(self, system, prompt):
        self.calls += 1
        self.last_system = system
        self.last_prompt = prompt
        return self.answer


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "memory").mkdir()
        (self.root / "memory" / "strategy.md").write_text("Ищи простые цифровые услуги.", encoding="utf-8")
        self.store = Store(self.root / "test.sqlite3")
        self.store.initialize()
        config = SimpleNamespace(
            ollama_url="http://127.0.0.1:11434",
            model="test",
            timeout=1,
            auto_plan_cooldown_hours=6,
            auto_tasks_daily_limit=4,
            auto_tasks_per_plan=2,
            max_tasks=3,
            freehire_auto_refresh=False,
            openradar_auto_refresh=False,
            himalayas_auto_refresh=False,
        )
        self.agent = MoneyAgent(config, self.store, self.root)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_new_openradar_gigs_become_deduplicated_source_tasks(self):
        item = {
            "id": "radar-new-1",
            "url": "https://example.com/gigs/1",
            "title": "Create a spreadsheet automation",
        }
        old = {"id": "radar-old", "url": "https://example.com/gigs/old", "title": "Old"}
        self.store.remember_source_items("openradar", [old])
        self.store.remember_source_items("openradar", [old, item])
        with patch.object(self.agent.source_manager, "refresh", return_value={
            "openradar": {"new_items": [item]}
        }):
            self.agent.refresh_sources()
        task = self.store.claim_pending(1)[0]
        self.assertEqual(task["origin"], "source")
        self.assertEqual(task["source_item_url"], item["url"])
        self.assertIn(item["title"], task["title"])
        self.assertEqual(self.store.source_item("openradar", item["url"])["id"], item["id"])

    def test_source_manager_refreshes_freehire_without_merging_it_into_buyer_signals(self):
        from moneyagent.source_registry import SourceManager

        self.agent.config.freehire_auto_refresh = True
        self.agent.source_manager = SourceManager(self.root, self.store, self.agent.config)
        job = {
            "public_slug": "sample-contract",
            "title": "Sample freelance contract",
            "company": "Example",
            "location": "Remote",
            "employment_type": ["freelance"],
            "regions": ["eu"],
            "countries": ["PL"],
            "posted_at": "2026-12-24T08:00:00Z",
            "last_seen_at": "2026-12-24T09:00:00Z",
            "salary": {"min": None, "max": None, "currency": "", "period": ""},
            "description": "A sample contract.",
            "source": "Example",
            "reality": "fresh",
            "url": "https://freehire.me/jobs/sample-contract",
            "status": "open",
        }
        with patch("moneyagent.source_registry.FreeHireClient") as client, \
             patch("moneyagent.source_registry.render_freehire_report", return_value="# sample"):
            client.return_value.search.return_value = [job]
            self.agent.source_manager.refresh()
        report = self.root / "reports" / "FREEHIRE_REMOTE_JOBS.md"
        self.assertTrue(report.exists())
        self.assertIn("sample", report.read_text(encoding="utf-8"))
        self.assertFalse(self.store.buyer_signals())

    def test_source_manager_skips_disabled_feeds(self):
        with patch("moneyagent.source_registry.FreeHireClient") as freehire, \
             patch("moneyagent.source_registry.OpenRadarClient") as radar, \
             patch("moneyagent.source_registry.HimalayasClient") as himalayas:
            self.agent.source_manager.refresh()
        freehire.assert_not_called()
        radar.assert_not_called()
        himalayas.assert_not_called()

    def test_closed_openradar_source_task_is_not_sent_to_llm(self):
        item = {
            "id": "radar-closed-1", "url": "https://client.example/orders/closed-1",
            "title": "Closed buyer order", "source_type": "openradar_gig",
        }
        self.store.remember_source_items("openradar", [item])
        self.store.add_task("Проверить новый заказ OpenRadar: Closed buyer order",
                            origin="source", source_item_url=item["url"])
        self.agent.llm = FakeLLM('{"report":"should not run"}')
        with patch("moneyagent.agent.OpenRadarClient") as client:
            client.return_value.verify_gig.return_value = {
                "status": "closed", "item": None, "note": "Live gate failed"
            }
            self.agent.run_once()
        self.assertEqual(self.agent.llm.calls, 0)
        row = self.store.recent(1)[0]
        self.assertEqual(row["status"], "done")
        report_path = next((self.root / "reports").glob("*.md"))
        report = report_path.read_text(encoding="utf-8")
        self.assertIn("Live gate failed", report)
        self.assertIn("Черновик предложения не создавался", report)

    def test_active_openradar_source_task_uses_fresh_detail_text(self):
        cached = {
            "id": "radar-active-refresh", "url": "https://client.example/orders/refresh-1",
            "title": "Old cached title", "text": "Old cached description",
            "snippet": "Old cached snippet", "source_type": "openradar_gig",
        }
        fresh = {
            "id": "radar-active-refresh", "url": cached["url"],
            "title": "Fresh verified title", "text": "Fresh verified buyer brief",
            "snippet": "Fresh verified snippet", "source_type": "openradar_gig",
        }
        self.store.remember_source_items("openradar", [cached])
        self.store.add_task("Проверить новый заказ OpenRadar: Old cached title",
                            origin="source", source_item_url=cached["url"])
        self.agent.llm = FakeLLM('{"report":"The live order was analyzed."}')
        class FakeResearch:
            def research(self, query, limit=3):
                return []
        self.agent.researcher = FakeResearch()
        with patch("moneyagent.agent.OpenRadarClient") as client:
            client.return_value.verify_gig.return_value = {
                "status": "active", "item": fresh, "note": "Still live"
            }
            self.agent.run_once()
        self.assertIn("Fresh verified title", self.agent.llm.last_prompt)
        self.assertIn("Fresh verified buyer brief", self.agent.llm.last_prompt)
        self.assertNotIn("Old cached description", self.agent.llm.last_prompt)

    def test_only_recently_verified_active_openradar_signals_are_proposal_eligible(self):
        urls = [
            "https://client.example/orders/active-1",
            "https://client.example/orders/closed-2",
        ]
        items = [
            {"id": "radar-active-1", "url": urls[0], "title": "Active order"},
            {"id": "radar-closed-2", "url": urls[1], "title": "Closed order"},
        ]
        self.store.remember_source_items("openradar", items)
        for index, url in enumerate(urls):
            self.store.save_buyer_signal({
                "source_url": url, "title": f"Order {index}", "platform": "OpenRadar",
                "buyer_need": "A buyer requests a concrete paid deliverable.",
                "signal_type": "service_request", "budget": "Unknown", "deadline": "Unknown",
                "posted_date": "2026-12-24", "status": "open", "buyer_intent_score": 5,
                "fit_score": 5, "confidence": 2, "rationale": "Specific buyer request.",
                "next_step": "Check the listing.",
            })
        with patch("moneyagent.agent.OpenRadarClient") as client:
            client.return_value.verify_gig.side_effect = [
                {"status": "active", "item": items[0], "note": "Live"},
                {"status": "closed", "item": None, "note": "Removed"},
            ]
            eligible = self.agent._eligible_proposal_signals(self.store.buyer_signals())
        self.assertEqual([row["source_url"] for row in eligible], [urls[0]])
        by_url = {row["source_url"]: row for row in self.store.buyer_signals()}
        self.assertEqual(by_url[urls[0]]["verification_status"], "active")
        self.assertEqual(by_url[urls[1]]["verification_status"], "closed")
        self.assertEqual(by_url[urls[1]]["status"], "closed")

    def test_proposal_validation_receives_only_verified_openradar_signal_urls(self):
        urls = [
            "https://client.example/orders/active-3",
            "https://client.example/orders/closed-4",
        ]
        items = [
            {"id": "radar-active-3", "url": urls[0], "title": "Active order"},
            {"id": "radar-closed-4", "url": urls[1], "title": "Closed order"},
        ]
        self.store.remember_source_items("openradar", items)
        for index, url in enumerate(urls):
            self.store.save_buyer_signal({
                "source_url": url, "title": f"Order {index}", "platform": "OpenRadar",
                "buyer_need": "A buyer requests a concrete paid deliverable.",
                "signal_type": "service_request", "budget": "Unknown", "deadline": "Unknown",
                "posted_date": "2026-12-24", "status": "open", "buyer_intent_score": 5,
                "fit_score": 5, "confidence": 2, "rationale": "Specific buyer request.",
                "next_step": "Check the listing.",
            })
        def proposal(url):
            return {
                "signal_url": url, "title": "Prepared offer",
                "scope": "Deliver the requested work.", "deliverables": ["Completed deliverable"],
                "hours_min": 1, "hours_max": 2, "price_amount": None, "currency": "EUR",
                "pricing_basis": "Price remains unknown pending comparable evidence.",
                "platform_fee_percent": None, "assumptions": "Buyer supplies required materials.",
                "exclusions": "Additional work is excluded.", "client_questions": [],
                "proposal_text": "I can prepare the requested deliverable after clarifying the scope.",
                "confidence": 1, "source_urls": [],
            }
        self.agent.llm = FakeLLM(json.dumps({
            "report": "Checked source leads.",
            "proposals": [proposal(urls[0]), proposal(urls[1])],
        }, ensure_ascii=False))
        class FakeResearch:
            def research(self, query, limit=3):
                return []
        self.agent.researcher = FakeResearch()
        self.store.add_task("Проверить состояние сохранённых заказов")
        with patch("moneyagent.agent.OpenRadarClient") as client:
            client.return_value.verify_gig.side_effect = [
                {"status": "active", "item": items[0], "note": "Live"},
                {"status": "closed", "item": None, "note": "Removed"},
            ]
            self.agent.run_once()
        saved = self.store.proposals()
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["signal_url"], urls[0])
        self.assertIn(urls[0], self.agent.llm.last_prompt)
        self.assertNotIn(urls[1], self.agent.llm.last_prompt)

    def test_agent_has_hungry_but_bounded_mission(self):
        from moneyagent.agent import SYSTEM, PLANNER_SYSTEM

        self.assertIn("голодный до результата охотник", SYSTEM)
        self.assertIn("кратчайший реалистичный путь к первой оплате", SYSTEM)
        self.assertIn("не нарушать закон", SYSTEM)
        self.assertIn("Не трать деньги", SYSTEM)
        self.assertIn("настойчивым и изобретательным", PLANNER_SYSTEM)
        self.assertIn("не застревай на одной нише", PLANNER_SYSTEM)
        self.assertIn("официальные комиссии", PLANNER_SYSTEM)
        self.assertIn("правила вывода денег", PLANNER_SYSTEM)
        self.assertIn("живые публичные запросы покупателей", PLANNER_SYSTEM)
        self.assertIn("Не связывайся с авторами", PLANNER_SYSTEM)

    def test_planner_adds_bounded_research_tasks(self):
        self.agent.llm = FakeLLM(json.dumps([
            "Изучить спрос на оформление карточек товаров для небольших магазинов",
            "Сравнить бесплатные инструменты для создания субтитров и спрос на эту услугу",
            "Третья лишняя задача, которая не должна попасть в очередь"
        ], ensure_ascii=False))
        added = self.agent.plan_tasks(force=True)
        self.assertEqual(added, 2)
        rows = self.store.pending(10)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["origin"], "auto")

    def test_planner_uses_real_experiment_outcomes_to_choose_followups(self):
        item = {
            "name": "Монтаж коротких видео", "summary": "Монтаж для авторов",
            "demand": 4, "competition": 3, "time_to_revenue": 4,
            "cost": 5, "risk": 4, "score": 79, "confidence": 2,
            "evidence_count": 2, "next_test": "Проверить спрос у игровых авторов",
        }
        self.store.save_opportunity(item)
        opportunity_id = self.store.opportunities()[0]["id"]
        won = self.store.add_experiment(
            "Проверить спрос у игровых авторов", "Сопоставить открытые предложения",
            opportunity_id=opportunity_id,
        )
        lost = self.store.add_experiment(
            "Проверить спрос у музыкальных авторов", "Сравнить публичные площадки",
            opportunity_id=opportunity_id,
        )
        self.store.update_experiment(won, status="won", result="Есть подтверждённый оплаченный спрос")
        self.store.update_experiment(lost, status="lost", result="В выбранном сегменте предложений нет")

        self.agent.llm = FakeLLM(json.dumps([
            "Изучить повторяемость спроса на монтаж коротких видео у игровых авторов",
        ], ensure_ascii=False))
        self.assertEqual(self.agent.plan_tasks(force=True), 1)
        prompt = self.agent.llm.last_prompt
        self.assertIn("Монтаж коротких видео", prompt)
        self.assertIn("1 успешных, 1 неудачных", prompt)
        self.assertIn("Есть подтверждённый оплаченный спрос", prompt)
        self.assertIn("В выбранном сегменте предложений нет", prompt)
        self.assertIn("непроверенный сегмент", prompt)
        self.assertIn("Один успешный эксперимент не доказывает устойчивый спрос", self.agent.llm.last_system)

    def test_planner_cooldown_prevents_repeat(self):
        self.agent.llm = FakeLLM('["Изучить востребованные цифровые услуги в малом бизнесе"]')
        self.store.set_state("last_auto_plan_at", self.store.now())
        self.assertEqual(self.agent.plan_tasks(), 0)
        self.assertEqual(self.agent.llm.calls, 0)

    def test_failed_planning_does_not_start_cooldown(self):
        self.agent.llm = FakeLLM("not valid json")
        self.assertEqual(self.agent.plan_tasks(force=True), 0)
        self.assertIsNone(self.store.get_state("last_auto_plan_at"))
        self.agent.llm = FakeLLM('["Изучить спрос на монтаж коротких роликов для малого бизнеса"]')
        self.assertEqual(self.agent.plan_tasks(), 1)

    def test_valid_empty_plan_still_starts_cooldown(self):
        self.agent.llm = FakeLLM("[]")
        self.assertEqual(self.agent.plan_tasks(force=True), 0)
        self.assertIsNotNone(self.store.get_state("last_auto_plan_at"))
        self.agent.llm = FakeLLM('["Изучить спрос на перевод коротких видео"]')
        self.assertEqual(self.agent.plan_tasks(), 0)
        self.assertEqual(self.agent.llm.calls, 0)

    def test_run_saves_structured_opportunity_and_report(self):
        class FakeResearch:
            def research(self, query, limit=3):
                return [{
                    "title": "Проверка спроса",
                    "url": "https://example.com/public",
                    "snippet": "Открытые сведения о спросе",
                    "text": "Описание услуги и потенциальной аудитории",
                }]

        opportunity = {
            "name": "Монтаж коротких видео",
            "summary": "Монтаж роликов для небольших авторов",
            "demand": 4, "competition": 3, "time_to_revenue": 4,
            "cost": 5, "risk": 4, "confidence": 2,
            "evidence_count": 1,
            "next_test": "Сравнить публичные предложения и спрос",
        }
        answer = json.dumps({
            "report": "Есть предварительный спрос, но выборка мала.",
            "opportunity": opportunity,
        }, ensure_ascii=False)
        self.agent.llm = FakeLLM(answer)
        self.agent.researcher = FakeResearch()
        self.store.add_task("Исследовать монтаж коротких видео для авторов")
        self.agent.run_once()

        rows = self.store.opportunities()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], opportunity["name"])
        self.assertEqual(rows[0]["score"], 79)
        reports = list((self.root / "reports").glob("*.md"))
        self.assertEqual(len(reports), 1)
        self.assertIn("79/100", reports[0].read_text(encoding="utf-8"))

    def test_run_saves_evidence_backed_platform_conditions(self):
        class FakeResearch:
            def research(self, query, limit=3):
                return [{
                    "title": "Official platform fees",
                    "url": "https://example.com/fees",
                    "snippet": "Official fee details",
                    "text": "Public platform information",
                }]

        platform = {
            "name": "Example Platform",
            "url": "https://example.com",
            "availability": "Доступность в стране владельца не проверена",
            "registration": "Аккаунт обязателен",
            "fees": "Неизвестно",
            "payout_threshold": "Неизвестно",
            "payout_timing": "Неизвестно",
            "restrictions": "Проверить региональные правила",
            "source_urls": ["https://example.com/fees"],
            "checked_date": "2026-12-24",
        }
        self.agent.llm = FakeLLM(json.dumps({
            "report": "Условия площадки требуют дополнительной проверки.",
            "opportunity": None,
            "action_package": None,
            "platforms": [platform],
        }, ensure_ascii=False))
        self.agent.researcher = FakeResearch()
        self.store.add_task("Проверить комиссии и выплаты на Example Platform")
        self.agent.run_once()

        rows = self.store.platforms()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "Example Platform")
        self.assertEqual(rows[0]["fees"], "Неизвестно")
        reports = list((self.root / "reports").glob("*.md"))
        self.assertIn("Подходящие площадки", reports[0].read_text(encoding="utf-8"))

    def test_run_saves_action_package_as_local_draft(self):
        class FakeResearch:
            def research(self, query, limit=3):
                return []

        package = {
            "type": "offer",
            "title": "Предложение услуги",
            "platform": "Площадка для фриланса",
            "audience": "Малый бизнес",
            "draft": "Помогаю оформить карточки товаров. Пример работы и условия обсуждаются отдельно.",
            "owner_steps": "Проверить правила площадки и вручную решить, публиковать ли предложение.",
            "risks": "Проверить спрос, комиссии и доступность площадки в своей стране.",
        }
        self.agent.llm = FakeLLM(json.dumps({
            "report": "Найдена предварительная возможность.",
            "opportunity": None,
            "action_package": package,
        }, ensure_ascii=False))
        self.agent.researcher = FakeResearch()
        self.store.add_task("Подготовить предложение услуги для малого бизнеса")
        self.agent.run_once()

        drafts = list((self.root / "reports" / "drafts").glob("*.md"))
        self.assertEqual(len(drafts), 1)
        draft = drafts[0].read_text(encoding="utf-8")
        self.assertIn(package["draft"], draft)
        self.assertIn(package["owner_steps"], draft)
        reports = list((self.root / "reports").glob("*.md"))
        self.assertTrue(any("Подготовленный материал" in p.read_text(encoding="utf-8") for p in reports))

    def test_run_builds_complete_digital_product_bundle(self):
        class FakeResearch:
            def research(self, query, limit=3):
                return []

        demand_signals = []
        for index in (1, 2):
            signal = {
                "title": f"Content planning request {index}",
                "platform": f"Public board {index}",
                "buyer_need": "A reusable content planning calendar and tracking template.",
                "signal_type": "service_request",
                "budget": "Unknown",
                "deadline": "Unknown",
                "posted_date": "2026-12-20",
                "status": "open",
                "buyer_intent_score": 4,
                "fit_score": 4,
                "confidence": 2,
                "rationale": "Specific buyer need.",
                "next_step": "Verify listing remains open.",
                "source_url": f"https://buyers.example/request/{index}",
            }
            self.store.save_buyer_signal(signal)
            demand_signals.append(signal["source_url"])

        package = {
            "type": "product_outline",
            "title": "Набор шаблонов для авторов",
            "platform": "Не выбрана",
            "audience": "Небольшие авторы",
            "draft": "Готовый набор календаря и инструкций для планирования публикаций.",
            "demand_signal_urls": demand_signals,
            "files": [
                {"name": "START_HERE.md", "content": "# Начало работы\n\nЭтот набор помогает планировать публикации и отслеживать их статус. Используйте календарь для регулярного планирования."},
                {"name": "calendar.csv", "content": "date,topic,status\n2027-01-01,Example,planned"},
            ],
            "listing": {
                "title": "Набор шаблонов для авторов",
                "short_description": "Практический календарь и инструкция для планирования публикаций.",
                "description": "Набор содержит календарь публикаций и инструкцию по его использованию. Подходит для самостоятельного планирования контента.",
                "category": "Цифровые шаблоны",
                "tags": ["контент", "планирование"],
                "price_guidance": "Неизвестно — нет подтверждённых сопоставимых цен.",
                "platform": "Площадка не выбрана",
                "requirements_checklist": ["Проверить комиссии", "Проверить региональную доступность"],
                "source_urls": [],
            },
            "owner_steps": "Проверить содержимое и вручную выбрать площадку.",
            "risks": "Проверить спрос, лицензии и требования площадки.",
        }
        self.agent.llm = FakeLLM(json.dumps({
            "report": "Подготовлен законченный цифровой продукт.",
            "opportunity": None,
            "action_package": package,
        }, ensure_ascii=False))
        self.agent.researcher = FakeResearch()
        self.store.add_task("Создать цифровой продукт для авторов")
        self.agent.run_once()

        bundles = list((self.root / "reports" / "products").iterdir())
        self.assertEqual(len(bundles), 1)
        self.assertTrue((bundles[0] / "START_HERE.md").exists())
        self.assertTrue((bundles[0] / "calendar.csv").exists())
        self.assertTrue((bundles[0] / "PRODUCT_INFO.md").exists())
        self.assertTrue((bundles[0] / "QUALITY_REPORT.md").exists())
        self.assertTrue((bundles[0] / "LISTING_DRAFT.md").exists())
        self.assertTrue((bundles[0] / "DEMAND_EVIDENCE.md").exists())
        listing_text = (bundles[0] / "LISTING_DRAFT.md").read_text(encoding="utf-8")
        self.assertIn("Ценовой ориентир", listing_text)
        report = next((self.root / "reports").glob("*.md")).read_text(encoding="utf-8")
        self.assertIn("Полный комплект цифрового продукта", report)

    def test_run_saves_only_buyer_signals_from_fetched_pages(self):
        class FakeResearch:
            def research(self, query, limit=3):
                return [{
                    "title": "Public paid project",
                    "url": "https://example.com/jobs/42",
                    "snippet": "Looking for a designer for a paid project",
                    "text": "A small business is looking for a designer to update its product page. Budget not specified.",
                }]

        signal = {
            "title": "Product page design request",
            "platform": "Example public jobs",
            "buyer_need": "A small business needs a product page redesign.",
            "signal_type": "job_post",
            "budget": "Not specified",
            "deadline": "Not specified",
            "posted_date": "2026-12-24",
            "status": "open",
            "buyer_intent_score": 5,
            "fit_score": 4,
            "confidence": 2,
            "rationale": "Specific deliverable requested by a buyer.",
            "next_step": "Check if the listing is still open and review platform terms.",
            "source_url": "https://example.com/jobs/42",
        }
        self.agent.llm = FakeLLM(json.dumps({
            "report": "Найден публичный запрос покупателя.",
            "opportunity": None,
            "action_package": None,
            "buyer_signals": [signal, dict(signal, source_url="https://example.com/not-fetched")],
        }, ensure_ascii=False))
        self.agent.researcher = FakeResearch()
        self.store.add_task("Найти открытые оплачиваемые запросы на дизайн карточек товаров")
        self.agent.run_once()

        rows = self.store.buyer_signals()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], signal["title"])
        reports = list((self.root / "reports").glob("*.md"))
        report = reports[0].read_text(encoding="utf-8")
        self.assertIn("Публичные запросы покупателей", report)
        self.assertIn(signal["source_url"], report)

    def test_run_prepares_local_proposal_for_saved_buyer_signal(self):
        class FakeResearch:
            def research(self, query, limit=3):
                return [
                    {"title": "Public paid project", "url": "https://example.com/jobs/88",
                     "snippet": "Looking for a product page designer",
                     "text": "Buyer needs one product page redesign."},
                    {"title": "Public price guide", "url": "https://example.com/prices",
                     "snippet": "Public comparable price examples",
                     "text": "Public pricing examples for product page design."},
                ]

        signal = {
            "title": "Product page redesign", "platform": "Example jobs",
            "buyer_need": "A buyer needs one product page redesigned.",
            "signal_type": "job_post", "budget": "Not specified", "deadline": "Not specified",
            "posted_date": "2026-12-24", "status": "open", "buyer_intent_score": 5,
            "fit_score": 5, "confidence": 2, "rationale": "Specific deliverable requested.",
            "next_step": "Check the project terms.", "source_url": "https://example.com/jobs/88",
        }
        proposal = {
            "signal_url": signal["source_url"], "title": "Product page redesign offer",
            "scope": "Redesign one product page using buyer-supplied assets.",
            "deliverables": ["Desktop layout", "Mobile layout"],
            "hours_min": 3, "hours_max": 5, "price_amount": 120, "currency": "EUR",
            "pricing_basis": "Based on the fetched public comparable price guide.",
            "platform_fee_percent": 10, "assumptions": "Buyer supplies text and images.",
            "exclusions": "Copywriting and photography are excluded.",
            "client_questions": ["Which shop platform is used?"],
            "proposal_text": "I can prepare the requested layouts after reviewing your assets.",
            "confidence": 2, "source_urls": ["https://example.com/prices"],
        }
        self.agent.llm = FakeLLM(json.dumps({
            "report": "Найден заказ и подготовлен локальный черновик предложения.",
            "opportunity": None, "action_package": None,
            "buyer_signals": [signal], "proposals": [proposal],
        }, ensure_ascii=False))
        self.agent.researcher = FakeResearch()
        self.store.add_task("Найти заказ и подготовить предложение по дизайну страницы")
        self.agent.run_once()

        rows = self.store.proposals()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["estimated_net"], 108)
        proposal_files = list((self.root / "reports" / "proposals").glob("*.md"))
        self.assertEqual(len(proposal_files), 1)
        draft = proposal_files[0].read_text(encoding="utf-8")
        self.assertIn("Черновик отклика", draft)
        self.assertIn("Комиссия площадки: 10.00%", draft)

    def test_daily_limit_is_respected(self):
        for index in range(4):
            self.store.add_task("Автоматическая задача номер " + str(index), origin="auto")
        self.agent.llm = FakeLLM('["Изучить спрос на перевод коротких видео"]')
        self.assertEqual(self.agent.plan_tasks(force=True), 0)
        self.assertEqual(self.agent.llm.calls, 0)


    def test_run_uses_configured_rss_feed_without_leaking_private_feed_url(self):
        class FakeResearch:
            def research(self, query, limit=3):
                return []

            def research_feeds(self, feed_urls, limit=3):
                self.received = feed_urls
                return [{
                    "title": "RSS buyer request",
                    "url": "https://example.com/jobs/rss-7",
                    "snippet": "Buyer needs a short translation.",
                    "text": "Public feed entry: translate a short product guide. Budget unknown.",
                    "published": "2026-12-24",
                    "source_type": "rss",
                }]

        signal = {
            "title": "Short translation request", "platform": "Example RSS",
            "buyer_need": "Translate a short product guide.",
            "signal_type": "job_post", "budget": "Unknown", "deadline": "Unknown",
            "posted_date": "2026-12-24", "status": "open", "buyer_intent_score": 4,
            "fit_score": 5, "confidence": 2, "rationale": "Specific deliverable in feed entry.",
            "next_step": "Open the public listing and verify it is active.",
            "source_url": "https://example.com/jobs/rss-7",
        }
        private_feed_url = "https://example.com/private-feed?token=do-not-leak"
        self.agent.config.buyer_rss_feeds = (private_feed_url,)
        research = FakeResearch()
        self.agent.researcher = research
        self.agent.llm = FakeLLM(json.dumps({
            "report": "Найден запрос из RSS.",
            "opportunity": None, "action_package": None,
            "buyer_signals": [signal],
        }, ensure_ascii=False))
        self.store.add_task("Проверить RSS-запросы на перевод")
        self.agent.run_once()

        self.assertEqual(research.received, (private_feed_url,))
        self.assertEqual(len(self.store.buyer_signals()), 1)
        report = next((self.root / "reports").glob("*.md")).read_text(encoding="utf-8")
        self.assertIn("RSS/Atom: 1", report)
        self.assertIn(signal["source_url"], report)
        self.assertNotIn(private_feed_url, report)
        self.assertNotIn("do-not-leak", report)

    def test_run_builds_portfolio_sample_linked_to_saved_signal_and_proposal(self):
        class FakeResearch:
            def research(self, query, limit=3):
                return []

        signal_url = "https://example.com/jobs/portfolio-demo"
        self.store.save_buyer_signal({
            "source_url": signal_url, "title": "Product page audit request",
            "platform": "Example jobs", "buyer_need": "A buyer needs a clear product page audit.",
            "signal_type": "job_post", "budget": "Unknown", "deadline": "Unknown",
            "posted_date": "2026-12-24", "status": "open", "buyer_intent_score": 5,
            "fit_score": 5, "confidence": 2, "rationale": "Specific deliverable requested.",
            "next_step": "Review the public brief.",
        })
        self.store.save_proposal({
            "signal_url": signal_url, "title": "Product page audit proposal",
            "scope": "Review one product page.", "deliverables": ["Audit report"],
            "hours_min": 2, "hours_max": 3, "exclusions": "No implementation.",
        })
        sample = {
            "signal_url": signal_url,
            "title": "Fictional product page audit",
            "summary": "A fictional audit demonstrates a structured review of a sample product page.",
            "files": [{
                "name": "audit.md",
                "content": "# Demonstration audit\n\nThis fictional audit checks clarity, product details, mobile usability and calls to action using synthetic observations only.\n",
            }],
        }
        self.agent.llm = FakeLLM(json.dumps({
            "report": "Подготовлен демонстрационный образец.",
            "opportunity": None, "action_package": None,
            "portfolio_samples": [sample],
        }, ensure_ascii=False))
        self.agent.researcher = FakeResearch()
        self.store.add_task("Подготовить демонстрационный образец для сохранённого заказа")
        self.agent.run_once()

        rows = self.store.portfolio_samples()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["signal_url"], signal_url)
        self.assertEqual(rows[0]["proposal_title"], "Product page audit proposal")
        artifact = self.root / rows[0]["artifact_path"]
        self.assertTrue((artifact / "audit.md").exists())
        self.assertIn("ДЕМОНСТРАЦИОННЫЙ ОБРАЗЕЦ",
                      (artifact / "PORTFOLIO_INFO.md").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
