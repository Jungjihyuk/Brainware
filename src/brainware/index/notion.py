"""Notion 색인. `last_edited_time`이 같으면 내용을 다시 읽지 않는다.

기록은 `~/.brainware/index/notion.json`.
페이지별 `last_edited_time`은 변경 감사(`brainware audit`)에도 쓴다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from brainware import store
from brainware.sources.notion import NotionClient, NotionPage, page_title, read_page

INDEX_REL = "index/notion.json"
FORMAT = 1


@dataclass
class NotionStats:
    total: int = 0
    read: int = 0
    reused: int = 0
    removed: int = 0

    def line(self) -> str:
        return (
            f"문서 {self.total} · 다시 읽음 {self.read} · "
            f"그대로 {self.reused} · 사라짐 {self.removed}"
        )


def load(home: Path) -> dict[str, NotionPage]:
    f = home / INDEX_REL
    if not f.is_file():
        return {}
    data: dict[str, Any] = json.loads(f.read_text(encoding="utf-8"))
    if data.get("format") != FORMAT:
        return {}
    return {k: NotionPage.from_dict(v) for k, v in data.get("pages", {}).items()}


def last_edited(pages: dict[str, NotionPage]) -> dict[str, str]:
    """원천 지문용: 페이지 id → last_edited_time."""
    return {k: p.last_edited_time for k, p in sorted(pages.items())}


def live_last_edited(client: NotionClient, ids: set[str]) -> dict[str, str]:
    """지금 Notion에 있는 페이지들의 last_edited_time (색인한 페이지만). 사라진 페이지는 '없음'."""
    seen = {str(r["id"]): str(r.get("last_edited_time", "")) for r in client.search_pages()}
    return {i: seen.get(i, "없음") for i in sorted(ids)}


def build(
    home: Path, client: NotionClient, knowledge_roots: tuple[Path, ...]
) -> tuple[dict[str, NotionPage], NotionStats]:
    old = load(home)
    pages: dict[str, NotionPage] = {}
    st = NotionStats()
    for raw in client.search_pages():
        if raw.get("archived") or raw.get("in_trash"):
            continue
        pid = str(raw["id"])
        prev = old.get(pid)
        if prev and prev.last_edited_time == raw.get("last_edited_time"):
            prev.title = page_title(raw) or prev.title
            pages[pid] = prev
            st.reused += 1
        else:
            pages[pid] = read_page(client, raw)
            st.read += 1
    st.total = len(pages)
    st.removed = len(set(old) - set(pages))
    payload = {"format": FORMAT, "pages": {k: p.to_dict() for k, p in pages.items()}}
    store.save_record(home, INDEX_REL, json.dumps(payload, ensure_ascii=False), knowledge_roots)
    return pages, st
