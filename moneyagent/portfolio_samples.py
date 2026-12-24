"""Safe, signal-linked demonstration portfolio samples."""
import re
from pathlib import Path
from .product_factory import validate_product_files
from .product_review import review_product_files

ALLOWED_EXTENSIONS = {".md", ".txt", ".csv", ".tsv", ".html", ".json"}

def validate_portfolio_sample(item, proposals_by_signal):
    if not isinstance(item, dict):
        raise ValueError("Образец портфолио должен быть объектом.")
    signal_url = item.get("signal_url")
    if not isinstance(signal_url, str) or signal_url not in proposals_by_signal:
        raise ValueError("Образец должен ссылаться на сохранённый заказ с черновиком предложения.")
    title, summary, files = item.get("title"), item.get("summary"), item.get("files")
    if not isinstance(title, str) or not 3 <= len(title.strip()) <= 140:
        raise ValueError("Недопустимое название образца.")
    if not isinstance(summary, str) or not 30 <= len(summary.strip()) <= 2000:
        raise ValueError("Недопустимое описание образца.")
    if not isinstance(files, list) or not 1 <= len(files) <= 6:
        raise ValueError("Образец должен содержать от 1 до 6 файлов.")
    validated = validate_product_files(files)
    total = 0
    for entry in validated:
        path = Path(entry["name"])
        if (path.suffix.lower() not in ALLOWED_EXTENSIONS or path.name != entry["name"]
                or path.name.casefold() in {"portfolio_info.md", "quality_report.md"}):
            raise ValueError("Недопустимое имя или формат файла образца.")
        total += len(entry["content"].encode("utf-8"))
    if total > 50000:
        raise ValueError("Общий размер образца превышает 50 КБ.")
    findings = review_product_files(validated)
    blockers = [finding for finding in findings if finding["level"] == "blocker"]
    if blockers:
        raise ValueError("Образец не прошёл проверку безопасности/качества: " +
                         "; ".join(finding["message"] for finding in blockers[:3]))
    return {"signal_url": signal_url, "proposal_title": proposals_by_signal[signal_url],
            "title": title.strip(), "summary": summary.strip(),
            "files": validated, "findings": findings}

def build_portfolio_sample(root: Path, task_id: int, stamp: str, sample: dict) -> dict:
    slug = re.sub(r"[^a-zA-Zа-яА-Я0-9_-]+", "-", sample["title"])[:40].strip("-") or "sample"
    relative = Path("reports") / "portfolio" / f"{task_id}-{stamp}-{slug}"
    destination = root / relative
    destination.mkdir(parents=True, exist_ok=False)
    for entry in sample["files"]:
        (destination / entry["name"]).write_text(entry["content"], encoding="utf-8", newline="")
    (destination / "PORTFOLIO_INFO.md").write_text(
        f"# {sample['title']}\n\n"
        "**ДЕМОНСТРАЦИОННЫЙ ОБРАЗЕЦ — НЕ РЕАЛЬНЫЙ ЗАКАЗ И НЕ ОПЫТ ИСПОЛНИТЕЛЯ.**\n\n"
        f"{sample['summary']}\n\n"
        f"Связанный публичный запрос: {sample['signal_url']}\n"
        f"Связанный черновик предложения: {sample['proposal_title']}\n\n"
        "Материалы созданы искусственно для демонстрации возможного подхода. Они не содержат "
        "материалов или персональных данных заказчика. Перед использованием проверьте точность, "
        "права и качество. Ничего не отправлено и не опубликовано.\n\n"
        "## Состав\n\n" +
        "".join(f"- {entry['name']} ({len(entry['content'].encode('utf-8'))} байт)\n"
                for entry in sample["files"]), encoding="utf-8")
    findings = sample["findings"]
    quality = ("# Проверка демонстрационного образца\n\n"
        f"Предупреждений: {len(findings)}\n\n" +
        ("".join(f"- {finding['level'].upper()} {finding['file']}: {finding['message']}\n"
                 for finding in findings) or "Базовые автоматические проверки замечаний не нашли.\n") +
        "\nАвтопроверка не гарантирует корректность, полезность, оригинальность или право на публикацию. "
        "Обязательна ручная проверка.\n")
    (destination / "QUALITY_REPORT.md").write_text(quality, encoding="utf-8")
    return {"path": str(relative).replace("\\", "/"), "file_count": len(sample["files"]),
            "bytes": sum(len(entry["content"].encode("utf-8")) for entry in sample["files"]),
            "warnings": len(findings)}
