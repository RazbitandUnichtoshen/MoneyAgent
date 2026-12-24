"""Local-only user profile and transparent suitability scoring."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_PROFILE: dict[str, Any] = {
    "country": "Poland",
    "english_level": "unknown",
    "smartphone": True,
    "computer": True,
    "age_18_plus": None,
    "hours_per_week": None,
    "local_years": None,
    "payout_methods": [],
}

ENGLISH_LEVELS = {"unknown": 0, "none": 0, "basic": 1, "intermediate": 2, "advanced": 3, "native": 4}


def load_profile(path: Path) -> dict[str, Any]:
    profile = dict(DEFAULT_PROFILE)
    if path.exists():
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                profile.update(stored)
        except (OSError, ValueError):
            pass
    return profile


def save_profile(path: Path, updates: dict[str, Any], clear_fields: tuple[str, ...] | list[str] = ()) -> dict[str, Any]:
    profile = load_profile(path)
    for key, value in updates.items():
        if value is not None:
            profile[key] = value
    allowed_clear_fields = {"age_18_plus", "hours_per_week", "local_years"}
    for key in clear_fields:
        if key not in allowed_clear_fields:
            raise ValueError(f"Cannot clear profile field: {key}")
        profile[key] = None
    profile["country"] = str(profile.get("country") or "").strip()
    if profile.get("hours_per_week") is not None and not 0 <= float(profile["hours_per_week"]) <= 168:
        raise ValueError("hours_per_week must be between 0 and 168")
    if profile.get("local_years") is not None and not 0 <= float(profile["local_years"]) <= 100:
        raise ValueError("local_years must be between 0 and 100")
    profile["english_level"] = str(profile.get("english_level") or "unknown").lower()
    profile["payout_methods"] = sorted({
        str(value).strip().lower() for value in profile.get("payout_methods", [])
        if str(value).strip()
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return profile


def _check(profile: dict, key: str, required: Any, weight: int, label: str,
           comparator=None) -> tuple[int | None, str]:
    actual = profile.get(key)
    if required is None:
        return None, f"{label}: требование не указано"
    if actual is None or actual == "unknown" or actual == []:
        return None, f"{label}: в профиле не указано"
    passed = comparator(actual, required) if comparator else actual == required
    return (weight if passed else 0), f"{label}: {'подходит' if passed else 'не подходит'}"


def score_candidate(candidate: dict, profile: dict) -> dict:
    """Scores fit and first-payment readiness; neither is a probability."""
    req = candidate.get("profile_requirements") or {}
    checks = [
        _check(profile, "country", req.get("country"), 20, "Страна",
               lambda actual, required: str(actual).casefold() == str(required).casefold()),
        _check(profile, "age_18_plus", req.get("age_18_plus"), 10, "Возраст 18+"),
        _check(profile, "smartphone", req.get("smartphone"), 10, "Смартфон"),
        _check(profile, "computer", req.get("computer"), 10, "Компьютер"),
        _check(profile, "english_level", req.get("english_min"), 20, "Английский",
               lambda actual, required: ENGLISH_LEVELS.get(str(actual).lower(), 0) >= ENGLISH_LEVELS.get(str(required).lower(), 99)),
        _check(profile, "local_years", req.get("local_years_min"), 15, "Знание местности",
               lambda actual, required: float(actual) >= float(required)),
        _check(profile, "hours_per_week", req.get("hours_per_week_min"), 10, "Время в неделю",
               lambda actual, required: float(actual) >= float(required)),
        _check(profile, "payout_methods", req.get("payout_methods_any"), 5, "Способ выплаты",
               lambda actual, required: bool(set(map(str.lower, actual)) & set(map(str.lower, required)))),
    ]
    known = [(score, explanation) for score, explanation in checks if score is not None]
    weights = sum((20, 10, 10, 10, 20, 15, 10, 5)[i] for i, (score, _) in enumerate(checks) if score is not None)
    fit = round(sum(score for score, _ in known) / weights * 100) if weights else None
    coverage = round(weights / 100 * 100)
    mismatch = any(score == 0 for score, _ in known)
    status = str(candidate.get("status", "candidate")).lower()
    opportunity = candidate.get("opportunity_type", "")
    # These are friction/evidence points, not a statistical chance of getting paid.
    payout_clarity = 0
    pay_text = str(candidate.get("pay", "")).lower()
    if any(token in pay_text for token in ("pln", "usd", "eur", "$", "paid per")):
        payout_clarity = 20
    elif "paid" in pay_text or "оплач" in pay_text:
        payout_clarity = 10
    payout_speed = 0
    payout_text = str(candidate.get("payout_timing", "")).lower()
    if any(token in payout_text for token in ("3 working days", "3 рабочих дня", "within 3 days")):
        payout_speed = 20
    elif any(token in payout_text for token in ("weekly", "twice monthly", "weekly", "еженед")):
        payout_speed = 14
    elif payout_text and "unknown" not in payout_text and "неизвест" not in payout_text:
        payout_speed = 10
    access = 20 if status == "possibly_open" else 10 if status in {"candidate", "applications_open_not_work_guaranteed", "application_listed"} else 0
    friction = 20
    if opportunity in {"talent_pool_application", "contract_role"}:
        friction = 3
    elif opportunity in {"data_collection_project", "remote_evaluation_project", "project_invitation"}:
        friction = 6
    elif opportunity == "microtask":
        friction = 10
    fit_component = round((fit or 0) * 0.3)
    first_payment = 0 if mismatch else max(0, min(100, fit_component + payout_clarity + payout_speed + access + friction))
    reasons = [explanation for _, explanation in checks]
    if mismatch:
        reasons.append("Есть известное несоответствие обязательному требованию; приоритет обнулён.")
    if fit is None:
        reasons.append("Профиль почти пуст: оценка соответствия предварительная.")
    return {
        **candidate,
        "fit_score": fit,
        "profile_coverage": coverage,
        "first_payment_score": first_payment,
        "score_explanation": reasons,
        "known_mismatch": mismatch,
    }


def render_profile(profile: dict) -> str:
    fields = (
        ("country", "Страна"), ("english_level", "Английский"),
        ("smartphone", "Смартфон"), ("computer", "Компьютер"),
        ("age_18_plus", "18+"), ("hours_per_week", "Часов в неделю"),
        ("local_years", "Лет знакомства с местностью"),
        ("payout_methods", "Способы выплат"),
    )
    lines = ["Локальный профиль MoneyAgent (хранится только в data/user_profile.json):"]
    lines.extend(f"- {label}: {profile.get(key) if profile.get(key) is not None else 'не указано'}"
                 for key, label in fields)
    lines.append("Неизвестные значения не считаются подтверждёнными.")
    return "\n".join(lines)
