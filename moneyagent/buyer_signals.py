"""Validation for public buyer-intent signals. Store listing URLs, not people's personal data."""
from datetime import date
from urllib.parse import urlparse


SIGNAL_TYPES = {"job_post", "request_for_quote", "tender", "challenge", "service_request"}
STATUSES = {"open", "closed", "unknown"}
TEXT_FIELDS = ("title", "platform", "buyer_need", "budget", "deadline", "posted_date", "rationale", "next_step")


def validate_buyer_signal(item: dict, allowed_source_urls) -> dict:
    if not isinstance(item, dict):
        raise ValueError("Сигнал покупателя должен быть объектом.")
    result = {}
    for field in TEXT_FIELDS:
        value = item.get(field)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 1800:
            raise ValueError(f"Недопустимое поле сигнала покупателя: {field}.")
        result[field] = value.strip()

    signal_type = item.get("signal_type")
    status = item.get("status")
    if not isinstance(signal_type, str) or signal_type not in SIGNAL_TYPES:
        raise ValueError("Неизвестный тип сигнала покупателя.")
    if not isinstance(status, str) or status not in STATUSES:
        raise ValueError("Статус сигнала должен быть open, closed или unknown.")
    result["signal_type"] = signal_type
    result["status"] = status

    for field in ("buyer_intent_score", "fit_score"):
        value = item.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 5:
            raise ValueError(f"{field} должен быть целым числом от 0 до 5.")
        result[field] = value
    confidence = item.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, int) or not 0 <= confidence <= 3:
        raise ValueError("confidence должен быть целым числом от 0 до 3.")
    result["confidence"] = confidence

    posted_date = result["posted_date"]
    if posted_date.lower() != "неизвестно":
        try:
            date.fromisoformat(posted_date)
        except ValueError as exc:
            raise ValueError("posted_date должен быть YYYY-MM-DD или Неизвестно.") from exc

    source_url = item.get("source_url")
    parsed = urlparse(source_url.strip()) if isinstance(source_url, str) else None
    if not parsed or parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Нужна публичная HTTP(S)-ссылка на исходное объявление.")
    if source_url.strip() not in set(allowed_source_urls):
        raise ValueError("Объявление не входит в реально загруженные источники.")
    result["source_url"] = source_url.strip()
    return result


def buyer_signal_priority(item: dict, today=None) -> int:
    """Conservative 0-100 triage score; not a prediction of winning a contract."""
    from datetime import date

    today = today or date.today()
    intent = max(0, min(5, int(item.get("buyer_intent_score", 0))))
    fit = max(0, min(5, int(item.get("fit_score", 0))))
    confidence = max(0, min(3, int(item.get("confidence", 0))))
    status = item.get("status", "unknown")
    base = min(100, intent * 8 + fit * 7 + confidence * 5 +
               (10 if status == "open" else 4 if status == "unknown" else 0))
    posted = item.get("posted_date", "Неизвестно")
    if posted == "Неизвестно":
        freshness = 0.70
    else:
        try:
            age = max(0, (today - date.fromisoformat(posted)).days)
        except (TypeError, ValueError):
            freshness = 0.70
        else:
            freshness = 1.0 if age <= 7 else 0.85 if age <= 30 else 0.65 if age <= 90 else 0.40
    return 0 if status == "closed" else round(base * freshness)
