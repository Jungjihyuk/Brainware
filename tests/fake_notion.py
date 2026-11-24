"""가짜 Notion API (네트워크 없음). 받은 요청을 기록하고, 쓰기 요청이 오면 실패한다."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs, urlsplit


def rt(text: str, mention_page: bool = False) -> dict[str, Any]:
    if mention_page:
        return {"type": "mention", "plain_text": text, "mention": {"type": "page"}}
    return {"type": "text", "plain_text": text}


def page(pid: str, title: str, edited: str, **props: Any) -> dict[str, Any]:
    properties: dict[str, Any] = {"Name": {"type": "title", "title": [rt(title)]}}
    properties.update(props)
    return {
        "object": "page",
        "id": pid,
        "url": f"https://www.notion.so/{pid}",
        "last_edited_time": edited,
        "properties": properties,
    }


def block(
    bid: str, kind: str, text: str = "", children: bool = False, **extra: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {"rich_text": [rt(text)] if text else []}
    body.update(extra)
    return {"object": "block", "id": bid, "type": kind, "has_children": children, kind: body}


class FakeNotion:
    def __init__(
        self, pages: list[dict[str, Any]], blocks: dict[str, list[dict[str, Any]]]
    ) -> None:
        self.pages = pages
        self.blocks = blocks
        self.requests: list[tuple[str, str]] = []
        self.page_size = 2  # 넘기기(pagination)를 시험하려고 작게

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> Any:
        parts = urlsplit(url)
        self.requests.append((method, parts.path))
        assert method in ("GET", "POST"), f"쓰기 요청: {method} {url}"
        assert headers["Authorization"].startswith("Bearer ")
        if method == "POST" and parts.path == "/v1/search":
            req = json.loads(body or b"{}")
            start = int(req.get("start_cursor") or 0)
            return self._slice(self.pages, start)
        if method == "GET" and parts.path.startswith("/v1/blocks/"):
            bid = parts.path.split("/")[3]
            q = parse_qs(parts.query)
            start = int(q.get("start_cursor", ["0"])[0])
            return self._slice(self.blocks.get(bid, []), start)
        raise AssertionError(f"예상 밖 요청: {method} {url}")

    def _slice(self, items: list[dict[str, Any]], start: int) -> dict[str, Any]:
        chunk = items[start : start + self.page_size]
        more = start + self.page_size < len(items)
        return {
            "results": chunk,
            "has_more": more,
            "next_cursor": str(start + self.page_size) if more else None,
        }
