"""Notion 어댑터: 색인한 페이지 → 핵심 `Doc`."""

from __future__ import annotations

from pathlib import Path

from brainware.core.model import Doc
from brainware.index import notion as notion_index
from brainware.sources.notion import NotionPage

SOURCE = "Notion"


def doc(pid: str, p: NotionPage) -> Doc:
    return Doc(
        ref=pid,
        title=p.title,
        source=SOURCE,
        area=SOURCE,
        aliases=list(p.aliases),
        links=list(p.links),
        tags=list(p.tags),
        terms=list(p.terms),
        headings=list(p.headings),
        is_moc="moc" in p.title.casefold(),
    )


def docs(pages: dict[str, NotionPage] | None) -> list[Doc]:
    return [doc(pid, p) for pid, p in (pages or {}).items() if p.title]


def load(home: Path) -> list[Doc]:
    return docs(notion_index.load(home))
