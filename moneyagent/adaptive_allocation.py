"""Evidence-weighted platform effort allocation from owner-recorded outcomes.

Scores are priorities, not probabilities. A fixed exploration share prevents early
small samples from monopolizing discovery.
"""
from __future__ import annotations

import sqlite3
from urllib.parse import urlparse


def _key(value: str) -> str:
    return " ".join(str(value or "").casefold().replace("_", " ").replace("-", " ").split())


def _host(url: str) -> str:
    try:
        return (urlparse(str(url)).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def build_platform_allocation(db_path, candidate_platforms=()) -> dict:
    """Return per-platform outcome evidence and recommended effort shares."""
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        tables = {r["name"] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        if "earning_funnel" not in tables:
            leads = []
        else:
            columns = {r["name"] for r in db.execute("PRAGMA table_info(earning_funnel)")}
            platform_expr = "platform" if "platform" in columns else "'' AS platform"
            leads = [dict(r) for r in db.execute(
                f"SELECT source_url,stage,{platform_expr} FROM earning_funnel"
            )]
        events = ([dict(r) for r in db.execute(
            "SELECT source_url,stage FROM earning_funnel_events"
        )] if "earning_funnel_events" in tables else [])
        payments = ([dict(r) for r in db.execute(
            "SELECT source_url,platform,currency,net FROM payout_ledger"
        )] if "payout_ledger" in tables else [])

    payment_platform = {}
    payment_totals = {}
    for payment in payments:
        url = str(payment.get("source_url") or "")
        platform = str(payment.get("platform") or "").strip()
        if url and platform:
            payment_platform.setdefault(url, platform)
        if platform:
            key = _key(platform)
            item = payment_totals.setdefault(key, {"count": 0, "net_by_currency": {}})
            item["count"] += 1
            currency = str(payment.get("currency") or "UNKNOWN").upper()
            item["net_by_currency"][currency] = round(
                item["net_by_currency"].get(currency, 0.0) + float(payment.get("net") or 0), 2
            )

    rows = {}
    url_platform = {}
    for lead in leads:
        url = str(lead["source_url"])
        name = str(lead.get("platform") or payment_platform.get(url) or _host(url) or "Unknown source")
        key = _key(name)
        url_platform[url] = key
        item = rows.setdefault(key, {
            "platform": name, "leads": set(), "sent": set(), "replied": set(),
            "won": set(), "paid": set(), "lost": set(), "payments": 0,
            "net_by_currency": {},
        })
        item["leads"].add(url)

    for event in events:
        key = url_platform.get(str(event["source_url"]))
        if key not in rows:
            continue
        stage = str(event["stage"])
        stage_key = {"sent_manually": "sent", "replied": "replied",
                     "won": "won", "paid": "paid", "lost": "lost"}.get(stage)
        if stage_key:
            rows[key][stage_key].add(str(event["source_url"]))

    for payment in payments:
        url = str(payment.get("source_url") or "")
        key = url_platform.get(url)
        platform = str(payment.get("platform") or "").strip()
        if key is None and platform:
            key = _key(platform)
            rows.setdefault(key, {
                "platform": platform, "leads": set(), "sent": set(), "replied": set(),
                "won": set(), "paid": set(), "lost": set(), "payments": 0,
                "net_by_currency": {},
            })
        if key in rows:
            rows[key]["payments"] += 1
            currency = str(payment.get("currency") or "UNKNOWN").upper()
            rows[key]["net_by_currency"][currency] = round(
                rows[key]["net_by_currency"].get(currency, 0.0) + float(payment.get("net") or 0), 2
            )
            if url:
                rows[key]["paid"].add(url)

    for name in candidate_platforms:
        label = str(name).strip()
        if label:
            rows.setdefault(_key(label), {
                "platform": label, "leads": set(), "sent": set(), "replied": set(),
                "won": set(), "paid": set(), "lost": set(), "payments": 0,
                "net_by_currency": {},
            })

    result = []
    for key, item in rows.items():
        sent = len(item["sent"])
        reliability = min(1.0, sent / 5.0)
        if sent:
            raw_adjustment = (
                30 * len(item["paid"]) / sent
                + 20 * len(item["won"]) / sent
                + 10 * len(item["replied"]) / sent
                - 10 * len(item["lost"]) / sent
            )
            priority = round(max(25, min(85, 50 + raw_adjustment * reliability)))
        else:
            priority = 50
        result.append({
            "platform": item["platform"],
            "leads": len(item["leads"]), "sent": sent,
            "replied": len(item["replied"]), "won": len(item["won"]),
            "paid": len(item["paid"]), "lost": len(item["lost"]), "payments": item["payments"],
            "priority_score": priority,
            "evidence_strength": "low" if sent < 5 else "growing" if sent < 10 else "usable",
            "net_by_currency": dict(sorted(item["net_by_currency"].items())),
        })

    if not result:
        return {
            "platforms": [], "exploration_share": 100,
            "note": "Пока нет платформ-кандидатов или истории. Все усилия направляются на открытие новых источников.",
        }

    # Reserve 35% explicitly for discovering new sources. Allocate only the
    # remaining 65% among known/candidate platforms using bounded outcomes.
    factors = [max(0.25, row["priority_score"] / 50) for row in result]
    total = sum(factors)
    for row, factor in zip(result, factors):
        row["recommended_share"] = round(65 * factor / total, 1)
    # Rounding may create a small drift; platform shares must sum to 65%.
    drift = round(65 - sum(row["recommended_share"] for row in result), 1)
    result[0]["recommended_share"] = round(result[0]["recommended_share"] + drift, 1)
    result.sort(key=lambda row: (-row["recommended_share"], -row["priority_score"], row["platform"].casefold()))
    return {
        "platforms": result,
        "exploration_share": 35,
        "note": (
            "Распределение — эвристика, не прогноз дохода. 35% усилий резервируются отдельно на новые направления; "
            "65% распределяются по фактическим ответам, заказам и выплатам. При малом числе откликов "
            "влияние результатов автоматически уменьшается. Валюты не суммируются между собой."
        ),
    }


def render_platform_allocation(data: dict) -> str:
    lines = ["# Распределение исследовательских усилий MoneyAgent", "",
             "| Площадка | Доля усилий | Приоритет | Лиды | Отклики | Ответы | Заказы | Оплачено | Потеряно |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in data["platforms"]:
        lines.append(
            f"| {row['platform']} | {row['recommended_share']:.1f}% | {row['priority_score']}/100 "
            f"| {row['leads']} | {row['sent']} | {row['replied']} | {row['won']} | {row['paid']} | {row['lost']} |"
        )
        if row["net_by_currency"]:
            amounts = ", ".join(f"{currency} {amount:.2f}" for currency, amount in row["net_by_currency"].items())
            lines.append(f"  - Фактические чистые выплаты: {amounts}")
        lines.append(f"  - Надёжность выборки: {row['evidence_strength']}; записей выплат: {row['payments']}")
    if not data["platforms"]:
        lines.append("\nПока нет платформ с историей или кандидатов.")
    if data["exploration_share"]:
        lines.append(f"| Новые площадки (исследование) | {data['exploration_share']:.1f}% | — | — | — | — | — | — | — |")
    lines.extend(["", f"> {data['note']}", ""])
    return "\n".join(lines)
