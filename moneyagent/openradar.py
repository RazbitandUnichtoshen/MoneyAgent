"""Read-only guest client for OpenRadar's public gig feed.

OpenRadar code is AGPL-3.0; its research data is published under CC BY 4.0.
This module uses the documented HTTP API and does not copy OpenRadar code.
"""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener

from .research import _SafeRedirectHandler, _validate_public_url

API_URL = "https://openradar.fun/api/leads"
LEAD_URL = API_URL + "/{lead_id}"
USER_AGENT = "MoneyAgent/0.1 (personal read-only research)"
MAX_RESPONSE_BYTES = 1_000_000


def normalize_gig(item: dict) -> dict:
    if not isinstance(item, dict):
        raise ValueError("Карточка OpenRadar должна быть объектом.")
    if item.get("type") != "gig":
        raise ValueError("OpenRadar record is not a gig.")
    title = item.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("У заказа OpenRadar нет названия.")
    url = item.get("canonicalUrl") or item.get("url")
    if not isinstance(url, str):
        raise ValueError("У заказа OpenRadar нет ссылки.")
    _validate_public_url(url)
    remote = item.get("isRemote") is True or item.get("workplaceType") == "remote"
    if not remote:
        raise ValueError("Заказ не подтверждён как удалённый.")

    source_ref = item.get("sourceRef") if isinstance(item.get("sourceRef"), dict) else {}
    skills = item.get("skills") if isinstance(item.get("skills"), list) else []
    score = item.get("score")
    score = score if isinstance(score, int) and not isinstance(score, bool) else None
    if score is not None and score < 45:
        raise ValueError("Оценка заказа ниже минимального порога.")
    budget = item.get("budget")
    if isinstance(budget, bool) or not isinstance(budget, (int, float)):
        budget = None
    published = str(item.get("publishedAt") or item.get("createdAt") or "")[:80]
    text = str(item.get("text") or "")[:12000]
    platform = str(source_ref.get("platform") or "OpenRadar")[:120]
    return {
        "id": str(item.get("id") or url)[:200],
        "type": "gig",
        "title": title.strip()[:300],
        "url": url,
        "text": text,
        "snippet": (text[:900] or str(item.get("category") or "Публичный заказ")[:900]),
        "published": published,
        "platform": platform,
        "budget": budget,
        "currency": str(item.get("currency") or "")[:12],
        "payment_period": str(item.get("paymentPeriod") or "")[:30],
        "score": score,
        "verdict": str(item.get("verdict") or "unknown")[:30],
        "skills": [str(value)[:80] for value in skills[:20]],
        "is_remote": True,
        "source_type": "openradar_gig",
        "attribution": "OpenRadar — research data CC BY 4.0",
    }


