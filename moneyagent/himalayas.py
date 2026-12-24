"""Read-only public Himalayas API client for Poland-eligible contractor roles."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, build_opener

from .research import _SafeRedirectHandler, _validate_public_url

API_URL = "https://himalayas.app/jobs/api/search"
USER_AGENT = "MoneyAgent/0.1 (personal read-only research)"
MAX_RESPONSE_BYTES = 1_000_000


class _DescriptionParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip += 1
        elif tag in {"p", "br", "div", "li", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"} and self.skip:
            self.skip -= 1
        elif tag in {"p", "div", "li"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            cleaned = " ".join(data.split())
            if cleaned:
                self.parts.append(cleaned)


def _clean_html(value: str) -> str:
    parser = _DescriptionParser()
    parser.feed(value or "")
    return " ".join(" ".join(parser.parts).split())[:12000]


def _poland_timezone_eligible(restrictions) -> bool:
    if not isinstance(restrictions, list):
        return False
    if not restrictions:
        return True
    for value in restrictions:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if float(value) == 1.0:
                return True
        elif isinstance(value, str):
            cleaned = value.strip().upper().replace("UTC", "").replace(" ", "")
            try:
                if float(cleaned) == 1.0:
                    return True
            except ValueError:
                continue
    return False


def normalize_job(item: dict) -> dict:
    if not isinstance(item, dict):
        raise ValueError("Карточка Himalayas должна быть объектом.")
    guid = item.get("guid")
    title = item.get("title")
    link = item.get("applicationLink")
    if not isinstance(guid, str) or not guid.strip():
        raise ValueError("У вакансии Himalayas нет guid.")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("У вакансии Himalayas нет названия.")
    if not isinstance(link, str):
        raise ValueError("У вакансии Himalayas нет ссылки на карточку.")
    _validate_public_url(link)
    employment = str(item.get("employmentType") or "")
    if employment not in {"Contractor", "Temporary"}:
        raise ValueError("Вакансия не относится к Contractor/Temporary.")
    restrictions = item.get("locationRestrictions")
    if not isinstance(restrictions, list):
        raise ValueError("У вакансии некорректны ограничения по стране.")
    if restrictions and not any(
        str(value).strip().lower() in {"pl", "poland", "polska"} for value in restrictions
    ):
        raise ValueError("Вакансия недоступна кандидатам из Польши.")
    timezone_restrictions = item.get("timezoneRestrictions")
    if not _poland_timezone_eligible(timezone_restrictions):
        raise ValueError("Вакансия не подходит по стандартному часовому поясу Польши (UTC+1).")
    pub_date = item.get("pubDate")
    expiry_date = item.get("expiryDate")
    try:
        posted = datetime.fromtimestamp(float(pub_date), tz=timezone.utc).isoformat() if pub_date else ""
    except (ValueError, TypeError, OSError, OverflowError):
        posted = ""
    try:
        expiry = datetime.fromtimestamp(float(expiry_date), tz=timezone.utc).isoformat() if expiry_date else ""
    except (ValueError, TypeError, OSError, OverflowError):
        expiry = ""
    return {
        "id": guid[:300],
        "title": title.strip()[:300],
        "company": str(item.get("companyName") or "Не указана")[:200],
        "employment_type": employment,
        "location_restrictions": [str(x)[:80] for x in restrictions[:30]] if isinstance(restrictions, list) else [],
        "timezone_restrictions": timezone_restrictions if isinstance(timezone_restrictions, list) else [],
        "min_salary": item.get("minSalary") if isinstance(item.get("minSalary"), (int, float)) else None,
        "max_salary": item.get("maxSalary") if isinstance(item.get("maxSalary"), (int, float)) else None,
        "currency": str(item.get("currency") or "")[:12],
        "salary_period": str(item.get("salaryPeriod") or "annual")[:30],
        "posted": posted,
        "expiry_date": expiry,
        "excerpt": str(item.get("excerpt") or "")[:1200],
        "description": _clean_html(str(item.get("description") or "")),
        "url": link,
        "source_type": "himalayas_contract",
    }


class HimalayasClient:
    def __init__(self, timeout: int = 12, opener=None):
        self.timeout = max(3, min(int(timeout), 30))
        self.opener = opener or build_opener(_SafeRedirectHandler())

    def verify_job(self, job: dict) -> dict:
        """Check a listing through the documented single-job API endpoint."""
        if not isinstance(job, dict) or not isinstance(job.get("url"), str):
            raise ValueError("Для проверки вакансии нужна исходная ссылка Himalayas.")
        parsed = urlsplit(job["url"])
        if (parsed.scheme != "https" or parsed.hostname != "himalayas.app"
                or parsed.username or parsed.password or parsed.port not in (None, 443)):
            raise ValueError("Недопустимый домен или формат ссылки Himalayas.")
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) != 4 or parts[0] != "companies" or parts[2] != "jobs":
            raise ValueError("Ссылка не соответствует формату карточки Himalayas.")
        company, slug = parts[1], parts[3]
        endpoint = (
            "https://himalayas.app/jobs/api/companies/"
            + quote(company, safe="") + "/jobs/" + quote(slug, safe="")
        )
        _validate_public_url(endpoint)
        request = Request(endpoint, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        })
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                _validate_public_url(response.geturl())
                if response.headers.get_content_type() != "application/json":
                    raise ValueError("Himalayas вернул не JSON при проверке вакансии.")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            if exc.code == 410:
                return {"status": "closed", "job": None, "note": "Himalayas подтвердил, что вакансия закрыта."}
            if exc.code == 404:
                return {"status": "not_found", "job": None, "note": "Карточка не найдена в API Himalayas."}
            if exc.code == 429:
                raise RuntimeError("Himalayas ограничил частоту проверок; повтори позже.") from exc
            raise RuntimeError(f"Himalayas API вернул HTTP {exc.code} при проверке вакансии.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Himalayas API временно недоступен: {type(exc).__name__}.") from exc

        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Ответ Himalayas превышает допустимый размер.")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Himalayas вернул некорректный JSON при проверке вакансии.") from exc
        item = payload.get("job") if isinstance(payload, dict) else None
        if not isinstance(item, dict):
            return {"status": "unknown", "job": None, "note": "API не вернул объект job."}
        if str(item.get("guid") or "") != str(job.get("id") or ""):
            return {"status": "changed", "job": None, "note": "ID карточки изменился; требуется ручная сверка."}
        try:
            fresh = normalize_job(item)
        except ValueError as exc:
            return {"status": "ineligible", "job": None, "note": str(exc)[:500]}
        if fresh["url"] != job["url"]:
            return {"status": "changed", "job": fresh, "note": "Ссылка карточки изменилась; требуется ручная сверка."}
        if fresh["expiry_date"]:
            try:
                expires = datetime.fromisoformat(fresh["expiry_date"])
                if expires <= datetime.now(timezone.utc):
                    return {"status": "expired", "job": None, "note": "Срок публикации по expiryDate уже истёк."}
            except ValueError:
                pass
        return {"status": "open", "job": fresh, "note": "Himalayas подтвердил, что вакансия открыта."}

    def search_contracts(self, country: str = "PL", limit: int = 20) -> list[dict]:
        limit = max(1, min(int(limit), 20))
        params = {
            "country": country.upper(),
            "employment_type": "Contractor,Temporary",
            "sort": "recent",
            "page": "1",
        }
        _validate_public_url(API_URL)
        request = Request(API_URL + "?" + urlencode(params), headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        })
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                _validate_public_url(response.geturl())
                if response.headers.get_content_type() != "application/json":
                    raise ValueError("Himalayas вернул не JSON.")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            if exc.code == 429:
                raise RuntimeError("Himalayas ограничил частоту запросов; повтори позже.") from exc
            raise RuntimeError(f"Himalayas API вернул HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Himalayas API временно недоступен: {type(exc).__name__}.") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Ответ Himalayas превышает допустимый размер.")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Himalayas вернул некорректный JSON.") from exc
        rows = payload.get("jobs") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise ValueError("Неожиданный формат ответа Himalayas.")
        jobs, seen = [], set()
        for row in rows:
            try:
                job = normalize_job(row)
            except ValueError:
                continue
            if job["id"] in seen:
                continue
            seen.add(job["id"])
            jobs.append(job)
            if len(jobs) >= limit:
                break
        return jobs


def render_report(jobs: list[dict], rejected: list[dict] | None = None) -> str:
    lines = [
        "# Удалённые контрактные вакансии Himalayas",
        "",
        "Источник: https://himalayas.app",
        "API: https://himalayas.app/api",
        "Фильтры: кандидаты из Польши, Contractor/Temporary, сортировка по свежести.",
        "Публичный API бесплатный, без ключа; ответы могут кэшироваться до часа и дольше.",
        "MoneyAgent сохраняет отчёт локально. Каждая карточка проверяется через официальный single-job API.",
        "В отчёт попадают только вакансии, которые API подтвердил как открытые; закрытые и отсутствующие исключаются.",
        "Перед откликом проверь актуальность, навыки, график, оплату и требования работодателя.",
        "",
    ]
    if not jobs:
        lines.extend(["Подходящих вакансий пока нет.", ""])
    for index, job in enumerate(jobs, 1):
        salary = "Не указана"
        if job["min_salary"] is not None or job["max_salary"] is not None:
            salary = f"{job['min_salary'] if job['min_salary'] is not None else '?'}–{job['max_salary'] if job['max_salary'] is not None else '?'} {job['currency']} / {job['salary_period']}"
        lines.extend([
            f"## {index}. {job['title']}",
            "",
            f"- Компания: {job['company']}",
            f"- Тип: {job['employment_type']}",
            f"- Ограничения по стране: {', '.join(job['location_restrictions']) or 'нет'}",
            f"- Часовые пояса: {', '.join(map(str, job['timezone_restrictions'])) or 'не ограничены/не указаны'}",
            f"- Оплата: {salary}",
            f"- Обновлено: {job['posted'] or 'неизвестно'}",
            f"- Срок публикации до: {job['expiry_date'] or 'не указан'}",
            f"- Страница / отклик на Himalayas: {job['url']}",
            "",
            job["excerpt"] or job["description"][:2500] or "Описание отсутствует.",
            "",
        ])
    if rejected:
        lines.extend(["---", "", "## Исключены при проверке актуальности", ""])
        for item in rejected:
            lines.extend([
                f"- {item.get('title', 'Без названия')} — {item.get('status', 'unknown')}: "
                f"{item.get('note', 'Не подтверждено')}",
                f"  {item.get('url', '')}",
            ])
        lines.append("")
    lines.extend([
        "Проверка выполняется через документированный endpoint Himalayas: "
        "200 — открыта, 410 — закрыта, 404 — не найдена. "
        "При ошибке API вакансия исключается из списка до следующей проверки.",
        "",
    ])
    return "\n".join(lines)
