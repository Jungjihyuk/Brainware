"""Notion 읽기 (읽기만, AC-B2). 모든 요청은 `notion_http.request` 관문을 거친다.

- 통합에 연결된 페이지를 `POST /v1/search`로 찾는다
- 페이지 내용은 `GET /v1/blocks/{id}/children`으로 읽는다 (하위 블록은 깊이 제한)
- `last_edited_time`이 지난번과 같으면 내용을 다시 읽지 않는다
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from brainware.secret import Secret
from brainware.sources import notion_http
from brainware.sources.obsidian import WORD, nfc

MAX_DEPTH = 3
MAX_TERMS = 400
ALIAS_PROPS = {"aliases", "alias", "별칭"}
TAG_PROPS = {"tags", "tag", "태그"}


@dataclass
class NotionClient:
    token: Secret
    transport: notion_http.Transport | None = None
    min_interval: float = 0.34  # Notion 요청 한도(초당 약 3번)
    sleep: Callable[[float], None] = time.sleep
    calls: int = 0
    _last: float = 0.0

    def _call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            self.sleep(wait)
        self._last = time.monotonic()
        self.calls += 1
        return notion_http.request(method, path, self.token, payload, transport=self.transport)

    def search_pages(self) -> Iterator[dict[str, Any]]:
        cursor: str | None = None
        while True:
            body: dict[str, Any] = {
                "filter": {"property": "object", "value": "page"},
                "page_size": 100,
            }
            if cursor:
                body["start_cursor"] = cursor
            res = self._call("POST", "/v1/search", body)
            yield from res.get("results", [])
            if not res.get("has_more"):
                return
            cursor = res.get("next_cursor")

    def block_children(self, block_id: str) -> Iterator[dict[str, Any]]:
        cursor: str | None = None
        while True:
            q = "?page_size=100" + (f"&start_cursor={cursor}" if cursor else "")
            res = self._call("GET", f"/v1/blocks/{block_id}/children{q}")
            yield from res.get("results", [])
            if not res.get("has_more"):
                return
            cursor = res.get("next_cursor")


def _plain(rich: list[dict[str, Any]]) -> str:
    return "".join(str(r.get("plain_text", "")) for r in rich)


def page_title(page: dict[str, Any]) -> str:
    for prop in page.get("properties", {}).values():
        if prop.get("type") == "title":
            return nfc(_plain(prop.get("title", [])).strip())
    return ""


def _prop_values(prop: dict[str, Any]) -> list[str]:
    t = prop.get("type")
    if t in ("multi_select",):
        return [nfc(str(o.get("name", ""))) for o in prop.get(t, [])]
    if t == "select" and prop.get("select"):
        return [nfc(str(prop["select"].get("name", "")))]
    if t == "rich_text":
        return [nfc(x.strip()) for x in _plain(prop.get("rich_text", [])).split(",") if x.strip()]
    return []


@dataclass
class NotionPage:
    id: str
    title: str
    url: str
    last_edited_time: str
    aliases: list[str]
    tags: list[str]
    links: list[str]
    headings: list[str]
    terms: list[str]

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> NotionPage:
        return NotionPage(**d)


def read_page(client: NotionClient, page: dict[str, Any]) -> NotionPage:
    aliases: list[str] = []
    tags: list[str] = []
    for name, prop in page.get("properties", {}).items():
        key = str(name).casefold()
        if key in ALIAS_PROPS:
            aliases += _prop_values(prop)
        elif key in TAG_PROPS:
            tags += _prop_values(prop)
    headings: list[str] = []
    links: list[str] = []
    words: dict[str, None] = {}

    def walk(block_id: str, depth: int) -> None:
        for b in client.block_children(block_id):
            t = str(b.get("type", ""))
            data: dict[str, Any] = b.get(t, {}) if isinstance(b.get(t), dict) else {}
            rich: list[dict[str, Any]] = data.get("rich_text", [])
            text = nfc(_plain(rich))
            if t.startswith("heading_") and text.strip():
                headings.append(text.strip())
            for r in rich:
                mention = r.get("mention", {})
                if r.get("type") == "mention" and mention.get("type") == "page":
                    links.append(nfc(str(r.get("plain_text", "")).strip()))
            if t == "child_page":
                links.append(nfc(str(data.get("title", "")).strip()))
            for w in WORD.findall(text):
                if len(words) < MAX_TERMS:
                    words.setdefault(w.casefold(), None)
            if b.get("has_children") and depth < MAX_DEPTH and t != "child_page":
                walk(str(b["id"]), depth + 1)

    walk(str(page["id"]), 1)
    return NotionPage(
        id=str(page["id"]),
        title=page_title(page),
        url=str(page.get("url", "")),
        last_edited_time=str(page.get("last_edited_time", "")),
        aliases=[a for a in dict.fromkeys(aliases) if a],
        tags=[t for t in dict.fromkeys(tags) if t],
        links=[x for x in dict.fromkeys(links) if x],
        headings=headings,
        terms=sorted(words),
    )
