"""W-003 AC-1 ~ AC-4 · AC-8: MCP `document` — 초안은 기록에만, 사람에게 뜬 창에서만 만든다."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import mcp_types as types
import pytest

from brainware.interfaces.mcp_server import build_server
from brainware.workflows import notes

BODY = "# Checkpointer\n\n그래프 상태를 단계마다 저장한다.\n"
NOTE = Path("2. Study") / "Brainware" / "Checkpointer.md"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    monkeypatch.setenv("HOME", str(tmp_path / "user"))  # 실제 ~/.claude 설정을 읽지 않게
    monkeypatch.chdir(tmp_path)
    vault = tmp_path / "vault"
    (vault / "2. Study" / "Brainware").mkdir(parents=True)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["2. Study"]\ndeny = []\n'
        'write_dir = "2. Study/Brainware"\n',
        encoding="utf-8",
    )
    return home, vault


def _call(
    home: Path, answers: list[dict[str, Any] | None] | None, args: dict[str, Any]
) -> tuple[str, list[str]]:
    """answers가 None이면 창을 못 띄우는 앱. 리스트면 창마다 그 답 (None = 닫기)."""
    from mcp import Client

    asked: list[str] = []
    queue = list(answers or [])

    async def on_elicit(context: Any, params: Any) -> types.ElicitResult:
        asked.append(params.message)
        content = queue.pop(0)
        if content is None:
            return types.ElicitResult(action="cancel")
        return types.ElicitResult(action="accept", content=content)

    async def go(body: Callable[[Any], Awaitable[Any]]) -> Any:
        kw: dict[str, Any] = {"mode": "legacy"}
        if answers is not None:
            kw["elicitation_callback"] = on_elicit
        async with Client(build_server(home), **kw) as c:
            return await body(c)

    res = asyncio.run(go(lambda c: c.call_tool("document", args)))
    return "\n".join(getattr(x, "text", "") for x in res.content), asked


ARGS = {"title": "Checkpointer", "body": BODY, "concept": "LangGraph"}


def test_approved_in_window_creates_note(world: tuple[Path, Path]) -> None:
    home, vault = world
    text, asked = _call(home, [{"make": True}], ARGS)
    assert (vault / NOTE).read_bytes() == BODY.encode("utf-8")
    assert "만들었다" in text and str(NOTE.as_posix()) in text
    assert len(asked) == 1 and NOTE.as_posix() in asked[0] and "그래프 상태를" in asked[0]
    d = notes.created(home)[0]
    assert d.surface == "mcp" and d.path == NOTE.as_posix()


@pytest.mark.parametrize("answer", [{"make": False}, None])
def test_declined_or_closed_creates_nothing(
    world: tuple[Path, Path], answer: dict[str, Any] | None
) -> None:
    home, vault = world
    text, _ = _call(home, [answer], ARGS)
    assert not (vault / NOTE).exists()
    assert "만들지 않기로" in text
    assert notes.drafts(home)["N-001"].status == notes.DECLINED


def test_no_window_means_terminal(world: tuple[Path, Path]) -> None:
    home, vault = world
    text, asked = _call(home, None, ARGS)
    assert not (vault / NOTE).exists() and asked == []
    assert "brainware note N-001" in text
    assert notes.drafts(home)["N-001"].status == notes.PROPOSED


def test_ai_cannot_approve_by_argument(world: tuple[Path, Path]) -> None:
    home, vault = world
    from mcp import Client

    async def go() -> Any:
        async with Client(build_server(home)) as c:
            return await c.call_tool("document", {**ARGS, "make": True, "approve": True})

    asyncio.run(go())
    assert not (vault / NOTE).exists()


def test_elicitation_hook_means_terminal(world: tuple[Path, Path], tmp_path: Path) -> None:
    home, vault = world
    claude = tmp_path / "user" / ".claude"
    claude.mkdir(parents=True)
    hooks = {"hooks": {"Elicitation": [{"hooks": [{"type": "command", "command": "echo"}]}]}}
    (claude / "settings.json").write_text(json.dumps(hooks), encoding="utf-8")
    text, asked = _call(home, [{"make": True}], ARGS)
    assert asked == [] and not (vault / NOTE).exists()
    assert "hook" in text and "brainware note N-001" in text


def test_existing_file_not_overwritten(world: tuple[Path, Path]) -> None:
    home, vault = world
    (vault / NOTE).write_bytes(b"mine")
    text, _ = _call(home, [{"make": True}], ARGS)
    assert (vault / NOTE).read_bytes() == b"mine"
    assert "같은 이름" in text


def test_no_write_dir_is_off(world: tuple[Path, Path]) -> None:
    home, vault = world
    cfg = home / "config.toml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8").replace('write_dir = "2. Study/Brainware"\n', "")
    )
    text, asked = _call(home, [{"make": True}], ARGS)
    assert asked == [] and not (vault / NOTE).exists()
    assert "꺼져" in text and notes.drafts(home)["N-001"].status == notes.PROPOSED
