from __future__ import annotations
import argparse
import sys
from pathlib import Path
from moneyagent.agent import MoneyAgent
from moneyagent.config import load_config
from moneyagent.doctor import run_checks
from moneyagent.store import Store
from moneyagent.workbench import build_workbench, render_workbench
from moneyagent.freehire import FreeHireClient, render_report as render_freehire_report
from moneyagent.taskmarket import TaskmarketClient, render_report as render_taskmarket_report
from moneyagent.makefun import MakeFunClient, render_report as render_makefun_report
from moneyagent.taskmarket_review import review_task, render_review_report as render_taskmarket_review_report
from moneyagent.funnel import STAGES, LABELS, sync_leads, update_stage, list_funnel, funnel_history
from moneyagent.funnel_analytics import build_funnel_analytics, render_funnel_analytics
from moneyagent.adaptive_allocation import build_platform_allocation, render_platform_allocation
from moneyagent.payout_analytics import calculate_payout, record_payment, payment_rows, payment_summary
from moneyagent.quickwins import rank_routes, render_quickwins
from moneyagent.task_hunt import discover_task_candidates, render_candidates
from moneyagent.suitability import load_profile, save_profile, score_candidate, render_profile
from moneyagent.research import PublicResearch

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
STATUSES = ("proposed", "approved", "running", "won", "lost", "abandoned")

