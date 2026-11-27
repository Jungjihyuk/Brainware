"""W-002: 10분 만들기 기록 — 고정(AC-3) · 끝냄(AC-5) · 링크 없으면 거절(AC-6) · 한 파일에만."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware import make


def test_start_fixes_and_returns_same_open_task(tmp_path: Path) -> None:
    t = make.start(tmp_path, "Checkpoint", "대화 두 개를 따로 저장", ["thread_id 둘", "다시 읽힘"])
    assert t["id"].startswith("m-") and t["fixed"]
    again = make.start(tmp_path, "Checkpoint", "다른 과제", ["x"])
    assert again["id"] == t["id"] and again["task"] == "대화 두 개를 따로 저장"
    assert make.open_task(tmp_path, "Checkpoint") == t
    assert {p.name for p in tmp_path.iterdir()} <= {make.LOG_REL, make.LOG_REL + ".lock"}


def test_start_needs_task_and_criteria(tmp_path: Path) -> None:
    with pytest.raises(make.MakeError):
        make.start(tmp_path, "State", "과제", ["  "])
    with pytest.raises(make.MakeError):
        make.start(tmp_path, "State", " ", ["기준"])
    assert make.read_log(tmp_path) == []


def test_finish_records_one_line(tmp_path: Path) -> None:
    t = make.start(tmp_path, "State", "리듀서 하나 만들기", ["합쳐진다"])
    d = make.finish(tmp_path, t["id"], "~/code/reducer.py", "생각보다 쉬움", surface="mcp")
    assert d["concept"] == "State" and d["link"] == "~/code/reducer.py"
    assert d["feeling"] == "생각보다 쉬움" and d["without_ai"] is True and d["at"]
    (m,) = make.made(tmp_path)
    assert m.task == "리듀서 하나 만들기" and m.surface == "mcp"
    assert make.open_task(tmp_path, "State") is None  # 끝나면 열린 과제가 아니다
    assert "State" in make.made_on(tmp_path)


def test_finish_refuses_without_link_or_twice(tmp_path: Path) -> None:
    t = make.start(tmp_path, "State", "과제", ["기준"])
    with pytest.raises(make.MakeError, match="결과 링크"):
        make.finish(tmp_path, t["id"], "  ")
    assert make.made(tmp_path) == []  # 거절되면 기록이 남지 않는다
    with pytest.raises(make.MakeError, match="고정된 과제가 없다"):
        make.finish(tmp_path, "m-없음", "link")
    make.finish(tmp_path, t["id"], "link")
    with pytest.raises(make.MakeError, match="이미 끝낸"):
        make.finish(tmp_path, t["id"], "link2")


def test_is_make_id() -> None:
    assert make.is_make_id(" m-abc") and not make.is_make_id("q-abc")
