"""Descriptive, owner-entered funnel outcome analytics (not predictive probabilities)."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from statistics import median

from moneyagent.funnel import initialize_funnel
from moneyagent.payout_analytics import initialize_ledger


def _parse_time(value: str):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def build_funnel_analytics(db_path) -> dict:
    initialize_funnel(db_path)
    initialize_ledger(db_path)
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        leads = [dict(x) for x in db.execute(
            "SELECT source_url,title,stage,created_at,updated_at FROM earning_funnel"
        ).fetchall()]
        events = [dict(x) for x in db.execute(
            "SELECT source_url,stage,created_at FROM earning_funnel_events ORDER BY id"
        ).fetchall()]
        payments = [dict(x) for x in db.execute(
            "SELECT source_url,platform,gross,fee,net,currency,paid_at FROM payout_ledger"
        ).fetchall()]

    stages = ("discovered", "screened", "proposal_prepared", "sent_manually",
              "replied", "won", "paid")
    reached: dict[str, set[str]] = {stage: set() for stage in stages}
    first_seen: dict[tuple[str, str], datetime] = {}
    for event in events:
        stage, url = event["stage"], event["source_url"]
        if stage in reached:
            reached[stage].add(url)
        stamp = _parse_time(event["created_at"])
        if stamp is not None and (url, stage) not in first_seen:
            first_seen[(url, stage)] = stamp

    payment_urls = {p["source_url"] for p in payments if p["source_url"]}
    linked_payments = [p for p in payments if p["source_url"]]
    linked_leads = len({p["source_url"] for p in linked_payments})
    # A recorded real payment is authoritative evidence of the paid stage,
    # even if the owner forgot to update the funnel manually.
    for payment in linked_payments:
        url = payment["source_url"]
        reached["paid"].add(url)
        stamp = _parse_time(payment["paid_at"])
        if stamp is not None and (url, "paid") not in first_seen:
            first_seen[(url, "paid")] = stamp

    paid_durations = []
    for url in reached["paid"]:
        start, finish = first_seen.get((url, "discovered")), first_seen.get((url, "paid"))
        if start and finish and finish >= start:
            paid_durations.append((finish - start).total_seconds() / 86400)

    current = {}
    for lead in leads:
        current[lead["stage"]] = current.get(lead["stage"], 0) + 1

    conversions = {
        "reply_from_sent": (len(reached["replied"]), len(reached["sent_manually"])),
        "won_from_sent": (len(reached["won"]), len(reached["sent_manually"])),
        "paid_from_won": (len(reached["paid"]), len(reached["won"])),
        "paid_from_discovered": (len(reached["paid"]), len(reached["discovered"])),
    }
    rates = {
        key: {
            "numerator": numerator,
            "denominator": denominator,
            "percent": round(numerator / denominator * 100, 1) if denominator else None,
        }
        for key, (numerator, denominator) in conversions.items()
    }
    currencies = {}
    for payment in payments:
        currency = payment["currency"]
        item = currencies.setdefault(currency, {"payments": 0, "gross": 0.0, "fees": 0.0, "net": 0.0})
        item["payments"] += 1
        item["gross"] += float(payment["gross"])
        item["fees"] += float(payment["fee"])
        item["net"] += float(payment["net"])
    for item in currencies.values():
        for key in ("gross", "fees", "net"):
            item[key] = round(item[key], 2)

    return {
        "lead_count": len(leads),
        "current_stages": current,
        "reached_stages": {stage: len(urls) for stage, urls in reached.items()},
        "conversion_rates": rates,
        "paid_leads_with_timing": len(paid_durations),
        "median_days_to_paid": round(median(paid_durations), 2) if paid_durations else None,
        "payment_count": len(payments),
        "linked_paid_leads": linked_leads,
        "unlinked_payments": sum(1 for p in payments if not p["source_url"]),
        "payment_totals_by_currency": currencies,
        "sample_warning": (
            "Мало наблюдений: не делай выводов о вероятности успеха."
            if len(leads) < 30 or len(reached["sent_manually"]) < 10
            else "Описательная статистика; не является прогнозом."
        ),
        "note": "Считаются только вручную внесённые этапы и фактические выплаты. Пустая ссылка не связывает выплату с заказом.",
    }


def render_funnel_analytics(data: dict) -> str:
    labels = {
        "discovered": "Найдено", "screened": "Проверено",
        "proposal_prepared": "Предложение подготовлено", "sent_manually": "Отправлено",
        "replied": "Ответ", "won": "Получен заказ", "paid": "Оплачено",
    }
    lines = ["# Статистика результатов MoneyAgent", "",
             f"- Всего заказов в воронке: {data['lead_count']}",
             f"- Фактических выплат записано: {data['payment_count']}",
             f"- Заказы со связанной выплатой: {data['linked_paid_leads']}",
             f"- Выплаты без ссылки на заказ: {data['unlinked_payments']}", "",
             "## Сколько лидов достигло этапа"]
    for stage, label in labels.items():
        lines.append(f"- {label}: {data['reached_stages'].get(stage, 0)}")
    lines.extend(["", "## Конверсии по истории этапов"])
    names = {
        "reply_from_sent": "Ответы / отправленные отклики",
        "won_from_sent": "Полученные заказы / отправленные отклики",
        "paid_from_won": "Оплаченные / полученные заказы",
        "paid_from_discovered": "Оплаченные / все найденные",
    }
    for key, label in names.items():
        item = data["conversion_rates"][key]
        value = "н/д" if item["percent"] is None else f"{item['percent']}%"
        lines.append(f"- {label}: {item['numerator']}/{item['denominator']} ({value})")
    days = data["median_days_to_paid"]
    lines.extend(["", f"- Медианное время от обнаружения до оплаты: {days} дн. (по {data['paid_leads_with_timing']} заказам)" if days is not None
                  else "- Время до оплаты: пока недостаточно связанных событий.",
                  "", "## Фактические суммы по валютам"])
    if data["payment_totals_by_currency"]:
        for currency, item in sorted(data["payment_totals_by_currency"].items()):
            lines.append(f"- {currency}: {item['payments']} выплат; валовая {item['gross']:.2f}; комиссии {item['fees']:.2f}; чистая {item['net']:.2f}")
    else:
        lines.append("- Выплат пока нет.")
    lines.extend(["", f"> {data['sample_warning']}", "", data["note"], ""])
    return "\n".join(lines)
