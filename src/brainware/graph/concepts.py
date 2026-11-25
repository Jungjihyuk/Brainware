"""개념 합치기 (AC-B2, 정의서 7-2).

**이름이나 별칭이 똑같을 때만** 한 점으로 합친다
(`concept_key`: NFC · 앞뒤 공백 · 겹친 공백만 정리).
비슷한 것(대소문자 · 앞 이모지 · 번호 · 구분자만 다름)은 합치지 않고
`similar_pairs`로 "같은 개념인가요?" 후보만 낸다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from brainware.core.model import Debt, Doc, Topic
from brainware.core.text import concept_key, loose_key

__all__ = ["Concept", "Member", "build_concepts", "concept_key", "loose_key", "similar_pairs"]

DOC = "doc"  # 지식 문서
DEBT = "debt"  # 부채 (물은 것)
TOPIC = "topic"  # 프로젝트가 쓰는 개념 (막힌 것은 아니다)


@dataclass
class Member:
    kind: str  # DOC | DEBT | TOPIC
    source: str  # 표시용 원천 이름 (어댑터가 정함)
    ref: str  # 문서 ref · 부채 ref
    title: str
    area: str = ""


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
        """지식 문서가 하나라도 있나 (부채만 있는 점은 아니다)."""
        return any(m.kind == DOC for m in self.members)

    @property
    def merged(self) -> bool:
        """서로 다른 원천의 문서가 한 점으로 합쳐졌나."""
        return len({m.source for m in self.members if m.kind == DOC}) >= 2


def build_concepts(docs: list[Doc], debts: list[Debt] | None = None) -> dict[str, Concept]:
    """문서들과 부채를 개념 점으로 묶는다. 돌려주는 값: 대표 키 → 개념.

    부채도 같은 규칙(이름 · 별칭이 똑같을 때만)으로 합친다 (F-002).
    """
    items: list[tuple[Member, list[str]]] = []
    for d in docs:
        if d.title:
            items.append((Member(DOC, d.source, d.ref, d.title, d.area), [d.title, *d.aliases]))
    for b in debts or []:
        area = f"{b.source} {b.project}"
        kind = TOPIC if isinstance(b, Topic) else DEBT
        items.append((Member(kind, b.source, b.ref, b.name, area), [b.name, *b.aliases]))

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
    for _, names in items:
        keys = [k for k in dict.fromkeys(concept_key(n) for n in names) if k]
        doc_keys.append(keys)
        for k in keys[1:]:
            union(keys[0], k)

    out: dict[str, Concept] = {}
    for (member, names), keys in zip(items, doc_keys, strict=True):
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
