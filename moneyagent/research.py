"""Best-effort public web research. No login, cookies, browser automation or bypasses."""
from __future__ import annotations

from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urljoin, urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
import ipaddress
import re
import socket
import xml.etree.ElementTree as ET

USER_AGENT = "MoneyAgentResearch/0.1 (personal research; respectful low-volume requests)"
SEARCH_URL = "https://html.duckduckgo.com/html/"
MAX_RESULTS = 5
MAX_PAGE_BYTES = 900_000
TIMEOUT = 15


def _validate_public_url(url: str) -> str:
    """Allow only public HTTP(S) URLs and reject local/private destinations."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Разрешены только публичные HTTP(S)-адреса.")
    if parsed.username or parsed.password:
        raise ValueError("URL с логином или паролем запрещён.")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError("Локальные адреса запрещены.")
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)]
        except (OSError, ValueError, IndexError) as exc:
            raise ValueError("Не удалось безопасно проверить адрес хоста.") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Частные, локальные и служебные IP-адреса запрещены.")
    return url


class _SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        _validate_public_url(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


class SearchParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self._item = None
        self._depth = 0
        self._mode = None
        self._text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if tag == "div" and "result" in classes and self._item is None:
            self._item = {"title": "", "url": "", "snippet": ""}
            self._depth = 1
            return
        if self._item is None:
            return
        if tag == "div":
            self._depth += 1
        if tag == "a" and "result__a" in classes:
            self._mode = "title"
            self._item["url"] = attrs.get("href", "")
            self._text = []
        elif "result__snippet" in classes:
            self._mode = "snippet"
            self._text = []

    def handle_data(self, data):
        if self._mode:
            self._text.append(data)

    def handle_endtag(self, tag):
        if self._mode == "title" and tag == "a":
            self._item["title"] = " ".join(" ".join(self._text).split())
            self._mode = None
            self._text = []
        elif self._mode == "snippet" and tag == "div":
            self._item["snippet"] = " ".join(" ".join(self._text).split())
            self._mode = None
            self._text = []
        if tag == "div" and self._item is not None:
            self._depth -= 1
            if self._depth <= 0:
                if self._item["title"] and self._item["url"]:
                    self.results.append(self._item)
                self._item = None
                self._depth = 0


class _TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self._skip += 1
        elif tag in ("p", "br", "div", "li", "h1", "h2", "h3"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self._skip:
            self._skip -= 1
        elif tag in ("p", "div", "li"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            cleaned = " ".join(data.split())
            if cleaned:
                self.parts.append(cleaned)


def _read_limited(response, limit=MAX_PAGE_BYTES):
    data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Страница превышает допустимый размер.")
    charset = response.headers.get_content_charset() or "utf-8"
    return data.decode(charset, errors="replace")



def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].split(":")[-1].lower()


def parse_rss_feed(xml_text: str, limit: int = 20):
    """Parse RSS 2.0 or Atom entries without resolving external XML entities."""
    if not isinstance(xml_text, str) or not xml_text.strip():
        return []
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", xml_text, flags=re.IGNORECASE):
        raise ValueError("DTD и XML-сущности в RSS запрещены.")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError("Некорректный RSS/Atom XML.") from exc

    root_name = _local_name(root.tag)
    if root_name == "rss":
        containers = [node for node in root.iter() if _local_name(node.tag) == "channel"]
        entries = [child for container in containers for child in list(container)
                   if _local_name(child.tag) == "item"]
    elif root_name == "feed":
        entries = [child for child in list(root) if _local_name(child.tag) == "entry"]
    else:
        raise ValueError("Поддерживаются только RSS 2.0 и Atom.")

    def child_text(entry, names):
        for child in list(entry):
            if _local_name(child.tag) in names:
                value = "".join(child.itertext()).strip()
                if value:
                    return value
        return ""

    result = []
    for entry in entries[:max(0, min(int(limit), 50))]:
        title = child_text(entry, {"title"})
        link = ""
        for child in list(entry):
            if _local_name(child.tag) != "link":
                continue
            href = child.attrib.get("href", "").strip()
            rel = child.attrib.get("rel", "alternate").strip().lower()
            text_value = "".join(child.itertext()).strip()
            if href and rel in ("", "alternate"):
                link = href
                break
            if text_value and not link:
                link = text_value
        description = child_text(entry, {"description", "summary", "encoded", "content"})
        published = child_text(entry, {"pubdate", "published", "updated", "date"})
        if not title or not link:
            continue
        text_parser = _TextParser()
        text_parser.feed(description)
        clean_text = re.sub(r"\s+", " ", " ".join(text_parser.parts)).strip()
        result.append({
            "title": title[:300], "url": link[:2048],
            "snippet": clean_text[:1000], "text": clean_text[:20_000],
            "published": published[:100],
        })
    return result


class PublicResearch:
    def __init__(self, timeout: int = TIMEOUT):
        self.timeout = timeout
        self.opener = build_opener(_SafeRedirectHandler())

    def _get(self, url: str) -> str:
        safe_url = _validate_public_url(url)
        request = Request(safe_url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        with self.opener.open(request, timeout=self.timeout) as response:
            final_url = _validate_public_url(response.geturl())
            if response.headers.get_content_type() not in ("text/html", "application/xhtml+xml"):
                raise ValueError("Источник не является HTML-страницей.")
            return _read_limited(response)

    def _get_feed(self, url: str) -> str:
        """Fetch a user-configured feed; never expose or log the feed URL."""
        safe_url = _validate_public_url(url)
        request = Request(
            safe_url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
            },
        )
        with self.opener.open(request, timeout=self.timeout) as response:
            _validate_public_url(response.geturl())
            content_type = response.headers.get_content_type()
            if content_type not in ("application/rss+xml", "application/atom+xml",
                                    "application/xml", "text/xml", "text/plain"):
                raise ValueError("Источник не является RSS/Atom XML.")
            return _read_limited(response, limit=500_000)

    def research_feeds(self, feed_urls, limit: int = 3):
        """Read configured RSS/Atom feeds and normalize public listing URLs."""
        results = []
        seen = set()
        remaining = max(0, min(int(limit), 10))
        for feed_url in list(feed_urls or [])[:5]:
            if remaining <= 0:
                break
            try:
                xml_text = self._get_feed(feed_url)
                entries = parse_rss_feed(xml_text, limit=min(remaining * 3, 30))
            except (OSError, URLError, HTTPError, ValueError, TimeoutError):
                continue
            for entry in entries:
                try:
                    url = _validate_public_url(entry["url"])
                except ValueError:
                    continue
                if url in seen:
                    continue
                seen.add(url)
                results.append({
                    "title": entry["title"], "url": url,
                    "snippet": entry["snippet"], "text": entry["text"],
                    "published": entry["published"], "source_type": "rss",
                })
                remaining -= 1
                if remaining <= 0:
                    break
        return results

    @staticmethod
    def _unwrap_result_url(url: str) -> str:
        absolute = urljoin(SEARCH_URL, url)
        parsed = urlparse(absolute)
        if parsed.hostname and parsed.hostname.endswith("duckduckgo.com"):
            target = parse_qs(parsed.query).get("uddg", [])
            if target:
                return target[0]
        return absolute

    def research(self, query: str, limit: int = 3):
        limit = max(0, min(int(limit), 3))
        if not query.strip() or limit == 0:
            return []
        search_url = SEARCH_URL + "?" + urlencode({"q": query})
        html = self._get(search_url)
        parser = SearchParser()
        parser.feed(html)
        results = []
        seen = set()
        for item in parser.results:
            url = self._unwrap_result_url(item["url"])
            try:
                _validate_public_url(url)
            except ValueError:
                continue
            if url in seen:
                continue
            seen.add(url)
            try:
                page = self._get(url)
                text_parser = _TextParser()
                text_parser.feed(page)
                page_text = re.sub(r"[ \t]+", " ", "".join(text_parser.parts))
                page_text = re.sub(r"\n{3,}", "\n\n", page_text).strip()
                results.append({
                    "title": item["title"][:300],
                    "url": url,
                    "snippet": item["snippet"][:1000],
                    "text": page_text[:20_000],
                })
            except (OSError, URLError, HTTPError, ValueError, TimeoutError):
                continue
            if len(results) >= limit:
                break
        return results
