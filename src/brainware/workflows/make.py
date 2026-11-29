"""10분 만들기 (W-002, ADR-016): 과제 고정 → AI 없이 만들기 → 결과 링크로 끝냄.

기록은 `~/.brainware/makes.jsonl` 한 파일에 덧붙이기만 한다 (볼트 · 카드 · 프로젝트에 쓰지 않는다).

- `start`: 과제와 다 됨 기준을 **만들기 전에** 고정한다 (`m-` 번호 · 해시). 그 개념에 끝나지 않은
  과제가 있으면 새로 만들지 않고 그것을 돌려준다
- `finish`: 고정된 과제에만, 결과 링크가 있을 때만 끝낸다. 과제 하나에 끝냄은 한 번.
  "AI 없이"는 본인 표시다 (기계로 확인하지 않는다, ADR-011)
- `made`: 끝낸 기록 — 부족한 곳 · 개념 보기 · 프로젝트 보기의 🛠 만듦 증거
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from brainware import store
from brainware.core.model import local
from brainware.graph.concepts import concept_key
from brainware.workflows.review import fixed_hash

LOG_REL = "makes.jsonl"
PREFIX = "m-"


class MakeError(ValueError):
    """만들기 순서가 맞지 않는다."""


@dataclass
class Made:
    """끝낸 만들기 하나."""

    id: str
    concept: str
    task: str
    link: str
    feeling: str
    on: date
    surface: str


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def is_make_id(text: str) -> bool:
    """`m-`로 시작하면 만들기 과제 번호다 (복습 질문은 `q-`)."""
    return text.strip().startswith(PREFIX)


def log_path(home: Path) -> Path:
    return home.expanduser().resolve() / LOG_REL


def read_log(home: Path) -> list[dict[str, Any]]:
    return store.read_lines(log_path(home))


def _open(events: list[dict[str, Any]], concept: str) -> dict[str, Any] | None:
    done = {e["id"] for e in events if e["kind"] == "done"}
    key = concept_key(concept)
    tasks = [e for e in events if e["kind"] == "task" and e["id"] not in done]
    return next((e for e in reversed(tasks) if concept_key(e["concept"]) == key), None)


def open_task(home: Path, concept: str) -> dict[str, Any] | None:
    """그 개념의 끝나지 않은 과제 (가장 최근 것). 없으면 None."""
    return _open(read_log(home), concept)


def start(
    home: Path,
    concept: str,
    task: str,
    done_when: list[str],
    *,
    source: str = "",
    surface: str = "terminal",
    knowledge_roots: tuple[Path, ...] = (),
) -> dict[str, Any]:
    """과제를 고정한다. 그 개념에 열린 과제가 있으면 그것을 그대로 돌려준다 (AC-3)."""
    criteria = [c.strip() for c in done_when if c.strip()]
    if not task.strip() or not criteria:
        raise MakeError("과제와 다 됨 기준이 모두 있어야 고정할 수 있다")
    if (found := open_task(home, concept)) is not None:
        return found

    def build(events: list[dict[str, Any]]) -> dict[str, Any]:
        if (again := _open(events, concept)) is not None:
            raise _Same(again)
        return {
            "kind": "task",
            "id": PREFIX + uuid.uuid4().hex[:12],
            "concept": concept,
            "task": task.strip(),
            "done_when": criteria,
            "fixed": fixed_hash(task.strip(), criteria),
            "source": source,
            "surface": surface,
            "at": _now(),
        }

    try:
        return store.append_record(home, LOG_REL, build, knowledge_roots)
    except _Same as same:  # 잠금을 기다리는 사이 같은 개념의 과제가 생겼다
        return same.task


class _Same(Exception):
    def __init__(self, task: dict[str, Any]) -> None:
        super().__init__(task["id"])
        self.task = task


def finish(
    home: Path,
    mid: str,
    link: str,
    feeling: str = "",
    *,
    surface: str = "terminal",
    knowledge_roots: tuple[Path, ...] = (),
) -> dict[str, Any]:
    """결과 링크와 소감으로 끝낸다. 링크가 없거나 고정이 어긋나거나 이미 끝났으면 거절 (AC-6)."""
    mid = mid.strip()
    if not link.strip():
        raise MakeError("결과 링크(파일 경로 · 저장소 주소)가 있어야 끝낼 수 있다")

    def build(events: list[dict[str, Any]]) -> dict[str, Any]:
        t = next((e for e in events if e["kind"] == "task" and e["id"] == mid), None)
        if t is None:
            raise MakeError(f"고정된 과제가 없다: {mid}")
        if fixed_hash(t["task"], t["done_when"]) != t["fixed"]:
            raise MakeError("과제나 다 됨 기준이 고정된 뒤 바뀌었다")
        if any(e["kind"] == "done" and e["id"] == mid for e in events):
            raise MakeError(f"이미 끝낸 과제다: {mid}")
        return {
            "kind": "done",
            "id": mid,
            "concept": t["concept"],
            "link": link.strip(),
            "feeling": feeling.strip(),
            "without_ai": True,  # 본인 표시
            "surface": surface,
            "at": _now(),
        }

    return store.append_record(home, LOG_REL, build, knowledge_roots)


def made(home: Path) -> list[Made]:
    """끝낸 만들기 (오래된 것부터)."""
    events = read_log(home)
    tasks = {e["id"]: e for e in events if e["kind"] == "task"}
    out: list[Made] = []
    for e in events:
        if e["kind"] != "done":
            continue
        t = tasks.get(e["id"], {})
        on = local(datetime.fromisoformat(str(e["at"]))).date()
        out.append(
            Made(e["id"], e["concept"], str(t.get("task", "")), e["link"],
                 str(e.get("feeling", "")), on, str(e.get("surface", "")))
        )  # fmt: skip
    return out


def made_on(home: Path) -> dict[str, date]:
    """개념 열쇠 → 처음 끝낸 날 (🛠 증거)."""
    out: dict[str, date] = {}
    for m in made(home):
        out.setdefault(concept_key(m.concept), m.on)
    return out


def task_text(t: dict[str, Any]) -> str:
    """고정된 과제를 글로 (MCP · 터미널 같은 꼴)."""
    lines = [
        f"🛠 10분 만들기 · id {t['id']} · 개념 {t['concept']}",
        f"과제: {t['task']}",
        "다 됨 기준:",
    ]
    lines += [f"  {i}. {c}" for i, c in enumerate(t["done_when"], 1)]
    return "\n".join(lines)
