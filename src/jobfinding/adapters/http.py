from __future__ import annotations

import json
import ssl
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

import certifi


class _HTMLStripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self._parts.append(data.strip())

    def text(self) -> str:
        return " ".join(self._parts)


class _LinkExtractor(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.links: list[tuple[str, str]] = []
        self._current_href = ""
        self._current_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        mapping = dict(attrs)
        href = mapping.get("href") or ""
        if href:
            self._current_href = urljoin(self.base_url, href)
            self._current_text = []

    def handle_data(self, data: str) -> None:
        if self._current_href and data.strip():
            self._current_text.append(data.strip())

    def handle_endtag(self, tag: str) -> None:
        if tag != "a" or not self._current_href:
            return
        text = " ".join(self._current_text).strip()
        self.links.append((self._current_href, text))
        self._current_href = ""
        self._current_text = []


def strip_html(value: str) -> str:
    stripper = _HTMLStripper()
    stripper.feed(value or "")
    return stripper.text().strip()


def fetch_text(url: str, accept: str = "text/html,application/xhtml+xml") -> str:
    request = Request(
        url,
        headers={
            "User-Agent": "jobfinding/0.1 (+local monitor)",
            "Accept": accept,
        },
    )
    ssl_context = ssl.create_default_context(cafile=certifi.where())
    with urlopen(request, timeout=30, context=ssl_context) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        payload = response.read()
    return payload.decode(charset, errors="ignore")


def fetch_json(url: str) -> object:
    return json.loads(fetch_text(url, accept="application/json"))


def post_json(url: str, payload: object) -> object:
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "User-Agent": "jobfinding/0.1 (+local monitor)",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    ssl_context = ssl.create_default_context(cafile=certifi.where())
    with urlopen(request, timeout=30, context=ssl_context) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        text = response.read().decode(charset, errors="ignore")
    return json.loads(text)


def extract_links(html: str, base_url: str, same_domain_only: bool = True) -> list[tuple[str, str]]:
    extractor = _LinkExtractor(base_url)
    extractor.feed(html or "")
    base_host = urlparse(base_url).netloc.lower()
    results = []
    seen = set()
    for href, text in extractor.links:
        parsed = urlparse(href)
        if not parsed.scheme.startswith("http"):
            continue
        if same_domain_only and parsed.netloc.lower() != base_host:
            continue
        href = href.split("#", 1)[0]
        if href and href not in seen:
            seen.add(href)
            results.append((href, text))
    return results
