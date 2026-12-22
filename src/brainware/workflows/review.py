"""복습: 질문 고정 → 답 → 힌트 → 판정 → 간격.

기록은 `~/.brainware/reviews.jsonl` 한 파일에 덧붙이기만 한다 (지우고 다시 만들 수 없는 기록).

- `start_question`: 질문과 채점 기준을 **답보다 먼저** 기록하고 고정한다. 고정값(해시)이 남는다
- `record_answer`: 고정된 질문에만 답할 수 있다. 답 · 쓴 힌트 · 판정 · 다음 날짜를 한 번에 남긴다.
  질문 한 개에 판정은 한 번
- AI 없이(로컬 화면 · 터미널) 내가 판정하면 `judged_by="self"` + **채점 대기**로 남는다.
  나중에 AI가 `grade_pending`으로 채점하면 **따로 한 줄**(`grade`)이 붙어 둘이 구분되어 보인다.
  간격 · 부족한 곳은 AI 채점이 있으면 그것을, 없으면 내 판정을 쓴다
- 간격: 힌트 없이 맞힌 횟수(연속)에 따라 1 → 7 → 30일.
  틀리거나 · 부분이거나 · 힌트를 쓰면 1일로 되돌린다
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from brainware import store
from brainware.core.model import local
from brainware.graph.concepts import concept_key, loose_key

if TYPE_CHECKING:
    from brainware.core.model import Section
    from brainware.graph.edges import Graph

LOG_REL = "reviews.jsonl"
INTERVALS = (1, 7, 30)
DONT_KNOW = "(모르겠어요)"  # 답 대신 이것 — 틀림으로 남고 채점을 기다리지 않는다
RESULTS = ("correct", "partial", "wrong")
RESULT_KO = {"correct": "맞음", "partial": "일부", "wrong": "틀림"}


class ReviewError(ValueError):
    """복습 순서가 맞지 않는다."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def fixed_hash(question: str, rubric: list[str]) -> str:
    key = json.dumps({"q": question, "r": rubric}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def log_path(home: Path) -> Path:
    return home.expanduser().resolve() / LOG_REL


def read_log(home: Path) -> list[dict[str, Any]]:
    return store.read_lines(log_path(home))


class _Same(Exception):
    def __init__(self, question: dict[str, Any]) -> None:
        super().__init__(question["id"])
        self.question = question


def _unanswered(events: list[dict[str, Any]], concept: str, fixed: str) -> dict[str, Any] | None:
    """개념과 고정값이 같고 아직 판정이 없는 질문 (가장 최근 것)."""
    judged = {e["qid"] for e in events if e["type"] == "verdict"}
    key = concept_key(concept)
    return next(
        (
            e
            for e in reversed(events)
            if e["type"] == "question"
            and e["id"] not in judged
            and e["fixed"] == fixed
            and concept_key(e["concept"]) == key
        ),
        None,
    )


def start_question(
    home: Path,
    concept: str,
    question: str,
    rubric: list[str],
    *,
    source: str = "",
    asked_by: str = "ai",
    surface: str = "cli",
    knowledge_roots: tuple[Path, ...] = (),
    reuse: bool = False,
) -> dict[str, Any]:
    """질문과 채점 기준을 고정한다.

    `reuse`면 판정이 없는 같은 질문이 있을 때 새로 쓰지 않고 그것을 돌려준다 (앱이 입력 창의 답을
    들고 도구를 처음부터 다시 부를 때 같은 질문이 두 번 남지 않게).
    """
    if not question.strip() or not [r for r in rubric if r.strip()]:
        raise ReviewError("질문과 채점 기준이 모두 있어야 고정할 수 있다")
    ev: dict[str, Any] = {
        "type": "question",
        "id": "q-" + uuid.uuid4().hex[:12],
        "concept": concept,
        "question": question,
        "rubric": rubric,
        "fixed": fixed_hash(question, rubric),
        "source": source,
        "asked_by": asked_by,
        "surface": surface,
        "at": _now(),
    }

    def build(events: list[dict[str, Any]]) -> dict[str, Any]:
        if reuse and (same := _unanswered(events, concept, ev["fixed"])) is not None:
            raise _Same(same)
        return ev

    try:
        return store.append_record(home, LOG_REL, build, knowledge_roots)
    except _Same as same:
        return same.question


def _effective(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """판정마다 실제로 쓸 결과: AI 채점이 붙었으면 그것, 아니면 내 판정."""
    grades = {e["qid"]: e for e in events if e["type"] == "grade"}
    out: list[dict[str, Any]] = []
    for e in events:
        if e["type"] == "verdict":
            g = grades.get(e["qid"])
            out.append({**e, "result": g["result"], "next_due": g["next_due"]} if g else e)
    return out


def _stage(events: list[dict[str, Any]], concept: str, before_qid: str | None = None) -> int:
    """이 개념을 힌트 없이 연속으로 맞힌 횟수 (판정 순서대로, before_qid 앞까지)."""
    k = concept_key(concept)
    n = 0
    for e in _effective(events):
        if before_qid is not None and e["qid"] == before_qid:
            break
        if concept_key(e["concept"]) == k:
            n = n + 1 if e["result"] == "correct" and not e["hints"] else 0
    return n


def next_interval(stage_before: int, result: str, hints: list[str]) -> int:
    if result != "correct" or hints:
        return INTERVALS[0]
    return INTERVALS[min(stage_before, len(INTERVALS) - 1)]


def is_dont_know(answer: str) -> bool:
    return answer.strip().strip("()（） .·!") in ("모르겠어요", "모르겠습니다", "모르겠음")


def record_answer(
    home: Path,
    qid: str,
    answer: str,
    result: str,
    *,
    hints: list[str] | None = None,
    judged_by: str = "ai",
    note: str = "",
    surface: str = "cli",
    on: date | None = None,
    knowledge_roots: tuple[Path, ...] = (),
) -> dict[str, Any]:
    if result not in RESULTS:
        raise ReviewError(f"판정은 {RESULTS} 중 하나: {result}")
    if not answer.strip():
        raise ReviewError("답이 비어 있다 — 모르면 「모르겠어요」로 남긴다")
    if is_dont_know(answer):
        answer, result = DONT_KNOW, "wrong"
    hints = hints or []

    def build(events: list[dict[str, Any]]) -> dict[str, Any]:
        q = next((e for e in events if e["type"] == "question" and e["id"] == qid), None)
        if q is None:
            raise ReviewError(f"고정된 질문이 없다: {qid} (답보다 질문이 먼저다)")
        if fixed_hash(q["question"], q["rubric"]) != q["fixed"]:
            raise ReviewError("질문이나 채점 기준이 고정된 뒤 바뀌었다")
        if any(e["type"] == "verdict" and e["qid"] == qid for e in events):
            raise ReviewError(f"이미 판정한 질문이다: {qid}")
        today = on or date.today()
        days = next_interval(_stage(events, q["concept"]), result, hints)
        return {
            "type": "verdict",
            "qid": qid,
            "concept": q["concept"],
            "fixed": q["fixed"],
            "answer": answer,
            "hints": hints,
            "result": result,
            "judged_by": judged_by,
            "pending_ai": judged_by == "self" and answer != DONT_KNOW,
            "note": note,
            "surface": surface,
            "on": today.isoformat(),
            "interval_days": days,
            "next_due": (today + timedelta(days=days)).isoformat(),
            "at": _now(),
        }

    return store.append_record(home, LOG_REL, build, knowledge_roots)


def grade_pending(
    home: Path,
    qid: str,
    result: str,
    *,
    note: str = "",
    surface: str = "mcp",
    knowledge_roots: tuple[Path, ...] = (),
) -> dict[str, Any]:
    """채점 대기인 내 판정을 AI가 채점한다. 내 판정은 그대로 두고 한 줄을 따로 붙인다."""
    if result not in RESULTS:
        raise ReviewError(f"판정은 {RESULTS} 중 하나: {result}")

    def build(events: list[dict[str, Any]]) -> dict[str, Any]:
        v = next((e for e in events if e["type"] == "verdict" and e["qid"] == qid), None)
        if v is None:
            raise ReviewError(f"판정 기록이 없다: {qid}")
        if not v.get("pending_ai"):
            raise ReviewError(f"채점 대기가 아니다 (이미 AI가 판정함): {qid}")
        if any(e["type"] == "grade" and e["qid"] == qid for e in events):
            raise ReviewError(f"이미 AI가 채점했다: {qid}")
        days = next_interval(_stage(events, v["concept"], before_qid=qid), result, v["hints"])
        on = date.fromisoformat(v["on"])
        return {
            "type": "grade",
            "qid": qid,
            "concept": v["concept"],
            "fixed": v["fixed"],
            "result": result,
            "judged_by": "ai",
            "self_result": v["result"],
            "note": note,
            "surface": surface,
            "interval_days": days,
            "next_due": (on + timedelta(days=days)).isoformat(),
            "at": _now(),
        }

    return store.append_record(home, LOG_REL, build, knowledge_roots)


@dataclass
class ReviewView:
    question: dict[str, Any]
    verdict: dict[str, Any] | None = None
    grade: dict[str, Any] | None = None
    extra: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])

    @property
    def pending(self) -> bool:
        return bool(self.verdict and self.verdict.get("pending_ai") and self.grade is None)


