"""Validation helpers for public earning-platform facts."""
from datetime import date
from urllib.parse import urlparse


FIELDS = (
    "name", "url", "availability", "registration", "fees",
    "payout_threshold", "payout_timing", "restrictions",
)


def validate_platform(item: dict) -> dict:
    if not isinstance(item, dict):
        raise ValueError("Карточка площадки должна быть объектом.")
    result = {}
    for field in FIELDS:
        value = item.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Не заполнено поле площадки: {field}")
        value = value.strip()
        if len(value) > 1600:
            raise ValueError(f"Слишком длинное поле площадки: {field}")
        result[field] = value

    parsed = urlparse(result["url"])
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL площадки должен быть публичной HTTP(S)-ссылкой.")

    sources = item.get("source_urls")
    if not isinstance(sources, list) or not 1 <= len(sources) <= 8:
        raise ValueError("Нужен хотя бы один и не более восьми URL-источников.")
    clean_sources = []
    for source in sources:
        if not isinstance(source, str):
            raise ValueError("URL источника должен быть строкой.")
        parsed_source = urlparse(source.strip())
        if parsed_source.scheme not in ("http", "https") or not parsed_source.hostname:
            raise ValueError("Источники должны быть публичными HTTP(S)-ссылками.")
        if source.strip() not in clean_sources:
            clean_sources.append(source.strip())

    checked = item.get("checked_date")
    try:
        date.fromisoformat(checked)
    except (TypeError, ValueError):
        raise ValueError("checked_date должен быть датой YYYY-MM-DD.")

    result["source_urls"] = clean_sources
    result["checked_date"] = checked
    return result
