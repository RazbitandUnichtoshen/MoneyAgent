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
ALLOWED = {"adwadatasolutions.com", "www.adwadatasolutions.com", "utest.com", "www.utest.com"}

def normalize_candidate(item: dict, checked_at: str | None = None) -> dict | None:
    title = str(item.get("title") or "").strip()[:300]
    url = str(item.get("url") or "").strip()
    snippet = str(item.get("snippet") or "").strip()[:1200]
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in ALLOWED or not title or not url:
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
        "task_type": kind, "status": status, "pay": "Не указана в доступном публичном фрагменте",
        "deadline": "Неизвестно", "requirements": snippet or "Нужно открыть карточку и проверить требования.",
        "checked_at": checked_at or datetime.now(timezone.utc).isoformat(),
        "verification": "search_index_candidate; требуется открыть исходную карточку и подтвердить доступность в аккаунте",
    }

def discover_task_candidates(researcher, limit: int = 15) -> list[dict]:
    limit = max(1, min(int(limit), 30))
    found, seen = [], set()
    # Adwa exposes this individual task page publicly; verify that Poland remains listed.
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
                found.append(row)
                seen.add(adwa_url)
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
            if not row or row["url"] in seen:
                continue
            seen.add(row["url"])
            found.append(row)
            if len(found) >= limit:
                return found
    return found

def render_candidates(items: list[dict]) -> str:
    lines = ["# Конкретные оплачиваемые задания — кандидаты", "",
             "Это результаты публичного поиска, а не подтверждение доступности в личном аккаунте. Перед работой открой карточку, проверь статус, требования, сумму и выплату.", ""]
    if not items:
        lines.append("Подходящих карточек не найдено. Это не доказывает отсутствие заданий: часть каталогов доступна только после входа или загружается JavaScript.")
    for index, row in enumerate(items, 1):
        lines.extend([f"## {index}. {row['title']}", f"- Площадка: {row['platform']} | регион: {row['region']}",
                      f"- Тип: {row['task_type']} | статус поиска: {row['status']}",
                      f"- Оплата: {row['pay']} | срок: {row['deadline']}",
                      f"- Требования/фрагмент: {row['requirements']}",
                      f"- Проверка: {row['verification']} | {row['checked_at']}", f"- Карточка: {row['url']}", ""])
    lines.extend(["## Ограничения",
                  "- Adwa публикует отдельные задания для Польши, но объём и допуск определяются профилем; оплата только за одобренные задания.",
                  "- uTest загружает доску проектов через JavaScript; поисковый результат может быть устаревшим. Не считать его открытым без проверки карточки.",
                  "- Clickworker не добавлен в публичный сборщик: его API предназначен для заказчиков, а список заданий исполнителя зависит от аккаунта.",
                  "- Не платить за доступ, не передавать пароли/одноразовые коды и не выполнять задания с фиктивными отзывами, спамом или подозрительными переводами.", ""])
    return "\n".join(lines)
