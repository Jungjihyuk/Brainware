"""질문과 채점 기준이 답보다 먼저 기록되고,
답 · 힌트 · 판정 · 다음 날짜(1 · 7 · 30일)가 남는다.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pytest

from brainware import index
from brainware.config import VaultConfig
from brainware.interfaces.cli import main
from brainware.interfaces.load import load_graph
from brainware.status.gaps import Mark, Signals, find_gaps
from brainware.workflows import review
from brainware.workflows.review import ReviewError, record_answer, start_question
from vault_defaults import ALLOW, DENY, NOTES, TOML

D0 = date(2026, 11, 25)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path / "home"


def q(home: Path, concept: str = "Checkpoint") -> dict[str, object]:
    return start_question(home, concept, "체크포인트란?", ["상태 저장", "thread_id"], source="x.md")


def lines(home: Path) -> list[dict[str, object]]:
    return [json.loads(x) for x in (home / review.LOG_REL).read_text(encoding="utf-8").splitlines()]


def test_question_written_before_answer(home: Path) -> None:
    qq = q(home)
    assert [e["type"] for e in lines(home)] == ["question"]  # 답보다 먼저, 따로 한 줄
    record_answer(home, str(qq["id"]), "상태를 저장한다", "correct", on=D0)
    log = lines(home)
    assert [e["type"] for e in log] == ["question", "verdict"]
    assert str(log[0]["at"]) <= str(log[1]["at"])
    assert log[1]["fixed"] == log[0]["fixed"]


def test_answer_without_question_refused(home: Path) -> None:
    with pytest.raises(ReviewError, match="질문이 먼저"):
        record_answer(home, "q-nope", "답", "correct")
    assert not (home / review.LOG_REL).exists() or lines(home) == []


def test_question_needs_rubric(home: Path) -> None:
    with pytest.raises(ReviewError):
        start_question(home, "X", "질문", [])
    with pytest.raises(ReviewError):
        start_question(home, "X", " ", ["기준"])


def test_fixed_question_cannot_change(home: Path) -> None:
    qq = q(home)
    log_file = home / review.LOG_REL
    tampered = log_file.read_text(encoding="utf-8").replace("체크포인트란?", "더 쉬운 질문")
    log_file.write_text(tampered, encoding="utf-8")
    with pytest.raises(ReviewError, match="바뀌었다"):
        record_answer(home, str(qq["id"]), "답", "correct")


def test_one_verdict_per_question(home: Path) -> None:
    qq = q(home)
    record_answer(home, str(qq["id"]), "답", "wrong", on=D0)
    with pytest.raises(ReviewError, match="이미 판정"):
        record_answer(home, str(qq["id"]), "다시", "correct", on=D0)
    assert len(lines(home)) == 2


def test_everything_recorded(home: Path) -> None:
    qq = q(home)
    v = record_answer(
        home,
        str(qq["id"]),
        "상태 저장",
        "partial",
        hints=["thread_id"],
        judged_by="ai",
        note="반쯤",
        on=D0,
    )
    assert v["answer"] == "상태 저장" and v["hints"] == ["thread_id"]
    assert v["result"] == "partial" and v["judged_by"] == "ai" and v["note"] == "반쯤"
    assert v["next_due"] == "2026-11-26" and v["interval_days"] == 1


def test_intervals_1_7_30_and_reset(home: Path) -> None:
    def once(result: str, hints: list[str] | None = None) -> int:
        qq = q(home)
        return int(
            record_answer(home, str(qq["id"]), "a", result, hints=hints, on=D0)["interval_days"]
        )

    assert [once("correct"), once("correct"), once("correct"), once("correct")] == [1, 7, 30, 30]
    assert once("wrong") == 1
    assert once("correct") == 1  # 틀린 뒤 다시 처음부터
    assert once("correct") == 7
    assert once("correct", hints=["h"]) == 1  # 힌트를 쓰면 되돌림
    assert once("partial") == 1


def test_intervals_per_concept(home: Path) -> None:
    a = q(home, "A")
    record_answer(home, str(a["id"]), "x", "correct", on=D0)
    b = q(home, "B")
    assert record_answer(home, str(b["id"]), "x", "correct", on=D0)["interval_days"] == 1


def test_history_and_gaps_from_log(home: Path) -> None:
    qq = q(home)
    record_answer(home, str(qq["id"]), "모름", "wrong", on=date(2026, 11, 24))
    views = review.history(home, "Checkpoint")
    assert len(views) == 1 and views[0].verdict is not None
    text = review.format_view(views[0])
    assert "AI 판정: 틀림" in text and "다음 복습 2026-11-25" in text
    from brainware.adapters.obsidian import docs as obs_docs
    from brainware.graph.concepts import build_concepts
    from brainware.graph.edges import build_graph
    from brainware.sources.obsidian import Note

    notes = {"c.md": Note(path="c.md", title="Checkpoint")}
    g = build_graph(build_concepts(obs_docs(notes)), obs_docs(notes))
    gaps = find_gaps(g, Signals(reviews=review.signals_reviews(home)), date(2026, 11, 27))
    assert {x.mark for x in gaps} >= {Mark.CONFUSED}
    assert any(x.reason == "2026-11-24에 틀렸다" for x in gaps)
    p = q(home)
    record_answer(home, str(p["id"]), "반", "partial", on=date(2026, 11, 26))
    gaps = find_gaps(g, Signals(reviews=review.signals_reviews(home)), date(2026, 11, 27))
    assert any(x.reason == "2026-11-26에 부분만 맞혔다" for x in gaps)


def test_default_question_from_headings() -> None:
    qtext, rubric = review.default_question(
        "Checkpoint", ["Checkpoint", "SqliteSaver", "thread_id"]
    )
    assert "Checkpoint" in qtext and rubric == ["SqliteSaver", "thread_id"]
    assert review.default_question("01-LangGraph 개요", ["LangGraph 개요", "배경"])[1] == ["배경"]
    assert review.default_question("X", [])[1] == review.GENERIC


def test_cli_review_flow(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "vault"
    p = root / NOTES / "Checkpoint.md"
    p.parent.mkdir(parents=True)
    p.write_text("# Checkpoint\n## SqliteSaver\n## thread_id\n", encoding="utf-8")
    home = tmp_path / "home"
    index.build(home, VaultConfig(root, ALLOW, DENY), (root,))
    (home / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n{TOML}',
        encoding="utf-8",
    )
    assert load_graph(home).concepts
    code = main(
        ["--home", str(home), "review", "Checkpoint", "--answer", "상태를 저장",
         "--hint", "SqliteSaver", "--result", "partial"]
    )  # fmt: skip
    assert code == 0
    out = capsys.readouterr().out
    assert "채점 기준: SqliteSaver / thread_id" in out
    assert "기록: 내 판정 일부 · ⏳ AI 채점 대기 · 다음 복습" in out
    assert main(["--home", str(home), "log"]) == 0
    assert "내 판정: 일부 · 힌트 1개 (cli)" in capsys.readouterr().out
    log = lines(home)
    assert [e["type"] for e in log] == ["question", "verdict"]
    assert (
        main(["--home", str(home), "review", "없는것", "--answer", "a", "--result", "wrong"]) == 4
    )


def test_reuse_returns_unanswered_same_question(home: Path) -> None:
    """판정 없는 같은 질문은 다시 쓰고, 질문 · 기준 · 개념이 다르면 새로 고정한다."""

    def ask(concept: str = "Checkpoint", question: str = "무엇?", rubric: str = "상태") -> str:
        return start_question(home, concept, question, [rubric], reuse=True)["id"]

    first = ask()
    assert ask() == first
    assert len(review.read_log(home)) == 1
    others = {ask(question="왜?"), ask(rubric="다른 기준"), ask("Command")}
    assert first not in others and len(others) == 3
    assert start_question(home, "Checkpoint", "무엇?", ["상태"])["id"] != first  # 기본은 늘 새로


def test_reuse_starts_again_after_verdict(home: Path) -> None:
    first = start_question(home, "Checkpoint", "무엇?", ["상태"], reuse=True)
    record_answer(home, first["id"], "상태 저장", "correct", on=D0)
    again = start_question(home, "Checkpoint", "무엇?", ["상태"], reuse=True)
    assert again["id"] != first["id"]
    assert start_question(home, "Checkpoint", "무엇?", ["상태"], reuse=True)["id"] == again["id"]


def test_reuse_is_one_line_when_called_together(home: Path) -> None:
    """동시에 불러도 찾기와 쓰기가 같은 잠금 안이라 한 줄만 남는다."""

    def ask(_: int) -> str:
        return start_question(home, "Checkpoint", "무엇?", ["상태"], reuse=True)["id"]

    with ThreadPoolExecutor(8) as pool:
        ids = set(pool.map(ask, range(16)))
    assert len(ids) == 1 and len(review.read_log(home)) == 1
