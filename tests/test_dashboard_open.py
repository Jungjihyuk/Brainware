"""화면 대시보드를 서버가 직접 열기: 세션 종류 · 설정 · 입력 창 답 · 한 대화에 한 번 · 열기 실패.

- 열기는 바꿔 끼운 여는 함수의 호출 횟수로 센다 (진짜 브라우저는 conftest가 막는다)
- 화면을 그리지 못하는 세션의 결과 글: 맨 앞은 "(AI에게) 이미 처리했다", 맨 끝은 🖼 한 줄
- 결과 글에 다른 도구 이름 · 슬래시 명령 이름이 없다
"""

# ruff: noqa: F811 — 픽스처 home을 test_dashboard에서 가져와 같은 이름의 인자로 받는다
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import mcp_types as types
import pytest

from brainware.config import load_config
from brainware.interfaces import dashboard_open, mcp_server, note_screen
from brainware.interfaces.mcp_server import build_server
from test_dashboard import home  # noqa: F401  # pyright: ignore[reportUnusedImport] — 픽스처

LOCAL = {"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_SESSION_ID": "s-1"}
OTHER_TOOLS = ("Hide", "hide ", "ADE", "/mcp__", "open <", "xdg-open")


class Browser:
    def __init__(self, ok: bool = True) -> None:
        self.urls: list[str] = []
        self.ok = ok

    def __call__(self, url: str) -> bool:
        self.urls.append(url)
        return self.ok


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch) -> Browser:
    b = Browser()
    monkeypatch.setattr(note_screen, "open_browser", b)
    return b


