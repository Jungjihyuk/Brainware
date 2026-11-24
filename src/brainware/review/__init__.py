"""복습 (AC-B6, 정의서 7-7): 질문 고정 → 답 → 힌트 → 판정 → 간격.

기록은 `~/.brainware/reviews.jsonl` 한 파일에 덧붙이기만 한다 (지우고 다시 만들 수 없는 기록).

- `start_question`: 질문과 채점 기준을 **답보다 먼저** 기록하고 고정한다. 고정값(해시)이 남는다
- `record_answer`: 고정된 질문에만 답할 수 있다. 답 · 쓴 힌트 · 판정 · 다음 날짜를 한 번에 남긴다.
  질문 한 개에 판정은 한 번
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
from typing import Any

from brainware import store
from brainware.graph.concepts import concept_key, loose_key

LOG_REL = "reviews.jsonl"
INTERVALS = (1, 7, 30)
RESULTS = ("correct", "partial", "wrong")
RESULT_KO = {"correct": "맞음", "partial": "부분", "wrong": "틀림"}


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
) -> dict[str, Any]:
    if not question.strip() or not [r for r in rubric if r.strip()]:
        raise ReviewError("질문과 채점 기준이 모두 있어야 고정할 수 있다")
    ev = {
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
    store.append_record(home, LOG_REL, ev, knowledge_roots)
    return ev


def _stage(events: list[dict[str, Any]], concept: str) -> int:
    """이 개념을 힌트 없이 연속으로 맞힌 횟수 (판정 순서대로)."""
    k = concept_key(concept)
    n = 0
    for e in events:
        if e["type"] == "verdict" and concept_key(e["concept"]) == k:
            n = n + 1 if e["result"] == "correct" and not e["hints"] else 0
    return n


def next_interval(stage_before: int, result: str, hints: list[str]) -> int:
    if result != "correct" or hints:
        return INTERVALS[0]
    return INTERVALS[min(stage_before, len(INTERVALS) - 1)]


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
            "note": note,
            "surface": surface,
            "on": today.isoformat(),
            "interval_days": days,
            "next_due": (today + timedelta(days=days)).isoformat(),
            "at": _now(),
        }

    return store.append_record(home, LOG_REL, build, knowledge_roots)


@dataclass
class ReviewView:
    question: dict[str, Any]
    verdict: dict[str, Any] | None = None
    extra: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])


def history(home: Path, concept: str | None = None) -> list[ReviewView]:
    events = read_log(home)
    views: dict[str, ReviewView] = {}
    for e in events:
        if e["type"] == "question":
            views[e["id"]] = ReviewView(question=e)
        elif e["type"] == "verdict" and e["qid"] in views:
            views[e["qid"]].verdict = e
    out = list(views.values())
    if concept is not None:
        k = concept_key(concept)
        out = [v for v in out if concept_key(v.question["concept"]) == k]
    return out


def default_question(concept: str, headings: list[str]) -> tuple[str, list[str]]:
    """AI 없이 노트의 제목줄로 질문과 채점 기준을 만든다 (터미널 · 로컬 화면용)."""
    items = [h for h in headings if loose_key(h) != loose_key(concept)][:4]
    rubric = items or ["핵심 뜻을 한 문장으로", "언제 · 왜 쓰는지 예 하나"]
    q = f"「{concept}」를 노트를 보지 않고 설명해 보세요. 채점 기준에 있는 것을 말하면 됩니다."
    return q, rubric


def signals_reviews(home: Path) -> list[Any]:
    """부족한 곳(⚠ ⏰ 🛠) 계산용: 판정 기록 → gaps.Review."""
    from brainware.gaps import Review

    out: list[Review] = []
    for e in read_log(home):
        if e["type"] != "verdict":
            continue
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


def format_view(v: ReviewView) -> str:
    q = v.question
    lines = [
        f"[{q['at']}] {q['concept']} · 질문 고정({q['fixed'][:8]})"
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
    lines.append(
        f"  판정: {RESULT_KO[d['result']]} ({d['judged_by']}){hint} · 다음 복습 {d['next_due']}"
        f" ({d['interval_days']}일 뒤)"
    )
    return "\n".join(lines)
