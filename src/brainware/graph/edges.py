"""연결과 근거 (AC-B3, 정의서 7-3). 모든 선은 근거를 글로 말한다.

| 근거 | 뜻 |
|---|---|
| 🔗 직접 링크 | 위키 링크 · Notion 언급으로 이었다 |
| 🗂 같은 묶음 | 같은 MOC에 걸렸거나 같은 태그다 (너무 큰 묶음은 뺀다) |
| 👻 드문 말이 겹침 | 다른 문서에는 잘 없는 말을 함께 쓴다 — **추정** |
| 🛠 함께 쓰임 | 같은 작업에서 함께 물었다 (LanternSpec 부채 카드) |
| 🌀 함께 틀림 | 같은 때에 헷갈렸다 (복습 기록, P4에서 채움) |

- 세기 = **서로 다른 근거가 몇 가지인지**. 두 가지 이상이면 "강한 연결".
  한 근거가 많아도 강하지 않다.
- 👻 하나뿐인 선은 추정이다.
- 부채 카드(LanternSpec)도 점이다 (F-002): 카드의 `note`가 열린 범위의 문서면 🔗,
  같은 작업의 카드끼리 🛠, 카드의 맥락 · 설명 글로 👻.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum

from brainware.graph.concepts import Concept, card_ref, concept_key
from brainware.sources.lanternspec import DebtCard
from brainware.sources.notion import NotionPage
from brainware.sources.obsidian import WIKILINK, WORD, Note, nfc

MAX_GROUP = 40  # 이보다 큰 MOC · 태그 묶음은 근거로 쓰지 않는다 (너무 넓다)
RARE_MIN_SHARED = 3  # 드문 말이 이만큼 겹쳐야 👻
RARE_SHOW = 5


class Kind(Enum):
    LINK = ("🔗", "직접 링크")
    GROUP = ("🗂", "같은 묶음")
    RARE = ("👻", "드문 말이 겹침")
    USED = ("🛠", "함께 쓰임")
    WRONG = ("🌀", "함께 틀림")

    @property
    def icon(self) -> str:
        return self.value[0]

    @property
    def label(self) -> str:
        return self.value[1]


@dataclass
class Evidence:
    kind: Kind
    text: str

    def line(self) -> str:
        return f"{self.kind.icon} {self.kind.label}: {self.text}"


@dataclass
class Edge:
    a: str
    b: str
    evidence: list[Evidence] = field(default_factory=list[Evidence])

    @property
    def kinds(self) -> set[Kind]:
        return {e.kind for e in self.evidence}

    @property
    def strength(self) -> int:
        return len(self.kinds)

    @property
    def strong(self) -> bool:
        return self.strength >= 2

    @property
    def guess(self) -> bool:
        return self.kinds == {Kind.RARE}

    def lines(self) -> list[str]:
        """근거를 종류마다 한 줄로. 예: '🔗 직접 링크 2개: …'"""
        out: list[str] = []
        for kind in Kind:
            texts = [e.text for e in self.evidence if e.kind == kind]
            if texts:
                n = f" {len(texts)}개" if len(texts) > 1 else ""
                out.append(f"{kind.icon} {kind.label}{n}: " + " · ".join(texts))
        return out

    def other(self, key: str) -> str:
        return self.b if key == self.a else self.a

    def label(self) -> str:
        if self.strong:
            return f"💪 강한 연결 · 근거 {self.strength}가지"
        if self.guess:
            return "┊ 👻 추정 · 근거 1가지"
        return "─ 근거 1가지"


@dataclass
class Graph:
    concepts: dict[str, Concept]
    edges: dict[tuple[str, str], Edge]
    doc_concept: dict[str, str]  # 문서(ref) → 개념 키
    unresolved: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    # 개념 키 → 문서가 없는 링크 대상 (🕳 빈 개념 후보)

    def neighbors(self, key: str) -> list[Edge]:
        out = [e for (a, b), e in self.edges.items() if key in (a, b)]
        return sorted(out, key=lambda e: (-e.strength, -len(e.evidence), e.other(key)))


@dataclass
class _Doc:
    ref: str
    title: str
    links: list[str]
    tags: list[str]
    terms: list[str]
    is_moc: bool
    card: bool = False


_LANTERN_ID = re.compile(r"^(?:w|d|t|ac|idea|adr)-\d", re.IGNORECASE)


def _card_terms(card: DebtCard) -> list[str]:
    """카드 이름 · 별칭 · 맥락 · 설명의 낱말. 작업 · 카드 ID(W-001-T04 등)는 낱말이 아니다."""
    text = WIKILINK.sub(" ", " ".join([card.name, *card.aliases, card.text]))
    return sorted({w.casefold() for w in WORD.findall(text) if not _LANTERN_ID.match(w)})


def _docs(notes: dict[str, Note], pages: dict[str, NotionPage] | None) -> list[_Doc]:
    out: list[_Doc] = []
    for path, n in notes.items():
        is_moc = n.meta.get("type", "").casefold() == "moc" or "moc" in n.title.casefold()
        out.append(_Doc(path, n.title, n.links, n.tags, n.terms, is_moc))
    for pid, p in (pages or {}).items():
        out.append(_Doc(pid, p.title, p.links, p.tags, p.terms, "moc" in p.title.casefold()))
    return out


def build_graph(
    concepts: dict[str, Concept],
    notes: dict[str, Note],
    pages: dict[str, NotionPage] | None = None,
    cards: list[tuple[str, DebtCard]] | None = None,
) -> Graph:
    name_to_concept: dict[str, str] = {}
    doc_concept: dict[str, str] = {}
    for key, c in concepts.items():
        for n in c.names:
            name_to_concept.setdefault(concept_key(n), key)
        for m in c.members:
            doc_concept[m.ref] = key
    # 볼트 색인의 경로는 디스크에 적힌 그대로(macOS는 한글을 NFD로)라, 카드 `note`(NFC)로도
    # 찾을 수 있게 NFC 이름을 함께 둔다
    for ref, key in list(doc_concept.items()):
        doc_concept.setdefault(nfc(ref), key)
    edges: dict[tuple[str, str], Edge] = {}

    def add(x: str, y: str, ev: Evidence) -> None:
        if x == y:
            return
        a, b = sorted((x, y))
        e = edges.setdefault((a, b), Edge(a, b))
        if not any(old.kind == ev.kind and old.text == ev.text for old in e.evidence):
            e.evidence.append(ev)

    docs = _docs(notes, pages)
    for project, card in cards or []:
        docs.append(
            _Doc(card_ref(project, card), card.id, [], [], _card_terms(card), False, card=True)
        )

    # 🔗 직접 링크
    moc_members: dict[str, list[str]] = {}
    unresolved: dict[str, list[str]] = defaultdict(list)
    for d in docs:
        src = doc_concept.get(d.ref)
        if src is None:
            continue
        for target in d.links:
            dst = name_to_concept.get(concept_key(target))
            if dst is None:
                if target not in unresolved[src]:
                    unresolved[src].append(target)
                continue
            add(src, dst, Evidence(Kind.LINK, f"「{d.title}」에서 [[{target}]]"))
            if d.is_moc:
                moc_members.setdefault(d.title, []).append(dst)

    # 🔗 부채 카드의 노트 (LanternSpec이 이어 둔 경로). 색인에 있는 문서일 때만 — 닫힌 범위의
    #    경로는 색인에 없으므로 이어지지도, 보이지도 않는다
    for project, card in cards or []:
        src = doc_concept.get(card_ref(project, card))
        dst = doc_concept.get(nfc(card.note)) if card.note else None
        if src is not None and dst is not None:
            title = concepts[dst].names[0]
            add(src, dst, Evidence(Kind.LINK, f"부채 카드 {card.id}의 노트 「{title}」"))

    # 🛠 함께 쓰임: 같은 작업에서 물은 부채 카드
    by_work: dict[tuple[str, str], list[str]] = defaultdict(list)
    for project, card in cards or []:
        c = doc_concept.get(card_ref(project, card))
        if c is not None:
            for w in card.works:
                by_work[(project, w)].append(c)
    for (project, w), cs in by_work.items():
        uniq = sorted(set(cs))
        for i, x in enumerate(uniq):
            for y in uniq[i + 1 :]:
                add(x, y, Evidence(Kind.USED, f"{project} {w}에서 함께 물음"))

    # 🗂 같은 묶음: 같은 MOC에 걸림 · 같은 태그
    groups: list[tuple[str, list[str]]] = [
        (f"MOC「{t}」", sorted(set(m))) for t, m in moc_members.items()
    ]
    by_tag: dict[str, set[str]] = defaultdict(set)
    for d in docs:
        c = doc_concept.get(d.ref)
        if c is not None:
            for t in d.tags:
                by_tag[t].add(c)
    groups += [(f"태그 #{t}", sorted(cs)) for t, cs in by_tag.items()]
    for label, members in groups:
        if len(members) > MAX_GROUP:
            continue
        for i, x in enumerate(members):
            for y in members[i + 1 :]:
                add(x, y, Evidence(Kind.GROUP, label))

    # 👻 드문 말이 겹침
    n_docs = max(1, len(docs))
    rare_max = max(2, math.ceil(n_docs * 0.01))
    df: dict[str, list[str]] = defaultdict(list)
    for d in docs:
        c = doc_concept.get(d.ref)
        if c is None:
            continue
        for t in set(d.terms):
            if len(t) >= 3 and not t.isdigit():
                df[t].append(c)
    shared: dict[tuple[str, str], list[str]] = defaultdict(list)
    for term, cs in df.items():
        uniq = sorted(set(cs))
        if not 2 <= len(uniq) <= rare_max:
            continue
        for i, x in enumerate(uniq):
            for y in uniq[i + 1 :]:
                shared[(x, y)].append(term)
    for (x, y), terms in shared.items():
        if len(terms) >= RARE_MIN_SHARED:
            terms.sort(key=lambda t: (len(df[t]), t))
            more = f" 외 {len(terms) - RARE_SHOW}개" if len(terms) > RARE_SHOW else ""
            text = ", ".join(terms[:RARE_SHOW]) + more
            add(x, y, Evidence(Kind.RARE, text))

    return Graph(
        concepts=concepts, edges=edges, doc_concept=doc_concept, unresolved=dict(unresolved)
    )
