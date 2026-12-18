"""프로젝트 보기.

프로젝트를 고르면 그 프로젝트에 쓰인 개념(부채 카드의 이름 · 별칭)만 남기고 셋으로 나눈다.

| 무리 | 단계 (🌱 물음 → 📝 앎 → 🔁 기억함 → 🛠 만듦 → 🚀 씀) | 조건 |
|---|---|---|
| 아는 것 | 🚀 씀 · 🔁 기억함 | 사람이 **직접**(AI 없이) 한 할 일 · 힌트 없이 맞힌 마지막 복습 |
| 자라는 중 | 🛠 만듦 · 📝 앎 | 카드가 연습 중 · 노트가 있거나 카드에 내 말로 쓴 설명이 있다 |
| 모르는 것 | 🌱 물음 | 물은 기록만 있다 |

"🤖 AI만 함"은 할 일의 작업자(`[한 사람:: …]`)로 계산한다:
개념이 걸린 작업의 끝난 할 일이 모두 AI만 했다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from brainware.core.model import Asked, Debt, Project, Review, Task, TaskUse
from brainware.graph.concepts import concept_key
from brainware.graph.edges import Graph

GROUPS = ("아는 것", "자라는 중", "모르는 것")

# 카드 상태: 카드 주인(프로젝트 쪽)이 정한다. Brainware는 읽기만 하고 단계는 자기 증거로 정한다
CARD_OPEN, CARD_PRACTICING, CARD_RESOLVED = "open", "practicing", "resolved"
CARD_KO = {CARD_OPEN: "카드 열림", CARD_PRACTICING: "카드 연습 중", CARD_RESOLVED: "카드 ✅ 해결"}


def card_state(card: Debt) -> str:
    """카드 상태 셋: 열림 · 연습 중 · 해결 (그 밖의 값은 열림)."""
    return card.status if card.status in (CARD_PRACTICING, CARD_RESOLVED) else CARD_OPEN


@dataclass
class ConceptView:
    card: Debt
    stage: str  # 🚀 씀 · 🔁 기억함 · 🛠 만듦 · 📝 앎 · 🌱 물음
    group: str
    why: str
    tasks: list[Task] = field(default_factory=list[Task])
    ai_only: bool = False
    note: str | None = None
    remembered: date | None = None  # 🔁 기억함에 닿은 날 (복습 증거)

    @property
    def card_state(self) -> str:
        return card_state(self.card)


def _names(card: Debt) -> set[str]:
    return {concept_key(n) for n in [card.name, *card.aliases]}


def remembered_on(debt: Debt, reviews: list[Review], until: date | None = None) -> date | None:
    """🔁 기억함에 닿은 날 ("시간이 지난 뒤 노트를 안 보고 답했다"). 없으면 None.

    기억함 = 막힌 것이 **생긴 다음 날 이후**에 본 복습 중 **가장 최근 것**이 힌트 없이 맞음.
    돌려주는 날은 그 맞힘이 끊기지 않고 이어진 첫 날이다. 뒤에 틀리면 다시 None (잊었다).
    `until`을 주면 그날까지의 복습만 본다. 생긴 날을 모르면 어느 날의 복습이든 센다.
    """
    keys = _names(debt)
    born = debt.created
    rs = sorted(
        (r for r in reviews if concept_key(r.concept) in keys and (until is None or r.on <= until)),
        key=lambda r: r.on,
    )

    def good(r: Review) -> bool:
        return r.correct and not r.hint_used and (born is None or r.on > born)

    if not rs or not good(rs[-1]):
        return None
    start = rs[-1].on
    for r in reversed(rs):
        if not good(r):
            break
        start = r.on
    return start


def classify(
    project: Project,
    graph: Graph,
    reviews: list[Review],
    made: dict[str, date] | None = None,
) -> list[ConceptView]:
    """막힌 것마다 단계 · 묶음 · 이유. `made`는 개념 열쇠 → 처음 10분 만들기를 끝낸 날."""
    made = made or {}
    note_of: dict[str, str] = {}
    for c in graph.concepts.values():
        if c.has_doc:  # 지식 문서가 있는 개념만 노트다 (부채 자신은 아니다)
            for n in c.names:
                note_of.setdefault(concept_key(n), c.names[0])
    last: dict[str, Review] = {}
    for r in sorted(reviews, key=lambda r: r.on):
        last[concept_key(r.concept)] = r
    by_work: dict[str, list[Task]] = {}
    for t in project.tasks:
        by_work.setdefault(t.work, []).append(t)

    out: list[ConceptView] = []
    for card in project.debts:
        keys = _names(card)
        tasks = [t for w in card.works for t in by_work.get(w, [])]
        done = [t for t in tasks if t.done]
        human = [t for t in done if t.who == "사람"]  # 사람이 직접 (AI와 함께는 🚀가 아니다)
        ai_only = bool(done) and all(not t.by_human and t.by_ai for t in done)
        note = next((note_of[k] for k in keys if k in note_of), None)
        if note is None and card.note in graph.doc_concept:  # 카드에 이어 둔 노트
            note = graph.concepts[graph.doc_concept[card.note]].names[0]
        for ref in card.links if note is None else []:  # 사람이 승인한 연결
            key = graph.doc_concept.get(ref)
            if key is not None:
                note = graph.concepts[key].names[0]
                break
        rev = next((last[k] for k in keys if k in last), None)
        remembered = remembered_on(card, reviews) if rev else None
        if human:
            stage, group = "🚀 씀", "아는 것"
            why = "사람이 직접 한 할 일: " + ", ".join(
                f"{t.id}({', '.join(t.workers)})" for t in human
            )
        elif rev and remembered is not None:
            stage, group = "🔁 기억함", "아는 것"
            why = f"{rev.on.isoformat()} 복습을 힌트 없이 맞혔다"
        elif (on := next((made[k] for k in keys if k in made), None)) is not None:
            stage, group, why = "🛠 만듦", "자라는 중", f"{on.isoformat()}에 만들었다 (10분 만들기)"
        elif note or card.explained:
            stage, group = "📝 앎", "자라는 중"
            why = (
                f"노트「{note}」가 있다"
                if note
                else f"부채 카드 {card.id}에 내 말로 쓴 설명이 있다"
            )
            if rev:
                why += " · 복습은 아직 " + ("힌트를 씀" if rev.correct else "못 맞힘")
        else:
            stage, group = "🌱 물음", "모르는 것"
            why = f"부채 카드 {card.id}에서 {card.ask_count}번 물었고 노트 · 설명이 없다"
        if card.status == "practicing" and stage not in ("🛠 만듦", "🚀 씀", "🔁 기억함"):
            why += " · 카드는 연습 중 (만든 기록은 아직 없음)"
        out.append(ConceptView(card, stage, group, why, tasks, ai_only, note, remembered))
    return out


def project_signals(project: Project, on: date | None = None) -> tuple[list[Asked], list[TaskUse]]:
    """부족한 곳(🌱 🤖)용 신호."""
    when = on or date.today()
    asked = [
        Asked(c.name, when, project.name, c.aliases, note=c.note, tag=c.id) for c in project.debts
    ]
    uses: list[TaskUse] = []
    by_work: dict[str, list[Task]] = {}
    for t in project.tasks:
        by_work.setdefault(t.work, []).append(t)
    for c in project.debts:
        for w in c.works:
            for t in by_work.get(w, []):
                if t.done and t.workers:
                    uses.append(TaskUse(c.name, t.id, "human" if t.by_human else "ai"))
    return asked, uses


def render(project: Project, views: list[ConceptView]) -> str:
    lines = [f"🏗 {project.name}  ({project.root})"]
    lines.append(f"쓰인 개념 {len(views)}개 · 할 일 {len(project.tasks)}개")
    for g in GROUPS:
        items = [v for v in views if v.group == g]
        lines.append(f"\n{g} {len(items)}")
        for v in items:
            mark = "  🤖 AI만 함" if v.ai_only else ""
            lines.append(f"  {v.stage} {v.card.name} ({v.card.id}){mark}")
            lines.append(f"      {v.why}")
    lines.append("\n할 일과 작업자")
    for t in project.tasks:
        box = "x" if t.done else " "
        who = ", ".join(t.workers) or "-"
        lines.append(f"  [{box}] {t.id} {t.title} — {t.who} ({who})")
    return "\n".join(lines)
