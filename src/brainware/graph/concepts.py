"""개념 합치기 (AC-B2, 정의서 7-2).

**이름이나 별칭이 똑같을 때만** 한 점으로 합친다
(`concept_key`: NFC · 앞뒤 공백 · 겹친 공백만 정리).
비슷한 것(대소문자 · 앞 이모지 · 번호 · 구분자만 다름)은 합치지 않고
`similar_pairs`로 "같은 개념인가요?" 후보만 낸다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from brainware.sources.lanternspec import DebtCard
from brainware.sources.notion import NotionPage
from brainware.sources.obsidian import Note, nfc

DOC_SOURCES = ("obsidian", "notion")  # 노트(문서)인 원천. "lanternspec"은 부채 카드

_LEAD = re.compile(r"^[^\w가-힣]*(?:\d+[\s.\-_)]+)?[^\w가-힣]*")
_SEP = re.compile(r"[\s\-_]+")


def concept_key(name: str) -> str:
    """똑같은 이름인지 보는 열쇠: NFC로 맞추고 공백만 정리한다."""
    return " ".join(nfc(name).split())


def loose_key(name: str) -> str:
    """비슷한 이름 열쇠: 앞 이모지 · 번호를 떼고, 소문자, 구분자 통일."""
    s = _LEAD.sub("", concept_key(name), count=1)
    return _SEP.sub(" ", s.casefold()).strip()


@dataclass
class Member:
    source: str  # "obsidian" | "notion" | "lanternspec"
    ref: str  # 볼트 경로 · Notion 페이지 id · "프로젝트:D-NNN"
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
    def has_doc(self) -> bool:
        """볼트 · Notion 문서가 하나라도 있나 (부채 카드만 있는 점은 아니다)."""
        return any(m.source in DOC_SOURCES for m in self.members)

    @property
    def merged(self) -> bool:
        return self.sources == {"obsidian", "notion"}


def card_ref(project: str, card: DebtCard) -> str:
    return f"{project}:{card.id}"


def build_concepts(
    notes: dict[str, Note],
    pages: dict[str, NotionPage] | None = None,
    cards: list[tuple[str, DebtCard]] | None = None,
) -> dict[str, Concept]:
    """문서들과 부채 카드를 개념 점으로 묶는다. 돌려주는 값: 대표 키 → 개념.

    부채 카드도 같은 규칙(이름 · 별칭이 똑같을 때만)으로 합친다 (F-002).
    """
    docs: list[tuple[Member, list[str]]] = []
    for path, n in notes.items():
        docs.append((Member("obsidian", path, n.title), [n.title, *n.aliases]))
    for pid, p in (pages or {}).items():
        if p.title:
            docs.append((Member("notion", pid, p.title), [p.title, *p.aliases]))
    for project, card in cards or []:
        ref = card_ref(project, card)
        docs.append((Member("lanternspec", ref, card.name), [card.name, *card.aliases]))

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


def similar_pairs(concepts: dict[str, Concept]) -> list[tuple[str, str]]:
    """합치지 않은 개념 중 이름이 비슷한 쌍 ("같은 개념인가요?" 후보)."""
    by_loose: dict[str, list[str]] = {}
    for key, c in concepts.items():
        for lk in {loose_key(n) for n in c.names}:
            if lk:
                by_loose.setdefault(lk, []).append(key)
    pairs: set[tuple[str, str]] = set()
    for keys in by_loose.values():
        uniq = sorted(set(keys))
        for i, a in enumerate(uniq):
            for b in uniq[i + 1 :]:
                pairs.add((a, b))
    return sorted(pairs)
