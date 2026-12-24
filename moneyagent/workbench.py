"""Deterministic owner workbench for deciding which public leads merit a manual response."""
import re
from datetime import date


UNKNOWN = {"", "unknown", "неизвестно", "неизвестна", "неизвестен", "не выбрана", "не выбрано"}
STOP_WORDS = {
    "about", "after", "also", "and", "are", "for", "from", "need", "needs",
    "the", "this", "with", "you", "your", "buyer", "нужно", "нужен", "нужна",
    "для", "это", "или", "что", "как", "при", "под", "есть", "заказ",
}


def _known(value):
    return isinstance(value, str) and value.strip().casefold() not in UNKNOWN


def _age_days(posted_date, today):
    if not isinstance(posted_date, str) or posted_date.casefold() == "неизвестно":
        return None
    try:
        return max(0, (today - date.fromisoformat(posted_date)).days)
    except ValueError:
        return None


def _tokens(value):
    if not isinstance(value, str):
        return set()
    return {word for word in re.findall(r"[a-zа-яё0-9]{3,}", value.casefold())
            if word not in STOP_WORDS}


def _similar_demand_count(signal, signals):
    own = _tokens(signal.get("buyer_need", ""))
    if not own:
        return 0
    count = 0
    for other in signals:
        if other is signal or other.get("status") != "open":
            continue
        other_tokens = _tokens(other.get("buyer_need", ""))
        union = own | other_tokens
        if union and len(own & other_tokens) / len(union) >= 0.30:
            count += 1
    return count


def _attractiveness(signal, proposal, sample, age, corroborating):
    """A transparent evidence checklist, not a conversion-probability model."""
    intent = signal.get("buyer_intent_score", 0)
    fit = signal.get("fit_score", 0)
    confidence = signal.get("confidence", 0)
    intent = intent if isinstance(intent, (int, float)) and not isinstance(intent, bool) else 0
    fit = fit if isinstance(fit, (int, float)) and not isinstance(fit, bool) else 0
    confidence = confidence if isinstance(confidence, (int, float)) and not isinstance(confidence, bool) else 0

    freshness = 15 if age is not None and age <= 3 else (
        12 if age is not None and age <= 7 else
        9 if age is not None and age <= 14 else
        5 if age is not None and age <= 30 else 0
    )
    budget_known = _known(signal.get("budget"))
    proposal_complete = bool(
        proposal and _known(proposal.get("scope"))
        and proposal.get("deliverables")
        and _known(proposal.get("proposal_text"))
    )
    pricing_evidence = bool(
        proposal and proposal.get("price_amount") is not None
        and proposal.get("source_urls")
    )
    parts = {
        "buyer_intent": round(max(0, min(5, intent)) / 5 * 25),
        "fit": round(max(0, min(5, fit)) / 5 * 20),
        "confidence": round(max(0, min(3, confidence)) / 3 * 10),
        "freshness": freshness,
        "budget": 5 if budget_known else 0,
        "corroboration": min(10, corroborating * 5),
        "proposal": 5 if proposal_complete else 0,
        "sample": 5 if sample else 0,
        "pricing_evidence": 5 if pricing_evidence else 0,
    }
    score = sum(parts.values())
    if signal.get("status") == "closed":
        score = 0
    elif signal.get("status") != "open":
        score = min(score, 45)
    verification_status = signal.get("verification_status", "unverified")
    is_openradar = ("openradar" in str(signal.get("platform", "")).casefold()
                    or verification_status != "unverified")
    if is_openradar and verification_status != "active":
        score = min(score, 35)
    return max(0, min(100, score)), parts


