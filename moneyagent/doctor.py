from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from urllib.request import Request, urlopen


def run_checks(config, root: Path):
    """Return (check_name, passed, detail) without starting agent tasks."""
    checks = [("Python", sys.version_info >= (3, 10), sys.version.split()[0])]
    try:
        with sqlite3.connect(config.db_path) as connection:
            result = connection.execute("PRAGMA quick_check").fetchone()[0]
        checks.append(("SQLite", result == "ok", result))
    except Exception as exc:
        checks.append(("SQLite", False, f"{type(exc).__name__}: {exc}"))

    request = Request(config.ollama_url + "/api/tags", headers={"Accept": "application/json"})
    try:
        with urlopen(request, timeout=min(config.timeout, 5)) as response:
            payload = json.loads(response.read().decode("utf-8"))
        models = payload.get("models", [])
        names = [item.get("name", "") for item in models if isinstance(item, dict)]
        found = any(name == config.model or (":" not in config.model and name.split(":")[0] == config.model)
                    for name in names)
        checks.append(("Ollama", True, f"сервер доступен: {config.ollama_url}"))
        detail = config.model if found else f"{config.model} не найдена; доступно: {', '.join(names) or 'нет'}"
        checks.append(("Модель", found, detail))
    except Exception as exc:
        checks.append(("Ollama", False, f"{type(exc).__name__}: {exc}"))
        checks.append(("Модель", False, "не проверена: Ollama недоступна"))
    return checks
