"""프로젝트에 필요한 개념과 정리된 노트: 새 학습 대시보드의 바탕.

- 개념 = 프로젝트가 쓰는 기술(`Project.topics`) + 사람이 남긴 막힌 것. AI가 막힌 것은 세지 않는다
- 노트 상태: 있음(제목이 같은 노트) · 일부(다른 노트의 제목 · 소제목 · 이어 둔 노트) · 없음.
  제목과 소제목으로만 맞춘 **추정**이다. 초안은 노트로 세지 않는다
- 숙지할 것 = 노트가 없거나 복습에서 못 맞힌 것 (이미 안다고 한 것 · 맞힌 것은 뺀다).
  기한 = 처음 쓰인 날 + 7일. 처음 쓰인 날을 모르면 날짜를 쓰지 않는다
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from brainware.core.model import Debt, Doc, Project, Topic
from brainware.core.text import concept_key, loose_key, nfc
from brainware.graph.concepts import DOC
from brainware.graph.edges import Graph
from brainware.status.gaps import Review
from brainware.status.pace_rules import CHECK_DAYS, SOON_DAYS

OK, PART, NO = "ok", "part", "no"
STATE_KO = {OK: "있음", PART: "일부", NO: "없음"}
RESULT_KO = {"correct": "맞음", "partial": "일부", "wrong": "틀림", "hint": "힌트 씀", "": "-"}
MAX_NOTES = 2
OTHER = "그 밖"


# 노트를 이은 근거 (센 것부터). 바깥 도구에 그대로 내보내는 값이라 이름을 바꾸지 않는다
SAME_CONCEPT, SAME_TITLE, LINKED, TITLE_HAS, HEADING_HAS = (
    "same_concept", "same_title", "linked", "title_has", "heading_has",
)  # fmt: skip


@dataclass
class NoteRef:
    ref: str
    title: str
    source: str
    basis: str = ""  # 이은 근거 (위 값 중 하나)


@dataclass
class TopicView:
    item: Debt  # Topic 또는 사람이 남긴 막힌 것
    title: str
    group: str
    state: str
    notes: list[NoteRef] = field(default_factory=list[NoteRef])
    draft: bool = False
    known: bool = False  # 사람이 "이미 알아요"라고 한 것
    review: Review | None = None
    due: date | None = None
    overdue: bool = False
    works: list[str] = field(default_factory=list[str])  # 작업 제목
    part: str = ""  # 쓰인 부품
    also: set[str] = field(default_factory=set[str])  # 지도에서 같은 점의 다른 이름 (열쇠)

    @property
    def is_debt(self) -> bool:
        return not isinstance(self.item, Topic)

    @property
    def names(self) -> list[str]:
        return [self.item.name, *self.item.aliases]

    @property
    def keys(self) -> set[str]:
        return {concept_key(n) for n in self.names} | self.also

    @property
    def result(self) -> str:
        """마지막 복습: correct · partial · wrong · hint(힌트를 쓰고 맞음) · ""(없음)."""
        r = self.review
        if r is None:
            return ""
        if r.correct:
            return "hint" if r.hint_used else "correct"
        return "partial" if r.partial else "wrong"

    @property
    def understood(self) -> bool:
        return self.known or self.result == "correct"

    @property
    def needed(self) -> bool:
        """숙지할 것: 노트가 없거나 복습에서 못 맞혔다."""
        return not self.understood and (self.state == NO or bool(self.result))

    @property
    def soon(self) -> bool:
        return self.due is not None and not self.overdue


@dataclass
class Label:
    """사람 · AI가 붙인 쉬운 제목과 묶음 (`~/.brainware`에만)."""

    title: str = ""
    group: str = ""
    aliases: list[str] = field(default_factory=list[str])


# --- 노트와 맞추기 ----------------------------------------------------------------


def _hit(name: str, text: str) -> bool:
    """이름이 글에 낱말로 들어 있나. 영문은 낱말 경계(짧으면 대소문자까지), 한글은 포함."""
    if len(name) < 2:
        return False
    if re.fullmatch(r"[\x00-\x7f]+", name):
        if len(name) < 3:
            return False
        flag = re.IGNORECASE if len(name) >= 5 else 0
        return (
            re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", text, flag)
            is not None
        )
    return name in text


def _names_of(item: Debt) -> list[str]:
    return [n for n in dict.fromkeys(nfc(x) for x in [item.name, *item.aliases]) if n]


def _in_family(doc: Doc, family: str) -> bool:
    hay = "\n".join([doc.ref, doc.area, doc.title, *doc.tags, *doc.headings]).casefold()
    return family.casefold() in hay


def match(item: Debt, graph: Graph, extra: list[str] | None = None) -> tuple[str, list[NoteRef]]:
    """개념 하나 → (상태, 노트 최대 2개).

    '있음'은 이름 · 별칭이 제목과 같을 때. 짧은 이름(흔한 말)은 그 묶음의 노트일 때만,
    AI가 붙인 다른 이름(`extra`)은 '일부'까지만 만든다.
    """
    key = graph.doc_concept.get(item.ref)
    same = {m.ref for m in graph.concepts[key].members if m.kind == DOC} if key else set[str]()
    linked: set[str] = set()
    for ref in [item.note, *item.links]:
        k = graph.doc_concept.get(nfc(ref)) if ref else None
        if k is not None:
            linked |= {m.ref for m in graph.concepts[k].members if m.kind == DOC}
    is_topic = isinstance(item, Topic)
    return find_notes(
        _names_of(item), graph,
        short=item.short if is_topic else [], family=item.family if is_topic else "",
        same=same, linked=linked, extra=extra,
    )  # fmt: skip


def find_notes(
    names: list[str],
    graph: Graph,
    *,
    short: list[str] | None = None,
    family: str = "",
    same: set[str] | None = None,
    linked: set[str] | None = None,
    extra: list[str] | None = None,
) -> tuple[str, list[NoteRef]]:
    """이름 목록 → (상태, 노트 최대 2개). 노트마다 이은 근거(`basis`)를 붙인다.

    `same`은 같은 개념으로 묶인 문서, `linked`는 이어 둔 문서의 ref다.
    """
    own = [n for n in dict.fromkeys(nfc(x) for x in names) if n]
    short = short or []
    same, linked = same or set(), linked or set()
    words = [*own, *short, *(nfc(x) for x in extra or [])]
    loose = {loose_key(n) for n in own}
    loose_short = {loose_key(n) for n in short}
    scored: list[tuple[int, str, Doc]] = []
    exact: list[NoteRef] = []
    for doc in graph.docs.values():
        title = nfc(doc.title)
        titles = {loose_key(x) for x in [title, *doc.aliases]}
        fam = not family or _in_family(doc, family)
        if doc.ref in same:
            exact.append(NoteRef(doc.ref, doc.title, doc.source, SAME_CONCEPT))
            continue
        if loose & titles or (family and fam and loose_short & titles):
            exact.append(NoteRef(doc.ref, doc.title, doc.source, SAME_TITLE))
            continue
        if doc.is_moc:
            continue
        score = 5 if doc.ref in linked else 0
        if fam and any(_hit(n, title) for n in words):
            score = max(score, 4)
        elif fam and any(_hit(n, nfc(h)) for n in words for h in doc.headings):
            score = max(score, 3)
        if score:
            scored.append((score, title, doc))
    if exact:
        return OK, exact[:MAX_NOTES]
    scored.sort(key=lambda x: (-x[0], len(x[2].headings), x[1]))
    top = scored[0][0] if scored else 0
    basis = {5: LINKED, 4: TITLE_HAS, 3: HEADING_HAS}.get(top, "")
    best = [d for s, _, d in scored if s == top][:MAX_NOTES]
    return (PART if best else NO), [NoteRef(d.ref, d.title, d.source, basis) for d in best]


# --- 보기 만들기 ------------------------------------------------------------------


def last_review(keys: set[str], reviews: list[Review]) -> Review | None:
    mine = [r for r in reviews if concept_key(r.concept) in keys]
    return max(enumerate(mine), key=lambda x: (x[1].on, x[0]))[1] if mine else None


def views(
    project: Project,
    graph: Graph,
    reviews: list[Review],
    today: date,
    known: set[str] | None = None,
    labels: dict[str, Label] | None = None,
) -> list[TopicView]:
    """프로젝트의 개념들. 묶음이 처음 나온 순서대로, `그 밖`은 맨 뒤."""
    known, labels = known or set(), labels or {}
    items: list[Debt] = [*project.topics, *project.debts]
    out: list[TopicView] = []
    for it in items:
        ck = graph.doc_concept.get(it.ref)
        also = {concept_key(n) for n in graph.concepts[ck].names} if ck else set[str]()
        keys = {concept_key(n) for n in [it.name, *it.aliases]} | also
        label = next((labels[k] for k in [concept_key(it.name), *sorted(keys)] if k in labels),
                     Label())  # fmt: skip
        state, notes = match(it, graph, label.aliases)
        v = TopicView(
            it,
            label.title or it.name,
            label.group or (it.family if isinstance(it, Topic) else "") or OTHER,
            state,
            notes,
            draft=isinstance(it, Topic) and it.draft,
            known=(isinstance(it, Topic) and it.known) or bool(keys & known),
            review=last_review(keys, reviews),
            works=[project.works[w] for w in it.works if w in project.works],
            part=it.part if isinstance(it, Topic) else "",
            also=also,
        )
        if v.needed and it.created is not None:
            v.due = it.created + timedelta(days=CHECK_DAYS)
            v.overdue = v.due < today
        out.append(v)
    order: dict[str, int] = {}
    for v in out:
        order.setdefault(v.group, len(order))
    order[OTHER] = len(order) + 1
    return sorted(out, key=lambda v: order[v.group])


def due_soon(v: TopicView, today: date) -> bool:
    return v.due is not None and today <= v.due <= today + timedelta(days=SOON_DAYS)


def why(v: TopicView) -> str:
    """오늘 먼저 볼 이유 한 문장."""
    note = {NO: "노트가 없고", PART: "다른 노트에 일부만 있고", OK: "노트는 있지만"}[v.state]
    last = {
        "wrong": "지난 복습에서 틀렸습니다",
        "partial": "지난 복습에서 일부만 맞혔습니다",
        "hint": "지난 복습에서 힌트를 썼습니다",
    }.get(v.result, "아직 복습하지 않았습니다")
    late = "기한이 지났고 " if v.overdue else ""
    return f"{late}{note} {last}"


def priority(v: TopicView, today: date, work: str = "") -> tuple[int, int, str]:
    """작을수록 먼저: 기한 지남 · 곧 → 지금 작업 → 못 맞힘 · 노트 없음 (같으면 복습한 것부터)."""
    s = {"wrong": 2, "partial": 1, "hint": 1}.get(v.result, 0)
    s += {NO: 2, PART: 1}.get(v.state, 0)
    s += 4 if v.overdue else (2 if due_soon(v, today) else 0)
    s += 3 if work and work in v.item.works else 0
    return (-s, 0 if v.result else 1, v.title)


def dues(vs: list[TopicView]) -> list[TopicView]:
    """숙지할 것: 기한 순 (모르면 뒤), 사람이 남긴 막힌 것은 `deadlines`가 맡는다."""
    need = [v for v in vs if v.needed and not v.is_debt]
    return sorted(need, key=lambda v: (v.due is None, v.due or date.max))


@dataclass
class Evidence:
    """'따라가나'의 근거 셋: 노트 · 부채 · 복습. 이미 안다고 한 것은 노트 · 복습에서 뺀다."""

    ok: int = 0
    part: int = 0
    no: int = 0
    known: int = 0
    debts: dict[str, int] = field(default_factory=dict[str, int])
    correct: int = 0
    partial: int = 0
    wrong: int = 0

    @property
    def total(self) -> int:
        return self.ok + self.part + self.no

    @property
    def reviewed(self) -> int:
        return self.correct + self.partial + self.wrong


def evidence(project: Project, vs: list[TopicView], kinds: tuple[str, ...] = ()) -> Evidence:
    e = Evidence(debts=dict.fromkeys(kinds, 0))
    known = {v.item.ref for v in vs if v.known}
    for d in project.debts:
        if d.status != "resolved" and d.ref not in known:
            k = d.kind or OTHER
            e.debts[k] = e.debts.get(k, 0) + 1
    for v in vs:
        if v.known:
            e.known += 1
            continue
        e.ok += v.state == OK
        e.part += v.state == PART
        e.no += v.state == NO
        e.correct += v.result == "correct"
        e.partial += v.result in ("partial", "hint")
        e.wrong += v.result == "wrong"
    return e
