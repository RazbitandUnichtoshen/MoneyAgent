"""Read-only client for FreeHire's public personal-use job search API.

This feed contains vacancies/contracts, not necessarily buyer-issued freelance projects.
It is intentionally kept separate from buyer_signals and never applies or tracks jobs remotely.
"""
from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from .research import _SafeRedirectHandler, _validate_public_url

API_URL = "https://freehire.me/api/v1/jobs/search"
PUBLIC_JOB_URL = "https://freehire.me/jobs/{slug}"
USER_AGENT = "MoneyAgent/0.1 (personal read-only research)"
MAX_RESPONSE_BYTES = 1_000_000
ALLOWED_EMPLOYMENT_TYPES = {"freelance", "contract"}


def normalize_job(item: dict) -> dict:
    """Validate and normalize one public FreeHire job card."""
    if not isinstance(item, dict):
        raise ValueError("Карточка вакансии должна быть объектом.")
    slug = item.get("public_slug")
    if not isinstance(slug, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,179}", slug):
        raise ValueError("У вакансии отсутствует корректный public_slug.")

    title = item.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("У вакансии отсутствует название.")

    employment = item.get("employment_type") or []
    if isinstance(employment, str):
        employment = [part.strip().lower() for part in employment.split(",") if part.strip()]
    if not isinstance(employment, list):
        employment = []
    employment = sorted({str(value).strip().lower() for value in employment
                         if str(value).strip().lower() in ALLOWED_EMPLOYMENT_TYPES})
    if not employment:
        raise ValueError("Вакансия не помечена как freelance или contract.")

    salary = item.get("salary")
    if not isinstance(salary, dict):
        salary = {}
    regions = item.get("regions")
    countries = item.get("countries")
    return {
        "public_slug": slug,
        "title": title.strip()[:300],
        "company": str(item.get("company") or "Не указана")[:200],
        "location": str(item.get("location") or "Не указано")[:200],
        "employment_type": employment,
        "regions": [str(value)[:80] for value in regions[:20]] if isinstance(regions, list) else [],
        "countries": [str(value)[:8] for value in countries[:30]] if isinstance(countries, list) else [],
        "posted_at": str(item.get("posted_at") or "")[:80],
        "last_seen_at": str(item.get("last_seen_at") or "")[:80],
        "salary": {
            "min": salary.get("min"),
            "max": salary.get("max"),
            "currency": str(salary.get("currency") or "")[:12],
            "period": str(salary.get("period") or "")[:20],
        },
        "description": str(item.get("description") or "")[:12000],
        "source": str(item.get("source") or "FreeHire")[:120],
        "reality": str(item.get("reality") or "unknown")[:40],
        "url": PUBLIC_JOB_URL.format(slug=slug),
        "status": "open",
    }


class FreeHireClient:
    """One bounded public API request; no keys, cookies or account actions."""

    def __init__(self, timeout: int = 12, opener=None):
        self.timeout = max(3, min(int(timeout), 30))
        self.opener = opener or build_opener(_SafeRedirectHandler())

    def search(self, limit: int = 20) -> list[dict]:
        limit = max(1, min(int(limit), 30))
        params = {
            "work_mode": "remote",
            "employment_type": "freelance,contract",
            "open_within_days": "30",
            "regions": "eu",
            "sort": "posted_at",
            "order": "desc",
            "limit": str(limit),
        }
        url = API_URL + "?" + urlencode(params)
        _validate_public_url(API_URL)
        request = Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        })
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                _validate_public_url(response.geturl())
                if response.headers.get_content_type() != "application/json":
                    raise ValueError("FreeHire вернул не JSON.")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            if exc.code == 429:
                raise RuntimeError("FreeHire ограничил частоту запросов; повтори позже.") from exc
            raise RuntimeError(f"FreeHire API вернул HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"FreeHire API временно недоступен: {type(exc).__name__}.") from exc

        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Ответ FreeHire превышает допустимый размер.")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("FreeHire вернул некорректный JSON.") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("Неожиданный формат ответа FreeHire.")

        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        ignored = meta.get("ignored_params") or []
        if ignored:
            names = []
            for item in ignored:
                if isinstance(item, str):
                    names.append(item)
                elif isinstance(item, dict) and isinstance(item.get("param"), str):
                    names.append(item["param"])
            raise ValueError("FreeHire проигнорировал фильтры: " + ", ".join(names or ["неизвестные"]))

        jobs = []
        seen = set()
        for item in payload["data"]:
            try:
                job = normalize_job(item)
            except ValueError:
                continue
            if job["public_slug"] in seen:
                continue
            seen.add(job["public_slug"])
            jobs.append(job)
            if len(jobs) >= limit:
                break
        return jobs


def render_report(jobs: list[dict]) -> str:
    lines = [
        "# Удалённые freelance/contract-вакансии FreeHire",
        "",
        "Источник: https://freehire.me/docs/api",
        "Фильтры: remote, freelance/contract, EU, добавлены в каталог за последние 30 дней.",
        "",
        "Это вакансии/контракты, а не обязательно разовые заказы клиентов. Публичная выдача",
        "не гарантирует, что работодатель принимает кандидатов из любой страны или что выплата",
        "доступна владельцу. Проверяй оригинальные условия перед любым решением.",
        "",
    ]
    if not jobs:
        lines.extend(["Пока нет подходящих объявлений.", ""])
    for index, job in enumerate(jobs, 1):
        salary = job["salary"]
        salary_text = "Не указана"
        if salary["min"] is not None or salary["max"] is not None:
            amount = f"{salary['min'] or '?'}–{salary['max'] or '?'}"
            salary_text = " ".join(part for part in (amount, salary["currency"], salary["period"]) if part)
        lines.extend([
            f"## {index}. {job['title']}",
            "",
            f"- Компания: {job['company']}",
            f"- Формат: {', '.join(job['employment_type'])}",
            f"- География: {', '.join(job['countries'] or job['regions']) or job['location']}",
            f"- Оплата: {salary_text}",
            f"- Опубликовано: {job['posted_at'] or 'неизвестно'}",
            f"- Последняя проверка источником: {job['last_seen_at'] or 'неизвестно'}",
            f"- Реальность объявления: {job['reality']}",
            f"- Карточка: {job['url']}",
            "",
            (job["description"].strip()[:2500] or "Описание не предоставлено."),
            "",
        ])
    lines.extend([
        "---",
        "MoneyAgent только прочитал публичную выдачу. Он не входил в аккаунт, не сохранял",
        "вакансии в профиль FreeHire, не отправлял отклики и не выполнял никаких действий.",
        "",
    ])
    return "\n".join(lines)
