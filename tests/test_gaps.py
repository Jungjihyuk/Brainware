"""일곱 가지 부족 표시가 각각 이유 한 줄과 함께 나오고, 오늘 할 것은 최대 3개."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from brainware import index
from brainware.adapters.obsidian import docs as obs_docs
from brainware.config import VaultConfig
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import Graph, build_graph
from brainware.interfaces.cli import main
from brainware.sources.obsidian import Note
from brainware.status.gaps import (
    Asked,
    Mark,
    Review,
    Signals,
    TaskUse,
    find_gaps,
    summary,
    today_list,
)
from leak import find_leaks
from vault_defaults import ALLOW, DENY, NOTES, PRIVATE

TODAY = date(2026, 11, 25)


def n(title: str, links: list[str] | None = None, tags: list[str] | None = None) -> Note:
    return Note(path=f"{NOTES}/{title}.md", title=title, links=links or [], tags=tags or [])


def graph() -> Graph:
    notes = [
        n("Checkpoint", ["State", "Reducer", "Thread"], ["lg"]),
        n("State", ["Checkpoint", "Reducer"], ["lg"]),
        n("Interrupt", ["State", "Reducer", "diagram.png"], ["lg"]),
        n("Command", ["Interrupt"], ["lg"]),
        n("Island Note"),
    ]
    d = {x.path: x for x in notes}
    return build_graph(build_concepts(obs_docs(d)), obs_docs(d))


def signals() -> Signals:
    return Signals(
        reviews=[
            Review("Interrupt", date(2026, 11, 24), correct=False),
            Review("State", date(2026, 11, 20), correct=True, hint_used=True),
            Review("Checkpoint", date(2026, 10, 1), correct=True, next_due=date(2026, 11, 1)),
            Review("Command", date(2026, 11, 22), correct=True, next_due=date(2026, 12, 22)),
        ],
        asked=[Asked("Structured Output", date(2026, 11, 23), "LanternSpec 부채 D-002")],
        made={"Checkpoint"},
        uses=[
            TaskUse("Checkpoint", "T-003", "ai"),
            TaskUse("State", "T-002", "ai"),
            TaskUse("State", "T-004", "human"),
        ],
        current={"Checkpoint"},
    )


def test_all_seven_marks_with_reason() -> None:
    gaps = find_gaps(graph(), signals(), TODAY)
    by: dict[Mark, list[str]] = {}
    for g in gaps:
        by.setdefault(g.mark, []).append(g.concept)
        assert g.reason.strip() and "\n" not in g.reason  # 이유 한 줄
    assert set(by) == set(Mark)
    assert by[Mark.CONFUSED] == ["State", "Interrupt"]
    assert by[Mark.DUE] == ["Checkpoint"]
    assert by[Mark.ASKED_NO_NOTE] == ["Structured Output"]
    assert by[Mark.NEVER_MADE] == ["Command"]  # Checkpoint는 만든 기록이 있다
    assert by[Mark.AI_ONLY] == ["Checkpoint"]  # State는 사람이 한 작업이 있다
    assert by[Mark.ISLAND] == ["Island Note"]
    assert by[Mark.EMPTY] == ["Reducer"]  # 3개 문서가 말함. Thread(1개) · 첨부는 아님


def test_reason_texts() -> None:
    lines = {g.mark: g.line() for g in find_gaps(graph(), signals(), TODAY)}
    assert "2026-11-24에 틀렸다" in lines[Mark.CONFUSED] or "힌트" in lines[Mark.CONFUSED]
    assert "24일 지났다" in lines[Mark.DUE]
    assert "LanternSpec 부채 D-002" in lines[Mark.ASKED_NO_NOTE]
    assert "끝난 할 일 1개를 모두 AI가 했다" in lines[Mark.AI_ONLY]
    assert "문서 3개가 말하지만" in lines[Mark.EMPTY]
    assert lines[Mark.EMPTY].endswith("→ 노트 만들기 제안")


def test_today_max_three_in_order() -> None:
    gaps = find_gaps(graph(), signals(), TODAY)
    today = today_list(gaps)
    assert len(today) == 3
    # 지금 작업(Checkpoint) → 최근에 틀린 것(Interrupt 11-24, State 11-20)
    assert [(g.concept, g.mark) for g in today] == [
        ("Checkpoint", Mark.DUE),
        ("Interrupt", Mark.CONFUSED),
        ("State", Mark.CONFUSED),
    ]


def test_old_mistake_not_confused() -> None:
    s = Signals(reviews=[Review("State", date(2026, 9, 1), correct=False)])
    assert not [g for g in find_gaps(graph(), s, TODAY) if g.mark == Mark.CONFUSED]


def test_today_fewer_and_none() -> None:
    d = {"a.md": Note(path="a.md", title="A", links=["B"]), "b.md": Note(path="b.md", title="B")}
    g = build_graph(build_concepts(obs_docs(d)), obs_docs(d))
    assert today_list(find_gaps(g, today=TODAY)) == []
    assert summary([], []).startswith("오늘 할 것: 없음")


def test_without_signals_only_map_marks() -> None:
    marks = {g.mark for g in find_gaps(graph(), today=TODAY)}
    assert marks == {Mark.ISLAND, Mark.EMPTY}


def test_summary_text() -> None:
    gaps = find_gaps(graph(), signals(), TODAY)
    out = summary(gaps, today_list(gaps))
    assert out.splitlines()[0] == "오늘 할 것"
    assert out.splitlines()[1].startswith("  1. ⏰ 때가 됨 · Checkpoint")
    assert "⚠ 헷갈림 2 · ⏰ 때가 됨 1 · 🌱 물었지만 노트 없음 1" in out


def test_cli_today_and_gaps(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "vault"
    for rel, text in {
        f"{NOTES}/A.md": "[[B]] [[빈 개념]]",
        f"{NOTES}/B.md": "[[A]] [[빈 개념]]",
        f"{NOTES}/외딴.md": "혼자",
        f"{PRIVATE}/W.md": "SECRET-WORK-7f3a [[빈 개념]]",
    }.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    home = tmp_path / "home"
    index.build(home, VaultConfig(root, ALLOW, DENY), (root,))
    assert main(["--home", str(home), "checkpoint"]) == 0
    assert main(["--home", str(home), "gaps"]) == 0
    out = capsys.readouterr().out
    assert "1. 🕳 빈 개념 · 빈 개념 — 문서 2개가 말하지만(A, B)" in out
    assert "2. 🏝 외딴 문서 · 외딴" in out
    assert "🏝 외딴 문서 1개 — 할 일: 연결 후보 보기" in out
    assert find_leaks(out) == []
