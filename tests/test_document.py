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


# ---- 채팅 안 화면 (MCP Apps): 데이터 · 표는 _meta에만, 저장은 앱 전용 도구 + 표로만 ------


def _session(home: Path, body: Callable[[Any], Awaitable[Any]]) -> Any:
    from mcp import Client

    async def go() -> Any:
        async with Client(build_server(home), mode="legacy") as c:
            return await body(c)

    return asyncio.run(go())


@pytest.fixture
def apps(monkeypatch: pytest.MonkeyPatch) -> None:
    from brainware.interfaces import mcp_server

    monkeypatch.setattr(mcp_server, "client_supports_apps", lambda _ctx: True)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]


def _decide(c: Any, token: str, **kw: str) -> Any:
    args = {"id": "N-001", "token": token, "action": "save", "title": "Checkpointer",
            "body": BODY, "folder": "", **kw}  # fmt: skip
    return c.call_tool("note_decide", args)


def test_app_tool_is_app_only_and_document_shows_screen(world: tuple[Path, Path]) -> None:
    from brainware.interfaces.mcp_server import NOTE_URI

    async def body(c: Any) -> Any:
        return {t.name: t for t in (await c.list_tools()).tools}, await c.read_resource(NOTE_URI)

    tools, res = _session(world[0], body)
    assert tools["note_decide"].meta["ui"]["visibility"] == ["app"]
    assert tools["document"].meta["ui"]["resourceUri"] == NOTE_URI
    assert "note_decide" in res.contents[0].text


def test_in_chat_screen_gets_data_and_token_only_in_meta(
    world: tuple[Path, Path], apps: None, browser: list[str]
) -> None:
    home, vault = world
    from brainware.interfaces.mcp_server import NOTE_META

    async def body(c: Any) -> tuple[Any, Any, Any]:
        r = await c.call_tool("document", ARGS)
        token = r.meta[NOTE_META]["token"]
        bad = await _decide(c, "x" * 43)
        ok = await _decide(c, token, title="Checkpointer 정리", folder="LangGraph")
        again = await _decide(c, token)
        return r, (bad, ok, again), token

    r, (bad, ok, again), token = _session(home, body)
    text = "\n".join(x.text for x in r.content)
    assert browser == [] and token not in text and r.structured_content is None
    assert r.meta[NOTE_META]["note"]["id"] == "N-001" and "brainware note N-001" in text
    assert "하지 않았다" in bad.content[0].text
    assert ok.meta[NOTE_META]["outcome"] == "created"
    made = vault / NOTES / "Brainware" / "LangGraph" / "Checkpointer 정리.md"
    assert made.read_bytes() == BODY.encode("utf-8")
    assert notes.drafts(home)["N-001"].surface == "app"
    assert "하지 않았다" in again.content[0].text  # 표는 정해지면 버린다


def test_model_cannot_save_with_app_tool(world: tuple[Path, Path], browser: list[str]) -> None:
    """MCP Apps가 없는 앱(터미널)에서 앱 전용 도구를 불러도, 표를 알아도 저장하지 않는다."""
    home, vault = world

    async def body(c: Any) -> Any:
        await c.call_tool("document", ARGS)
        return await _decide(c, "")

    r = _session(home, body)
    assert "하지 않았다" in r.content[0].text
    assert not (vault / NOTE).exists() and notes.drafts(home)["N-001"].open


def test_in_chat_result_carries_browser_link_without_key(
    world: tuple[Path, Path], apps: None, browser: list[str]
) -> None:
    home, _ = world
    from brainware.interfaces.mcp_server import NOTE_META

    r = _session(home, lambda c: c.call_tool("document", ARGS))
    link = r.meta[NOTE_META]["browser"]
    (srv,) = note_screen._servers.values()  # pyright: ignore[reportPrivateUsage]
    assert link.startswith("http://127.0.0.1:") and "/note/N-001?pass=" in link
    assert srv.key not in link and browser == []  # 브라우저는 사람이 누를 때만 연다
    assert link.split("?pass=", 1)[1] == srv.note_passes["N-001"]
    assert link not in "\n".join(x.text for x in r.content)


TPL_A = "---\ntags:\nstarted: {{date}}\nprogress:\n---\n# {{title}}\n\n## 개념\n\n## 실습\n"


def _two_step_world(home: Path, vault: Path, *, templates: bool) -> None:
    """이웃 노트 3개가 있는 하위 폴더와 (고르면) 보호할 폴더 안의 템플릿 폴더, 색인까지."""
    from brainware import index
    from brainware.config import load_config
    from vault_defaults import PRIVATE

    mcp = vault / NOTES / "Brainware" / "AI"
    mcp.mkdir(parents=True)
    for i, name in enumerate(("MCP 구현 방법", "MCP 도구", "MCP 보안")):
        (mcp / f"{name}.md").write_text(
            f"---\nprogress: {'50% - 진행중' if i else '100% - 완료'}\ntags: [mcp]\n---\n"
            "## 정의\n글\n",
            encoding="utf-8",
        )
    lines = (home / "config.toml").read_text(encoding="utf-8")
    if templates:
        tpl = vault / PRIVATE / "Template"
        tpl.mkdir(parents=True)
        (tpl / "02 실습 학습 노트.md").write_text(TPL_A, encoding="utf-8")
        (tpl / "01 개념 노트.md").write_text("## 핵심\n", encoding="utf-8")
        (tpl / "템플릿 사용 가이드.md").write_text("실습이 있으면 02를 쓴다\n", encoding="utf-8")
        lines = lines.replace("deny = []", f'deny = ["{PRIVATE}"]')
        lines += f'templates = "{PRIVATE}/Template"\n'
    (home / "config.toml").write_text(lines, encoding="utf-8")
    cfg = load_config(home)
    assert cfg.vault is not None
    index.build(home, cfg.vault, (vault,))


