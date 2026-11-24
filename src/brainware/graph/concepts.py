"""개념 합치기: 같은 이름 · 별칭이면 Obsidian 노트와 Notion 페이지가 한 점이 된다 (AC-B2).

이름 맞추기 규칙(`concept_key`): NFC → 앞의 이모지 · 번호(`📌 00-`, `01.`) 떼기 → 소문자 →
공백 · `-` · `_` 하나로. 별칭도 같은 규칙. 이름 하나라도 같으면 한 점(합집합).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from brainware.sources.notion import NotionPage
from brainware.sources.obsidian import Note, nfc

_LEAD = re.compile(r"^[^\w가-힣]*(?:\d+[\s.\-_)]+)?[^\w가-힣]*")
_SEP = re.compile(r"[\s\-_]+")


def concept_key(name: str) -> str:
    s = nfc(name).strip()
    s = _LEAD.sub("", s, count=1)
    s = _SEP.sub(" ", s.casefold()).strip()
    return s


@dataclass
class Member:
    source: str  # "obsidian" | "notion"
    ref: str  # 볼트 경로 또는 Notion 페이지 id
    title: str


@dataclass
class Concept:
    key: str
    names: list[str] = field(default_factory=list[str])
    members: list[Member] = field(default_factory=list[Member])

    @property
    def sources(self) -> set[str]:
        return {m.source for m in self.members}

    @property
    def merged(self) -> bool:
        return self.sources == {"obsidian", "notion"}


def build_concepts(
    notes: dict[str, Note], pages: dict[str, NotionPage] | None = None
) -> dict[str, Concept]:
    """문서들을 개념 점으로 묶는다. 돌려주는 값: 대표 키 → 개념."""
    docs: list[tuple[Member, list[str]]] = []
    for path, n in notes.items():
        docs.append((Member("obsidian", path, n.title), [n.title, *n.aliases]))
    for pid, p in (pages or {}).items():
        if p.title:
            docs.append((Member("notion", pid, p.title), [p.title, *p.aliases]))

    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    doc_keys: list[list[str]] = []
    for _, names in docs:
        keys = [k for k in dict.fromkeys(concept_key(n) for n in names) if k]
        doc_keys.append(keys)
        for k in keys[1:]:
            union(keys[0], k)

    out: dict[str, Concept] = {}
    for (member, names), keys in zip(docs, doc_keys, strict=True):
        if not keys:
            continue
        root = find(keys[0])
        c = out.setdefault(root, Concept(key=root))
        c.members.append(member)
        for n in names:
            if n and n not in c.names:
                c.names.append(n)
    return out
