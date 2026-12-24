"""Local, append-only funnel tracking from discovery to payment."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

STAGES = (
    "discovered", "screened", "proposal_prepared", "owner_reviewed",
    "sent_manually", "replied", "won", "paid", "lost", "abandoned",
)
LABELS = {
    "discovered": "Найдено",
    "screened": "Проверено владельцем",
    "proposal_prepared": "Предложение подготовлено",
    "owner_reviewed": "Владелец рассмотрел",
    "sent_manually": "Отправлено вручную",
    "replied": "Получен ответ",
    "won": "Заказ получен",
    "paid": "Оплачено",
    "lost": "Проиграно",
    "abandoned": "Отложено / отказ",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def initialize_funnel(db_path) -> None:
    with sqlite3.connect(db_path) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS earning_funnel (
                source_url TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                stage TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                platform TEXT NOT NULL DEFAULT ''
            )
        """)
        columns = {row[1] for row in db.execute("PRAGMA table_info(earning_funnel)")}
        if "platform" not in columns:
            db.execute("ALTER TABLE earning_funnel ADD COLUMN platform TEXT NOT NULL DEFAULT ''")
        db.execute("""
            CREATE TABLE IF NOT EXISTS earning_funnel_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_url TEXT NOT NULL,
                stage TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)


def sync_leads(db_path, signals, proposals) -> int:
    """Add known leads once; never overwrite a stage already tracked by the owner."""
    initialize_funnel(db_path)
    proposal_urls = {str(item.get("signal_url", "")) for item in proposals}
    added = 0
    now = _now()
    with sqlite3.connect(db_path) as db:
        for signal in signals:
            url = str(signal.get("source_url", "")).strip()
            title = str(signal.get("title", "")).strip() or url
            if not url:
                continue
            stage = "proposal_prepared" if url in proposal_urls else "discovered"
            platform = str(signal.get("platform", "")).strip()[:120]
            if platform:
                db.execute(
                    "UPDATE earning_funnel SET platform=? WHERE source_url=? AND platform=''",
                    (platform, url),
                )
            cur = db.execute("""
                INSERT OR IGNORE INTO earning_funnel
                (source_url,title,stage,note,created_at,updated_at,platform)
                VALUES(?,?,?,?,?,?,?)
            """, (url, title[:300], stage, "", now, now, platform))
            if cur.rowcount:
                db.execute("""
                    INSERT INTO earning_funnel_events(source_url,stage,note,created_at)
                    VALUES(?,?,?,?)
                """, (url, stage, "Автоматически добавлено из локальной базы сигналов.", now))
                added += 1
    return added


def update_stage(db_path, source_url: str, stage: str, title: str = "", note: str = "",
                 platform: str = "") -> None:
    initialize_funnel(db_path)
    if stage not in STAGES:
        raise ValueError("Недопустимый этап: " + ", ".join(STAGES))
    url = str(source_url).strip()
    if not url.startswith(("https://", "http://")) or len(url) > 2048:
        raise ValueError("Нужна полная публичная HTTP(S)-ссылка исходного заказа.")
    now = _now()
    safe_note = str(note or "").strip()[:1000]
    with sqlite3.connect(db_path) as db:
        row = db.execute("SELECT title,platform FROM earning_funnel WHERE source_url=?", (url,)).fetchone()
        final_title = (str(title).strip()[:300] if title else (row[0] if row else url))
        final_platform = str(platform).strip()[:120] or (row[1] if row else "")
        db.execute("""
            INSERT INTO earning_funnel(source_url,title,stage,note,created_at,updated_at,platform)
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(source_url) DO UPDATE SET
                title=excluded.title, stage=excluded.stage, note=excluded.note,
                updated_at=excluded.updated_at, platform=excluded.platform
        """, (url, final_title, stage, safe_note, now, now, final_platform))
        db.execute("""
            INSERT INTO earning_funnel_events(source_url,stage,note,created_at)
            VALUES(?,?,?,?)
        """, (url, stage, safe_note, now))


def list_funnel(db_path, limit: int = 100) -> list[dict]:
    initialize_funnel(db_path)
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT f.*,
                (SELECT COUNT(*) FROM earning_funnel_events e
                 WHERE e.source_url=f.source_url) AS event_count
            FROM earning_funnel f
            ORDER BY f.updated_at DESC LIMIT ?
        """, (max(0, min(int(limit), 500)),)).fetchall()
        return [dict(row) for row in rows]


def funnel_history(db_path, source_url: str) -> list[dict]:
    initialize_funnel(db_path)
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT stage,note,created_at FROM earning_funnel_events
            WHERE source_url=? ORDER BY id
        """, (source_url,)).fetchall()
        return [dict(row) for row in rows]
