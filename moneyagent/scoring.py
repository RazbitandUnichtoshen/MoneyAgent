"""Transparent, deterministic scoring for zero-budget earning opportunities."""

WEIGHTS = {
    "demand": 30,
    "competition": 20,
    "time_to_revenue": 20,
    "cost": 15,
    "risk": 15,
}


def calculate_score(values: dict) -> int:
    """Return a 0-100 score from five 0-5 ratings; higher is always better."""
    total = 0
    for key, weight in WEIGHTS.items():
        value = values.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 5:
            raise ValueError(f"{key} must be a number from 0 to 5")
        total += value * weight
    return round(total / 5)


def validate_opportunity(item):
    if not isinstance(item, dict):
        raise ValueError("opportunity must be an object")
    name = item.get("name")
    summary = item.get("summary")
    next_test = item.get("next_test")
    if not all(isinstance(v, str) and v.strip() for v in (name, summary, next_test)):
        raise ValueError("name, summary and next_test are required")
    if len(name) > 160 or len(summary) > 1200 or len(next_test) > 500:
        raise ValueError("opportunity text is too long")
    scores = {key: item.get(key) for key in WEIGHTS}
    score = calculate_score(scores)
    confidence = item.get("confidence")
    evidence_count = item.get("evidence_count")
    if isinstance(confidence, bool) or not isinstance(confidence, int) or confidence not in (0, 1, 2, 3):
        raise ValueError("confidence must be 0, 1, 2 or 3")
    if isinstance(evidence_count, bool) or not isinstance(evidence_count, int) or not 0 <= evidence_count <= 20:
        raise ValueError("evidence_count must be an integer from 0 to 20")
    return {
        "name": name.strip(),
        "summary": summary.strip(),
        **scores,
        "score": score,
        "confidence": confidence,
        "evidence_count": evidence_count,
        "next_test": next_test.strip(),
    }
