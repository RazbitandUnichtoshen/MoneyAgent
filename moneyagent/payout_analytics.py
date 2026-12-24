"""Transparent payout estimates and an owner-entered payment ledger."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
import math

def calculate_payout(gross: float, fee_percent: float, threshold: float) -> dict:
    values = (gross, fee_percent, threshold)
    if not all(math.isfinite(float(x)) for x in values):
        raise ValueError("Все суммы должны быть конечными числами.")
    gross, fee_percent, threshold = map(float, values)
    if gross <= 0 or threshold < 0 or not 0 <= fee_percent <= 100:
        raise ValueError("Сумма должна быть > 0, порог ≥ 0, комиссия от 0 до 100%.")
    fee = gross * fee_percent / 100
    net = gross - fee
    return {
        "gross": round(gross, 2), "fee": round(fee, 2),
        "net": round(net, 2), "threshold": round(threshold, 2),
        "withdrawable": net >= threshold,
        "shortfall": round(max(0.0, threshold - net), 2),
    }


def initialize_ledger(db_path) -> None:
    with sqlite3.connect(db_path) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS payout_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL, source_url TEXT NOT NULL DEFAULT '',
                gross REAL NOT NULL, fee REAL NOT NULL, net REAL NOT NULL,
                currency TEXT NOT NULL, paid_at TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT ''
            )
        """)


def record_payment(db_path, platform: str, gross: float, fee: float,
                   currency: str, source_url: str = "", note: str = "",
                   paid_at: str = "") -> int:
    initialize_ledger(db_path)
    platform, currency = platform.strip(), currency.strip().upper()
    gross, fee = float(gross), float(fee)
    if not platform or not currency or len(currency) > 8:
        raise ValueError("Укажи площадку и валюту.")
    if not math.isfinite(gross) or not math.isfinite(fee) or gross <= 0 or fee < 0 or fee > gross:
        raise ValueError("Сумма должна быть > 0, комиссия — от 0 до суммы.")
    url = source_url.strip()
    if url and not url.startswith(("https://", "http://")):
        raise ValueError("Ссылка должна начинаться с http:// или https://.")
    stamp = paid_at.strip() or datetime.now(timezone.utc).isoformat(timespec="seconds")
    with sqlite3.connect(db_path) as db:
        cur = db.execute("""
            INSERT INTO payout_ledger(platform,source_url,gross,fee,net,currency,paid_at,note)
            VALUES(?,?,?,?,?,?,?,?)
        """, (platform[:120], url[:2048], round(gross,2), round(fee,2),
              round(gross-fee,2), currency, stamp[:80], note.strip()[:1000]))
        return int(cur.lastrowid)


def payment_rows(db_path, limit: int = 100) -> list[dict]:
    initialize_ledger(db_path)
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(
            "SELECT * FROM payout_ledger ORDER BY paid_at DESC,id DESC LIMIT ?",
            (max(0,min(int(limit),500)),)).fetchall()]


def payment_summary(db_path) -> list[dict]:
    initialize_ledger(db_path)
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("""
            SELECT platform,currency,COUNT(*) AS payments,
                   ROUND(SUM(gross),2) AS gross,
                   ROUND(SUM(fee),2) AS fees,
                   ROUND(SUM(net),2) AS net,
                   ROUND(AVG(net),2) AS average_net
            FROM payout_ledger GROUP BY platform,currency
            ORDER BY net DESC,platform
        """).fetchall()]
