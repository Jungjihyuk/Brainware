"""다른 도구가 읽는 공개 출력 (`brainware find` · `evidence --json`).

형식은 `schema` 값(`이름/큰 번호`)으로 지킨다. 칸을 더하는 것은 같은 번호,
칸을 빼거나 뜻을 바꾸면 큰 번호를 올린다. `~/.brainware/` 안의 파일 형식은 공개 형식이 아니다.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

from brainware.config import Config
from brainware.core.model import Debt, Review
from brainware.core.text import concept_key, nfc
from brainware.graph.concepts import DOC
from brainware.graph.edges import Graph
from brainware.graph.project import remembered_on
from brainware.status.learning import Unknown
from brainware.status.topics import NoteRef, find_notes

FIND = "brainware.find/1"
EVIDENCE = "brainware.evidence/1"


def names_of(query: str, aliases: list[str] | None = None) -> list[str]:
    """찾을 이름: 용어 + 별칭 (빈 것 · 겹친 것은 뺀다)."""
    return [n for n in dict.fromkeys(nfc(x).strip() for x in [query, *(aliases or [])]) if n]


def concept_keys(graph: Graph, names: list[str]) -> set[str]:
    """이름의 열쇠 + 지도에서 같은 개념으로 묶인 다른 이름의 열쇠."""
    keys = {concept_key(n) for n in names} - {""}
    out = set(keys)
    for c in graph.concepts.values():
        ck = {concept_key(n) for n in c.names}
        if keys & ck:
            out |= ck
    return out - {""}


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


def result_of(r: Review) -> str:
    """복습 하나의 결과: correct · hint(힌트를 쓰고 맞음) · partial · wrong."""
    if r.correct:
        return "hint" if r.hint_used else "correct"
    return "partial" if r.partial else "wrong"


def evidence(
    cfg: Config,
    graph: Graph,
    concept: str,
    aliases: list[str] | None = None,
    *,
    reviews: list[Review],
    made: list[tuple[str, date, str]],
    cards: list[Debt],
    unknowns: Mapping[str, Unknown] | None = None,
) -> dict[str, Any]:
    """개념 하나의 이해 증거 (`brainware.evidence/1`): 노트 · 복습 · 7일 통과 · 만듦 · 모름.

    `made`는 (개념, 날, 결과 링크), `cards`는 등록한 프로젝트의 카드 · 개념, `unknowns`는
    Brainware에 직접 남긴 모름(개념 열쇠 → 모름)이다.
    🔁 기억함(`remembered`)은 학습 대시보드와 같은 기준이다.
    생긴 날은 같은 이름 카드의 가장 이른 날, 카드가 없으면 모름으로 남긴 날,
    그것도 없으면 첫 복습 날이다. 닫을지는 적지 않는다 (카드 주인이 정한다).
    """
    names = names_of(concept, aliases)
    keys = concept_keys(graph, names) if names else set[str]()
    note: dict[str, Any] | None = None
    if names:
        state, refs = find_notes(names, graph, same=same_concept(graph, names))
        if refs:
            note = note_json(refs[0], state, cfg, notion_urls(cfg.home))
    mine = sorted((r for r in reviews if concept_key(r.concept) in keys), key=lambda r: r.on)
    born = [
        c.created
        for c in cards
        if c.created and keys & {concept_key(n) for n in [c.name, *c.aliases]}
    ]
    left = next(
        (u for k in [*(concept_key(n) for n in names), *sorted(keys)]
         if (u := (unknowns or {}).get(k)) is not None),
        None,
    )  # fmt: skip
    if not born and left is not None:
        born = [left.since]
    first = min(born) if born else (mine[0].on if mine else None)
    on = None
    if mine:
        probe = Debt(ref="", id="", name=names[0], project="", source="", created=first)
        on = remembered_on(replace(probe, aliases=sorted(keys)), mine)
    done = [(d, link) for c, d, link in made if concept_key(c) in keys]
    return {
        "schema": EVIDENCE,
        "concept": names[0] if names else nfc(concept),
        "found": bool(note or mine or done or left),
        "note": note,
        "reviews": [{"on": r.on.isoformat(), "result": result_of(r)} for r in mine],
        "remembered": {"passed": on is not None, "on": on.isoformat() if on else None},
        "made": [{"on": d.isoformat(), "link": link} for d, link in sorted(done)],
        "unknown": {"since": left.since.isoformat()} if left else None,
    }