def test_first_step_returns_plan_only_and_is_stable(world: tuple[Path, Path]) -> None:
    """본문 없이 부르면 추천 위치 · 템플릿 후보 · 사용 가이드만, 기록 없음, 두 번 같다."""
    home, vault = world
    _two_step_world(home, vault, templates=True)
    args = {"title": "MCP Apps", "concept": "MCP"}
    first = _call(home, args)
    assert first == _call(home, args)
    assert notes.drafts(home) == {}
    assert (
        f"추천 위치: {NOTES}/Brainware/AI — 옆에: 「MCP 구현 방법」 · 「MCP 도구」 · 「MCP 보안」"
        in first
    )
    assert first.index("### 01 개념 노트") < first.index("### 02 실습 학습 노트")
    assert "started: {{date}}" in first and "실습이 있으면 02를 쓴다" in first
    assert "template" in first and "why" in first


def test_second_step_fits_template_and_records_choice(
    world: tuple[Path, Path], browser: list[str]
) -> None:
    home, vault = world
    _two_step_world(home, vault, templates=True)
    body = "---\nprogress: 50% - 진행중\nsource: x\n---\n# {{title}}\n\n## 실습\n해 봄\n"
    args = {"title": "MCP Apps", "concept": "MCP", "body": body,
            "template": "02 실습 학습 노트", "why": "실습이 있어서"}  # fmt: skip
    text = _call(home, args)
    d = notes.drafts(home)["N-001"]
    assert (d.format, d.template, d.template_why) == (
        "template",
        "02 실습 학습 노트",
        "실습이 있어서",
    )
    assert d.suggested == "AI" and len(d.neighbors) == 3
    assert d.choices["progress"] == ("50% - 진행중", "100% - 완료")  # 많은 순
    assert d.body.startswith("---\ntags:\nstarted: {{date}}\nprogress: 50% - 진행중\n---\n")
    assert "템플릿: 02 실습 학습 노트" in text and "뺀 속성: source" in text
    assert browser  # 확인 화면을 열었다


def test_unknown_template_records_nothing(world: tuple[Path, Path]) -> None:
    home, vault = world
    _two_step_world(home, vault, templates=True)
    text = _call(home, {"title": "T", "body": "본문\n", "template": "없는 것"})
    assert notes.drafts(home) == {}
    assert "모르는 템플릿: 없는 것" in text and "01 개념 노트 · 02 실습 학습 노트" in text


def test_without_templates_follows_neighbor_format(
    world: tuple[Path, Path], browser: list[str]
) -> None:
    home, vault = world
    _two_step_world(home, vault, templates=False)
    plan = _call(home, {"title": "MCP Apps", "concept": "MCP"})
    assert "형식: 이웃 노트 3개에서" in plan and "progress (50% - 진행중 · 100% - 완료)" in plan
    assert "쓰지 않는다" in plan and "brainware init" in plan
    text = _call(home, {"title": "MCP Apps", "concept": "MCP", "body": "# MCP Apps\n\n본문\n"})
    d = notes.drafts(home)["N-001"]
    assert d.format == "neighbors" and d.format_n == 3
    assert d.body == "---\nprogress:\ntags:\n---\n본문\n"  # 이웃 키 · 첫 줄 제목 없음
    assert "형식: 이웃 노트 3개에서" in text


def test_in_chat_template_switch_keeps_token_and_records_nothing(
    world: tuple[Path, Path], apps: None, browser: list[str]
) -> None:
    home, vault = world
    _two_step_world(home, vault, templates=True)
    from brainware.interfaces.mcp_server import NOTE_META

    body = "## 개념\n뜻\n"
    args = {"title": "MCP Apps", "body": body, "template": "01 개념 노트", "why": "개념"}

    async def go(c: Any) -> tuple[Any, Any, Any]:
        r = await c.call_tool("document", args)
        token = r.meta[NOTE_META]["token"]
        sw = await _decide(c, token, action="template", template="02 실습 학습 노트", body=body)
        ok = await _decide(c, token, title="MCP Apps", body=sw.meta[NOTE_META]["body"],
                           template="02 실습 학습 노트")  # fmt: skip
        return r, sw, ok

    r, sw, ok = _session(home, go)
    assert r.meta[NOTE_META]["note"]["templates"] == ["01 개념 노트", "02 실습 학습 노트"]
    assert sw.meta[NOTE_META]["outcome"] == "template" and "바꾼 초안" in sw.content[0].text
    assert ok.meta[NOTE_META]["outcome"] == "created"
    assert notes.drafts(home)["N-001"].template == "02 실습 학습 노트"
