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
    if isinstance(payout_gate, dict) and payout_gate.get("open") is not True:
        reasons.append("payout_gate_closed_or_unknown")

    expiry = detail.get("expiryTime")
    if isinstance(expiry, str):
        try:
            expiry_dt = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
            if expiry_dt.tzinfo is None:
                expiry_dt = expiry_dt.replace(tzinfo=timezone.utc)
            if expiry_dt <= now:
                reasons.append("deadline_passed")
        except ValueError:
            reasons.append("deadline_unparseable")
    else:
        reasons.append("deadline_unknown")

    reward = _amount(detail.get("reward"))
    net_reward = _amount(detail.get("netReward"))
    fee_bps = detail.get("platformFeeBps")
    if not isinstance(fee_bps, int) or not 0 <= fee_bps <= 10000:
        fee_bps = None
    economics = {
        "gross_reward": str(reward) if reward is not None else None,
        "net_reward": str(net_reward) if net_reward is not None else None,
        "platform_fee_bps": fee_bps,
        "currency": listing.get("currency", "unknown"),
        "submission_count": detail.get("submissionCount") if isinstance(detail.get("submissionCount"), int) else None,
        "recent_activity_count": detail.get("recentActivityCount") if isinstance(detail.get("recentActivityCount"), int) else None,
        "estimated_hours": None,
        "hourly_net": None,
        "win_probability": None,
    }
    return {
        "decision": "eligible_for_manual_review" if not reasons else "reject",
        "reasons": reasons,
        "economics": economics,
    }
