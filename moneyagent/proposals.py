"""Local-only proposal preparation for public buyer signals."""
import math
from datetime import date
from urllib.parse import urlparse


def validate_proposal(item: dict, known_signal_urls, fetched_source_urls) -> dict:
    if not isinstance(item, dict):
        raise ValueError("Предложение должно быть объектом.")
    text_fields = (
        "signal_url", "title", "scope", "pricing_basis", "currency",
        "assumptions", "exclusions", "proposal_text",
    )
    result = {}
    for key in text_fields:
        value = item.get(key)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 12000:
            raise ValueError("Некорректное поле предложения: " + key)
        result[key] = value.strip()

    parsed = urlparse(result["signal_url"])
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Нужна публичная ссылка на заказ.")
    if result["signal_url"] not in set(known_signal_urls):
        raise ValueError("Предложение не связано с сохранённым сигналом покупателя.")

    for key in ("hours_min", "hours_max"):
        value = item.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 < value <= 1000:
            raise ValueError(key + " должен быть числом от 0 до 1000.")
        result[key] = float(value)
    if result["hours_min"] > result["hours_max"]:
        raise ValueError("Минимальные часы не могут превышать максимальные.")

    for key in ("price_amount", "platform_fee_percent"):
        value = item.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0):
            raise ValueError(key + " должен быть положительным числом или null.")
        if key == "platform_fee_percent" and value is not None and value > 100:
            raise ValueError("Комиссия должна быть от 0 до 100%.")
        result[key] = float(value) if value is not None else None

    if result["price_amount"] is not None and result["price_amount"] <= 0:
        raise ValueError("Цена должна быть больше нуля.")
    sources = item.get("source_urls")
    if not isinstance(sources, list) or any(not isinstance(url, str) for url in sources):
        raise ValueError("source_urls должен быть списком ссылок.")
    result["source_urls"] = list(dict.fromkeys(url.strip() for url in sources if url.strip()))
    if not set(result["source_urls"]).issubset(set(fetched_source_urls)):
        raise ValueError("Ценовые источники должны быть реально загруженными страницами.")
    if result["price_amount"] is not None and not result["source_urls"]:
        raise ValueError("Цена без проверенного публичного ценового источника запрещена.")

    deliverables = item.get("deliverables")
    questions = item.get("client_questions")
    if not isinstance(deliverables, list) or not 1 <= len(deliverables) <= 15:
        raise ValueError("Нужно от 1 до 15 результатов работы.")
    if not isinstance(questions, list) or len(questions) > 10:
        raise ValueError("Некорректный список уточняющих вопросов.")
    for key, values in (("deliverables", deliverables), ("client_questions", questions)):
        if any(not isinstance(value, str) or not value.strip() or len(value) > 1000 for value in values):
            raise ValueError("Некорректный список: " + key)
        result[key] = [value.strip() for value in values]

    confidence = item.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, int) or not 0 <= confidence <= 3:
        raise ValueError("Уверенность должна быть от 0 до 3.")
    result["confidence"] = confidence
    fee = result["platform_fee_percent"]
    amount = result["price_amount"]
    result["estimated_net"] = round(amount * (1 - fee / 100), 2) if amount is not None and fee is not None else None
    result["hourly_gross_min"] = round(amount / result["hours_max"], 2) if amount is not None else None
    result["hourly_gross_max"] = round(amount / result["hours_min"], 2) if amount is not None else None
    result["hourly_net_min"] = round(result["estimated_net"] / result["hours_max"], 2) if result["estimated_net"] is not None else None
    result["hourly_net_max"] = round(result["estimated_net"] / result["hours_min"], 2) if result["estimated_net"] is not None else None
    result["checked_date"] = date.today().isoformat()
    return result


def render_proposal(item: dict) -> str:
    price = (f"{item['price_amount']:.2f} {item['currency']}" if item["price_amount"] is not None
             else "Не оценена: нет подтверждённых сопоставимых цен")
    fee = f"{item['platform_fee_percent']:.2f}%" if item["platform_fee_percent"] is not None else "Неизвестна"
    net = f"{item['estimated_net']:.2f} {item['currency']}" if item["estimated_net"] is not None else "Не рассчитан"
    hourly = "Не рассчитана"
    if item.get("hourly_gross_min") is not None:
        hourly = f"{item['hourly_gross_min']:.2f}–{item['hourly_gross_max']:.2f} {item['currency']}/ч"
        if item.get("hourly_net_min") is not None:
            hourly += f"; после комиссии {item['hourly_net_min']:.2f}–{item['hourly_net_max']:.2f} {item['currency']}/ч"
    lines = [
        "# " + item["title"], "",
        "**Исходный заказ:** " + item["signal_url"], "",
        "## Объём и результаты", item["scope"], "",
        *["- " + value for value in item["deliverables"]], "",
        f"## Трудозатраты: {item['hours_min']:g}–{item['hours_max']:g} ч.",
        "Это предварительная оценка по описанию, не гарантия фактического времени.", "",
        f"## Цена: {price}", item["pricing_basis"], "",
        f"Комиссия площадки: {fee}. Оценка после комиссии: {net}. Оценка за час: {hourly}.",\n        "Налоги, конвертация и прочие удержания не учтены.", "",
        "## Предположения", item["assumptions"], "",
        "## Не входит в объём", item["exclusions"], "",
        "## Что уточнить",
        *["- " + value for value in item["client_questions"]], "",
        "## Черновик отклика", item["proposal_text"], "",
        f"Уверенность: {item['confidence']}/3. Дата подготовки: {item['checked_date']}.",
        "Не отправлять без проверки владельцем; никаких сообщений или заявок автоматически не отправляется.",
    ]
    if item["source_urls"]:
        lines += ["", "## Источники цен", *["- " + url for url in item["source_urls"]]]
    return "\n".join(lines) + "\n"
