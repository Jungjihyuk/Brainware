"""MCP `document` — 초안은 기록에만, 저장은 사람이 확인 화면에서 누를 때만."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from brainware.interfaces import note_screen
from brainware.interfaces.mcp_server import build_server
from brainware.workflows import notes
from vault_defaults import NOTES

BODY = "# Checkpointer\n\n그래프 상태를 단계마다 저장한다.\n"
NOTE = Path(NOTES) / "Brainware" / "Checkpointer.md"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    monkeypatch.setenv("HOME", str(tmp_path / "user"))  # 실제 ~/.claude 설정을 읽지 않게
    monkeypatch.chdir(tmp_path)
    vault = tmp_path / "vault"
    (vault / NOTES / "Brainware").mkdir(parents=True)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\ndeny = []\n'
        f'write_dir = "{NOTES}/Brainware"\n',
        encoding="utf-8",
    )
    return home, vault


@pytest.fixture(autouse=True)
def browser(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """브라우저를 실제로 열지 않고 연 주소만 모은다. 켠 로컬 화면은 끝에 닫는다."""
    opened: list[str] = []

    def fake(url: str) -> bool:
        opened.append(url)
        return True

    monkeypatch.setattr(note_screen, "open_browser", fake)
    yield opened
    for srv in note_screen._servers.values():  # pyright: ignore[reportPrivateUsage]
        srv.shutdown()
        srv.server_close()
    note_screen._servers.clear()  # pyright: ignore[reportPrivateUsage]


def _call(home: Path, args: dict[str, Any]) -> str:
    from mcp import Client

    async def go(body: Callable[[Any], Awaitable[Any]]) -> Any:
        async with Client(build_server(home), mode="legacy") as c:
            return await body(c)

    res = asyncio.run(go(lambda c: c.call_tool("document", args)))
    return "\n".join(getattr(x, "text", "") for x in res.content)


ARGS = {"title": "Checkpointer", "body": BODY, "concept": "LangGraph"}


def test_opens_local_screen_without_key_in_result(
    world: tuple[Path, Path], browser: list[str]
) -> None:
    home, vault = world
    text = _call(home, ARGS)
    assert not (vault / NOTE).exists()
    assert notes.drafts(home)["N-001"].status == notes.PROPOSED
    (url,) = browser
    assert url.startswith("http://127.0.0.1:") and "/note/N-001?key=" in url
    key = url.split("?key=", 1)[1]
    assert key not in text and "key=" not in text
    assert url.split("?", 1)[0] in text and "brainware note N-001" in text
    assert "AI는 저장할 수 없다" in text


def test_ai_cannot_approve_by_argument(world: tuple[Path, Path]) -> None:
    home, vault = world
    _call(home, {**ARGS, "make": True, "approve": True})
    assert not (vault / NOTE).exists()
    assert notes.drafts(home)["N-001"].status == notes.PROPOSED


def test_elicitation_hook_does_not_matter(
    world: tuple[Path, Path], tmp_path: Path, browser: list[str]
) -> None:
    home, vault = world
    claude = tmp_path / "user" / ".claude"
    claude.mkdir(parents=True)
    hooks = {"hooks": {"Elicitation": [{"hooks": [{"type": "command", "command": "echo"}]}]}}
    (claude / "settings.json").write_text(json.dumps(hooks), encoding="utf-8")
    text = _call(home, ARGS)
    assert len(browser) == 1 and "확인 화면을 열었다" in text
    assert not (vault / NOTE).exists()


def test_browser_not_opened_says_so(
    world: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    home, _ = world
    monkeypatch.setattr(note_screen, "open_browser", lambda _url: False)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    text = _call(home, ARGS)
    assert "열지 못했다" in text and "brainware note N-001" in text


def test_no_write_dir_is_off(world: tuple[Path, Path], browser: list[str]) -> None:
    home, vault = world
    cfg = home / "config.toml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8").replace(f'write_dir = "{NOTES}/Brainware"\n', "")
    )
    text = _call(home, ARGS)
    assert browser == [] and not (vault / NOTE).exists()
    assert "꺼져" in text and notes.drafts(home)["N-001"].status == notes.PROPOSED
