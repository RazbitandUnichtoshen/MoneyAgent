"""Common source registry and independent refresh orchestration."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .freehire import FreeHireClient, render_report as render_freehire_report
from .himalayas import HimalayasClient, render_report as render_himalayas_report
from .openradar import OpenRadarClient, render_report as render_openradar_report
from .taskmarket import TaskmarketClient, render_report as render_taskmarket_report


@dataclass(frozen=True)
class SourceSpec:
    name: str
    kind: str
    interval_seconds: int
    enabled: bool


class SourceManager:
    """Refresh public sources independently; one failure never blocks another."""

    def __init__(self, root: Path, store, config):
        self.root = Path(root)
        self.store = store
        self.config = config
        self.specs = (
            SourceSpec("openradar", "buyer_gigs", 3600,
                       getattr(config, "openradar_auto_refresh", False)),
            SourceSpec("himalayas", "contract_vacancies", 7200,
                       getattr(config, "himalayas_auto_refresh", False)),
            SourceSpec("freehire", "contract_vacancies", 3600,
                       getattr(config, "freehire_auto_refresh", True)),
            SourceSpec("taskmarket", "paid_agent_tasks", 3600,
                       getattr(config, "taskmarket_auto_refresh", False)),
        )
        for spec in self.specs:
            self.store.register_source(
                spec.name, spec.kind, spec.interval_seconds, spec.enabled
            )

    def _write_report(self, filename: str, content: str):
        reports = self.root / "reports"
        reports.mkdir(exist_ok=True)
        (reports / filename).write_text(content, encoding="utf-8")

    def refresh(self, force: bool = False) -> dict:
        results = {}
        for spec in self.specs:
            if not spec.enabled or (not force and not self.store.source_due(spec.name)):
                continue
            self.store.start_source_run(spec.name)
            try:
                if spec.name == "openradar":
                    items = OpenRadarClient(timeout=getattr(self.config, "timeout", 12)).search_gigs(20)
                    new_items = self.store.remember_source_items(spec.name, items)
                    self._write_report("OPENRADAR_GIGS.md", render_openradar_report(items))
                    results[spec.name] = {"items": items, "new_items": new_items}
                elif spec.name == "himalayas":
                    client = HimalayasClient(timeout=getattr(self.config, "timeout", 12))
                    candidates = client.search_contracts(country="PL", limit=20)
                    items, rejected = [], []
                    for candidate in candidates:
                        try:
                            check = client.verify_job(candidate)
                        except Exception as exc:
                            rejected.append({
                                "title": candidate.get("title", "Без названия"),
                                "url": candidate.get("url", ""),
                                "status": "error",
                                "note": type(exc).__name__,
                            })
                            continue
                        if check["status"] == "open" and check.get("job"):
                            items.append(check["job"])
                        else:
                            rejected.append({
                                "title": candidate.get("title", "Без названия"),
                                "url": candidate.get("url", ""),
                                "status": check["status"],
                                "note": check.get("note", ""),
                            })
                    self._write_report(
                        "HIMALAYAS_CONTRACTS.md",
                        render_himalayas_report(items, rejected=rejected),
                    )
                    results[spec.name] = {
                        "items": items, "new_items": [], "rejected": rejected,
                    }
                elif spec.name == "freehire":
                    items = FreeHireClient(timeout=getattr(self.config, "timeout", 12)).search(limit=20)
                    self._write_report("FREEHIRE_REMOTE_JOBS.md", render_freehire_report(items))
                    results[spec.name] = {"items": items, "new_items": []}
                elif spec.name == "taskmarket":
                    items = TaskmarketClient(timeout=getattr(self.config, "timeout", 12)).search(limit=20)
                    self._write_report("TASKMARKET_TASKS.md", render_taskmarket_report(items))
                    results[spec.name] = {"items": items, "new_items": []}
                else:
                    continue
                self.store.finish_source_run(spec.name, True, len(items))
                print(f"{spec.name}: обновлено, записей {len(items)}")
            except Exception as exc:
                self.store.finish_source_run(spec.name, False, error=type(exc).__name__)
                print(f"{spec.name}: ошибка {type(exc).__name__}; остальные источники продолжают работу.")
        return results
