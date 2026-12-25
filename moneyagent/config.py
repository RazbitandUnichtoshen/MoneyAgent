from dataclasses import dataclass
from pathlib import Path
import os


@dataclass(frozen=True)
class Config:
    ollama_url: str
    model: str
    timeout: int
    max_tasks: int
    db_path: Path
    auto_tasks_per_plan: int
    auto_tasks_daily_limit: int
    auto_plan_cooldown_hours: int
    buyer_rss_feeds: tuple[str, ...]
    freehire_auto_refresh: bool
    openradar_auto_refresh: bool
    himalayas_auto_refresh: bool
    taskmarket_auto_refresh: bool


def load_config(root: Path) -> Config:
    env_file = root / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    data = root / "data"
    data.mkdir(exist_ok=True)
    return Config(
        ollama_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"),
        model=os.getenv("OLLAMA_MODEL", "qwen2.5:7b"),
        timeout=int(os.getenv("OLLAMA_TIMEOUT", "180")),
        max_tasks=max(1, min(10, int(os.getenv("MAX_TASKS_PER_RUN", "3")))),
        db_path=data / "moneyagent.sqlite3",
        auto_tasks_per_plan=max(1, min(3, int(os.getenv("AUTO_TASKS_PER_PLAN", "2")))),
        auto_tasks_daily_limit=max(1, min(6, int(os.getenv("AUTO_TASKS_DAILY_LIMIT", "4")))),
        auto_plan_cooldown_hours=max(1, min(24, int(os.getenv("AUTO_PLAN_COOLDOWN_HOURS", "6")))),
        buyer_rss_feeds=tuple(
            item.strip() for item in os.getenv("BUYER_RSS_FEEDS", "").split(";")
            if item.strip()
        )[:5],
        freehire_auto_refresh=(
            os.getenv("FREEHIRE_AUTO_REFRESH", "true").strip().lower()
            in {"1", "true", "yes", "on"}
        ),
        openradar_auto_refresh=(
            os.getenv("OPENRADAR_AUTO_REFRESH", "true").strip().lower()
            in {"1", "true", "yes", "on"}
        ),
        himalayas_auto_refresh=(
            os.getenv("HIMALAYAS_AUTO_REFRESH", "true").strip().lower()
            in {"1", "true", "yes", "on"}
        ),
        taskmarket_auto_refresh=(
            os.getenv("TASKMARKET_AUTO_REFRESH", "false").strip().lower()
            in {"1", "true", "yes", "on"}
        ),
    )
