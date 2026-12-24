"""Discover concrete public paid-task candidates without account access."""
from __future__ import annotations
from datetime import datetime, timezone
from urllib.parse import urlparse
import re
from .research import _TextParser

QUERIES = (
    "site:adwadatasolutions.com/contribute/poland open paid task Poland",
    "site:utest.com/projects Poland paid testing project recruiting",
)
SEARCH_RESULT_HOSTS = {"adwadatasolutions.com", "www.adwadatasolutions.com", "utest.com", "www.utest.com"}

def normalize_candidate(item: dict, checked_at: str | None = None) -> dict | None:
    title = str(item.get("title") or "").strip()[:300]
    url = str(item.get("url") or "").strip()
    snippet = str(item.get("snippet") or "").strip()[:1200]
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in SEARCH_RESULT_HOSTS or not title or not url:
        return None
    if host.endswith("adwadatasolutions.com"):
        platform, region, kind = "Adwa", "Poland", "AI data collection / microtask"
    else:
        platform, region, kind = "uTest", "Poland (confirm per project)", "software testing project"
    text = (title + " " + snippet).casefold()
    status = "candidate"
    if any(word in text for word in ("no longer recruiting", "archived", "closed", "expired")):
        status = "closed"
    elif any(word in text for word in ("open", "ongoing", "currently looking", "start this task")):
        status = "possibly_open"
    return {
        "platform": platform, "title": title, "url": url, "region": region,
        "task_type": kind, "opportunity_type": "microtask" if platform == "Adwa" else "project_invitation", "status": status, "pay": "Не указана в доступном публичном фрагменте",
        "deadline": "Неизвестно", "requirements": snippet or "Нужно открыть карточку и проверить требования.",
        "checked_at": checked_at or datetime.now(timezone.utc).isoformat(),
        "verification": "search_index_candidate; требуется открыть исходную карточку и подтвердить доступность в аккаунте",
    }

def discover_task_candidates(researcher, limit: int = 15) -> list[dict]:
    limit = max(1, min(int(limit), 30))
    found, seen = [], set()
    for row in _discover_additional_pages(researcher):
        if row["url"] + "|" + row["title"] not in seen and len(found) < limit:
            found.append(row)
            seen.add(row["url"] + "|" + row["title"])
    if len(found) >= limit:
        return found[:limit]
    # Adwa exposes this individual task page; verify that Poland remains listed.
    adwa_url = "https://adwadatasolutions.com/jobs/record-selfie-videos-in-english"
    try:
        page = researcher._get(adwa_url)
        parser = _TextParser()
        parser.feed(page)
        page_text = " ".join(" ".join(parser.parts).split())
        country_block = re.search(r"Open to people living in(.{0,8000}?)How to start", page_text, re.IGNORECASE)
        if country_block and re.search(r"\bPoland\b", country_block.group(1), re.IGNORECASE):
            row = normalize_candidate({
                "title": "Record short selfie videos in English",
                "url": adwa_url,
                "snippet": "Poland is explicitly listed among eligible countries. Contractor; paid per approved task. Full details are shown after free account sign-in.",
            })
            if row:
                row["requirements"] = "18+; record 30–60 second selfie videos in English on a phone; short English quiz; full task details after free account sign-in."
                row["pay"] = "Paid per approved task; exact amount not public."
                row["verification"] = "public_task_page_fetched; Poland eligibility confirmed on page; account still required for full terms"
                row["profile_requirements"] = {"country": "Poland", "age_18_plus": True, "smartphone": True, "english_min": "basic"}
                row["payout_timing"] = "Within 3 working days after payout request; confirm available method and threshold in account"
                found.append(row)
                seen.add(adwa_url + "|" + row["title"])
    except Exception:
        pass
    if len(found) >= limit:
        return found
    for query in QUERIES:
        remaining = max(1, min(5, limit - len(found)))
        try:
            results = researcher.research(query, limit=min(3, remaining))
        except Exception:
            continue
        for item in results:
            row = normalize_candidate(item)
            row_key = row["url"] + "|" + row["title"] if row else ""
            if not row or row_key in seen:
                continue
            seen.add(row_key)
            found.append(row)
            if len(found) >= limit:
                return found
    return found[:limit]


def _text_from_page(html: str) -> str:
    parser = _TextParser()
    parser.feed(html)
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def _page_candidate(platform: str, title: str, url: str, category: str,
                    region: str, pay: str, requirements: str, verification: str,
                    status: str = "candidate", profile_requirements: dict | None = None,
                    payout_timing: str = "Не указано на публичной странице") -> dict:
    return {
        "platform": platform, "title": title, "url": url, "region": region,
        "task_type": category, "opportunity_type": category, "status": status,
        "pay": pay, "deadline": "Не указано на публичной странице",
        "requirements": requirements,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "verification": verification, "profile_requirements": profile_requirements or {},
        "payout_timing": payout_timing,
    }