def history(home: Path, concept: str | None = None) -> list[ReviewView]:
    events = read_log(home)
    views: dict[str, ReviewView] = {}
    for e in events:
        if e["type"] == "question":
            views[e["id"]] = ReviewView(question=e)
        elif e["type"] == "verdict" and e["qid"] in views:
            views[e["qid"]].verdict = e
        elif e["type"] == "grade" and e["qid"] in views:
            views[e["qid"]].grade = e
    out = list(views.values())
    if concept is not None:
        k = concept_key(concept)
        out = [v for v in out if concept_key(v.question["concept"]) == k]
    return out


GENERIC = ["무엇인가", "왜 쓰나", "어떻게 동작하나"]


def default_question(concept: str, headings: list[str]) -> tuple[str, list[str]]:
    """AI 없이 노트의 제목줄로 질문과 채점 기준을 만든다 (터미널 · 로컬 화면용).

    무엇을 말해야 하는지 질문에 다 밝힌다 (기준을 숨기고 "기준에 있는 것을 말하라"고 하지 않는다).
    """
    items = [h for h in dict.fromkeys(headings) if loose_key(h) != loose_key(concept)][:4]
    rubric = items or list(GENERIC)
    return f"「{concept}」에 대해 노트를 보지 않고 설명해 보세요: " + " / ".join(rubric), rubric


