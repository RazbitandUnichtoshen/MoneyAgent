"""Build safe, reviewable digital-product drafts from model-generated text files."""
from pathlib import Path, PurePosixPath
import re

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


def build_product(root: Path, task_id: int, stamp: str, title: str, files: list) -> dict:
    """Write validated text files into reports/products; never execute generated content."""
    validated = validate_product_files(files)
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
    (destination / "PRODUCT_INFO.md").write_text(manifest, encoding="utf-8", newline="")
    return {
        "path": str(relative).replace("\\", "/"),
        "file_count": len(validated),
        "bytes": sum(len(item["content"].encode("utf-8")) for item in validated),
    }
