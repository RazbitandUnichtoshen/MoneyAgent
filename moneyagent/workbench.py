"""Deterministic owner workbench for deciding which public leads merit a manual response."""
from datetime import date


UNKNOWN = {"", "unknown", "неизвестно", "неизвестна", "неизвестен", "не выбрана", "не выбрано"}


def _known(value):
    return isinstance(value, str) and value.strip().casefold() not in UNKNOWN


def _age_days(posted_date, today):
    if not isinstance(posted_date, str) or posted_date.casefold() == "неизвестно":
        return None
    try:
        return max(0, (today - date.fromisoformat(posted_date)).days)
    except ValueError:
        return None


def build_workbench(signals, proposals, portfolio_samples, platforms, today=None):
    """Join saved records and return transparent readiness scores and owner actions."""
    today = today or date.today()
    proposals_by_url = {item["signal_url"]: item for item in proposals}
    samples_by_url = {item["signal_url"]: item for item in portfolio_samples}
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
        price_verified = bool(proposal and proposal.get("price_amount") is not None)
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
                actions.append("Определить цену только после проверки сопоставимых ставок; не угадывать.")
            if proposal and not fee_verified:
                actions.append("Уточнить комиссию площадки по официальному источнику.")
            if signal.get("status") == "open":
                actions.append("Вручную перечитать требования, проверить сроки и решить, подавать ли отклик.")
        rows.append({
            "signal": signal, "proposal": proposal, "sample": sample,
            "platform_info": platform, "platform_verified": platform_verified,
            "price_verified": price_verified, "fee_verified": fee_verified,
            "age_days": age, "readiness_score": score, "actions": actions,
        })

    rows.sort(key=lambda row: (
        row["signal"].get("status") == "open",
        row["readiness_score"],
        row["signal"].get("priority_score", 0),
    ), reverse=True)
    return rows


def render_workbench(rows):
    lines = [
        "# MoneyAgent — рабочий список заказов", "",
        "Оценка готовности — внутренняя сортировка, не вероятность получения заказа. "
        "Все внешние действия выполняет владелец вручную.", "",
    ]
    if not rows:
        return "\n".join(lines + ["Пока нет сохранённых публичных запросов покупателей.", ""])
    for index, row in enumerate(rows, 1):
        signal = row["signal"]
        status = signal.get("status", "unknown")
        lines.extend([
            f"## {index}. {signal['title']}",
            f"- Готовность: **{row['readiness_score']}/100** | статус: **{status}** | приоритет сигнала: {signal.get('priority_score', 0)}/100",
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
        "**Важно:** демонстрационные образцы не являются клиентскими работами. "
        "Цены и комиссии без подтверждённых источников не считаются известными. "
        "Ни один отклик не отправляется автоматически.", "",
    ])
    return "\n".join(lines)
