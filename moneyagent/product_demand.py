"""Demand gate for digital products: require multiple independent public buyer signals."""
from __future__ import annotations


def validate_product_demand(signal_urls, known_signals, minimum=2):
    if not isinstance(signal_urls, list):
        raise ValueError("Для цифрового продукта нужен список demand_signal_urls.")
    urls = list(dict.fromkeys(
        value.strip() for value in signal_urls
        if isinstance(value, str) and value.strip()
    ))
    if len(urls) < minimum:
        raise ValueError(f"Для цифрового продукта нужны минимум {minimum} независимых запросов покупателей.")
    indexed = {str(row.get("source_url", "")): row for row in known_signals}
    evidence = []
    for url in urls:
        row = indexed.get(url)
        if row is None:
            raise ValueError("Ссылка спроса не найдена в сохранённых сигналах покупателей.")
        if row.get("status") != "open":
            raise ValueError("Для подтверждения спроса принимаются только открытые объявления.")
        if int(row.get("buyer_intent_score", 0)) < 3 or int(row.get("fit_score", 0)) < 3:
            raise ValueError("Сигнал слишком слабый: нужны buyer_intent_score и fit_score не ниже 3/5.")
        if int(row.get("confidence", 0)) < 1:
            raise ValueError("У сигнала недостаточно подтверждений.")
        evidence.append({
            "source_url": url,
            "title": str(row.get("title", "")),
            "platform": str(row.get("platform", "")),
            "buyer_need": str(row.get("buyer_need", "")),
            "budget": str(row.get("budget", "Неизвестно")),
            "posted_date": str(row.get("posted_date", "Неизвестно")),
            "buyer_intent_score": int(row.get("buyer_intent_score", 0)),
            "fit_score": int(row.get("fit_score", 0)),
        })
    return evidence
