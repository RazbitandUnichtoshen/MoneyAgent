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
                    checked_date TEXT NOT NULL, updated_at TEXT NOT NULL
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
            """)
            experiment_columns = {row["name"] for row in db.execute("PRAGMA table_info(experiments)")}
            if "opportunity_id" not in experiment_columns:
                db.execute("ALTER TABLE experiments ADD COLUMN opportunity_id INTEGER")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(tasks)")}
            if "origin" not in columns:
                db.execute("ALTER TABLE tasks ADD COLUMN origin TEXT NOT NULL DEFAULT 'manual'")
            if "attempts" not in columns:
                db.execute("ALTER TABLE tasks ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    def add_task(self, title: str, origin: str = "manual") -> int:
        title = title.strip()
        if not title:
            raise ValueError("Название задачи не может быть пустым.")
        now = self.now()
        with self.connect() as db:
            cur = db.execute("INSERT INTO tasks(title,created_at,updated_at,origin) VALUES(?,?,?,?)",
                             (title, now, now, origin))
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
                    posted_date=excluded.posted_date, status=excluded.status,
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
