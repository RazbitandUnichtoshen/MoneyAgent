"""Anonymous, read-only make.fun competition board with strict escrow/freshness checks."""
from __future__ import annotations
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from .research import _SafeRedirectHandler, _validate_public_url

API_URL = "https://make.fun/api/competitions"
BOARD_URL = "https://make.fun/bounty/{slug}"
MAX_RESPONSE_BYTES = 1_500_000


def _positive(value):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return amount if amount.is_finite() and amount > 0 else None


def _entry_fee(value):
    """Return a conservative per-entrant fee classification without guessing."""
    if value is None or isinstance(value, bool):
        return "unknown", None
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return "unknown", None
    if not amount.is_finite() or amount < 0:
        return "unknown", None
    return ("free" if amount == 0 else "paid"), str(amount)


def normalize_competition(item, now=None):
    if not isinstance(item, dict):
        raise ValueError("invalid_record")
    slug, title = item.get("slug"), item.get("title")
    if not isinstance(slug, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", slug):
        raise ValueError("invalid_slug")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("missing_title")
    if item.get("demo") is True:
        raise ValueError("demo_competition")
    if str(item.get("visibility") or "").lower() != "public":
        raise ValueError("not_public")
    if str(item.get("status") or "").lower() != "open":
        raise ValueError("not_open")
    if item.get("resultsOut") is True:
        raise ValueError("results_already_published")
    deadline = item.get("deadline")
    if not isinstance(deadline, str) or not deadline.strip():
        raise ValueError("deadline_unknown")
    try:
        deadline_dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        if deadline_dt.tzinfo is None:
            raise ValueError("deadline_timezone_missing")
    except (ValueError, TypeError):
        raise ValueError("invalid_deadline")
    if deadline_dt <= (now or datetime.now(timezone.utc)):
        raise ValueError("deadline_expired")
    lifecycle = item.get("escrowLifecycle")
    if not isinstance(lifecycle, dict) or str(lifecycle.get("state") or "").lower() != "open":
        raise ValueError("escrow_not_open")
    if lifecycle.get("settled") is True:
        raise ValueError("escrow_not_payable")
    lock = item.get("escrowLock")
    if not isinstance(lock, dict):
        raise ValueError("escrow_lock_missing")
    held, total = _positive(lock.get("held_base_units")), _positive(lock.get("amount_base_units"))
    if held is None or total is None:
        raise ValueError("escrow_funding_unverified")
    pot = _positive(item.get("potUsd"))
    if pot is None:
        raise ValueError("prize_pool_unknown")
    places = item.get("paidPlaces")
    if not isinstance(places, int) or isinstance(places, bool) or places < 1:
        raise ValueError("paid_places_unknown")
    sponsor = item.get("sponsor")
    entry_fee_status, entry_fee_amount = _entry_fee(item.get("entryFeeUsd"))
    return {
        "id": str(item.get("id") or slug)[:120], "slug": slug,
        "title": title.strip()[:300], "url": BOARD_URL.format(slug=slug),
        "deadline": deadline_dt.astimezone(timezone.utc).isoformat(),
        "published_at": str(item.get("publishedAt") or "")[:80],
        "category": str(item.get("category") or "unknown")[:60],
        "skills": [str(x)[:60] for x in item.get("skills", [])[:20]] if isinstance(item.get("skills"), list) else [],
        "pot_usd": str(pot), "paid_places": places,
        "entry_fee_usd": entry_fee_amount or "unknown",
        "entry_fee_status": entry_fee_status,
        "entry_fees_total_usd": str(item.get("entryFeesUsd") if item.get("entryFeesUsd") is not None else "unknown")[:40],
        "held_base_units": str(held), "total_base_units": str(total),
        "escrow_state": str(lifecycle.get("state")),
        "sponsor": str(sponsor.get("name") or "unknown")[:120] if isinstance(sponsor, dict) else "unknown",
        "description": str(item.get("description") or "")[:12000],
    }


class MakeFunClient:
    """Bounded anonymous GET only; no account, key, entry or wallet operations."""
    def __init__(self, timeout=12, opener=None, clock=None):
        self.timeout = max(3, min(int(timeout), 30))
        self.opener = opener or build_opener(_SafeRedirectHandler())
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.rejected = []

    def search(self, limit=20):
        limit = max(1, min(int(limit), 30))
        _validate_public_url(API_URL)
        query = urlencode({"status": "open", "demo": "exclude", "limit": str(limit)})
        request = Request(API_URL + "?" + query, headers={
            "User-Agent": "MoneyAgent/0.1 anonymous read-only", "Accept": "application/json"})
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                _validate_public_url(response.geturl())
                if response.headers.get_content_type() != "application/json":
                    raise ValueError("make.fun returned non-JSON")
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            if exc.code == 429:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after and retry_after.isdigit():
                    message = f"make.fun rate limit; retry after {int(retry_after)} seconds"
                else:
                    message = "make.fun rate limit; Retry-After unavailable, retry later"
                raise RuntimeError(message) from exc
            raise RuntimeError(f"make.fun HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"make.fun unavailable: {type(exc).__name__}") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("make.fun response too large")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid make.fun JSON") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise ValueError("Unexpected make.fun board response")
        rows, seen = [], set()
        self.rejected = []
        for item in payload["items"]:
            try:
                row = normalize_competition(item, now=self.clock())
            except ValueError as exc:
                title = str(item.get("title") or "Untitled")[:120] if isinstance(item, dict) else "Invalid record"
                self.rejected.append({"title": title, "reason": str(exc)})
                continue
            if row["slug"] not in seen:
                seen.add(row["slug"])
                rows.append(row)
            if len(rows) >= limit:
                break
        return rows


def render_report(rows, rejected=None):
    lines = [
        "# make.fun — публичные финансируемые coding competitions", "",
        "Источник: https://make.fun/api/competitions?status=open",
        "Анонимный GET без ключа; OpenAPI: https://github.com/makedotfun/makefun-api-docs.",
        "Допуск требует public + open, будущий deadline, не demo, неопубликованные результаты, открытый escrow и положительные held_base_units и amount_base_units; held может превышать первоначальный amount при добавлении взносов участников.",
        "Призовой пул в USD; escrow base units приводятся отдельно. Это конкурс с призовыми местами, а не гарантированная оплата за выполнение.",
        "Вход и получение выигрыша требуют действий участника и кошелька; MoneyAgent ничего такого не выполняет.", ""
    ]
    if not rows:
        lines.extend(["Актуальных и подтверждённо профинансированных конкурсов не найдено.", ""])
    for i, row in enumerate(rows, 1):
        lines.extend([
            f"## {i}. {row['title']}", "",
            f"- Призовой пул: {row['pot_usd']} USD | оплачиваемых мест: {row['paid_places']}",
            f"- Взнос за вход: {row['entry_fee_usd']} USD ({row['entry_fee_status']}) | сумма собранных взносов: {row['entry_fees_total_usd']} USD",
            f"- Дедлайн: {row['deadline']} | опубликовано: {row['published_at'] or 'неизвестно'}",
            f"- Escrow: {row['escrow_state']} | удерживается base units: {row['held_base_units']} / {row['total_base_units']}",
            f"- Категория: {row['category']} | навыки: {', '.join(row['skills']) or 'не указаны'}",
            f"- Спонсор: {row['sponsor']} | {row['url']}", "",
            row["description"][:2000] or "Описание отсутствует.", ""
        ])
    if rejected:
        lines.extend(["## Отсеянные записи", ""])
        for item in rejected[:20]:
            lines.append(f"- {item['title']}: {item['reason']}")
        lines.append("")
    lines.extend(["---", "Только анонимные GET. Аккаунт/кошелёк не создавался, транзакции не подписывались, оплаты и заявки не выполнялись.", ""])
    return "\n".join(lines)
