"""Obsidian 어댑터: 색인한 노트 → 핵심 `Doc`."""

from __future__ import annotations

from pathlib import Path

from brainware.core.model import Doc
from brainware.index import load as load_index
from brainware.sources.obsidian import Note

SOURCE = "Obsidian"


def area(path: str) -> str:
    """분야 이름: 볼트의 맨 위 두 폴더."""
    parts = path.split("/")
    return "/".join(parts[:2]) if len(parts) > 2 else parts[0]


def doc(path: str, n: Note) -> Doc:
    is_moc = n.meta.get("type", "").casefold() == "moc" or "moc" in n.title.casefold()
    return Doc(
        ref=path,
        title=n.title,
        source=SOURCE,
        area=area(path),
        aliases=list(n.aliases),
        links=list(n.links),
        tags=list(n.tags),
        terms=list(n.terms),
        headings=list(n.headings),
        is_moc=is_moc,
    )


def docs(notes: dict[str, Note]) -> list[Doc]:
    return [doc(p, n) for p, n in notes.items()]


def load(home: Path) -> list[Doc]:
    raw = load_index(home)
    return docs({k: Note.from_dict(v["note"]) for k, v in raw.get("entries", {}).items()})
