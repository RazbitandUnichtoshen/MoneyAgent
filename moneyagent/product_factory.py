"""Build safe, reviewable digital-product drafts from model-generated text files."""
from pathlib import Path, PurePosixPath
import re

from .product_review import review_product_files, validate_listing_draft

ALLOWED_EXTENSIONS = {".md", ".txt", ".csv", ".tsv", ".html", ".json"}
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def validate_product_files(files):
    if not isinstance(files, list) or not 1 <= len(files) <= 12:
        raise ValueError("Цифровой продукт должен содержать от 1 до 12 файлов.")
    validated = []
    names = set()
    total_bytes = 0
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Каждый файл продукта должен быть объектом name/content.")
        name, content = item.get("name"), item.get("content")
        if not isinstance(name, str) or not isinstance(content, str):
            raise ValueError("У файла должны быть текстовые поля name и content.")
        name = name.strip()
        path = PurePosixPath(name)
        if (not name or path.name != name or name in {".", ".."}
                or "/" in name or "\\" in name or ":" in name):
            raise ValueError(f"Недопустимое имя файла: {name!r}")
        if path.suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError(f"Недопустимый формат файла: {name}")
        if path.stem.upper() in RESERVED_NAMES or name.casefold() == "product_info.md":
            raise ValueError(f"Зарезервированное имя файла: {name}")
        if name.casefold() in names:
            raise ValueError(f"Повторяющееся имя файла: {name}")
        if not content.strip() or len(content) > 30000:
            raise ValueError(f"Пустой или слишком большой файл: {name}")
        size = len(content.encode("utf-8"))
        total_bytes += size
        if total_bytes > 100000:
            raise ValueError("Общий размер продукта превышает 100 КБ.")
        names.add(name.casefold())
        validated.append({"name": name, "content": content})
    return validated


def build_product(root: Path, task_id: int, stamp: str, title: str, files: list, listing=None, allowed_source_urls=None, demand_evidence=None) -> dict:
    """Write validated text files into reports/products; never execute generated content."""
    validated = validate_product_files(files)
    findings = review_product_files(validated)
    listing_data = validate_listing_draft(listing, set(allowed_source_urls or [])) if listing is not None else None
    slug = re.sub(r"[^a-zA-Zа-яА-Я0-9_-]+", "-", title)[:40].strip("-") or "product"
    relative = Path("reports") / "products" / f"{task_id}-{stamp}-{slug}"
    destination = root / relative
    destination.mkdir(parents=True, exist_ok=False)
    for item in validated:
        (destination / item["name"]).write_text(item["content"], encoding="utf-8", newline="")
    manifest = (
        f"# {title}\n\n"
        f"Файлов: {len(validated)}\n\n"
        "## Состав\n\n"
        + "".join(f"- {item['name']} ({len(item['content'].encode('utf-8'))} байт)\n"
                  for item in validated)
        + "\n## Автоматические проверки\n\n"
        "- Имена файлов и расширения проверены.\n"
        "- Пустые файлы и превышение лимитов отклоняются.\n"
        "- Содержимое не запускалось и не публиковалось.\n"
        "- Перед продажей проверьте факты, лицензии, оформление и требования площадки.\n"
    )
    blockers = [item for item in findings if item["level"] == "blocker"]
    warnings = [item for item in findings if item["level"] == "warning"]
    quality_report = (
        "# Проверка качества продукта\n\n"
        + ("Статус: НЕ ГОТОВ К РАЗМЕЩЕНИЮ — есть блокирующие замечания.\n\n" if blockers
           else "Статус: можно передать на ручную проверку; автоматическая проверка не гарантирует качество.\n\n")
        + f"Блокирующих замечаний: {len(blockers)}\nПредупреждений: {len(warnings)}\n\n"
        + "".join(f"- **{item['level'].upper()}** `{item['file']}`: {item['message']}\n" for item in findings)
        + ("\nЗамечаний не найдено базовыми автоматическими проверками.\n" if not findings else "")
        + "\nПроверьте фактическую точность, полноту, права на материалы, доступность и правила площадки вручную.\n"
    )
    (destination / "QUALITY_REPORT.md").write_text(quality_report, encoding="utf-8", newline="")
    (destination / "PRODUCT_INFO.md").write_text(
        manifest + f"\nАвтопроверка: {len(blockers)} блокирующих замечаний, {len(warnings)} предупреждений.\n",
        encoding="utf-8", newline=""
    )
    if demand_evidence:
        evidence_text = (
            "# Основание спроса\n\n"
            "Продукт подготовлен на основе нескольких сохранённых публичных запросов. "
            "Это подтверждение существования запросов, а не гарантия продаж. "
            "Перед выпуском проверьте, что потребность остаётся актуальной.\n\n"
            + "".join(
                f"## {item['title']}\n\n"
                f"- Площадка: {item['platform']}\n"
                f"- Потребность: {item['buyer_need']}\n"
                f"- Бюджет в объявлении: {item['budget']}\n"
                f"- Дата публикации: {item['posted_date']}\n"
                f"- Оценка намерения: {item['buyer_intent_score']}/5; соответствие: {item['fit_score']}/5\n"
                f"- Источник: {item['source_url']}\n\n"
                for item in demand_evidence
            )
        )
        (destination / "DEMAND_EVIDENCE.md").write_text(evidence_text, encoding="utf-8", newline="")
    if listing_data:
        listing_text = (
            f"# Черновик карточки товара\n\n"
            f"**Площадка:** {listing_data['platform']}\n\n"
            f"**Название:** {listing_data['title']}\n\n"
            f"**Краткое описание:** {listing_data['short_description']}\n\n"
            f"**Категория:** {listing_data['category']}\n\n"
            f"**Теги:** {', '.join(listing_data['tags'])}\n\n"
            f"**Описание:**\n\n{listing_data['description']}\n\n"
            f"**Ценовой ориентир:** {listing_data['price_guidance']}\n\n"
            "## Чек-лист перед размещением\n\n"
            + "".join(f"- [ ] {value}\n" for value in listing_data["requirements_checklist"])
            + "\n## Источники\n\n"
            + ("".join(f"- {url}\n" for url in listing_data["source_urls"]) or "Источники для карточки не указаны.\n")
            + "\nЭто черновик. Ничего не опубликовано; перед размещением вручную перепроверьте актуальные правила и комиссии.\n"
        )
        (destination / "LISTING_DRAFT.md").write_text(listing_text, encoding="utf-8", newline="")
    return {
        "path": str(relative).replace("\\", "/"),
        "file_count": len(validated),
        "bytes": sum(len(item["content"].encode("utf-8")) for item in validated),
        "blockers": len(blockers),
        "warnings": len(warnings),
        "listing_created": listing_data is not None,
    }