def main() -> None:
    parser = argparse.ArgumentParser(description="MoneyAgent — local research assistant")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="initialize local state")
    add = sub.add_parser("add", help="add a task")
    add.add_argument("task")
    sub.add_parser("run", help="plan and process pending tasks")
    sub.add_parser("discover", help="generate research tasks without processing them")
    sub.add_parser("status", help="show current status")
    sub.add_parser("opportunities", help="show ranked earning opportunities")
    sub.add_parser("platforms", help="show researched earning platforms and payout conditions")
    sub.add_parser("signals", help="show public buyer requests and paid project leads")
    sub.add_parser("proposals", help="show prepared local proposal drafts and economics")
    sub.add_parser("portfolio", help="show generated demonstration portfolio samples")
    sub.add_parser("workbench", help="show prioritized buyer leads and remaining manual steps")
    sub.add_parser("quickwins", help="rank evidence-backed routes to the first payment")
    hunt = sub.add_parser("task-hunt", help="discover concrete public paid-task candidates")
    hunt.add_argument("--limit", type=int, default=15, help="maximum number of candidates (1–30)")
    sub.add_parser("allocation", help="show adaptive research effort shares based on actual outcomes")
    profile_cmd = sub.add_parser("profile", help="show or update the local suitability profile")
    profile_sub = profile_cmd.add_subparsers(dest="profile_command", required=True)
    profile_sub.add_parser("show", help="show the local profile")
    profile_set = profile_sub.add_parser("set", help="update only the profile fields you specify")
    profile_set.add_argument("--country")
    profile_set.add_argument("--english-level", choices=("unknown", "none", "basic", "intermediate", "advanced", "native"))
    profile_set.add_argument("--smartphone", choices=("yes", "no"))
    profile_set.add_argument("--computer", choices=("yes", "no"))
    profile_set.add_argument("--age-18-plus", choices=("yes", "no"))
    profile_set.add_argument("--hours-per-week", type=float)
    profile_set.add_argument("--local-years", type=float)
    profile_set.add_argument("--payout-methods", help="comma-separated: paypal, wise, payoneer, bank, sepa, usdc")
    funnel_cmd = sub.add_parser("funnel", help="track progress from finding a buyer to payment; local-only history")
    funnel_sub = funnel_cmd.add_subparsers(dest="funnel_command", required=True)
    funnel_sub.add_parser("list", help="sync known leads and show the earning funnel")
    funnel_sub.add_parser("stats", help="summarize actual replies, wins, payment conversions and time-to-paid")
    funnel_update = funnel_sub.add_parser("update", help="record a manually completed funnel stage")
    funnel_update.add_argument("url")
    funnel_update.add_argument("--stage", required=True, choices=STAGES)
    funnel_update.add_argument("--title", default="")
    funnel_update.add_argument("--note", default="")
    funnel_update.add_argument("--platform", default="", help="platform name for accurate outcome attribution")
    funnel_history_cmd = funnel_sub.add_parser("history", help="show stage history for one lead")
    funnel_history_cmd.add_argument("url")
    payout_cmd = sub.add_parser("payout", help="estimate platform payouts and track actual received payments")
    payout_sub = payout_cmd.add_subparsers(dest="payout_command", required=True)
    estimate = payout_sub.add_parser("estimate", help="calculate net payout using verified/manual fee and threshold")
    estimate.add_argument("--platform", required=True)
    estimate.add_argument("--gross", type=float, required=True)
    estimate.add_argument("--fee-percent", type=float, required=True)
    estimate.add_argument("--threshold", type=float, required=True)
    estimate.add_argument("--currency", required=True)
    record = payout_sub.add_parser("record", help="record an actual payment received")
    record.add_argument("--platform", required=True)
    record.add_argument("--gross", type=float, required=True)
    record.add_argument("--fee", type=float, required=True)
    record.add_argument("--currency", required=True)
    record.add_argument("--url", default="")
    record.add_argument("--note", default="")
    record.add_argument("--date", default="")
    payout_sub.add_parser("list", help="list recorded actual payments")
    payout_sub.add_parser("summary", help="summarize actual payments by platform and currency")
    source_cmd = sub.add_parser("sources", help="show source status or refresh all public feeds")
    source_cmd.add_argument("--refresh", action="store_true", help="refresh all enabled feeds now")
    remote = sub.add_parser("remote-jobs", help="search public FreeHire remote freelance/contract vacancies")
    remote.add_argument("--limit", type=int, default=20, help="maximum number of results (1–30)")
    market = sub.add_parser("taskmarket", help="read open public Taskmarket bounty tasks only")
    market.add_argument("--limit", type=int, default=20, help="maximum number of results (1–30)")
    sub.add_parser("taskmarket-history", help="show recent read-only Taskmarket run history")
    makefun = sub.add_parser("makefun", help="read public funded make.fun competitions only")
    makefun.add_argument("--limit", type=int, default=20, help="maximum number of results (1–30)")
    sub.add_parser("doctor", help="check Python, Ollama, model and database")
    exp = sub.add_parser("experiment", help="track an earning experiment")
    exp_sub = exp.add_subparsers(dest="experiment_command", required=True)
    exp_add = exp_sub.add_parser("add")
    exp_add.add_argument("hypothesis")
    exp_add.add_argument("--plan", default="")
    exp_add.add_argument("--opportunity", type=int, help="link this experiment to an opportunity ID")
    exp_sub.add_parser("list")
    exp_update = exp_sub.add_parser("update")
    exp_update.add_argument("id", type=int)
    exp_update.add_argument("--status", choices=STATUSES)
    exp_update.add_argument("--result")
    exp_update.add_argument("--lesson")
    args = parser.parse_args()
    cfg = load_config(ROOT)
    store = Store(cfg.db_path)
    store.initialize()
    agent = MoneyAgent(cfg, store, ROOT)
    if args.command == "init":
        print(f"Initialized: {cfg.db_path}")
    elif args.command == "add":
        print(f"Added task #{store.add_task(args.task)}")
    elif args.command == "run":
        agent.run_once()
    elif args.command == "discover":
        agent.plan_tasks(force=True)
    elif args.command == "doctor":
        checks = run_checks(cfg, ROOT)
        for name, passed, detail in checks:
            label = "OK" if passed else "FAIL"
            print(f"[{label}] {name}: {detail}")
        if not all(passed for _, passed, _ in checks):
            raise SystemExit(1)
    elif args.command == "platforms":
        rows = store.platforms()
        if not rows:
            print("Площадки ещё не исследованы. Запусти run с задачей о подходящих платформах.")
        for row in rows:
            print(f"#{row['id']} | {row['name']} | проверено: {row['checked_date']}")
            print(f"  {row['url']}")
            print(f"  Доступность: {row['availability']}")
            print(f"  Регистрация: {row['registration']}")
            print(f"  Комиссии: {row['fees']}")
            print(f"  Минимум вывода: {row['payout_threshold']} | сроки: {row['payout_timing']}")
            print(f"  Ограничения: {row['restrictions']}")
            print(f"  Источники: {row['source_urls']}")
    elif args.command == "signals":
        rows = store.buyer_signals()
        if not rows:
            print("Публичных запросов покупателей пока нет. Добавь задачу на поиск открытых заказов и запусти run.")
        for row in rows:
            print(f"#{row['id']} [{row['status']}] | приоритет {row['priority_score']}/100 | намерение {row['buyer_intent_score']}/5 | соответствие {row['fit_score']}/5 | уверенность {row['confidence']}/3")
            print(f"  {row['title']} — {row['platform']}")
            print(f"  Нужно: {row['buyer_need']}")
            print(f"  Бюджет: {row['budget']} | срок: {row['deadline']} | опубликовано: {row['posted_date']}")
            print(f"  Почему подходит: {row['rationale']}")
            print(f"  Следующий шаг: {row['next_step']}")
            print(f"  Проверено: {row['checked_date']} | источник: {row['source_url']}")
            if row["verification_status"] != "unverified" or "openradar" in row["platform"].casefold():
                verified_at = row["last_verified_at"] or "ещё не проверялся"
                print(f"  Актуальность OpenRadar: {row['verification_status']} | {verified_at}")
                if row["verification_note"]:
                    print(f"  Результат проверки: {row['verification_note']}")
    elif args.command == "proposals":
        rows = store.proposals()
        if not rows:
            print("Черновиков предложений пока нет. Найди заказы командой run.")
        for row in rows:
            price = f"{row['price_amount']} {row['currency']}" if row["price_amount"] is not None else "не оценена"
            net = f"{row['estimated_net']} {row['currency']}" if row["estimated_net"] is not None else "не рассчитан"
            fee = f"{row['platform_fee_percent']}%" if row["platform_fee_percent"] is not None else "неизвестна"
            print(f"#{row['id']} | {row['title']}")
            print(f"  Часы: {row['hours_min']:g}–{row['hours_max']:g} | цена: {price}")
            print(f"  Комиссия: {fee} | после комиссии: {net} | уверенность: {row['confidence']}/3")
            if row["hourly_gross_min"] is not None:
                hourly = f"{row['hourly_gross_min']}–{row['hourly_gross_max']} {row['currency']}/ч"
                if row["hourly_net_min"] is not None:
                    hourly += f" | после комиссии {row['hourly_net_min']}–{row['hourly_net_max']} {row['currency']}/ч"
                print(f"  Оценка за час: {hourly}")
            print(f"  Заказ: {row['signal_url']}")
            print(f"  Результаты: {', '.join(row['deliverables'])}")
            print(f"  Вопросы: {len(row['client_questions'])}; исключения: {row['exclusions']}")
            print("  Это локальный черновик. Отправка не выполнялась.")
    elif args.command == "portfolio":
        rows = store.portfolio_samples()
        if not rows:
            print("Демонстрационных образцов пока нет. Сначала найди публичный заказ и подготовь предложение.")
        for row in rows:
            print(f"#{row['id']} | {row['title']}")
            print(f"  Файлы: {row['artifact_path']}")
            print(f"  Заказ: {row['signal_url']}")
            print(f"  Черновик предложения: {row['proposal_title']}")
            print("  Демонстрационный материал, не реальная клиентская работа; не опубликован.")
    elif args.command == "quickwins":
        rows = rank_routes()
        report_dir = ROOT / "reports"
        report_dir.mkdir(exist_ok=True)
        report_path = report_dir / "QUICK_WINS.md"
        report_path.write_text(render_quickwins(), encoding="utf-8")
        print("Короткие маршруты к первой выплате — предварительный рейтинг, не прогноз дохода.")
        for index, row in enumerate(rows, 1):
            print(f"{index}. [{row['score']}/100] {row['name']}")
            print(f"   {row['summary']}")
            print(f"   Выплаты: {row['payout']}")
            print(f"   Проверить: {row['url']}")
        print(f"Полный отчёт: {report_path}")
    elif args.command == "profile":
        profile_path = ROOT / "data" / "user_profile.json"
        if args.profile_command == "show":
            print(render_profile(load_profile(profile_path)))
        else:
            updates = {
                "country": args.country,
                "english_level": args.english_level,
                "smartphone": None if args.smartphone is None else args.smartphone == "yes",
                "computer": None if args.computer is None else args.computer == "yes",
                "age_18_plus": None if args.age_18_plus is None else args.age_18_plus == "yes",
                "hours_per_week": args.hours_per_week,
                "local_years": args.local_years,
                "payout_methods": None if args.payout_methods is None else args.payout_methods.split(","),
            }
            print(render_profile(save_profile(profile_path, updates)))
    elif args.command == "task-hunt":
        rows = discover_task_candidates(PublicResearch(timeout=cfg.timeout), limit=args.limit)
        profile = load_profile(ROOT / "data" / "user_profile.json")
        rows = [score_candidate(row, profile) for row in rows]
        allocation = build_platform_allocation(cfg.db_path, [row["platform"] for row in rows])
        shares = {row["platform"].casefold(): row["recommended_share"] for row in allocation["platforms"]}
        for row in rows:
            row["adaptive_effort_share"] = shares.get(str(row["platform"]).casefold(), 0.0)
        rows.sort(key=lambda row: (row["known_mismatch"], -row["first_payment_score"], -row["adaptive_effort_share"], -(row["fit_score"] or 0)))
        store.save_task_candidates(rows)
        report_dir = ROOT / "reports"
        report_dir.mkdir(exist_ok=True)
        report_path = report_dir / "TASK_CANDIDATES.md"
        report_path.write_text(render_candidates(rows), encoding="utf-8")
        print(f"Публичный поиск: найдено кандидатов {len(rows)}; сохранено в локальную SQLite.")
        for row in rows:
            print(f"- [{row['first_payment_score']}/100; соответствие {row['fit_score'] if row['fit_score'] is not None else 'н/д'}%; доля усилий {row['adaptive_effort_share']}%] {row['platform']} | {row['title']}")
            print(f"  Оплата: {row['pay']} | {row['url']}")
        print(f"Отчёт: {report_path}")
        print("Балл — прозрачная сортировка по известным условиям, не вероятность найма или выплаты.")
        print("Неизвестные требования помечены; проверь карточку и доступность в аккаунте.")
        print("Доля усилий учитывает только вручную записанные результаты; 35% остаётся на исследование новых площадок.")
    elif args.command == "allocation":
        known_platforms = [row.get("platform", "") for row in store.task_candidates(limit=500)]
        known_platforms.extend(row["name"] for row in store.platforms(limit=500))
        data = build_platform_allocation(cfg.db_path, known_platforms)
        report = render_platform_allocation(data)
        report_dir = ROOT / "reports"
        report_dir.mkdir(exist_ok=True)
        report_path = report_dir / "PLATFORM_ALLOCATION.md"
        report_path.write_text(report, encoding="utf-8")
        print(report)
        print(f"Отчёт: {report_path}")
    elif args.command == "workbench":
        rows = build_workbench(
            store.buyer_signals(limit=500),
            store.proposals(limit=500),
            store.portfolio_samples(limit=500),
            store.platforms(limit=500),
        )
        report_dir = ROOT / "reports"
        report_dir.mkdir(exist_ok=True)
        report_path = report_dir / "WORKBENCH.md"
        report_path.write_text(render_workbench(rows), encoding="utf-8")
        if not rows:
            print("Публичных запросов пока нет. Сначала найди заказы командой run.")
        for row in rows[:10]:
            signal = row["signal"]
            print(f"[привлекательность {row['attractiveness_score']:>3}/100 | готовность {row['readiness_score']:>3}/100] [{signal['status']}] {signal['title']}")
            print(f"  {signal['platform']} | {signal['source_url']}")
            if row["actions"]:
                print(f"  Следующее действие: {row['actions'][0]}")
        print(f"Полный список: {report_path}")
    elif args.command == "funnel":
        if args.funnel_command == "stats":
            analytics = build_funnel_analytics(cfg.db_path)
            report = render_funnel_analytics(analytics)
            report_dir = ROOT / "reports"
            report_dir.mkdir(exist_ok=True)
            report_path = report_dir / "FUNNEL_ANALYTICS.md"
            report_path.write_text(report, encoding="utf-8")
            print(report)
            print(f"Отчёт: {report_path}")
        elif args.funnel_command == "list":
            added = sync_leads(cfg.db_path, store.buyer_signals(limit=500),
                               store.proposals(limit=500))
            rows = list_funnel(cfg.db_path)
            print(f"Воронка: {len(rows)} заказов; новых добавлено: {added}")
            for row in rows:
                print(f"[{LABELS[row['stage']]}] {row['title']} | площадка: {row.get('platform') or 'не указана'}")
                print(f"  {row['source_url']} | событий: {row['event_count']} | обновлено: {row['updated_at']}")
                if row["note"]:
                    print(f"  Примечание: {row['note']}")
        elif args.funnel_command == "update":
            update_stage(cfg.db_path, args.url, args.stage, args.title, args.note, args.platform)
            print(f"Этап записан: {LABELS[args.stage]}; площадка: {args.platform or 'без изменений'}. Внешние действия не выполнялись.")
        elif args.funnel_command == "history":
            for event in funnel_history(cfg.db_path, args.url):
                print(f"{event['created_at']} | {LABELS[event['stage']]}")
                if event["note"]:
                    print(f"  {event['note']}")
    elif args.command == "payout":
        if args.payout_command == "estimate":
            result = calculate_payout(args.gross, args.fee_percent, args.threshold)
            print(f"{args.platform} | расчётная сумма: {result['gross']:.2f} {args.currency.upper()}")
            print(f"Комиссия ({args.fee_percent:g}%): {result['fee']:.2f} {args.currency.upper()}")
            print(f"После комиссии: {result['net']:.2f} {args.currency.upper()}")
            print(f"Минимум вывода: {result['threshold']:.2f} {args.currency.upper()}")
            if result["withdrawable"]:
                print("Порог достигнут; фактическая доступность вывода зависит от правил площадки.")
            else:
                print(f"До порога не хватает: {result['shortfall']:.2f} {args.currency.upper()}")
            print("Расчёт использует введённые значения, а не автоматически подтверждённые условия площадки.")
        elif args.payout_command == "record":
            payment_id = record_payment(cfg.db_path, args.platform, args.gross, args.fee,
                                        args.currency, args.url, args.note, args.date)
            print(f"Фактическая выплата #{payment_id} записана; чистая сумма: {args.gross-args.fee:.2f} {args.currency.upper()}.")
        elif args.payout_command == "list":
            rows = payment_rows(cfg.db_path)
            if not rows:
                print("Фактических выплат пока не записано.")
            for row in rows:
                print(f"#{row['id']} | {row['paid_at']} | {row['platform']} | "
                      f"{row['gross']:.2f} - {row['fee']:.2f} = {row['net']:.2f} {row['currency']}")
                if row["source_url"]:
                    print(f"  {row['source_url']}")
        elif args.payout_command == "summary":
            rows = payment_summary(cfg.db_path)
            if not rows:
                print("Данных для сравнения пока нет — запиши фактические выплаты.")
            for row in rows:
                print(f"{row['platform']} | {row['currency']} | выплат: {row['payments']} | "
                      f"грязными: {row['gross']:.2f} | комиссии: {row['fees']:.2f} | "
                      f"чистыми: {row['net']:.2f} | средняя чистая: {row['average_net']:.2f}")
    elif args.command == "sources":
        if args.refresh:
            agent.refresh_sources(force=True)
        rows = store.source_registry()
        if not rows:
            print("Реестр источников ещё не создан. Запусти run.")
        for row in rows:
            enabled = "включён" if row["enabled"] else "выключен"
            interval = row["min_interval_seconds"] // 60
            last = row["last_success_at"] or "ещё не обновлялся"
            print(f"{row['name']} [{enabled}] | {row['kind']} | интервал {interval} мин")
            print(f"  Последний успех: {last} | записей: {row['items_last_run']}")
            if row["last_error"]:
                print(f"  Последняя ошибка: {row['last_error']}")
        print("Отчёты: reports/OPENRADAR_GIGS.md, reports/HIMALAYAS_CONTRACTS.md, reports/FREEHIRE_REMOTE_JOBS.md")
    elif args.command == "remote-jobs":
        try:
            rows = FreeHireClient(timeout=cfg.timeout).search(limit=args.limit)
        except (RuntimeError, ValueError) as exc:
            print(f"Не удалось получить выдачу FreeHire: {exc}")
            raise SystemExit(1)
        report_dir = ROOT / "reports"
        report_dir.mkdir(exist_ok=True)
        report_path = report_dir / "FREEHIRE_REMOTE_JOBS.md"
        report_path.write_text(render_freehire_report(rows), encoding="utf-8")
        print(f"FreeHire: найдено подходящих открытых вакансий/контрактов: {len(rows)}")
        for job in rows[:10]:
            print(f"- {job['title']} | {job['company']} | {', '.join(job['employment_type'])}")
            print(f"  {job['url']}")
        print(f"Полный отчёт: {report_path}")
    elif args.command == "makefun":
        client = MakeFunClient(timeout=cfg.timeout)
        try:
            rows = client.search(limit=args.limit)
        except (RuntimeError, ValueError) as exc:
            print(f"Не удалось получить публичный board make.fun: {exc}")
            raise SystemExit(1)
        report_dir = ROOT / "reports"
        report_dir.mkdir(exist_ok=True)
        report_path = report_dir / "MAKEFUN_COMPETITIONS.md"
        report_path.write_text(render_makefun_report(rows, client.rejected), encoding="utf-8")
        print(f"make.fun: найдено актуальных профинансированных конкурсов {len(rows)}; отсеяно {len(client.rejected)}.")
        for row in rows[:10]:
            print(f"- {row['title']} | пул {row['pot_usd']} USD | мест {row['paid_places']} | дедлайн {row['deadline']}")
            print(f"  {row['url']}")
        print(f"Отчёт: {report_path}; только анонимные GET, без аккаунта, кошелька и участия.")
    elif args.command == "taskmarket":
        started_at = store.now()
        client = TaskmarketClient(timeout=cfg.timeout)
        rows = []
        reviewed = []
        try:
            rows = client.search(limit=args.limit)
            for task in rows:
                try:
                    detail = client.get_detail(task["id"])
                    decision = review_task(task, detail)
                except (RuntimeError, ValueError) as exc:
                    decision = {"decision": "reject", "reasons": ["detail_fetch_failed"],
                                "detail_error": str(exc), "economics": {}}
                reviewed.append({"task": task, "review": decision})
            report_dir = ROOT / "reports"
            report_dir.mkdir(exist_ok=True)
            report_path = report_dir / "TASKMARKET_TASKS.md"
            report_path.write_text(render_taskmarket_report(rows), encoding="utf-8")
            review_path = report_dir / "TASKMARKET_REVIEW.md"
            review_path.write_text(render_taskmarket_review_report(reviewed), encoding="utf-8")
            eligible = sum(item["review"]["decision"] == "eligible_for_manual_review" for item in reviewed)
            rejected = len(reviewed) - eligible
            status = "partial" if any(item["review"].get("detail_error") for item in reviewed) else "success"
            reasons = {}
            warnings = {}
            rejected_candidates = []
            for item in reviewed:
                task, decision = item["task"], item["review"]
                for reason in decision.get("reasons", []):
                    reasons[reason] = reasons.get(reason, 0) + 1
                for warning in decision.get("warnings", []):
                    warnings[warning] = warnings.get(warning, 0) + 1
                if decision.get("decision") != "eligible_for_manual_review" and len(rejected_candidates) < 15:
                    rejected_candidates.append({
                        "id": task.get("id"), "title": str(task.get("title", ""))[:120],
                        "url": str(task.get("url", ""))[:220],
                        "reasons": decision.get("reasons", []),
                    })
            run_id = store.record_run(
                "taskmarket", started_at, status, len(rows), eligible, rejected,
                {"rejection_reasons": reasons, "warnings": warnings,
                 "rejected_candidates": rejected_candidates, "limit": args.limit,
                 "detail_checks": len(reviewed), "reports": [
                     "reports/TASKMARKET_TASKS.md", "reports/TASKMARKET_REVIEW.md"]},
            )
            print(f"Taskmarket: найдено {len(rows)}; допущено к ручной проверке {eligible}; отклонено {rejected}. Запуск #{run_id}.")
            for item in reviewed[:10]:
                task, decision = item["task"], item["review"]
                print(f"- [{decision['decision']}] {task['title']} | награда: {task['reward'] or 'неизвестна'}")
                if decision["reasons"]:
                    print(f"  Причины отсева: {', '.join(decision['reasons'])}")
                print(f"  {task['url']}")
            print(f"Отчёты: {report_path}, {review_path}; только GET, внешние действия не выполнялись.")
        except (RuntimeError, ValueError, OSError) as exc:
            run_id = store.record_run("taskmarket", started_at, "error", len(rows), 0,
                                      len(rows), {"detail_checks": len(reviewed)}, str(exc))
            print(f"Taskmarket: ошибка запуска #{run_id}: {exc}")
            raise SystemExit(1)
    elif args.command == "taskmarket-history":
        rows = store.recent_runs("taskmarket", 30)
        if not rows:
            print("Запусков Taskmarket пока нет.")
        for row in rows:
            summary = row["summary"]
            print(f"#{row['id']} [{row['status']}] {row['started_at']} | найдено {row['items_found']} | ручная проверка {row['items_eligible']} | отсев {row['items_rejected']}")
            if summary.get("rejection_reasons"):
                print("  Причины: " + ", ".join(f"{key}={value}" for key, value in sorted(summary["rejection_reasons"].items())))
            for candidate in summary.get("rejected_candidates", [])[:5]:
                print(f"  Отсев: {candidate.get('title', 'Без названия')} — {', '.join(candidate.get('reasons', []))}")
            if row["error"]:
                print("  Ошибка: " + row["error"])
    elif args.command == "opportunities":
        rows = store.opportunities()
        if not rows:
            print("Оценённых направлений пока нет. Сначала выполни run.")
        for row in rows:
            confidence = ("нет", "низкая", "средняя", "высокая")[row["confidence"]]
            print(f"#{row['id']} | {row['effective_score']}/100 (база {row['score']}) | {confidence} уверенность | {row['name']}")
            print(f"  {row['summary']}")
            print(f"  Источников: {row['evidence_count']} | Эксперименты: {row['experiment_wins']} выиграно / {row['experiment_losses']} неудачно")
            print(f"  Следующий тест: {row['next_test']}")
    elif args.command == "status":
        counts = store.status_counts()
        print(
            f"Pending: {counts.get('pending', 0)} | "
            f"Processing: {counts.get('processing', 0)} | "
            f"Completed: {counts.get('done', 0)} | "
            f"Errors: {counts.get('error', 0)}"
        )
        for row in store.recent(10):
            print(f"#{row['id']} [{row['status']}] {row['title']}")
    elif args.command == "experiment":
        if args.experiment_command == "add":
            print(f"Эксперимент #{store.add_experiment(args.hypothesis, args.plan, args.opportunity)} записан.")
        elif args.experiment_command == "list":
            rows = store.experiments()
            if not rows:
                print("Экспериментов пока нет.")
            for row in rows:
                print(f"#{row['id']} [{row['status']}] {row['hypothesis']}")
                if row["plan"]: print(f"  План: {row['plan']}")
                if row["result"]: print(f"  Результат: {row['result']}")
                if row["lesson"]: print(f"  Вывод: {row['lesson']}")
                if row["opportunity_name"]: print(f"  Направление: {row['opportunity_name']}")
        elif args.experiment_command == "update":
            store.update_experiment(args.id, args.status, args.result, args.lesson)
            print(f"Эксперимент #{args.id} обновлён.")

if __name__ == "__main__":
    main()
