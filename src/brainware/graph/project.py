"""프로젝트 보기 (AC-B8, 정의서 6장 · 7-5).

프로젝트를 고르면 그 프로젝트에 쓰인 개념(부채 카드의 이름 · 별칭)만 남기고 셋으로 나눈다.

| 무리 | 단계 (정의서 6장) | 조건 |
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
from pathlib import Path

from brainware.gaps import Asked, Review, TaskUse
from brainware.graph.concepts import concept_key
from brainware.graph.edges import Graph
from brainware.sources.lanternspec import DebtCard, Project, Task

GROUPS = ("아는 것", "자라는 중", "모르는 것")


@dataclass
class ConceptView:
    card: DebtCard
    stage: str  # 🚀 씀 · 🔁 기억함 · 🛠 만듦 · 📝 앎 · 🌱 물음
    group: str
    why: str
    tasks: list[Task] = field(default_factory=list[Task])
    ai_only: bool = False
    note: str | None = None


def _names(card: DebtCard) -> set[str]:
    return {concept_key(n) for n in [card.name, *card.aliases]}


def classify(project: Project, graph: Graph, reviews: list[Review]) -> list[ConceptView]:
    note_of: dict[str, str] = {}
    for c in graph.concepts.values():
        if c.has_doc:  # 볼트 · Notion 문서가 있는 개념만 노트다 (카드 자신은 아니다)
            for n in c.names:
                note_of.setdefault(concept_key(n), c.names[0])
    last: dict[str, Review] = {}
    for r in sorted(reviews, key=lambda r: r.on):
        last[concept_key(r.concept)] = r
    by_work: dict[str, list[Task]] = {}
    for t in project.tasks:
        by_work.setdefault(t.work, []).append(t)

    out: list[ConceptView] = []
    for card in project.cards:
        keys = _names(card)
        tasks = [t for w in card.works for t in by_work.get(w, [])]
        done = [t for t in tasks if t.done]
        human = [t for t in done if t.who == "사람"]  # 사람이 직접 (AI와 함께는 🚀가 아니다)
        ai_only = bool(done) and all(not t.by_human and t.by_ai for t in done)
        note = next((note_of[k] for k in keys if k in note_of), None)
        if note is None and card.note in graph.doc_concept:  # 카드에 이어 둔 노트 (F-001)
            note = graph.concepts[graph.doc_concept[card.note]].names[0]
        rev = next((last[k] for k in keys if k in last), None)
        if human:
            stage, group = "🚀 씀", "아는 것"
            why = "사람이 직접 한 할 일: " + ", ".join(
                f"{t.id}({', '.join(t.workers)})" for t in human
            )
        elif rev and rev.correct and not rev.hint_used:
            stage, group = "🔁 기억함", "아는 것"
            why = f"{rev.on.isoformat()} 복습을 힌트 없이 맞혔다"
        elif card.status == "practicing":
            stage, group, why = "🛠 만듦", "자라는 중", f"부채 카드 {card.id}가 연습 중"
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
        out.append(ConceptView(card, stage, group, why, tasks, ai_only, note))
    return out


def project_signals(project: Project, on: date | None = None) -> tuple[list[Asked], list[TaskUse]]:
    """부족한 곳(🌱 🤖)용 신호."""
    when = on or date.today()
    asked = [
        Asked(c.name, when, f"{project.name} {c.id}", c.aliases, note=c.note) for c in project.cards
    ]
    uses: list[TaskUse] = []
    by_work: dict[str, list[Task]] = {}
    for t in project.tasks:
        by_work.setdefault(t.work, []).append(t)
    for c in project.cards:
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


def registered_projects(home: Path) -> list[Path]:
    """config.toml 의 [projects] paths."""
    import tomllib

    f = home / "config.toml"
    if not f.is_file():
        return []
    with f.open("rb") as fh:
        data = tomllib.load(fh)
    proj: object = data.get("projects")
    if not isinstance(proj, dict):
        return []
    pd: dict[str, object] = proj  # pyright: ignore[reportUnknownVariableType]
    paths = pd.get("paths", [])
    if not isinstance(paths, list):
        return []
    items: list[object] = paths  # pyright: ignore[reportUnknownVariableType]
    return [Path(str(p)).expanduser() for p in items]
