"""Anonymous, read-only Taskmarket task discovery."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from .research import _SafeRedirectHandler, _validate_public_url

API_URL = "https://api.taskmarket.dev/api/tasks"
TASK_URL = "https://taskmarket.dev/tasks/{task_id}"
MAX_RESPONSE_BYTES = 1_500_000


def normalize_task(item, now=None):
    if not isinstance(item, dict):
        raise ValueError("Invalid task")
    task_id = item.get("id")
    if not isinstance(task_id, str) or not task_id.startswith("0x") or len(task_id) != 66:
        raise ValueError("Invalid task id")
    title = item.get("title") or item.get("description")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Missing task description")
    if str(item.get("status", "")).lower() != "open":
        raise ValueError("Task is not open")
    if str(item.get("mode", "")).lower() != "bounty":
        raise ValueError("Task is not a bounty")
    def money(value):
        if value is None:
            return None
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError):
            return None
        return str(number / Decimal("1000000")) if number.is_finite() and number >= 0 else None
    fee = item.get("platformFeeBps")
    try:
        fee = int(fee) if fee is not None and 0 <= int(fee) <= 10000 else None
    except (TypeError, ValueError):
        fee = None
    tags = item.get("tags")
    expiry = item.get("expiryTime")
    expiry_status = "unknown"
    if isinstance(expiry, (int, float)) and not isinstance(expiry, bool):
        try:
            expiry_dt = datetime.fromtimestamp(expiry, timezone.utc)
        except (OverflowError, OSError, ValueError):
            expiry_dt = None
    elif isinstance(expiry, str) and expiry.strip():
        try:
            expiry_dt = datetime.fromisoformat(expiry.strip().replace("Z", "+00:00"))
            if expiry_dt.tzinfo is None:
                expiry_dt = None
            else:
                expiry_dt = expiry_dt.astimezone(timezone.utc)
        except ValueError:
            expiry_dt = None
    else:
        expiry_dt = None
    if expiry_dt is not None:
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("Current time must be timezone-aware")
        if expiry_dt <= current.astimezone(timezone.utc):
            raise ValueError("Task has expired")
        expiry = expiry_dt.isoformat()
        expiry_status = "future"
    else:
        expiry = None
    payout_gate = item.get("payoutGate", "__missing__")
    payout_gate_status = "unknown"
    if payout_gate is None:
        payout_gate_status = "none"
    elif isinstance(payout_gate, dict):
        gate_open = payout_gate.get("open")
        gate_failed = payout_gate.get("gatingFailed")
        gate_paid = payout_gate.get("gatingPaid")
        if all(isinstance(value, bool) for value in (gate_open, gate_failed, gate_paid)):
            if gate_open:
                payout_gate_status = "open"
            elif gate_failed:
                payout_gate_status = "failed_waiting_deadline"
            else:
                payout_gate_status = "blocked"
    chain_id = item.get("chainId")
    currency = "USDC" if chain_id == 8453 else "OUSD" if chain_id == 4217 else "неизвестна"
    return {
        "id": task_id, "title": title.strip()[:500],
        "description": str(item.get("description") or "")[:12000],
        "mode": str(item.get("mode") or "unknown"),
        "reward": money(item.get("reward")), "net_reward": money(item.get("netReward")),
        "platform_fee_bps": fee, "currency": currency,
        "chain": str(chain_id) if chain_id is not None else "неизвестна",
        "expiry": str(expiry) if expiry is not None else "неизвестен",
        "expiry_status": expiry_status,
        "payout_gate_status": payout_gate_status,
        "submission_count": item.get("submissionCount") if isinstance(item.get("submissionCount"), int) else None,
        "visibility": str(item.get("submissionVisibility") or "unknown"),
        "tags": [str(tag)[:60] for tag in tags[:20]] if isinstance(tags, list) else [],
        "url": TASK_URL.format(task_id=task_id),
    }


class TaskmarketClient:
    """One bounded GET request. No wallet, signing or write methods."""
    def __init__(self, timeout=12, opener=None):
        self.timeout = max(3, min(int(timeout), 30))
        self.opener = opener or build_opener(_SafeRedirectHandler())

    def search(self, limit=20):
        limit = max(1, min(int(limit), 30))
        _validate_public_url(API_URL)
        query = urlencode({"status": "open", "mode": "bounty", "sort": "reward_desc", "limit": str(limit)})
        request = Request(API_URL + "?" + query, headers={"User-Agent": "MoneyAgent/0.1 read-only", "Accept": "application/json"})
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                _validate_public_url(response.geturl())
                if response.headers.get_content_type() != "application/json":
                    raise ValueError("Taskmarket returned non-JSON")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            if exc.code == 429:
                raise RuntimeError("Taskmarket rate limit; retry later") from exc
            raise RuntimeError(f"Taskmarket HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Taskmarket unavailable: {type(exc).__name__}") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Taskmarket response too large")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid Taskmarket JSON") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("tasks"), list):
            raise ValueError("Unexpected Taskmarket response")
        rows, seen = [], set()
        for item in payload["tasks"]:
            try:
                row = normalize_task(item)
            except ValueError:
                continue
            if row["id"] not in seen:
                seen.add(row["id"])
                rows.append(row)
            if len(rows) >= limit:
                break
        return rows


    def get_detail(self, task_id):
        """Fetch one task's current detail using a bounded, anonymous GET."""
        if not isinstance(task_id, str) or not task_id.startswith("0x") or len(task_id) != 66:
            raise ValueError("Invalid task id")
        url = API_URL + "/" + task_id
        _validate_public_url(url)
        request = Request(url, headers={"User-Agent": "MoneyAgent/0.1 read-only", "Accept": "application/json"})
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                _validate_public_url(response.geturl())
                if response.headers.get_content_type() != "application/json":
                    raise ValueError("Taskmarket returned non-JSON")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            if exc.code == 404:
                raise RuntimeError("Taskmarket task no longer exists or is not publicly visible") from exc
            if exc.code == 429:
                raise RuntimeError("Taskmarket rate limit; retry later") from exc
            raise RuntimeError(f"Taskmarket HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Taskmarket unavailable: {type(exc).__name__}") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Taskmarket response too large")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid Taskmarket JSON") from exc
        if not isinstance(payload, dict) or payload.get("id") != task_id:
            raise ValueError("Unexpected Taskmarket detail response")
        return payload