def signals_reviews(home: Path) -> list[Any]:
    """부족한 곳(⚠ ⏰ 🛠) 계산용: 판정 기록 → gaps.Review."""
    from brainware.core.model import Review

    out: list[Review] = []
    for e in _effective(read_log(home)):
        out.append(
            Review(
                concept=e["concept"],
                on=date.fromisoformat(e["on"]),
                correct=e["result"] == "correct",
                hint_used=bool(e["hints"]),
                next_due=date.fromisoformat(e["next_due"]),
                partial=e["result"] == "partial",
            )
        )
    return out


def _when(at: str) -> str:
    """기록 시각(UTC)을 이 컴퓨터의 시각으로."""
    try:
        return local(datetime.fromisoformat(at)).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return at


def verdict_from_checks(checked: int, total: int) -> str:
    """기준마다 "말했다" 표시 → 판정: 전부 맞음 · 하나라도 일부 · 하나도 없으면 틀림."""
    if total and checked >= total:
        return "correct"
    return "partial" if checked else "wrong"


HINT_CHARS = 60


def next_hint(sections: list[Section], used: list[str]) -> str:
    """다음 힌트: 아직 안 본 절의 첫머리. 기록(`used`)에는 절 제목만 남긴다 (본문은 저장 안 함)."""
    for s in sections:
        first = next((ln.lstrip("-> *\t").strip() for ln in s.text.splitlines()
                      if ln.strip() and "[!" not in ln), "")  # fmt: skip
        if s.heading not in used and first:
            used.append(s.heading)
            return f"{s.heading} — {first[:HINT_CHARS]}…"
    return ""


def format_view(v: ReviewView) -> str:
    q = v.question
    lines = [
        f"[{_when(q['at'])}] {q['concept']} · 질문 고정({q['fixed'][:8]})"
        f" · {q['asked_by']} · {q['surface']}",
        f"  질문: {q['question']}",
        "  채점 기준: " + " / ".join(q["rubric"]),
    ]
    if v.verdict is None:
        lines.append("  (아직 답 없음)")
        return "\n".join(lines)
    d = v.verdict
    hint = f" · 힌트 {len(d['hints'])}개" if d["hints"] else ""
    lines.append(f"  답: {d['answer']}")
    who = "내 판정" if d["judged_by"] == "self" else "AI 판정"
    why = f" — {d['note']}" if d.get("note") else ""
    lines.append(f"  {who}: {RESULT_KO[d['result']]}{hint} ({d['surface']}){why}")
    if v.grade is not None:
        g = v.grade
        same = "같음" if g["result"] == d["result"] else "다름"
        note = f" — {g['note']}" if g["note"] else ""
        lines.append(f"  AI 채점: {RESULT_KO[g['result']]} (내 판정과 {same}){note}")
        due, days = g["next_due"], g["interval_days"]
    else:
        if v.pending:
            lines.append("  AI 채점: ⏳ 채점 대기")
        due, days = d["next_due"], d["interval_days"]
    lines.append(f"  다음 복습 {due} ({days}일 뒤)")
    return "\n".join(lines)


def pending(home: Path) -> list[ReviewView]:
    return [v for v in history(home) if v.pending]


def start_for_concept(
    home: Path,
    name: str,
    graph: Graph,
    *,
    sections: list[Section] | None = None,
    asked_by: str = "brainware",
    surface: str = "cli",
    knowledge_roots: tuple[Path, ...] = (),
) -> dict[str, Any]:
    """개념 이름으로 질문을 만들어 고정한다 (터미널 · 로컬 화면이 같이 쓴다).

    `sections`(복습 재료)를 주면 그 절의 제목이 기준이다. 개념이 없으면 ReviewError.
    이어 둔 **다른** 노트의 제목줄은 기준으로 쓰지 않는다 — 개요 노트의 엉뚱한 절이 기준이 되었다.
    """
    from brainware.graph.show import find

    concept, cands = find(graph, name)
    if concept is None:
        hint = (" 비슷한 개념: " + ", ".join(c.names[0] for c in cands)) if cands else ""
        raise ReviewError(f"「{name}」 개념이 없다.{hint}")
    if sections is not None:
        headings = [s.heading for s in sections]
    else:
        headings = [h for m in concept.members if m.ref in graph.docs
                    for h in graph.docs[m.ref].headings]  # fmt: skip
    question, rubric = default_question(concept.names[0], headings)
    return start_question(
        home,
        concept.names[0],
        question,
        rubric,
        source=concept.members[0].ref if concept.members else "",
        asked_by=asked_by,
        surface=surface,
        knowledge_roots=knowledge_roots,
    )