def _env(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> None:
    for k, v in env.items():
        monkeypatch.setenv(k, v)


PROTOCOL = {"mode": "legacy"}


@pytest.fixture(autouse=True, params=["legacy", "auto"], ids=["옛 프로토콜", "2026-07-28"])
def _protocol(request: pytest.FixtureRequest) -> None:
    """모든 시험을 두 프로토콜로: 옛 판은 도구 실행 중 창 요청, 2026-07-28은 "입력이 필요하다"
    결과 뒤 앱이 답을 들고 다시 부른다 (Claude Code 2.1.352는 2026-07-28로 붙는다)."""
    PROTOCOL["mode"] = request.param


def _calls(
    home: Path,
    calls: list[dict[str, Any]],
    answers: list[dict[str, Any] | None] | None = None,
) -> tuple[list[str], list[str]]:
    """한 서버(= 한 MCP 연결)에서 dashboard를 차례로 부른다 → (결과 글들, 띄운 창 글들).

    answers가 None이면 창을 띄울 수 없는 앱. 항목이 None이면 그 창을 닫는다.
    """
    from mcp import Client

    asked: list[str] = []
    queue = list(answers or [])

    async def on_elicit(context: Any, params: Any) -> types.ElicitResult:
        asked.append(params.message)
        content = queue.pop(0)
        if content is None:
            return types.ElicitResult(action="cancel")
        return types.ElicitResult(action="accept", content=content)

    async def go() -> list[str]:
        kw: dict[str, Any] = {"mode": PROTOCOL["mode"]}
        if answers is not None:
            kw["elicitation_callback"] = on_elicit
        out: list[str] = []
        async with Client(build_server(home), **kw) as c:
            for args in calls:
                res = await c.call_tool("dashboard", args)
                out.append("\n".join(getattr(x, "text", "") for x in res.content))
        return out

    return asyncio.run(go()), asked


def _last(text: str) -> str:
    return text.rstrip().splitlines()[-1]


def _clean(text: str) -> None:
    assert not [w for w in OTHER_TOOLS if w in text], text


def test_local_ask_once_then_already(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """처음 한 번 묻고 '이번만'이면 연다. 같은 대화에서 다시 부르면 묻지도 열지도 않는다."""
    _env(monkeypatch, LOCAL)
    (first, again), asked = _calls(home, [{}, {}], [{"choice": "once"}])
    assert asked == [dashboard_open.ASK_MESSAGE]
    assert browser.urls == [(home / "dashboard.html").as_uri()]
    assert first.startswith(dashboard_open.LEAD) and _last(first) == dashboard_open.OPENED
    assert _last(again) == dashboard_open.ALREADY and str(home) not in again
    assert load_config(home).dashboard_open == "ask"  # 이번만은 설정을 바꾸지 않는다
    _clean(first + again)
    # 새 대화(새 연결)에서는 다시 묻는다
    _, asked2 = _calls(home, [{}], [{"choice": "once"}])
    assert len(asked2) == 1 and len(browser.urls) == 2


def test_always_saves_and_opens_next_time_without_asking(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    _env(monkeypatch, LOCAL)
    (text,), asked = _calls(home, [{}], [{"choice": "always"}])
    assert len(asked) == 1 and _last(text) == dashboard_open.OPENED
    assert load_config(home).dashboard_open == "always"
    (text2,), asked2 = _calls(home, [{}], [])
    assert asked2 == [] and _last(text2) == dashboard_open.OPENED and len(browser.urls) == 2


def test_never_saves_and_stays_closed(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    _env(monkeypatch, LOCAL)
    (text, again), asked = _calls(home, [{}, {}], [{"choice": "never"}])
    assert len(asked) == 1 and browser.urls == []
    assert _last(text) == dashboard_open.NOT_OPENED == _last(again)
    assert text.startswith(dashboard_open.LEAD) and str(home) not in text
    assert load_config(home).dashboard_open == "never"
    (text2,), asked2 = _calls(home, [{}], [])
    assert asked2 == [] and browser.urls == [] and _last(text2) == dashboard_open.NOT_OPENED
    _clean(text + text2)


@pytest.mark.parametrize("answers", [None, [None]], ids=["창 없음", "창 닫음"])
def test_no_window_or_closed_window_opens_nothing(
    home: Path,
    browser: Browser,
    monkeypatch: pytest.MonkeyPatch,
    answers: list[dict[str, Any] | None] | None,
) -> None:
    _env(monkeypatch, LOCAL)
    (text, again), asked = _calls(home, [{}, {}], answers)
    assert browser.urls == [] and len(asked) <= 1  # 같은 대화에서 다시 묻지 않는다
    assert _last(text) == dashboard_open.NOT_OPENED == _last(again)
    assert load_config(home).dashboard_open == "ask"


def test_open_failure_says_so_with_path(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _env(monkeypatch, LOCAL)
    b = Browser(ok=False)
    monkeypatch.setattr(note_screen, "open_browser", b)
    (text,), _ = _calls(home, [{}], [{"choice": "once"}])
    assert len(b.urls) == 1
    assert _last(text) == dashboard_open.FAILED.format(path=home / "dashboard.html")
    _clean(text)


def test_slow_browser_does_not_hang(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _env(monkeypatch, LOCAL)
    monkeypatch.setattr(dashboard_open, "OPEN_TIMEOUT", 0.2)

    def slow(url: str) -> bool:
        time.sleep(1)
        return True

    monkeypatch.setattr(note_screen, "open_browser", slow)
    started = time.monotonic()
    (text,), _ = _calls(home, [{}], [{"choice": "once"}])
    assert time.monotonic() - started < 1 + 0.9  # 기다림은 시간 제한 + 남은 스레드 정리뿐
    assert _last(text).startswith("🖼 화면 대시보드를 열지 못했습니다")


@pytest.mark.parametrize(
    "env",
    [
        {"CLAUDE_CODE_ENTRYPOINT": "orca", "ORCA_TERMINAL_HANDLE": "structworker_7"},
        {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"},
    ],
    ids=["Orca 작업자", "claude -p"],
)
def test_worker_and_sdk_have_no_screen_lines(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch, env: dict[str, str]
) -> None:
    _env(monkeypatch, env)
    (text,), asked = _calls(home, [{}], [])
    assert asked == [] and browser.urls == []
    assert "🖼" not in text and str(home) not in text and "(AI에게) 화면" not in text


def test_remote_never_opens(home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    _env(monkeypatch, {**LOCAL, "SSH_CONNECTION": "10.0.0.1 1 10.0.0.2 22"})
    (home / "config.toml").write_text(
        (home / "config.toml").read_text("utf-8") + '\n[dashboard]\nopen = "always"\n', "utf-8"
    )
    (text,), asked = _calls(home, [{}], [])
    assert asked == [] and browser.urls == []
    assert _last(text) == dashboard_open.REMOTE.format(path=home / "dashboard.html")
    _clean(text)


def test_unknown_session_does_not_open(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    (text,), asked = _calls(home, [{}], [])
    assert asked == [] and browser.urls == [] and _last(text) == dashboard_open.NOT_OPENED


def test_app_shows_in_chat_only(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    _env(monkeypatch, {**LOCAL, "CLAUDE_CODE_ENTRYPOINT": "claude-desktop"})
    monkeypatch.setattr(mcp_server, "client_supports_apps", lambda _ctx: True)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    (text,), asked = _calls(home, [{}], [])
    assert asked == [] and browser.urls == []
    assert "🖼" not in text and str(home) not in text
    assert text.startswith("(사용자 화면에 이 학습 대시보드가 그림으로 떠 있다.")


def test_each_conversation_opens_once(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """같은 서버 프로세스라도 대화 열쇠가 다르면 그 대화에서 처음 한 번 연다."""
    _env(monkeypatch, LOCAL)
    (home / "config.toml").write_text(
        (home / "config.toml").read_text("utf-8") + '\n[dashboard]\nopen = "always"\n', "utf-8"
    )
    from mcp import Client

    async def go() -> list[str]:
        out: list[str] = []
        async with Client(build_server(home)) as c:
            for sid in ("a", "a", "b"):
                monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", sid)
                res = await c.call_tool("dashboard", {})
                out.append(_last("\n".join(getattr(x, "text", "") for x in res.content)))
        return out

    got = asyncio.run(go())
    assert got == [dashboard_open.OPENED, dashboard_open.ALREADY, dashboard_open.OPENED]
    assert len(browser.urls) == 2


# --- 말로 다시 열기: dashboard(open=true) ----------------------------------------


def test_open_true_reopens_without_asking_or_changing_setting(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """열지 않기로 했어도, 이 대화에서 이미 열었어도, 사용자가 말하면 서버가 연다."""
    _env(monkeypatch, LOCAL)
    (shut, said, said_again), asked = _calls(
        home, [{}, {"open": True}, {"open": True}], [{"choice": "never"}]
    )
    assert len(asked) == 1 and _last(shut) == dashboard_open.NOT_OPENED
    assert _last(said) == dashboard_open.OPENED == _last(said_again)
    assert len(browser.urls) == 2 and load_config(home).dashboard_open == "never"
    _clean(said)


def test_open_true_without_brainware_command_on_path(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """플러그인만 깐 사람(PATH에 brainware 명령 없음)도 말로 연다 — 명령을 부르지 않는다."""
    _env(monkeypatch, {**LOCAL, "PATH": "/nonexistent"})
    (text,), asked = _calls(home, [{"open": True}], None)
    assert asked == [] and len(browser.urls) == 1 and _last(text) == dashboard_open.OPENED


@pytest.mark.parametrize(
    ("env", "apps", "want_tail"),
    [
        ({"CLAUDE_CODE_ENTRYPOINT": "cli", "SSH_TTY": "/dev/ttys9"}, False, "remote"),
        ({"CLAUDE_CODE_ENTRYPOINT": "orca", "ORCA_TERMINAL_HANDLE": "structworker_1"}, False, ""),
        ({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, False, ""),
        ({"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}, True, ""),
    ],
    ids=["원격", "작업자", "SDK", "화면이 뜨는 앱"],
)
def test_open_true_respects_sessions_that_must_not_open(
    home: Path,
    browser: Browser,
    monkeypatch: pytest.MonkeyPatch,
    env: dict[str, str],
    apps: bool,
    want_tail: str,
) -> None:
    _env(monkeypatch, env)
    if apps:
        monkeypatch.setattr(mcp_server, "client_supports_apps", lambda _ctx: True)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    (text,), _ = _calls(home, [{"open": True}], [])
    assert browser.urls == []
    if want_tail == "remote":
        assert _last(text) == dashboard_open.REMOTE.format(path=home / "dashboard.html")
    else:
        assert "🖼" not in text


# --- 다른 도구 이름 없음 · 다른 명령으로 열지 말라는 지시 ------------------------------

KINDS: list[tuple[dict[str, str], bool]] = [
    (LOCAL, False),
    ({"CLAUDE_CODE_ENTRYPOINT": "cli", "SSH_CONNECTION": "x"}, False),
    ({"CLAUDE_CODE_ENTRYPOINT": "orca", "ORCA_TERMINAL_HANDLE": "structworker_1"}, False),
    ({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, False),
    ({}, False),
    ({"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}, True),
]


@pytest.mark.parametrize(
    ("env", "apps"), KINDS, ids=["로컬", "원격", "작업자", "SDK", "모름", "앱"]
)
def test_texts_name_no_other_tool(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch, env: dict[str, str], apps: bool
) -> None:
    from mcp import Client

    from brainware.interfaces.mcp_server import INSTRUCTIONS

    _env(monkeypatch, env)
    if apps:
        monkeypatch.setattr(mcp_server, "client_supports_apps", lambda _ctx: True)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]

    async def go() -> tuple[str, str, str]:
        async with Client(build_server(home)) as c:
            res = await c.call_tool("dashboard", {})
            prompt = await c.get_prompt("dashboard", {})
            tools = (await c.list_tools()).tools
            return (
                "\n".join(getattr(x, "text", "") for x in res.content),
                "\n".join(getattr(m.content, "text", "") for m in prompt.messages),
                "\n".join(t.description or "" for t in tools if t.name == "dashboard"),
            )

    result, prompt, desc = asyncio.run(go())
    _clean(result + prompt + desc + INSTRUCTIONS)
    assert "다른 명령 · 도구" in prompt and "다른 명령 · 도구" in INSTRUCTIONS
    stays_quiet = (
        apps
        or env.get("ORCA_TERMINAL_HANDLE")
        or env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-")
    )
    if not stays_quiet:  # 화면을 그리지 못하고 사람이 보는 세션: 다른 명령으로 열지 말라
        assert result.startswith(dashboard_open.LEAD)
        assert "파일을 여는 다른 명령 · 다른 도구를" in result


# --- 터미널 명령 brainware dashboard --open ------------------------------------------


def test_cli_open_ignores_setting(
    home: Path, browser: Browser, capsys: pytest.CaptureFixture[str]
) -> None:
    from brainware.interfaces.cli import main

    (home / "config.toml").write_text(
        (home / "config.toml").read_text("utf-8") + '\n[dashboard]\nopen = "never"\n', "utf-8"
    )
    assert main(["--home", str(home), "dashboard", "--open"]) == 0
    out = capsys.readouterr().out
    assert "따라가나" in out and _last(out) == dashboard_open.OPENED
    assert browser.urls == [(home / "dashboard.html").as_uri()]


def test_cli_open_refuses_remote(
    home: Path,
    browser: Browser,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from brainware.interfaces.cli import main

    monkeypatch.setenv("SSH_CONNECTION", "1 2 3 4")
    assert main(["--home", str(home), "dashboard", "--open"]) == 0
    assert browser.urls == []
    assert _last(capsys.readouterr().out) == dashboard_open.REMOTE.format(
        path=home / "dashboard.html"
    )


def test_cli_open_failure(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from brainware.interfaces.cli import main

    monkeypatch.setattr(note_screen, "open_browser", Browser(ok=False))
    assert main(["--home", str(home), "dashboard", "--open"]) == 0
    assert _last(capsys.readouterr().out).startswith("🖼 화면 대시보드를 열지 못했습니다")


def test_record_calls_neither_ask_nor_open(
    home: Path, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """기록 호출(미루기 · 모름 남기기)은 묻지도 열지도 않는다. 그 뒤 대시보드는 한 번 묻는다."""
    _env(monkeypatch, LOCAL)
    (record, board), asked = _calls(
        home, [{"known": "Checkpoint", "yes": False}, {}], [{"choice": "once"}]
    )
    assert _last(record) == dashboard_open.NOT_OPENED
    assert asked == [dashboard_open.ASK_MESSAGE] and len(browser.urls) == 1
    assert _last(board) == dashboard_open.OPENED
