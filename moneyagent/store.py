import sqlite3
import json
from pathlib import Path
from datetime import datetime, timedelta, timezone

from .buyer_signals import buyer_signal_priority


class Store:
    def __init__(self, path: Path):
        self.path = path

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = 10000")
        return db

    def initialize(self):
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, result TEXT
                );
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL,
                    content TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS experiments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, hypothesis TEXT NOT NULL,
                    plan TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'proposed',
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    result TEXT NOT NULL DEFAULT '', lesson TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS opportunities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    summary TEXT NOT NULL,
                    demand REAL NOT NULL, competition REAL NOT NULL,
                    time_to_revenue REAL NOT NULL, cost REAL NOT NULL, risk REAL NOT NULL,
                    score INTEGER NOT NULL, confidence INTEGER NOT NULL,
                    evidence_count INTEGER NOT NULL, next_test TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'candidate',
                    source_task_id INTEGER,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS earning_platforms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    url TEXT NOT NULL, availability TEXT NOT NULL,
                    registration TEXT NOT NULL, fees TEXT NOT NULL,
                    payout_threshold TEXT NOT NULL, payout_timing TEXT NOT NULL,
                    restrictions TEXT NOT NULL, source_urls TEXT NOT NULL,
                    checked_date TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS buyer_signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_url TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL, platform TEXT NOT NULL,
                    buyer_need TEXT NOT NULL, signal_type TEXT NOT NULL,
                    budget TEXT NOT NULL, deadline TEXT NOT NULL,
                    posted_date TEXT NOT NULL, status TEXT NOT NULL,
                    buyer_intent_score INTEGER NOT NULL, fit_score INTEGER NOT NULL,
                    confidence INTEGER NOT NULL, rationale TEXT NOT NULL,
                    next_step TEXT NOT NULL, source_task_id INTEGER,
                    checked_date TEXT NOT NULL, updated_at TEXT NOT NULL,
                    verification_status TEXT NOT NULL DEFAULT 'unverified',
                    verification_note TEXT NOT NULL DEFAULT '',
                    last_verified_at TEXT
                );
                CREATE TABLE IF NOT EXISTS proposals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    signal_url TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    proposal_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS portfolio_samples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    signal_url TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    sample_json TEXT NOT NULL,
                    artifact_path TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS agent_state (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS source_registry (
                    name TEXT PRIMARY KEY, kind TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    min_interval_seconds INTEGER NOT NULL DEFAULT 3600,
                    last_attempt_at TEXT, last_success_at TEXT,
                    last_error TEXT NOT NULL DEFAULT '',
                    items_last_run INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS source_seen_items (
                    source_name TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    PRIMARY KEY(source_name, external_id)
                );
                CREATE TABLE IF NOT EXISTS run_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    items_found INTEGER NOT NULL DEFAULT 0,
                    items_eligible INTEGER NOT NULL DEFAULT 0,
                    items_rejected INTEGER NOT NULL DEFAULT 0,
                    summary_json TEXT NOT NULL DEFAULT '{}',
                    error TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS task_candidates (
                    source_url TEXT PRIMARY KEY, platform TEXT NOT NULL,
                    title TEXT NOT NULL, status TEXT NOT NULL,
                    payload_json TEXT NOT NULL, first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                );
            """)
            experiment_columns = {row["name"] for row in db.execute("PRAGMA table_info(experiments)")}
            if "opportunity_id" not in experiment_columns:
                db.execute("ALTER TABLE experiments ADD COLUMN opportunity_id INTEGER")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(tasks)")}
            if "origin" not in columns:
                db.execute("ALTER TABLE tasks ADD COLUMN origin TEXT NOT NULL DEFAULT 'manual'")
            if "attempts" not in columns:
                db.execute("ALTER TABLE tasks ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")
            if "source_item_url" not in columns:
                db.execute("ALTER TABLE tasks ADD COLUMN source_item_url TEXT")
            signal_columns = {row["name"] for row in db.execute("PRAGMA table_info(buyer_signals)")}
            if "verification_status" not in signal_columns:
                db.execute("ALTER TABLE buyer_signals ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'unverified'")
            if "verification_note" not in signal_columns:
                db.execute("ALTER TABLE buyer_signals ADD COLUMN verification_note TEXT NOT NULL DEFAULT ''")
            if "last_verified_at" not in signal_columns:
                db.execute("ALTER TABLE buyer_signals ADD COLUMN last_verified_at TEXT")

    def save_task_candidates(self, items: list[dict]) -> int:
        now = self.now()
        saved = 0
        with self.connect() as db:
            for item in items:
                url = str(item.get("url") or "").strip()
                title = str(item.get("title") or "").strip()
                if not url or not title:
                    continue
                # A listing page may contain several distinct projects; key by page URL + title.
                record_key = url + "|" + title
                payload = json.dumps(item, ensure_ascii=False)
                cursor = db.execute("""
                    INSERT INTO task_candidates(source_url,platform,title,status,payload_json,first_seen_at,last_seen_at)
                    VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(source_url) DO UPDATE SET
                        platform=excluded.platform,title=excluded.title,status=excluded.status,
                        payload_json=excluded.payload_json,last_seen_at=excluded.last_seen_at
                """, (record_key, str(item.get("platform") or ""), title,
                      str(item.get("status") or "candidate"), payload, now, now))
                saved += 1
        return saved

    def task_candidates(self, limit: int = 100) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT payload_json FROM task_candidates ORDER BY last_seen_at DESC LIMIT ?",
                (max(1, min(int(limit), 500)),),
            ).fetchall()
        result = []
        for row in rows:
            try:
                result.append(json.loads(row["payload_json"]))
            except (TypeError, json.JSONDecodeError):
                continue
        return result

    def register_source(self, name: str, kind: str, min_interval_seconds: int, enabled: bool = True):
        now = self.now()
        interval = max(300, min(int(min_interval_seconds), 7 * 86400))
        with self.connect() as db:
            db.execute("""
                INSERT INTO source_registry(name,kind,enabled,min_interval_seconds,updated_at)
                VALUES(?,?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET
                    kind=excluded.kind, enabled=excluded.enabled,
                    min_interval_seconds=excluded.min_interval_seconds,
                    updated_at=excluded.updated_at
            """, (name, kind, int(bool(enabled)), interval, now))

    def source_registry(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM source_registry ORDER BY name"
            ).fetchall()]

    def source_due(self, name: str, now=None) -> bool:
        now = now or datetime.now(timezone.utc)
        with self.connect() as db:
            row = db.execute("SELECT * FROM source_registry WHERE name=?", (name,)).fetchone()
        if row is None or not row["enabled"]:
            return False
        if not row["last_attempt_at"]:
            return True
        try:
            last = datetime.fromisoformat(row["last_attempt_at"])
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return True
        return now - last >= timedelta(seconds=row["min_interval_seconds"])

    def start_source_run(self, name: str):
        now = self.now()
        with self.connect() as db:
            db.execute(
                "UPDATE source_registry SET last_attempt_at=?,last_error='',updated_at=? WHERE name=?",
                (now, now, name),
            )

    def finish_source_run(self, name: str, success: bool, item_count: int = 0, error: str = ""):
        now = self.now()
        safe_error = str(error)[:120] if error else ""
        with self.connect() as db:
            if success:
                db.execute("""
                    UPDATE source_registry SET last_success_at=?,last_error='',
                    items_last_run=?,updated_at=? WHERE name=?
                """, (now, max(0, int(item_count)), now, name))
            else:
                db.execute("""
                    UPDATE source_registry SET last_error=?,items_last_run=0,
                    updated_at=? WHERE name=?
                """, (safe_error, now, name))

    def remember_source_items(self, source_name: str, items: list[dict]) -> list[dict]:
        """Deduplicate by source ID; seed the first snapshot without mass task creation."""
        now = self.now()
        fresh = []
        with self.connect() as db:
            existing_count = db.execute(
                "SELECT COUNT(*) AS n FROM source_seen_items WHERE source_name=?",
                (source_name,),
            ).fetchone()["n"]
            for item in items:
                external_id = str(item.get("id") or item.get("url") or "").strip()[:300]
                source_url = str(item.get("url") or "").strip()[:2048]
                title = str(item.get("title") or "Без названия").strip()[:300]
                if not external_id or not source_url:
                    continue
                payload = json.dumps(item, ensure_ascii=False)
                cursor = db.execute("""
                    INSERT OR IGNORE INTO source_seen_items(
                        source_name,external_id,source_url,title,payload_json,first_seen_at,last_seen_at
                    ) VALUES(?,?,?,?,?,?,?)
                """, (source_name, external_id, source_url, title, payload, now, now))
                if cursor.rowcount and existing_count:
                    fresh.append(item)
                if not cursor.rowcount:
                    db.execute("""
                        UPDATE source_seen_items SET last_seen_at=?,payload_json=?,title=?
                        WHERE source_name=? AND external_id=?
                    """, (now, payload, title, source_name, external_id))
        return fresh

    def source_item(self, source_name: str, source_url: str):
        with self.connect() as db:
            row = db.execute("""
                SELECT payload_json FROM source_seen_items
                WHERE source_name=? AND source_url=?
            """, (source_name, source_url)).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["payload_json"])
        except (TypeError, json.JSONDecodeError):
            return None


    def record_run(self, source: str, started_at: str, status: str,
                   items_found: int = 0, items_eligible: int = 0,
                   items_rejected: int = 0, summary: dict | None = None,
                   error: str = "") -> int:
        """Persist a bounded run summary; never store credentials or full task content."""
        allowed = {"success", "partial", "error"}
        if status not in allowed:
            raise ValueError("Недопустимый статус запуска.")
        now = self.now()
        safe_error = str(error or "")[:500]
        safe_summary = json.dumps(summary or {}, ensure_ascii=False)[:12000]
        with self.connect() as db:
            cursor = db.execute("""
                INSERT INTO run_history(
                    source,started_at,finished_at,status,items_found,
                    items_eligible,items_rejected,summary_json,error
                ) VALUES(?,?,?,?,?,?,?,?,?)
            """, (str(source)[:80], str(started_at)[:64], now, status,
                  max(0, int(items_found)), max(0, int(items_eligible)),
                  max(0, int(items_rejected)), safe_summary, safe_error))
            return int(cursor.lastrowid)

    def recent_runs(self, source: str | None = None, limit: int = 20) -> list[dict]:
        query = "SELECT * FROM run_history"
        params = []
        if source:
            query += " WHERE source=?"
            params.append(source)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(max(1, min(int(limit), 200)))
        with self.connect() as db:
            rows = db.execute(query, params).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try:
                item["summary"] = json.loads(item.pop("summary_json"))
            except (TypeError, json.JSONDecodeError):
                item["summary"] = {}
            result.append(item)
        return result

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    def add_task(self, title: str, origin: str = "manual", source_item_url=None) -> int:
        title = title.strip()
        if not title:
            raise ValueError("Название задачи не может быть пустым.")
        now = self.now()
        with self.connect() as db:
            cur = db.execute(
                "INSERT INTO tasks(title,created_at,updated_at,origin,source_item_url) VALUES(?,?,?,?,?)",
                (title, now, now, origin, source_item_url),
            )
            return int(cur.lastrowid)

    def pending(self, limit: int):
        with self.connect() as db:
            return db.execute("SELECT * FROM tasks WHERE status='pending' ORDER BY id LIMIT ?",
                              (limit,)).fetchall()

    def claim_pending(self, limit: int):
        """Atomically reserve pending tasks so parallel runs cannot process them twice."""
        limit = max(1, int(limit))
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT id FROM tasks WHERE status='pending' ORDER BY id LIMIT ?", (limit,)
            ).fetchall()
            ids = [row["id"] for row in rows]
            if not ids:
                return []
            placeholders = ",".join("?" for _ in ids)
            db.execute(
                f"UPDATE tasks SET status='processing', updated_at=? "
                f"WHERE status='pending' AND id IN ({placeholders})",
                (self.now(), *ids),
            )
            return db.execute(
                f"SELECT * FROM tasks WHERE status='processing' AND id IN ({placeholders}) ORDER BY id",
                ids,
            ).fetchall()

    def recover_stale_tasks(self, stale_minutes: int = 45):
        """Return abandoned processing tasks to the queue, counting an interrupted attempt."""
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)).isoformat()
        with self.connect() as db:
            cur = db.execute(
                """UPDATE tasks
                   SET attempts=attempts+1,
                       status=CASE WHEN attempts+1 < 3 THEN 'pending' ELSE 'error' END,
                       result='Задача была прервана или зависла; попытка учтена.',
                       updated_at=?
                   WHERE status='processing' AND updated_at < ?""",
                (self.now(), cutoff),
            )
            return cur.rowcount

    def finish(self, task_id: int, result: str):
        with self.connect() as db:
            db.execute("UPDATE tasks SET status='done',result=?,updated_at=? WHERE id=?",
                       (result, self.now(), task_id))

    def fail(self, task_id: int, error: str):
        with self.connect() as db:
            db.execute("""UPDATE tasks
                SET attempts=attempts+1,
                    status=CASE WHEN attempts+1 < 3 THEN 'pending' ELSE 'error' END,
                    result=?, updated_at=? WHERE id=?""",
                (error[:2000], self.now(), task_id))

    def counts(self):
        with self.connect() as db:
            row = db.execute("""SELECT
                SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending,
                SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) AS done FROM tasks""").fetchone()
            return int(row["pending"] or 0), int(row["done"] or 0)

    def status_counts(self):
        with self.connect() as db:
            rows = db.execute("SELECT status, COUNT(*) AS amount FROM tasks GROUP BY status").fetchall()
            return {row["status"]: int(row["amount"]) for row in rows}

    def recent(self, limit: int = 10):
        with self.connect() as db:
            return db.execute("SELECT id,title,status FROM tasks ORDER BY id DESC LIMIT ?",
                              (limit,)).fetchall()

    def recent_titles(self, limit: int = 100):
        with self.connect() as db:
            return [row["title"] for row in db.execute(
                "SELECT title FROM tasks ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()]

    def auto_tasks_today(self):
        today = datetime.now(timezone.utc).date().isoformat()
        with self.connect() as db:
            return int(db.execute(
                "SELECT COUNT(*) FROM tasks WHERE origin='auto' AND substr(created_at,1,10)=?",
                (today,),
            ).fetchone()[0])

    def get_state(self, key: str):
        with self.connect() as db:
            row = db.execute("SELECT value FROM agent_state WHERE key=?", (key,)).fetchone()
            return row["value"] if row else None

    def set_state(self, key: str, value: str):
        with self.connect() as db:
            db.execute(
                "INSERT INTO agent_state(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def add_experiment(self, hypothesis: str, plan: str = "", opportunity_id=None) -> int:
        hypothesis = hypothesis.strip()
        if not hypothesis:
            raise ValueError("Гипотеза эксперимента не может быть пустой.")
        now = self.now()
        with self.connect() as db:
            if opportunity_id is not None:
                exists = db.execute("SELECT 1 FROM opportunities WHERE id=?", (opportunity_id,)).fetchone()
                if not exists:
                    raise ValueError(f"Направление #{opportunity_id} не найдено.")
            cur = db.execute(
                "INSERT INTO experiments(hypothesis,plan,opportunity_id,created_at,updated_at) VALUES(?,?,?,?,?)",
                (hypothesis, plan.strip(), opportunity_id, now, now),
            )
            return int(cur.lastrowid)

    def experiments(self, limit: int = 30):
        with self.connect() as db:
            return db.execute("""
                SELECT e.*, o.name AS opportunity_name
                FROM experiments e LEFT JOIN opportunities o ON o.id=e.opportunity_id
                ORDER BY e.id DESC LIMIT ?
            """, (limit,)).fetchall()

    def update_experiment(self, experiment_id: int, status=None, result=None, lesson=None):
        allowed = {"proposed", "approved", "running", "won", "lost", "abandoned"}
        if status is not None and status not in allowed:
            raise ValueError("Недопустимый статус: " + ", ".join(sorted(allowed)))
        fields, values = [], []
        for key, value in (("status", status), ("result", result), ("lesson", lesson)):
            if value is not None:
                fields.append(key + "=?")
                values.append(value.strip())
        if not fields:
            raise ValueError("Укажи хотя бы одно поле для обновления.")
        fields.append("updated_at=?")
        values.extend([self.now(), experiment_id])
        with self.connect() as db:
            cur = db.execute("UPDATE experiments SET " + ", ".join(fields) + " WHERE id=?", values)
            if cur.rowcount == 0:
                raise ValueError(f"Эксперимент #{experiment_id} не найден.")


    def save_opportunity(self, item: dict, source_task_id=None):
        now = self.now()
        with self.connect() as db:
            db.execute("""
                INSERT INTO opportunities(
                    name,summary,demand,competition,time_to_revenue,cost,risk,
                    score,confidence,evidence_count,next_test,source_task_id,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET
                    summary=excluded.summary, demand=excluded.demand,
                    competition=excluded.competition, time_to_revenue=excluded.time_to_revenue,
                    cost=excluded.cost, risk=excluded.risk, score=excluded.score,
                    confidence=excluded.confidence, evidence_count=excluded.evidence_count,
                    next_test=excluded.next_test, source_task_id=excluded.source_task_id,
                    updated_at=excluded.updated_at
            """, (
                item["name"], item["summary"], item["demand"], item["competition"],
                item["time_to_revenue"], item["cost"], item["risk"], item["score"],
                item["confidence"], item["evidence_count"], item["next_test"],
                source_task_id, now,
            ))

    def opportunities(self, limit: int = 20):
        with self.connect() as db:
            return db.execute("""
                SELECT o.*,
                    SUM(CASE WHEN e.status='won' THEN 1 ELSE 0 END) AS experiment_wins,
                    SUM(CASE WHEN e.status='lost' THEN 1 ELSE 0 END) AS experiment_losses,
                    SUM(CASE WHEN e.status IN ('won','lost') THEN 1 ELSE 0 END) AS experiment_count,
                    MAX(-15, MIN(15,
                        5 * (SUM(CASE WHEN e.status='won' THEN 1 ELSE 0 END)
                           - SUM(CASE WHEN e.status='lost' THEN 1 ELSE 0 END))
                    )) AS experiment_adjustment,
                    MAX(0, MIN(100, o.score + MAX(-15, MIN(15,
                        5 * (SUM(CASE WHEN e.status='won' THEN 1 ELSE 0 END)
                           - SUM(CASE WHEN e.status='lost' THEN 1 ELSE 0 END))
                    )))) AS effective_score
                FROM opportunities o
                LEFT JOIN experiments e ON e.opportunity_id=o.id
                GROUP BY o.id
                ORDER BY effective_score DESC, o.confidence DESC, o.evidence_count DESC, o.updated_at DESC
                LIMIT ?
            """, (limit,)).fetchall()


    def save_platform(self, item: dict):
        now = self.now()
        with self.connect() as db:
            db.execute("""
                INSERT INTO earning_platforms(
                    name,url,availability,registration,fees,payout_threshold,
                    payout_timing,restrictions,source_urls,checked_date,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET
                    url=excluded.url, availability=excluded.availability,
                    registration=excluded.registration, fees=excluded.fees,
                    payout_threshold=excluded.payout_threshold,
                    payout_timing=excluded.payout_timing,
                    restrictions=excluded.restrictions,
                    source_urls=excluded.source_urls,
                    checked_date=excluded.checked_date, updated_at=excluded.updated_at
            """, (
                item["name"], item["url"], item["availability"], item["registration"],
                item["fees"], item["payout_threshold"], item["payout_timing"],
                item["restrictions"], "\n".join(item["source_urls"]),
                item["checked_date"], now,
            ))

    def platforms(self, limit: int = 50):
        with self.connect() as db:
            return db.execute(
                "SELECT * FROM earning_platforms ORDER BY checked_date DESC, name LIMIT ?",
                (limit,),
            ).fetchall()


    def save_buyer_signal(self, item: dict, source_task_id=None):
        now = self.now()
        checked_date = datetime.now(timezone.utc).date().isoformat()
        with self.connect() as db:
            db.execute("""
                INSERT INTO buyer_signals(
                    source_url,title,platform,buyer_need,signal_type,budget,deadline,
                    posted_date,status,buyer_intent_score,fit_score,confidence,
                    rationale,next_step,source_task_id,checked_date,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(source_url) DO UPDATE SET
                    title=excluded.title, platform=excluded.platform,
                    buyer_need=excluded.buyer_need, signal_type=excluded.signal_type,
                    budget=excluded.budget, deadline=excluded.deadline,
                    posted_date=excluded.posted_date,
                    status=CASE WHEN buyer_signals.verification_status='closed'
                                AND excluded.status='open' THEN 'closed' ELSE excluded.status END,
                    buyer_intent_score=excluded.buyer_intent_score,
                    fit_score=excluded.fit_score, confidence=excluded.confidence,
                    rationale=excluded.rationale, next_step=excluded.next_step,
                    source_task_id=excluded.source_task_id,
                    checked_date=excluded.checked_date, updated_at=excluded.updated_at
            """, (
                item["source_url"], item["title"], item["platform"], item["buyer_need"],
                item["signal_type"], item["budget"], item["deadline"], item["posted_date"],
                item["status"], item["buyer_intent_score"], item["fit_score"],
                item["confidence"], item["rationale"], item["next_step"],
                source_task_id, checked_date, now,
            ))

    def update_buyer_signal_verification(self, source_url: str, status: str, note: str = ""):
        allowed = {"active", "closed", "ineligible", "not_found", "unknown",
                   "error", "changed_url", "unavailable"}
        if status not in allowed:
            raise ValueError("Недопустимый статус проверки заказа.")
        now = self.now()
        safe_note = str(note or "")[:500]
        with self.connect() as db:
            db.execute("""
                UPDATE buyer_signals
                SET verification_status=?, verification_note=?, last_verified_at=?,
                    status=CASE
                        WHEN ?='closed' THEN 'closed'
                        WHEN ?='active' THEN 'open'
                        ELSE status
                    END,
                    updated_at=?
                WHERE source_url=?
            """, (status, safe_note, now, status, status, now, source_url))

    def buyer_signals(self, limit: int = 50):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM buyer_signals").fetchall()
        ranked = []
        for row in rows:
            item = dict(row)
            item["priority_score"] = buyer_signal_priority(item)
            ranked.append(item)
        ranked.sort(key=lambda item: (
            item["priority_score"], item["buyer_intent_score"],
            item["fit_score"], item["checked_date"]
        ), reverse=True)
        return ranked[:max(0, int(limit))]


    def save_proposal(self, item: dict):
        now = self.now()
        with self.connect() as db:
            db.execute("""
                INSERT INTO proposals(signal_url,title,proposal_json,created_at,updated_at)
                VALUES(?,?,?,?,?)
                ON CONFLICT(signal_url) DO UPDATE SET
                    title=excluded.title, proposal_json=excluded.proposal_json,
                    updated_at=excluded.updated_at
            """, (item["signal_url"], item["title"],
                  json.dumps(item, ensure_ascii=False), now, now))

    def proposals(self, limit: int = 50):
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM proposals ORDER BY updated_at DESC LIMIT ?",
                (max(0, int(limit)),),
            ).fetchall()
        result = []
        for row in rows:
            item = json.loads(row["proposal_json"])
            item["id"] = row["id"]
            item["updated_at"] = row["updated_at"]
            result.append(item)
        return result

    def save_portfolio_sample(self, item: dict, artifact_path: str):
        now = self.now()
        with self.connect() as db:
            db.execute("""
                INSERT INTO portfolio_samples(signal_url,title,sample_json,artifact_path,created_at,updated_at)
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(signal_url) DO UPDATE SET
                    title=excluded.title, sample_json=excluded.sample_json,
                    artifact_path=excluded.artifact_path, updated_at=excluded.updated_at
            """, (item["signal_url"], item["title"],
                  json.dumps({key: value for key, value in item.items() if key not in {"files", "findings"}},
                             ensure_ascii=False), artifact_path, now, now))

    def portfolio_samples(self, limit: int = 50):
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM portfolio_samples ORDER BY updated_at DESC LIMIT ?",
                (max(0, int(limit)),),
            ).fetchall()
        result = []
        for row in rows:
            item = json.loads(row["sample_json"])
            item.update({"id": row["id"], "artifact_path": row["artifact_path"],
                         "updated_at": row["updated_at"]})
            result.append(item)
        return result

    def remember(self, category: str, content: str):
        with self.connect() as db:
            db.execute("INSERT INTO notes(category,content,created_at) VALUES(?,?,?)",
                       (category, content, self.now()))

    def notes(self, limit: int = 12):
        with self.connect() as db:
            return db.execute("SELECT category,content FROM notes ORDER BY id DESC LIMIT ?",
                              (limit,)).fetchall()