class OpenRadarClient:
    def __init__(self, timeout: int = 12, opener=None):
        self.timeout = max(3, min(int(timeout), 30))
        self.opener = opener or build_opener(_SafeRedirectHandler())

    def verify_gig(self, external_id: str, expected_url: str | None = None) -> dict:
        """Re-read one public lead and require an explicit passing live gate."""
        if not isinstance(external_id, str) or not external_id.strip() or len(external_id) > 200:
            raise ValueError("Некорректный ID заказа OpenRadar.")
        url = LEAD_URL.format(lead_id=quote(external_id.strip(), safe=""))
        _validate_public_url(url)
        request = Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        })
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                _validate_public_url(response.geturl())
                if response.headers.get_content_type() != "application/json":
                    raise ValueError("OpenRadar вернул не JSON при проверке заказа.")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            if exc.code == 404:
                return {"status": "not_found", "item": None,
                        "note": "Карточка не найдена или пока недоступна гостевому уровню."}
            if exc.code == 429:
                raise RuntimeError("OpenRadar ограничил частоту проверок; повтори позже.") from exc
            raise RuntimeError(f"OpenRadar API вернул HTTP {exc.code} при проверке заказа.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"OpenRadar временно недоступен: {type(exc).__name__}.") from exc

        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Ответ OpenRadar превышает допустимый размер.")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("OpenRadar вернул некорректный JSON при проверке заказа.") from exc
        if isinstance(payload, dict) and isinstance(payload.get("lead"), dict):
            payload = payload["lead"]
        if not isinstance(payload, dict):
            raise ValueError("Неожиданный формат карточки OpenRadar.")
        if str(payload.get("id") or "") != external_id:
            return {"status": "unknown", "item": None,
                    "note": "ID в ответе не совпадает с запрошенным."}
        if payload.get("type") != "gig":
            return {"status": "ineligible", "item": None,
                    "note": "Карточка больше не является заказом покупателя."}

        gates = payload.get("gates")
        if not isinstance(gates, list):
            gates = []
        live_gate = next((gate for gate in gates
                          if isinstance(gate, dict) and str(gate.get("name", "")).casefold() == "live"), None)
        if live_gate is None or not isinstance(live_gate.get("pass"), bool):
            return {"status": "unknown", "item": None,
                    "note": "API не вернул однозначную проверку активности заказа."}
        if live_gate["pass"] is False:
            return {"status": "closed", "item": None,
                    "note": str(live_gate.get("note") or "OpenRadar пометил заказ как неактивный.")[:500]}

        failed_gates = [gate for gate in gates
                        if isinstance(gate, dict) and gate is not live_gate and gate.get("pass") is False]
        if failed_gates:
            note = "; ".join(str(gate.get("note") or gate.get("name") or "проверка не пройдена")
                             for gate in failed_gates)
            return {"status": "ineligible", "item": None, "note": note[:500]}

        try:
            item = normalize_gig(payload)
        except ValueError as exc:
            return {"status": "ineligible", "item": None, "note": str(exc)[:500]}
        if expected_url and item["url"] != expected_url:
            return {"status": "changed_url", "item": item,
                    "note": "Ссылка карточки изменилась; требуется ручная сверка."}
        return {"status": "active", "item": item,
                "note": str(live_gate.get("note") or "OpenRadar подтвердил, что заказ активен.")[:500]}

    def search_gigs(self, limit: int = 20) -> list[dict]:
        limit = max(1, min(int(limit), 30))
        params = {
            "type": "gig",
            "workplace": "remote",
            "sort": "new",
            "min_score": "45",
            "exclude_flags": "channel_ad,digest,mlm,outstaff,mystery_shopper",
            "limit": str(limit),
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
                    raise ValueError("OpenRadar вернул не JSON.")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            if exc.code == 429:
                raise RuntimeError("OpenRadar ограничил частоту запросов; повтори позже.") from exc
            raise RuntimeError(f"OpenRadar API вернул HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"OpenRadar временно недоступен: {type(exc).__name__}.") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Ответ OpenRadar превышает допустимый размер.")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("OpenRadar вернул некорректный JSON.") from exc
        rows = payload if isinstance(payload, list) else (
            payload.get("leads", payload.get("items", [])) if isinstance(payload, dict) else None
        )
        if not isinstance(rows, list):
            raise ValueError("Неожиданный формат ответа OpenRadar.")
        jobs, seen = [], set()
        for row in rows:
            try:
                item = normalize_gig(row)
            except ValueError:
                continue
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            jobs.append(item)
            if len(jobs) >= limit:
                break
        return jobs


def render_report(items: list[dict]) -> str:
    lines = [
        "# Удалённые заказы OpenRadar",
        "",
        "Источник: https://openradar.fun",
        "API: https://openradar.fun/docs",
        "Гостевая выдача бесплатная, без ключа, с задержкой и без контактных данных.",
        "Данные исследования: CC BY 4.0. При повторном распространении требуется атрибуция.",
        "MoneyAgent использует выдачу локально и не публикует её третьим лицам.",
        "",
    ]
    if not items:
        lines.extend(["Подходящих заказов пока нет.", ""])
    for index, item in enumerate(items, 1):
        budget = "Не указан"
        if item["budget"] is not None:
            budget = f"{item['budget']:g} {item['currency']}".strip()
            if item["payment_period"]:
                budget += f" ({item['payment_period']})"
        lines.extend([
            f"## {index}. {item['title']}",
            "",
            f"- Площадка-источник: {item['platform']}",
            f"- Бюджет: {budget}",
            f"- Опубликовано: {item['published'] or 'неизвестно'}",
            f"- Оценка OpenRadar: {item['score'] if item['score'] is not None else 'нет'}/100",
            f"- Вердикт источника: {item['verdict']}",
            f"- Навыки: {', '.join(item['skills']) or 'не указаны'}",
            f"- Оригинал: {item['url']}",
            "",
            item["text"][:3000] or "Описание отсутствует.",
            "",
        ])
    return "\n".join(lines)