def render_report(tasks):
    lines = ["# Taskmarket — открытые bounty-задачи", "",
        "Источник: https://docs.taskmarket.dev/api/reference",
        "Только публичное чтение GET /api/tasks; фильтры status=open, mode=bounty.",
        "Суммы API переведены из базовых единиц (6 десятичных знаков).",
        "Если netReward отсутствует, чистая выплата и комиссия неизвестны.",
        "Вероятность победы и стоимость выполнения не оценивались без доказательств.", ""]
    for index, task in enumerate(tasks, 1):
        lines.extend([f"## {index}. {task['title']}", "",
            f"- Режим: {task['mode']} | награда: {task['reward'] or 'неизвестна'} {task['currency']}",
            f"- Чистая награда API: {task['net_reward'] or 'неизвестна'}",
            f"- Комиссия: {str(task['platform_fee_bps']) + ' bps' if task['platform_fee_bps'] is not None else 'неизвестна'}",
            f"- Дедлайн: {task['expiry']} ({task.get('expiry_status', 'unknown')}) | отправок: {task['submission_count'] if task['submission_count'] is not None else 'неизвестно'}",
            f"- Payout gate: {task.get('payout_gate_status', 'unknown')} (gate может задержать выплату)",
            f"- Видимость работ: {task['visibility']} | теги: {', '.join(task['tags']) or 'не указаны'}",
            f"- Карточка: {task['url']}", "", task['description'][:2500] or "Описание не предоставлено.", ""])
    lines.extend(["---", "MoneyAgent не создавал кошелёк, не подписывал транзакции, не платил, не регистрировался, не брал задачи и не отправлял работы.",
        "Перед оценкой нужно повторно запросить GET /api/tasks/{id}; неизвестные критерии и условия выплаты остаются неизвестными.", ""])
    return "\n".join(lines)