def build_workbench(signals, proposals, portfolio_samples, platforms, today=None):
    """Join saved records and return transparent readiness and buyer-attractiveness scores."""
    today = today or date.today()
    signals = [dict(item) for item in signals]
    proposals_by_url = {item["signal_url"]: dict(item) for item in proposals}
    samples_by_url = {item["signal_url"]: dict(item) for item in portfolio_samples}
    platforms_by_name = {item["name"].strip().casefold(): dict(item) for item in platforms}
    rows = []

    for signal in signals:
        url = signal["source_url"]
        proposal = proposals_by_url.get(url)
        sample = samples_by_url.get(url)
        platform = platforms_by_name.get(signal["platform"].strip().casefold())
        age = _age_days(signal.get("posted_date"), today)
        verification_status = signal.get("verification_status", "unverified")
        is_openradar = ("openradar" in str(signal.get("platform", "")).casefold()
                        or verification_status != "unverified")
        platform_verified = bool(
            platform
            and platform.get("source_urls")
            and _known(platform.get("availability"))
            and _known(platform.get("fees"))
            and _known(platform.get("payout_threshold"))
            and _known(platform.get("payout_timing"))
        )
        price_verified = bool(proposal and proposal.get("price_amount") is not None
                              and proposal.get("source_urls"))
        fee_verified = bool(proposal and proposal.get("platform_fee_percent") is not None)

        score = round(signal.get("priority_score", 0) * 0.55)
        score += 15 if proposal else 0
        score += 15 if sample else 0
        score += 10 if platform_verified else 0
        score += 5 if price_verified and fee_verified else 0
        if signal.get("status") == "closed":
            score = 0
        elif signal.get("status") != "open":
            score = min(score, 65)
        if is_openradar and verification_status != "active":
            score = min(score, 35)
        if age is not None and age > 30:
            score = round(score * (0.75 if age <= 90 else 0.45))
        score = max(0, min(100, score))

        corroborating = _similar_demand_count(signal, signals)
        attractiveness, attractiveness_parts = _attractiveness(
            signal, proposal, sample, age, corroborating
        )
        actions = []
        if signal.get("status") == "closed":
            actions.append("Заказ закрыт: не откликаться, оставить только для истории.")
        else:
            if is_openradar and verification_status != "active":
                actions.append("OpenRadar API не подтвердил активность: не готовить отклик, открыть исходную карточку и проверить вручную.")
            elif is_openradar:
                actions.append("OpenRadar API подтвердил активность; перед откликом ещё раз проверь исходную карточку.")
            if signal.get("status") != "open":
                actions.append("Открыть исходное объявление и вручную подтвердить, что заказ ещё открыт.")
            if age is None:
                actions.append("Уточнить дату публикации и актуальность объявления.")
            elif age > 30:
                actions.append(f"Повторно проверить актуальность: объявлению примерно {age} дн.")
            if not proposal:
                actions.append("Подготовить персональный черновик предложения.")
            if not sample:
                actions.append("Подготовить небольшой демонстрационный образец под задачу.")
            if not platform_verified:
                actions.append("Проверить официальные комиссии, доступность, регистрацию и вывод денег на площадке.")
            if proposal and not price_verified:
                actions.append("Подтвердить цену сопоставимыми источниками; сейчас ценовое обоснование неполное.")
            if proposal and not fee_verified:
                actions.append("Уточнить комиссию площадки по официальному источнику.")
            if signal.get("status") == "open":
                actions.append("Вручную перечитать требования, проверить сроки и решить, подавать ли отклик.")
        rows.append({
            "signal": signal, "proposal": proposal, "sample": sample,
            "platform_info": platform, "platform_verified": platform_verified,
            "price_verified": price_verified, "fee_verified": fee_verified,
            "age_days": age, "readiness_score": score, "actions": actions,
            "attractiveness_score": attractiveness,
            "attractiveness_parts": attractiveness_parts,
            "corroborating_signals": corroborating,
        })

    rows.sort(key=lambda row: (
        row["signal"].get("status") == "open",
        row["attractiveness_score"],
        row["readiness_score"],
        row["signal"].get("priority_score", 0),
    ), reverse=True)
    return rows


def render_workbench(rows):
    lines = [
        "# MoneyAgent — рабочий список заказов", "",
        "Готовность показывает полноту комплекта. Привлекательность — эвристика по спросу, "
        "свежести и подготовке; ни один балл не является вероятностью получения заказа. "
        "Все внешние действия выполняет владелец вручную.", "",
    ]
    if not rows:
        return "\n".join(lines + ["Пока нет сохранённых публичных запросов покупателей.", ""])
    for index, row in enumerate(rows, 1):
        signal = row["signal"]
        status = signal.get("status", "unknown")
        lines.extend([
            f"## {index}. {signal['title']}",
            f"- Привлекательность: **{row['attractiveness_score']}/100** | готовность: **{row['readiness_score']}/100** | статус: **{status}**",
            f"- Факторы: намерение {row['attractiveness_parts']['buyer_intent']}/25, соответствие {row['attractiveness_parts']['fit']}/20, свежесть {row['attractiveness_parts']['freshness']}/15, подтверждение похожими запросами {row['corroborating_signals']}",
            f"- Площадка: {signal['platform']} | дата публикации: {signal['posted_date']}",
            f"- Проверка актуальности: {signal.get('verification_status', 'не выполнялась')}"
            + (f" ({signal.get('last_verified_at')})" if signal.get("last_verified_at") else ""),
            f"- Потребность: {signal['buyer_need']}",
            f"- Бюджет: {signal['budget']} | срок: {signal['deadline']}",
            f"- Исходное объявление: {signal['source_url']}",
            f"- Предложение: {row['proposal']['title'] if row['proposal'] else 'не подготовлено'}",
            f"- Образец: {row['sample']['title'] if row['sample'] else 'не подготовлен'}",
            f"- Условия площадки: {'проверены по сохранённым источникам' if row['platform_verified'] else 'нужна проверка'}",
            "### Следующие действия",
            *[f"- {action}" for action in row["actions"]],
            "",
        ])
    lines.extend([
        "---", "",
        "**Важно:** похожие объявления — только слабое подтверждение повторяемости потребности, "
        "не независимое исследование всего рынка. Демонстрационные образцы не являются клиентскими работами. "
        "Цены и комиссии без подтверждённых источников не считаются известными. "
        "Ни один отклик не отправляется автоматически.", "",
    ])
    return "\n".join(lines)
