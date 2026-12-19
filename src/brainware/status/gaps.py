"""부족한 곳 일곱 가지와 오늘 할 것.

| 표시 | 조건 | 바로 할 일 |
|---|---|---|
| ⚠ 헷갈림 | 최근에 틀렸거나 힌트를 썼다 | 복습 |
| ⏰ 때가 됨 | 복습할 날이 지났다 | 복습 |
| 🌱 물었지만 노트 없음 | 물은 기록만 있다 | 정리하기 |
| 🛠 만든 적 없음 | 기억하지만 직접 만든 기록이 없다 | 10분 만들기 |
| 🤖 AI만 함 | 프로젝트에 쓰였지만 사람이 한 작업이 없다 | 다음에 직접 해 보기 |
| 🏝 외딴 문서 | 이어진 것이 없다 | 연결 후보 보기 |
| 🕳 빈 개념 | 여러 문서가 말하지만 자기 문서가 없다 | 노트 만들기 제안 |

- 표시마다 이유 한 줄. 점수는 없다.
- 오늘 할 것은 최대 3개. 순서: 지금 작업에 쓰는 것 → 최근에 틀린 것 → 날이 지난 것 → 나머지.
- 복습 기록 · LanternSpec 기록은 `Signals`로 받는다. 없으면 지도만으로 되는 표시만 나온다.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from enum import Enum

from brainware.core.model import Asked, Review, TaskUse
from brainware.graph.concepts import concept_key
from brainware.graph.edges import Graph
from brainware.status.learning import LEARNING

RECENT_DAYS = 14
TODAY_MAX = 3
TIDY_MAX = 10  # 뇌 지도의 노트 정리 거리
EMPTY_MIN_DOCS = 2
_ATTACHMENT = re.compile(
    r"\.(png|jpe?g|gif|svg|webp|pdf|xlsx?|csv|mp4|mov|canvas|excalidraw)$", re.I
)


class Mark(Enum):
    CONFUSED = ("⚠", "헷갈림", "복습")
    DUE = ("⏰", "때가 됨", "복습")
    ASKED_NO_NOTE = ("🌱", "물었지만 노트 없음", "정리하기")
    NEVER_MADE = ("🛠", "만든 적 없음", "10분 만들기")
    AI_ONLY = ("🤖", "AI만 함", "다음에 직접 해 보기")
    ISLAND = ("🏝", "외딴 문서", "연결 후보 보기")
    EMPTY = ("🕳", "빈 개념", "노트 만들기 제안")

    @property
    def icon(self) -> str:
        return self.value[0]

    @property
    def label(self) -> str:
        return self.value[1]

    @property
    def action(self) -> str:
        return self.value[2]


@dataclass
class Signals:
    reviews: list[Review] = field(default_factory=list[Review])
    asked: list[Asked] = field(default_factory=list[Asked])
    made: set[str] = field(default_factory=set[str])  # 직접 만든 기록이 있는 개념 이름
    uses: list[TaskUse] = field(default_factory=list[TaskUse])
    current: set[str] = field(default_factory=set[str])  # 지금 작업에 쓰는 개념 이름


@dataclass
class Gap:
    mark: Mark
    concept: str
    reason: str
    current: bool = False
    on: date | None = None  # 최근에 틀린 날 · 복습 예정일 등 순서를 정하는 날짜
    tag: str = ""  # 도구의 번호 (작은 꼬리표)
    near: list[str] = field(default_factory=list[str])  # 닿는 개념 열쇠 (빈 개념: 말하는 쪽)
    weight: int = 0  # 노트 정리 거리의 순서: 말하는 문서 수

    def line(self) -> str:
        m = self.mark
        return f"{m.icon} {m.label} · {self.concept} — {self.reason} → {m.action}"


def _k(name: str) -> str:
    return concept_key(name)


def find_gaps(graph: Graph, signals: Signals | None = None, today: date | None = None) -> list[Gap]:
    s = signals or Signals()
    today = today or date.today()
    gaps: list[Gap] = []
    names = {_k(n): c.names[0] for c in graph.concepts.values() for n in c.names}
    # 노트가 있는 이름: 지식 문서가 있는 개념만 (부채만 있는 점은 노트가 아니다)
    has_doc = {_k(n) for c in graph.concepts.values() if c.has_doc for n in c.names}
    current = {_k(c) for c in s.current}

    def show(name: str) -> str:
        return names.get(_k(name), name)

    # ⚠ 헷갈림 · ⏰ 때가 됨 · 🛠 만든 적 없음 (복습 기록)
    last: dict[str, Review] = {}
    for r in sorted(s.reviews, key=lambda r: r.on):
        last[_k(r.concept)] = r
        if (not r.correct or r.hint_used) and (today - r.on).days <= RECENT_DAYS:
            why = "힌트를 썼다" if r.correct else ("부분만 맞혔다" if r.partial else "틀렸다")
            gaps.append(Gap(Mark.CONFUSED, show(r.concept), f"{r.on.isoformat()}에 {why}", on=r.on))
    confused = {_k(g.concept) for g in gaps}
    for k, r in last.items():
        if r.next_due and r.next_due < today and k not in confused:
            late = (today - r.next_due).days
            gaps.append(
                Gap(
                    Mark.DUE,
                    show(r.concept),
                    f"복습 날({r.next_due.isoformat()})이 {late}일 지났다",
                    on=r.next_due,
                )
            )
    made = {_k(m) for m in s.made}
    remembered = {k for k, r in last.items() if r.correct and not r.hint_used}
    for k in sorted(remembered - made):
        gaps.append(
            Gap(Mark.NEVER_MADE, show(last[k].concept), "복습은 맞혔지만 직접 만든 기록이 없다")
        )

    # 🌱 물었지만 노트 없음
    seen_asked: set[str] = set()
    for a in s.asked:
        k = _k(a.concept)
        if any(_k(n) in has_doc for n in [a.concept, *a.aliases]):
            continue
        if a.note and a.note in graph.doc_concept:
            continue
        if k not in seen_asked:
            seen_asked.add(k)
            gaps.append(
                Gap(
                    Mark.ASKED_NO_NOTE,
                    a.concept,
                    "모름으로 남겼지만 노트가 없다"
                    if a.where == LEARNING
                    else f"{a.where}에서 물었지만 노트가 없다",
                    on=a.on,
                    tag=a.tag,
                )  # fmt: skip
            )

    # 🤖 AI만 함
    by_concept: dict[str, list[TaskUse]] = defaultdict(list)
    for u in s.uses:
        by_concept[_k(u.concept)].append(u)
    for us in by_concept.values():
        if us and all(u.worker != "human" for u in us):
            n = len({u.task for u in us})
            gaps.append(
                Gap(Mark.AI_ONLY, show(us[0].concept), f"끝난 할 일 {n}개를 모두 AI가 했다")
            )

    # 🏝 외딴 문서
    linked: set[str] = set()
    for a, b in graph.edges:
        linked.update((a, b))
    for key, c in graph.concepts.items():
        if key not in linked and c.has_doc:
            gaps.append(Gap(Mark.ISLAND, c.names[0], "이어진 문서가 하나도 없다", near=[key]))

    # 🕳 빈 개념: 여러 문서가 링크하지만 자기 문서가 없다
    mentions: dict[str, dict[str, str]] = defaultdict(dict)  # 빈 이름 → 말하는 개념 열쇠 → 이름
    shown: dict[str, str] = {}
    for key, c in graph.concepts.items():
        for target in graph.unresolved.get(key, []):
            if _ATTACHMENT.search(target):
                continue
            tk = _k(target)
            if tk and tk not in has_doc:
                mentions[tk][key] = c.names[0]
                shown.setdefault(tk, target)
    for tk, by in sorted(mentions.items()):
        docs = sorted(by.values())
        if len(docs) >= EMPTY_MIN_DOCS:
            ex = ", ".join(docs[:3]) + (" 등" if len(docs) > 3 else "")
            why = f"문서 {len(docs)}개가 말하지만({ex}) 자기 문서가 없다"
            gaps.append(Gap(Mark.EMPTY, shown[tk], why, near=sorted(by), weight=len(docs)))

    for g in gaps:
        g.current = _k(g.concept) in current
    return gaps


_REST_ORDER = [Mark.ASKED_NO_NOTE, Mark.NEVER_MADE, Mark.AI_ONLY, Mark.EMPTY, Mark.ISLAND]


def today_list(gaps: list[Gap], limit: int = TODAY_MAX) -> list[Gap]:
    """오늘 할 것: 지금 작업 → 최근에 틀린 것 → 날이 지난 것 → 나머지. 개념마다 하나, 최대 3개."""

    def rank(g: Gap) -> tuple[int, int, float, str]:
        if g.mark == Mark.CONFUSED:
            group, when = 1, -(g.on or date.min).toordinal()  # 최근 것 먼저
        elif g.mark == Mark.DUE:
            group, when = 2, (g.on or date.max).toordinal()  # 오래 지난 것 먼저
        else:
            group, when = 3, _REST_ORDER.index(g.mark)
        return (0 if g.current else 1, group, when, g.concept)

    out: list[Gap] = []
    seen: set[str] = set()
    for g in sorted(gaps, key=rank):
        k = _k(g.concept)
        if k in seen:
            continue
        seen.add(k)
        out.append(g)
        if len(out) == limit:
            break
    return out


def tidy(graph: Graph, area: str = "", focus: str = "", limit: int = TIDY_MAX) -> list[Gap]:
    """노트 정리 거리: 🕳 빈 개념 · 🏝 외딴 문서, 많이 이어진 순 최대 `limit`개.

    `area`(분야 · 폴더 이름)나 `focus`(개념 열쇠)를 주면 그 범위에 닿는 것만 — 분야는 그 분야
    문서가 말하는 것, 개념은 그 개념과 이웃이 말하는 것.
    """
    found = [g for g in find_gaps(graph) if g.mark in (Mark.EMPTY, Mark.ISLAND)]
    if focus and focus in graph.concepts:
        keys = {focus, *(e.other(focus) for e in graph.neighbors(focus))}
        found = [g for g in found if keys & set(g.near)]
    elif area:
        a = area.casefold()

        def inside(k: str) -> bool:
            return any(a in m.ref.casefold() for m in graph.concepts[k].members)

        found = [g for g in found if any(inside(k) for k in g.near if k in graph.concepts)]
    found.sort(key=lambda g: (g.mark != Mark.EMPTY, -g.weight, g.concept))
    return found[:limit]


def tidy_text(items: list[Gap]) -> str:
    """노트 정리 거리 글. 없으면 빈 글."""
    if not items:
        return ""
    lines = ["노트 정리 거리 (볼트 정리, 많이 이어진 순):"]
    lines += [f"  {g.line()}" for g in items]
    return "\n".join(lines)


def summary(gaps: list[Gap], today_items: list[Gap]) -> str:
    lines = ["오늘 할 것" + ("" if today_items else ": 없음")]
    lines += [f"  {i}. {g.line()}" for i, g in enumerate(today_items, 1)]
    counts = {m: sum(1 for g in gaps if g.mark == m) for m in Mark}
    lines.append("부족한 곳: " + " · ".join(f"{m.icon} {m.label} {n}" for m, n in counts.items()))
    return "\n".join(lines)


__all__ = [
    "Asked",
    "Gap",
    "Mark",
    "Review",
    "Signals",
    "TaskUse",
    "find_gaps",
    "summary",
    "tidy",
    "tidy_text",
    "today_list",
]
