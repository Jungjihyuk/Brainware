"""세션 종류 판단: 기획의 "세션 종류" 표의 모든 줄."""

from __future__ import annotations

import pytest

from brainware.interfaces.surface import Kind, conversation, kind, unattended

ROWS: list[tuple[str, dict[str, str], bool, Kind]] = [
    ("Desktop Code 탭", {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}, True, Kind.APP),
    ("Desktop Chat 탭 (환경 변수 없음)", {}, True, Kind.APP),
    ("터미널", {"CLAUDE_CODE_ENTRYPOINT": "cli"}, False, Kind.LOCAL),
    (
        "다른 도구가 띄운 터미널 칸",
        {"CLAUDE_CODE_ENTRYPOINT": "cli", "TERM_PROGRAM": "other", "SSH_AUTH_SOCK": "/tmp/a"},
        False,
        Kind.LOCAL,
    ),
    ("Orca 팀장 봇 (화면 안 뜸)", {"CLAUDE_CODE_ENTRYPOINT": "orca"}, False, Kind.LOCAL),
    ("Orca 팀장 봇 (화면 뜸)", {"CLAUDE_CODE_ENTRYPOINT": "orca"}, True, Kind.APP),
    (
        "Orca 작업자",
        {"CLAUDE_CODE_ENTRYPOINT": "orca", "ORCA_TERMINAL_HANDLE": "structworker_1"},
        False,
        Kind.WORKER,
    ),
    (
        "Orca 팀장 칸 (작업자 아님)",
        {"CLAUDE_CODE_ENTRYPOINT": "orca", "ORCA_TERMINAL_HANDLE": "term_1"},
        False,
        Kind.LOCAL,
    ),
    ("SSH", {"CLAUDE_CODE_ENTRYPOINT": "cli", "SSH_CONNECTION": "1 2 3 4"}, False, Kind.REMOTE),
    ("SSH TTY", {"CLAUDE_CODE_ENTRYPOINT": "cli", "SSH_TTY": "/dev/ttys1"}, False, Kind.REMOTE),
    (
        "클라우드",
        {"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_REMOTE": "true"},
        False,
        Kind.REMOTE,
    ),
    ("claude -p", {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, False, Kind.SDK),
    ("SDK", {"CLAUDE_CODE_ENTRYPOINT": "sdk-py"}, False, Kind.SDK),
    ("VS Code", {"CLAUDE_CODE_ENTRYPOINT": "claude-vscode"}, False, Kind.LOCAL),
    ("알 수 없음", {}, False, Kind.UNKNOWN),
    ("모르는 앱", {"CLAUDE_CODE_ENTRYPOINT": "something"}, False, Kind.UNKNOWN),
]


@pytest.mark.parametrize(("name", "env", "apps", "want"), ROWS, ids=[r[0] for r in ROWS])
def test_session_table(name: str, env: dict[str, str], apps: bool, want: Kind) -> None:
    assert kind(env, apps=apps) == want, name


def test_worker_wins_over_remote_and_empty_remote_is_local() -> None:
    env = {"ORCA_TERMINAL_HANDLE": "structworker_9", "SSH_CONNECTION": "x"}
    assert kind(env) == Kind.WORKER
    assert kind({"CLAUDE_CODE_ENTRYPOINT": "cli", "SSH_CONNECTION": " "}) == Kind.LOCAL


@pytest.mark.parametrize(("name", "env", "apps", "want"), ROWS, ids=[r[0] for r in ROWS])
def test_unattended_table(name: str, env: dict[str, str], apps: bool, want: Kind) -> None:
    """답할 사람이 없는 곳은 작업자와 SDK뿐이다 (SSH · 모르는 앱에는 사람이 있다고 본다)."""
    assert unattended(env) == (want in (Kind.WORKER, Kind.SDK)), name


def test_unattended_inside_ssh() -> None:
    env = {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "SSH_CONNECTION": "x"}
    assert kind(env) == Kind.REMOTE and unattended(env)


def test_conversation_key() -> None:
    assert conversation({"CLAUDE_CODE_SESSION_ID": "abc"}) == "abc"
    assert conversation({}) == "process"
