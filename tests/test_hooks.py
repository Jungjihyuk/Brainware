"""Claude Code 훅: 입력 훅의 출력 · 기록 · 실패해도 조용히 · 속도."""

from __future__ import annotations

import io
import json
import time
from pathlib import Path
from typing import Any

import pytest

from brainware import index
from brainware.config import VaultConfig
from brainware.interfaces import hooks
from brainware.status import signal_log
from brainware.status.signal_log import (
    ANSWERED,
    ASKED,
    DECLINED,
    JUDGED,
    MISSED,
    REPROMPTED,
    Signal,
)
from vault_defaults import ALLOW, DENY, NOTES, TOML


@pytest.fixture
def setup(tmp_path: Path) -> tuple[Path, Path]:
    """볼트(양자화 · MoE 노트)와 등록한 프로젝트 하나. (기록 폴더, 프로젝트 폴더)."""
    root = tmp_path / "vault"
    for name in ("양자화", "MoE"):
        p = root / NOTES / f"{name}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"# {name}\n", encoding="utf-8")
    app = tmp_path / "app"
    (app / "src").mkdir(parents=True)
    h = tmp_path / "home"
    index.build(h, VaultConfig(root, ALLOW, DENY), (root,))
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n{TOML}\n[projects]\npaths = ["{app}"]\n', encoding="utf-8"
    )
    return h, app


def _run(home: Path, payload: dict[str, Any] | str) -> str:
    out = io.StringIO()
    raw = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    assert hooks.run("prompt", io.StringIO(raw), out, home) == 0
    return out.getvalue()


def _prompt(text: str, cwd: Path, session: str = "s1") -> dict[str, Any]:
    return {"hook_event_name": "UserPromptSubmit", "prompt": text, "cwd": str(cwd),
            "session_id": session}  # fmt: skip


