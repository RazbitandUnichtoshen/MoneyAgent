"""Conservative eligibility review for freshly fetched Taskmarket details.

This module never submits work or interacts with wallets. It separates facts
reported by Taskmarket from unknown economics that require human estimation.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation


def _amount(value):
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite() or number < 0:
        return None
    return number / Decimal("1000000")


def review_task(listing: dict, detail: dict, now: datetime | None = None) -> dict:
    """Return a reasoned gate decision; missing fields remain explicitly unknown."""
    now = now or datetime.now(timezone.utc)
    reasons = []
    task_id = listing.get("id")
    if not isinstance(detail, dict) or detail.get("id") != task_id:
        return {"decision": "reject", "reasons": ["detail_id_mismatch"], "economics": {}}

    if str(detail.get("status", "")).lower() != "open":
        reasons.append("status_not_open")
    if str(detail.get("mode", "")).lower() != "bounty":
        reasons.append("mode_not_bounty")
    if detail.get("phase") != "active":
        reasons.append("phase_not_active_or_unknown")
    if detail.get("submissionWindowOpen") is not True:
        reasons.append("submission_window_not_open_or_unknown")
    visibility = detail.get("taskVisibility", "unknown")
    if visibility != "public":
        reasons.append("task_not_confirmed_public")
    for field in ("identity", "verifiedBy"):
        requirements = detail.get(field)
        if requirements is None:
            reasons.append(f"{field}_unknown")
        elif requirements:
            reasons.append(f"{field}_requirements_present")
    payout_gate = detail.get("payoutGate")
    if "payoutGate" not in detail:
        reasons.append("payout_gate_unknown")
    elif payout_gate is not None:
        # The public schema documents a fixed object shape. Do not trust a
        # partial object merely because it happens to contain open=true.
        gate_fields = {
            "hook", "gatingTaskId", "deadline", "gatingPaid", "open",
            "maxDeadline", "gatingFailed", "relinked",
        }
        hook = payout_gate.get("hook") if isinstance(payout_gate, dict) else None
        gating_task_id = payout_gate.get("gatingTaskId") if isinstance(payout_gate, dict) else None
        deadline = payout_gate.get("deadline") if isinstance(payout_gate, dict) else None
        max_deadline = payout_gate.get("maxDeadline") if isinstance(payout_gate, dict) else None
        valid_task_id = (
            gating_task_id is None
            or (isinstance(gating_task_id, str)
                and len(gating_task_id) == 66
                and gating_task_id.startswith("0x")
                and all(char in "0123456789abcdefABCDEF" for char in gating_task_id[2:]))
        )
        valid_deadline = (
            isinstance(deadline, int) and not isinstance(deadline, bool) and deadline > 0
        )
        valid_max_deadline = (
            isinstance(max_deadline, int) and not isinstance(max_deadline, bool)
            and max_deadline >= deadline if valid_deadline else False
        )
        malformed_gate = (
            not isinstance(payout_gate, dict)
            or not gate_fields.issubset(payout_gate)
            or not isinstance(hook, str)
            or len(hook) != 42
            or not hook.startswith("0x")
            or any(char not in "0123456789abcdefABCDEF" for char in hook[2:])
            or not valid_task_id
            or not valid_deadline
            or not valid_max_deadline
            or not isinstance(payout_gate.get("open"), bool)
            or not isinstance(payout_gate.get("gatingPaid"), bool)
            or not isinstance(payout_gate.get("gatingFailed"), bool)
            or not isinstance(payout_gate.get("relinked"), bool)
        )
        if malformed_gate or payout_gate.get("open") is not True:
            # null explicitly means no gate; incomplete or inconsistent
            # objects must fail closed rather than silently pass payout review.
            reasons.append("payout_gate_closed_or_unknown")

    expiry = detail.get("expiryTime")
    if isinstance(expiry, str):
        try:
            expiry_dt = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
            if expiry_dt.tzinfo is None:
                reasons.append("deadline_timezone_missing")
            elif expiry_dt <= now:
                reasons.append("deadline_passed")
        except (ValueError, TypeError, OverflowError):
            reasons.append("deadline_unparseable")
    else:
        reasons.append("deadline_unknown")

    reward = _amount(detail.get("reward"))
    net_reward = _amount(detail.get("netReward"))
    fee_bps = detail.get("platformFeeBps")
    if isinstance(fee_bps, bool) or not isinstance(fee_bps, int) or not 0 <= fee_bps <= 10000:
        fee_bps = None
    warnings = []
    # netReward is authoritative; this only flags inconsistent metadata.
    if reward is not None and net_reward is not None and fee_bps is not None:
        expected_net = reward * Decimal(10000 - fee_bps) / Decimal(10000)
        if abs(net_reward - expected_net) > Decimal("0.000001"):
            warnings.append("reward_net_fee_fields_inconsistent")
    elif reward is not None and net_reward is not None and net_reward > reward:
        warnings.append("net_reward_exceeds_gross_reward")
    submission_visibility = detail.get("submissionVisibility")
    if submission_visibility == "public":
        warnings.append("submissions_publicly_visible")
    elif submission_visibility is None:
        warnings.append("submission_visibility_unknown")
    self_awards = detail.get("requesterSelfAwardCount")
    if isinstance(self_awards, int) and self_awards > 0:
        warnings.append("requester_self_awards_present")
    elif not isinstance(self_awards, int):
        warnings.append("requester_self_award_count_unknown")

    economics = {
        "gross_reward": str(reward) if reward is not None else None,
        "net_reward": str(net_reward) if net_reward is not None else None,
        "platform_fee_bps": fee_bps,
        "currency": listing.get("currency", "unknown"),
        "submission_visibility": submission_visibility or "unknown",
        "requester_self_award_count": self_awards if isinstance(self_awards, int) else None,
        "submission_count": detail.get("submissionCount") if isinstance(detail.get("submissionCount"), int) else None,
        "recent_activity_count": detail.get("recentActivityCount") if isinstance(detail.get("recentActivityCount"), int) else None,
        "estimated_hours": None,
        "hourly_net": None,
        "win_probability": None,
    }
    return {
        "decision": "eligible_for_manual_review" if not reasons else "reject",
        "reasons": reasons,
        "warnings": warnings,
        "economics": economics,
    }


def render_review_report(items: list[dict]) -> str:
    lines = [
        "# Taskmarket — повторная проверка кандидатов",
        "",
        "Каждая карточка запрошена отдельно через GET /api/tasks/{id}.",
        "В список для ручного изучения попадают только задачи с подтверждёнными active phase, открытым окном отправки и публичной видимостью.",
        "Неизвестные часы, вероятность победы и почасовой доход не оцениваются.",
        "",
    ]
    for item in items:
        task, review = item["task"], item["review"]
        lines.extend([f"## {task.get('title', 'Без названия')}", "",
                      f"- Решение: {review.get('decision', 'reject')}",
                      f"- Карточка: {task.get('url', '')}"])
        economics = review.get("economics", {})
        lines.append(f"- Чистая награда API: {economics.get('net_reward') or 'неизвестна'} {economics.get('currency', '')}")
        lines.append(f"- Отправок: {economics.get('submission_count') if economics.get('submission_count') is not None else 'неизвестно'}; активность за 24 ч.: {economics.get('recent_activity_count') if economics.get('recent_activity_count') is not None else 'неизвестно'}")
        lines.append(f"- Почасовой доход: неизвестен; вероятность победы: неизвестна")
        if review.get("reasons"):
            lines.append(f"- Причины отсева: {', '.join(review['reasons'])}")
        if review.get("warnings"):
            lines.append(f"- Предупреждения: {', '.join(review['warnings'])}")
        lines.append(f"- Видимость отправок: {economics.get('submission_visibility', 'unknown')}; self-awards заказчика: {economics.get('requester_self_award_count') if economics.get('requester_self_award_count') is not None else 'неизвестно'}")
        if review.get("detail_error"):
            lines.append(f"- Ошибка повторной проверки: {review['detail_error']}")
        lines.append("")
    lines.extend(["---", "MoneyAgent выполняет только публичные GET-запросы. Регистрация, кошельки, подписи, платежи, заявки и отправка работ не выполняются.", ""])
    return "\n".join(lines)