def _discover_additional_pages(researcher) -> list[dict]:
    """Fetch specific public listing pages and require page-specific evidence."""
    rows = []
    pages = (
        ("oneforma", "https://www.oneforma.com/projects/"),
        ("ypai", "https://freelancer.ypai.ai/jobs/openings/data-contributor-pl"),
        ("rws", "https://jobs.lever.co/rws/9af75c17-9cfc-47db-9d4e-317235ef5a61"),
    )
    for source, url in pages:
        try:
            page_text = _text_from_page(researcher._get(url))
        except Exception:
            continue
        low = page_text.casefold()
        if source == "oneforma":
            if "poland" not in low or "open projects" not in low:
                continue
            if "delivery text message collection" in low:
                rows.append(_page_candidate(
                    "OneForma", "Delivery Text Message Collection", url, "data_collection_project",
                    "Poland is included in the listed 28 countries",
                    "Paid project; exact rate is not shown on the public listing.",
                    "Collect real delivery SMS for a language-data project. Check the consent, permitted data scope and privacy instructions before contributing; never submit unrelated private messages.",
                    "oneforma_public_projects_page_fetched; project title and Poland availability both present",
                    profile_requirements={"country": "Poland"},
                ))
            if "local maps search evaluator" in low:
                rows.append(_page_candidate(
                    "OneForma", "Local Maps Search Evaluator", url, "remote_evaluation_project",
                    "Poland is included in the listed 17 countries",
                    "Paid per hour; exact rate is not shown on the public listing.",
                    "Evaluate map searches and local business information; listing asks for five years of local familiarity and about ten hours per week.",
                    "oneforma_public_projects_page_fetched; project title and Poland availability both present",
                    profile_requirements={"country": "Poland", "computer": True, "local_years_min": 5, "hours_per_week_min": 10},
                ))
        elif source == "ypai":
            if all(token in low for token in ("applications open", "poland", "pln 44-95 per hour", "paid after approved work")):
                rows.append(_page_candidate(
                    "YPAI", "Data Collection Contributor — Poland", url, "talent_pool_application",
                    "Remote, Poland",
                    "PLN 44–95/hour stated as typical project pay; exact terms are set in each invitation.",
                    "18+; capture audio, video, images or text to a brief. Applications are reviewed by a person; selection and a project invitation are not guaranteed. Payment after approved work via PayPal, Wise or bank transfer.",
                    "ypai_role_page_fetched; applications-open status, Poland, rate range and payment wording present",
                    "applications_open_not_work_guaranteed",
                    profile_requirements={"country": "Poland", "age_18_plus": True},
                    payout_timing="After approved work; exact payment cycle not stated on public page",
                ))
        elif source == "rws":
            if all(token in low for token in ("search engine evaluator - polish (poland)", "gmail", "poland", "11 usd per hour")):
                rows.append(_page_candidate(
                    "RWS TrainAI", "Search Engine Evaluator — Polish (Poland)", url, "contract_role",
                    "Remote, Poland",
                    "Approximately USD 11/hour stated in the application form.",
                    "Polish and English; 18+; 5–20 hours/week; computer and smartphone; training/test; NDA; valid Gmail address is mandatory. Payment via PayPal or bank account.",
                    "rws_lever_job_page_fetched; Poland role, application requirements and approximate rate present",
                    "application_listed",
                    profile_requirements={"country": "Poland", "age_18_plus": True, "english_min": "intermediate", "computer": True, "smartphone": True, "hours_per_week_min": 5},
                    payout_timing="Not stated on the public listing; verify contract and payment schedule before applying",
                ))
    return rows

def render_candidates(items: list[dict]) -> str:
    lines = ["# Конкретные оплачиваемые задания — кандидаты", "",
             "Это результаты публичного поиска, а не подтверждение доступности в личном аккаунте. Перед работой открой карточку, проверь статус, требования, сумму и выплату.", ""]
    if not items:
        lines.append("Подходящих карточек не найдено. Это не доказывает отсутствие заданий: часть каталогов доступна только после входа или загружается JavaScript.")
    for index, row in enumerate(items, 1):
        lines.extend([f"## {index}. {row['title']}", f"- Площадка: {row['platform']} | регион: {row['region']}",
                      f"- Тип: {row['task_type']} | класс: {row.get('opportunity_type', 'candidate')} | статус поиска: {row['status']}",
                      f"- Приоритет первой выплаты: {row.get('first_payment_score', 'не рассчитан')}/100; соответствие профилю: {row.get('fit_score', 'не рассчитано')}% (покрытие требований: {row.get('profile_coverage', 0)}%). Это не вероятность выплаты.",
                      f"- Рекомендуемая доля усилий по площадке: {row.get('adaptive_effort_share', 'не рассчитана')}% (35% общего времени оставляется на новые направления).",
                      f"- Оплата: {row['pay']} | срок: {row['deadline']} | график выплаты: {row.get('payout_timing', 'неизвестно')}",
                      f"- Требования/фрагмент: {row['requirements']}",
                      *[f"  - {reason}" for reason in row.get('score_explanation', [])],
                      f"- Проверка: {row['verification']} | {row['checked_at']}", f"- Карточка: {row['url']}", ""])
    lines.extend(["## Как читать рейтинг",
                  "- Приоритет первой выплаты — эвристика: соответствие известным требованиям, ясность оплаты, известность графика, статус объявления и сложность входа.",
                  "- Соответствие профилю рассчитывается только по известным требованиям; покрытие показывает, какая доля критериев вообще известна. Неизвестные данные не считаются совпадением.",
                  "- Это не статистическая вероятность найма, получения задания или выплаты. Для точной персональной оценки нужно заполнить профиль и проверить доступность в аккаунте.",
                  "## Ограничения",
                  "- Adwa публикует отдельные задания для Польши, но объём и допуск определяются профилем; оплата только за одобренные задания.",
                  "- uTest загружает доску проектов через JavaScript; поисковый результат может быть устаревшим. Не считать его открытым без проверки карточки.",
                  "- YPAI и RWS — заявки в пул/контрактные роли, а не гарантированные немедленные задания; приглашение, проверка и отбор могут занять время.",
                  "- OneForma: проверь условия конкретного проекта и приватность собираемых данных; название и страна в каталоге не гарантируют персональный допуск.",
                  "- Clickworker не добавлен в публичный сборщик: его API предназначен для заказчиков, а список заданий исполнителя зависит от аккаунта.",
                  "- Не платить за доступ, не передавать пароли/одноразовые коды и не выполнять задания с фиктивными отзывами, спамом или подозрительными переводами.", ""])
    return "\n".join(lines)