def test_concept_question_in_project_gets_directive(setup: tuple[Path, Path]) -> None:
    """등록한 프로젝트 안의 개념 질문 → additionalContext에 개념과 한 줄로 묻기 지시."""
    home, app = setup
    out = json.loads(_run(home, _prompt("MCP Apps는 무슨 기술이야?", app / "src")))
    text = out["hookSpecificOutput"]["additionalContext"]
    assert out["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    assert "「MCP Apps」를 이 프로젝트의 모름으로 남길까요?" in text and "맨 끝에 한 줄로" in text
    [row] = signal_log.read(home, "s1")
    assert (row.kind, row.ask, row.rules, row.project) == (JUDGED, True, ["A1"], str(app.resolve()))
    assert row.prompt_hash == signal_log.fingerprint("MCP Apps는 무슨 기술이야?")


def test_outside_project_says_learning_list_and_no_signal_says_nothing(
    setup: tuple[Path, Path], tmp_path: Path
) -> None:
    home, _ = setup
    out = json.loads(_run(home, _prompt("양자화가 뭐야", tmp_path)))
    assert "「양자화」를 학습 목록에 남길까요?" in out["hookSpecificOutput"]["additionalContext"]
    assert _run(home, _prompt("오늘 날씨 좋다", tmp_path)) == ""
    assert [r.ask for r in signal_log.read(home, "s1")] == [True, False]


def test_decline_and_missed_report_are_recorded(setup: tuple[Path, Path]) -> None:
    """물은 뒤 "아니" → 거절 기록, 신호 없던 문장 뒤 "왜 안 물어봐?" → 놓침 기록 · 다음엔 잡힘."""
    home, app = setup
    _run(home, _prompt("MoE가 뭐야", app))
    signal_log.record(home, Signal(signal_log.read(home)[0].at, "s1", ASKED, ["MoE"]))
    assert _run(home, _prompt("아니 괜찮아", app)) == ""
    assert signal_log.read(home, "s1")[-1].kind == DECLINED
    quiet = "Rust 소유권 정리 좀"
    assert _run(home, _prompt(quiet, app, "s2")) == ""
    assert _run(home, _prompt("왜 안 물어봐?", app, "s2")) != ""
    kinds = [r.kind for r in signal_log.read(home, "s2")]
    assert kinds == [JUDGED, MISSED, JUDGED]
    assert _run(home, _prompt(quiet, app, "s3")) != ""  # 놓친 문장은 이제 잡힌다


def test_failures_are_silent(setup: tuple[Path, Path], tmp_path: Path) -> None:
    """깨진 입력 · 깨진 색인 · 쓸 수 없는 기록 폴더여도 출력 없이 0."""
    home, app = setup
    assert _run(home, "not json") == ""
    assert _run(home, "[1, 2]") == ""
    (home / "index" / "obsidian.json").write_text("{broken", encoding="utf-8")
    assert _run(home, _prompt("MoE가 뭐야", app)) == ""
    bad = tmp_path / "not-a-folder"
    bad.write_text("x", encoding="utf-8")  # 기록 폴더 자리에 파일 → 쓰기 실패
    assert _run(bad, _prompt("MoE가 뭐야", app)) == ""


def test_prompt_hook_is_fast_with_a_big_index(setup: tuple[Path, Path]) -> None:
    """볼트 용어 3000개 · 기록 2000줄이어도 1초 안."""
    home, app = setup
    f = home / "index" / "obsidian.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    for i in range(1000):
        data["entries"][f"n{i}.md"] = {"note": {"title": f"개념 {i}", "aliases": [f"alias{i}"],
                                                "links": [f"링크 {i}"]}}  # fmt: skip
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for i in range(2000):
        signal_log.record(home, Signal(signal_log.read(home)[0].at if i else _now(), f"x{i}",
                                       JUDGED, [f"개념 {i}"], True))  # fmt: skip
    t = time.perf_counter()
    _run(home, _prompt("KV 캐시가 뭐야", app))
    assert time.perf_counter() - t < 1.0


def _now() -> Any:
    from datetime import datetime

    return datetime(2026, 12, 20, 10)


# --- 끝내기 훅 ---------------------------------------------------------------


def _stop(home: Path, message: str, session: str = "s1", active: bool = False) -> str:
    out = io.StringIO()
    payload = {"hook_event_name": "Stop", "session_id": session, "last_assistant_message": message,
               "stop_hook_active": active}  # fmt: skip
    assert hooks.run("stop", io.StringIO(json.dumps(payload, ensure_ascii=False)), out, home) == 0
    return out.getvalue()


def test_stop_blocks_once_when_question_is_missing(setup: tuple[Path, Path]) -> None:
    """묻기 판정 뒤 답에 질문이 없으면 한 번만 막아 다시 쓰게 한다 (같은 판정에 두 번 막지 않음)."""
    home, app = setup
    _run(home, _prompt("MCP Apps는 무슨 기술이야?", app))
    out = json.loads(_stop(home, "MCP Apps는 MCP 위의 화면 확장입니다."))
    assert out["decision"] == "block"
    assert "「MCP Apps」를 이 프로젝트의 모름으로 남길까요?" in out["reason"]
    assert _stop(home, "MCP Apps는 MCP 위의 화면 확장입니다.") == ""  # 같은 판정에 다시 막지 않음
    assert [r.kind for r in signal_log.read(home, "s1")][-1] == REPROMPTED


def test_stop_passes_and_records_asked_when_question_is_there(setup: tuple[Path, Path]) -> None:
    home, app = setup
    _run(home, _prompt("MCP Apps는 무슨 기술이야?", app))
    msg = (
        "MCP Apps는 `postMessage`로 통신합니다.\n\n「MCP Apps」를 이 프로젝트의 모름으로 남길까요?"
    )
    assert _stop(home, msg) == ""
    rows = signal_log.read(home, "s1")
    assert [r.kind for r in rows] == [JUDGED, ANSWERED, ASKED]
    assert rows[1].concepts == ["postMessage", "MCP Apps"] and rows[2].concepts == ["MCP Apps"]
    # 다음 입력에서 같은 개념은 이미 물음 · "그게 무슨 말이야"는 직전 답의 용어로
    assert _run(home, _prompt("MCP Apps가 뭐야", app)) == ""
    again = json.loads(_run(home, _prompt("그게 무슨 말이야?", app)))
    assert "「postMessage」" in again["hookSpecificOutput"]["additionalContext"]


def test_stop_does_nothing_without_a_pending_ask_or_when_already_continuing(
    setup: tuple[Path, Path],
) -> None:
    home, app = setup
    assert _stop(home, "테스트를 돌렸습니다.") == ""
    _run(home, _prompt("MoE가 뭐야", app))
    assert _stop(home, "MoE는 전문가 혼합입니다.", active=True) == ""
    assert REPROMPTED not in [r.kind for r in signal_log.read(home, "s1")]


# --- 모름에 규칙 번호 ------------------------------------------------------------


def test_unknown_left_after_hook_question_keeps_rule(setup: tuple[Path, Path]) -> None:
    """훅이 묻기로 판정한 개념을 남기면 rule이 붙고, 판정 없이 남긴 것은 비어 있다."""
    from brainware.interfaces.dashboard import set_known
    from brainware.status import events

    home, app = setup
    _run(home, _prompt("그 KV 캐시가 뭐야", app))
    set_known(home, "KV 캐시", yes=False, who="mcp", where=app)
    set_known(home, "양자화", yes=False, who="cli", where=app)
    got = {e.what: e.rule for e in events.from_own(home)}
    assert got == {"KV 캐시": "A1", "양자화": ""}
