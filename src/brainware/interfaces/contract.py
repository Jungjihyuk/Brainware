"""다른 도구가 읽는 공개 출력 (`brainware find` · `evidence --json`).

형식은 `schema` 값(`이름/큰 번호`)으로 지킨다. 칸을 더하는 것은 같은 번호,
칸을 빼거나 뜻을 바꾸면 큰 번호를 올린다. `~/.brainware/` 안의 파일 형식은 공개 형식이 아니다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from brainware.config import Config
from brainware.core.text import concept_key, nfc
from brainware.graph.concepts import DOC
from brainware.graph.edges import Graph
from brainware.status.topics import NoteRef, find_notes

FIND = "brainware.find/1"


def names_of(query: str, aliases: list[str] | None = None) -> list[str]:
    """찾을 이름: 용어 + 별칭 (빈 것 · 겹친 것은 뺀다)."""
    return [n for n in dict.fromkeys(nfc(x).strip() for x in [query, *(aliases or [])]) if n]


def same_concept(graph: Graph, names: list[str]) -> set[str]:
    """이름 중 하나라도 같은 개념으로 묶인 문서의 ref."""
    keys = {concept_key(n) for n in names} - {""}
    return {
        m.ref
        for c in graph.concepts.values()
        if keys & {concept_key(n) for n in c.names}
        for m in c.members
        if m.kind == DOC
    }


def note_json(n: NoteRef, state: str, cfg: Config, urls: dict[str, str]) -> dict[str, Any]:
    """노트 하나: 볼트 노트는 `file`(절대 경로), Notion 페이지는 `url`."""
    out: dict[str, Any] = {"ref": n.ref, "title": n.title, "source": n.source.casefold()}
    if n.ref in urls:
        out["url"] = urls[n.ref]
    elif cfg.vault is not None:
        out["file"] = str(cfg.vault.path / n.ref)
    out["state"] = state
    out["basis"] = n.basis
    return out


def notion_urls(home: Path) -> dict[str, str]:
    from brainware.index import notion as notion_index

    return {pid: p.url for pid, p in (notion_index.load(home) or {}).items() if p.url}


def find(cfg: Config, graph: Graph, query: str, aliases: list[str] | None = None) -> dict[str, Any]:
    """용어 하나에 닿는 노트들 (`brainware.find/1`). 없으면 빈 목록."""
    names = names_of(query, aliases)
    notes: list[dict[str, Any]] = []
    if names:
        state, refs = find_notes(names, graph, same=same_concept(graph, names))
        urls = notion_urls(cfg.home) if refs else {}
        notes = [note_json(n, state, cfg, urls) for n in refs]
    return {"schema": FIND, "query": nfc(query), "aliases": names[1:], "notes": notes}
