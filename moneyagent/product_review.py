"""Static quality checks and marketplace listing draft validation."""
import csv
import io
import json
import re
from html.parser import HTMLParser


PLACEHOLDERS = re.compile(
    r"(?i)\\b(todo|tbd|lorem ipsum|заполнить позже|вставить текст|пример текста|your text here)\\b"
)


class _HTMLSafetyParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.issues = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() in {"script", "iframe", "object", "embed", "form"}:
            self.issues.append(f"HTML содержит запрещённый активный элемент <{tag}>.")
        for key, value in attrs.items():
            if key.lower().startswith("on"):
                self.issues.append(f"HTML содержит обработчик событий {key}.")
            if key.lower() in {"src", "href"} and isinstance(value, str):
                if value.strip().lower().startswith(("javascript:", "data:")):
                    self.issues.append(f"HTML содержит небезопасную ссылку в {key}.")


def review_product_files(files):
    """Return deterministic findings; warnings require human review, blockers prevent listing."""
    findings = []
    normalized_contents = {}
    for item in files:
        name, content = item["name"], item["content"]
        if len(content.strip()) < 80:
            findings.append({"level": "warning", "file": name, "message": "Очень короткое содержимое; проверьте полезность."})
        if PLACEHOLDERS.search(content):
            findings.append({"level": "blocker", "file": name, "message": "Обнаружен незаполненный шаблон или заглушка."})
        normalized = re.sub(r"\\s+", " ", content).strip().casefold()
        if normalized in normalized_contents:
            findings.append({"level": "warning", "file": name, "message": f"Содержимое дублирует {normalized_contents[normalized]}."})
        else:
            normalized_contents[normalized] = name
        suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if suffix == "json":
            try:
                json.loads(content)
            except json.JSONDecodeError as exc:
                findings.append({"level": "blocker", "file": name, "message": f"Некорректный JSON: {exc.msg}."})
        elif suffix in {"csv", "tsv"}:
            try:
                delimiter = "," if suffix == "csv" else "\\t"
                rows = list(csv.reader(io.StringIO(content), delimiter=delimiter))
                widths = {len(row) for row in rows if row}
                if len(widths) > 1:
                    findings.append({"level": "blocker", "file": name, "message": "В таблице разное число столбцов в строках."})
                if len(rows) < 2:
                    findings.append({"level": "warning", "file": name, "message": "Таблица не содержит строк с данными."})
            except csv.Error:
                findings.append({"level": "blocker", "file": name, "message": "Не удалось разобрать таблицу."})
        elif suffix == "html":
            parser = _HTMLSafetyParser()
            try:
                parser.feed(content)
                for issue in parser.issues:
                    findings.append({"level": "blocker", "file": name, "message": issue})
            except Exception:
                findings.append({"level": "blocker", "file": name, "message": "Не удалось разобрать HTML."})
    return findings


def validate_listing_draft(item, allowed_source_urls):
    required = ("title", "short_description", "description", "category", "price_guidance", "platform")
    if not isinstance(item, dict) or any(not isinstance(item.get(key), str) for key in required):
        raise ValueError("Черновик карточки товара содержит не все текстовые поля.")
    result = {key: item[key].strip() for key in required}
    limits = {"title": 140, "short_description": 500, "description": 6000,
              "category": 120, "price_guidance": 500, "platform": 120}
    for key, limit in limits.items():
        if not result[key] or len(result[key]) > limit:
            raise ValueError(f"Недопустимое поле карточки товара: {key}.")
    tags = item.get("tags", [])
    checklist = item.get("requirements_checklist", [])
    sources = item.get("source_urls", [])
    if (not isinstance(tags, list) or not 1 <= len(tags) <= 12
            or any(not isinstance(tag, str) or not tag.strip() or len(tag) > 40 for tag in tags)):
        raise ValueError("Теги карточки должны содержать от 1 до 12 коротких строк.")
    if (not isinstance(checklist, list) or not 1 <= len(checklist) <= 12
            or any(not isinstance(value, str) or not value.strip() for value in checklist)):
        raise ValueError("Чек-лист размещения должен содержать от 1 до 12 пунктов.")
    if not isinstance(sources, list) or any(source not in allowed_source_urls for source in sources):
        raise ValueError("Источники карточки должны совпадать с реально загруженными страницами.")
    result["tags"] = [tag.strip() for tag in tags]
    result["requirements_checklist"] = [value.strip() for value in checklist]
    result["source_urls"] = list(dict.fromkeys(sources))
    return result
