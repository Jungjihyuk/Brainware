"""Claude Code 훅: 입구 게이트 · 지시문 · 기록 · 실패해도 조용히 · 속도."""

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
from brainware.status import signal_log, signal_rules
from brainware.status.signal_log import ASKED, DECLINED, GATE, MISSED, Signal
from vault_defaults import ALLOW, DENY, NOTES, TOML


@pytest.fixture(autouse=True)
def human_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """기본은 터미널에서 사람이 띄운 세션."""
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "cli")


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


def _context(out: str) -> str:
    return json.loads(out)["hookSpecificOutput"]["additionalContext"]


def test_human_prompt_in_project_gets_fixed_directive(setup: tuple[Path, Path]) -> None:
    """등록 프로젝트 안의 사람 말 → 고정 지시문. 코드가 뽑은 개념 이름은 없다."""
    home, app = setup
    out = _run(home, _prompt("MCP Apps는 무슨 기술이야?", app / "src"))
    assert json.loads(out)["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    assert _context(out) == signal_rules.DIRECTIVE
    assert "「MCP Apps」" not in _context(out)
    [row] = signal_log.read(home, "s1")
    assert (row.kind, row.ask, row.project, row.prompt_hash) == (GATE, True, str(app.resolve()), "")


AGENT_MAIL = (
    "──── From: ORCA_SESSION_ID:5E90 (orca_session_id:5e90) (status) ────\n"
    "Subject: 확인\nKV 캐시가 뭐야?\n[Agent mail. Status never wakes]"
)


def test_agent_mail_and_task_notification_stop_at_gate(setup: tuple[Path, Path]) -> None:
    """기계 표지로 시작하는 입력 → 출력 없음, 기록에는 멈춘 이유만."""
    home, app = setup
    assert _run(home, _prompt(AGENT_MAIL, app)) == ""
    assert _run(home, _prompt("<task-notification>done</task-notification>", app)) == ""
    rows = signal_log.read(home, "s1")
    assert [(r.kind, r.ask, r.reason, r.concepts, r.prompt_hash) for r in rows] == [
        (GATE, False, signal_rules.REASON_MACHINE, [], "")
    ] * 2


def test_long_paste_says_nothing(setup: tuple[Path, Path]) -> None:
    home, app = setup
    assert _run(home, _prompt("로그\n" * 20 + "이거 뭐야?", app)) == ""
    assert _run(home, _prompt("가" * 501, app)) == ""
    assert {r.reason for r in signal_log.read(home)} == {signal_rules.REASON_LONG}


@pytest.mark.parametrize("entry", ["orca", "sdk-cli", "sdk-py", ""])
def test_sessions_people_do_not_watch_say_and_record_nothing(
    setup: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    """Orca · SDK 등 사람이 보지 않는 세션 → 출력 · 기록 없음."""
    home, app = setup
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", entry)
    assert _run(home, _prompt("MoE가 뭐야", app)) == ""
    assert signal_log.read(home) == []


def test_desktop_code_tab_is_a_human_session(
    setup: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    home, app = setup
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "claude-desktop")
    assert _context(_run(home, _prompt("MoE가 뭐야", app))) == signal_rules.DIRECTIVE


def test_outside_registered_projects_says_and_records_nothing(
    setup: tuple[Path, Path], tmp_path: Path
) -> None:
    home, _ = setup
    assert _run(home, _prompt("양자화가 뭐야", tmp_path)) == ""
    assert signal_log.read(home) == []


FALSE_POSITIVES = [
    "봇이라는건 터미널로 켜서 요청하는거지?",
    "무슨 일이 있었던 거야",
    "설계 다시 보여 줘",
    "작",
    "고칠 곳 정리해 줘",
    "...",
    "MCP",
    "Command 목록이 떴네",
]
FRAGMENTS = ["봇이라는건", "터미널로 켜서 요청하는거", "무슨", "설계", "작", "고칠 곳", "...",
             "MCP", "Command"]  # fmt: skip


def test_false_positive_inputs_never_become_concepts(setup: tuple[Path, Path]) -> None:
    """예전에 잘못 뽑던 조각이 든 입력 → 지시문에 그 조각이 물을 개념으로 들어가지 않는다."""
    home, app = setup
    for i, prompt in enumerate(FALSE_POSITIVES):
        text = _context(_run(home, _prompt(prompt, app, f"s{i}")))
        assert not [f for f in FRAGMENTS if f"「{f}」" in text], prompt


def test_decline_after_question_is_kept_across_sessions(setup: tuple[Path, Path]) -> None:
    """물은 뒤 "아니" → 거절 기록 · 지시 없음. 다른 세션의 지시문 거절 목록에 그 개념이 있다."""
    home, app = setup
    _run(home, _prompt("MoE가 뭐야", app))
    signal_log.record(home, Signal(signal_log.read(home)[0].at, "s1", ASKED, ["MoE"]))
    assert _run(home, _prompt("아니 괜찮아", app)) == ""
    assert signal_log.read(home, "s1")[-1].kind == DECLINED
    assert _run(home, _prompt("아니 이건 뭐야", app, "s2")) != ""  # 묻지 않았으면 거절이 아님
    text = _context(_run(home, _prompt("양자화는 뭐야", app, "s3")))
    assert "묻지 않을 개념 — 거절함: 「MoE」" in text


def test_asked_and_known_are_listed(setup: tuple[Path, Path]) -> None:
    """이 세션에서 이미 물은 개념 · 이미 앎으로 남긴 개념이 목록에 붙는다."""
    from brainware.interfaces.dashboard import set_known

    home, app = setup
    set_known(home, "양자화", yes=True, who="cli")
    _run(home, _prompt("MoE가 뭐야", app))
    signal_log.record(home, Signal(signal_log.read(home)[0].at, "s1", ASKED, ["MoE"]))
    text = _context(_run(home, _prompt("KV 캐시는?", app)))
    assert "이미 앎: 「양자화」" in text and "이 대화에서 이미 물음: 「MoE」" in text


def test_missed_report_is_recorded_and_still_gets_directive(setup: tuple[Path, Path]) -> None:
    home, app = setup
    assert _context(_run(home, _prompt("왜 안 물어봐?", app))) == signal_rules.DIRECTIVE
    assert [r.kind for r in signal_log.read(home, "s1")] == [MISSED, GATE]


def test_failures_are_silent(setup: tuple[Path, Path], tmp_path: Path) -> None:
    """깨진 입력 · 쓸 수 없는 기록 폴더여도 출력 없이 0."""
    home, app = setup
    assert _run(home, "not json") == ""
    assert _run(home, "[1, 2]") == ""
    bad = tmp_path / "not-a-folder"
    bad.write_text("x", encoding="utf-8")  # 기록 폴더 자리에 파일 → 쓰기 실패
    assert _run(bad, _prompt("MoE가 뭐야", app)) == ""


def test_prompt_hook_is_fast_with_a_long_log(setup: tuple[Path, Path]) -> None:
    """기록 2000줄이어도 1초 안."""
    home, app = setup
    for i in range(2000):
        signal_log.record(
            home, Signal(_now(), f"x{i}", DECLINED if i % 2 else ASKED, [f"개념 {i}"])
        )
    t = time.perf_counter()
    _run(home, _prompt("KV 캐시가 뭐야", app))
    assert time.perf_counter() - t < 1.0


def _now() -> Any:
    from datetime import datetime

    return datetime(2026, 12, 20, 10)


# --- 끝내기 훅 ---------------------------------------------------------------


def _stop(home: Path, message: str, cwd: Path, session: str = "s1", active: bool = False) -> str:
    out = io.StringIO()
    payload = {"hook_event_name": "Stop", "session_id": session, "last_assistant_message": message,
               "stop_hook_active": active, "cwd": str(cwd)}  # fmt: skip
    assert hooks.run("stop", io.StringIO(json.dumps(payload, ensure_ascii=False)), out, home) == 0
    return out.getvalue()


ASK = "MCP Apps는 `postMessage`로 통신합니다.\n\n「MCP Apps」를 이 프로젝트의 모름으로 남길까요?"


def test_stop_never_blocks_and_records_every_question(setup: tuple[Path, Path]) -> None:
    """질문이 없는 답 · 다시 쓰는 중인 답 모두 막지 않고, "남길까요?" 줄이 있으면 늘 물음으로."""
    home, app = setup
    _run(home, _prompt("MCP Apps는 무슨 기술이야?", app))
    assert _stop(home, "MCP Apps는 MCP 위의 화면 확장입니다.", app) == ""
    assert _stop(home, ASK, app, active=True) == ""
    assert _stop(home, ASK, app) == ""
    rows = signal_log.read(home, "s1")
    assert [(r.kind, r.concepts) for r in rows] == [
        (GATE, []), (ASKED, ["MCP Apps"]), (ASKED, ["MCP Apps"])
    ]  # fmt: skip
    assert rows[1].project == str(app.resolve())
    assert "이미 물음: 「MCP Apps」" in _context(_run(home, _prompt("그게 무슨 말이야?", app)))


def test_stop_does_nothing_outside_projects_or_sessions_people_do_not_watch(
    setup: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home, app = setup
    assert _stop(home, ASK, tmp_path) == ""
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "orca")
    assert _stop(home, ASK, app) == ""
    assert signal_log.read(home) == []


# --- 상태 한 줄 ---------------------------------------------------------------


def test_status_shows_last_week_counts(setup: tuple[Path, Path], tmp_path: Path) -> None:
    """최근 7일의 게이트 지남 · 물음 · 비율 · 멈춤 · 거절이 한 줄로."""
    home, app = setup
    for i in range(4):
        _run(home, _prompt(f"개념 {i}은 뭐야?", app, f"s{i}"))
    _run(home, _prompt("가" * 600, app))
    _stop(home, ASK, app, "s0")
    _run(home, _prompt("아니", app, "s0"))
    out = hooks.status(home, tmp_path / ".claude" / "settings.json")
    assert "최근 7일: 게이트 지남 4 · 물음 1 (25%) · 멈춤 1 (너무 김 1) · 거절 1" in out


# --- 모름에 규칙 번호 ------------------------------------------------------------


def test_unknown_left_after_hook_question_keeps_rule(setup: tuple[Path, Path]) -> None:
    """훅 지시 뒤 물은 개념을 남기면 rule이 hook, 묻지 않고 남긴 것은 비어 있다."""
    from brainware.interfaces.dashboard import set_known
    from brainware.status import events

    home, app = setup
    _run(home, _prompt("그 KV 캐시가 뭐야", app))
    _stop(home, "KV 캐시는 …\n\n「KV 캐시」를 이 프로젝트의 모름으로 남길까요?", app)
    set_known(home, "KV 캐시", yes=False, who="mcp", where=app)
    set_known(home, "양자화", yes=False, who="cli", where=app)
    got = {e.what: e.rule for e in events.from_own(home)}
    assert got == {"KV 캐시": "hook", "양자화": ""}
