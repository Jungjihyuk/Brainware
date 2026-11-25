"""상황판 (P12, AC-D1 · AC-A1): 데이터 한 벌을 글 · 파일 · 채팅 화면(MCP Apps)에 똑같이.

- 글과 그림용 데이터에 네 가지(지금 · 따라가나 · 오늘 ≤3 · 언제까지)가 같은 내용으로
- `board.html`은 기록 폴더에만, 바깥 스크립트 · 글꼴 없음, 데이터가 스크립트를 끊지 않음,
  토큰 · 닫힌 범위 없음
- MCP `today`는 글 + `structuredContent.board`, `_meta.ui.resourceUri` = 상황판,
  도구는 다섯 개
- 미룸(이유): 판정은 그대로, 그날까지 오늘 목록에서만 빠지고 마감 옆에 이유가 보인다
- 가짜 어댑터(마크다운 할 일 목록)만으로 상황판이 돈다 (AC-A1)
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from brainware import index, pace
from brainware.config import VaultConfig
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import build_graph
from brainware.secret import Secret
from brainware.surfaces import board
from brainware.surfaces.cli import main
from brainware.surfaces.mcp_server import BOARD_URI, TOOL_NAMES, build_server
from fake_lantern import make_project
from leak import find_leaks
from test_adapters import PLAIN_NOTES, PLAIN_TODO, plain_adapter

FAKE_TOKEN = "ntn_FAKE_TOKEN_board_5e6f7a8b"
TODAY = date(2026, 11, 25)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    files = {
        "2. Study/LangGraph/Checkpoint.md": "# Checkpoint\n## SqliteSaver\n",
        "4. Work/Secret.md": "SECRET-WORK-7f3a [[Checkpoint]]\n",
        "1. Life Canvas/d.md": "SECRET-DIARY-91c2\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    proj = make_project(tmp_path / "proj")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root), (root,))
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n\n[projects]\npaths = ["{proj}"]\n', encoding="utf-8"
    )
    return h


def test_text_and_data_say_the_same(home: Path) -> None:
    b, gaps = board.load(home, TODAY)
    assert b is not None
    text = board.text(b, gaps)
    d = pace.to_dict(b)
    for part in ("🏗 지금:", "따라가나", "오늘", "언제까지", "부족한 곳:"):
        assert part in text
    assert d["pace"]["label"] in text  # type: ignore[index]
    assert len(d["items"]) <= 3  # type: ignore[arg-type]
    for it in d["items"]:  # type: ignore[union-attr]
        assert it["concept"] in text
    for x in d["deadlines"]:  # type: ignore[union-attr]
        assert x["concept"] in text and (x["on"] or "날짜 없음") in text
    # 번호는 본문이 아니라 꼬리표: 이유 줄에 D-NNN이 없다
    assert all(not re.search(r"D-\d{3}", it["reason"]) for it in d["items"])  # type: ignore[union-attr]


def test_html_file_is_safe(home: Path) -> None:
    b, _ = board.load(home, TODAY)
    assert b is not None
    b.today[0].reason = "</script><img src=x onerror=alert(1)> " + FAKE_TOKEN if b.today else ""
    Secret(FAKE_TOKEN)  # 지금 들고 있는 토큰으로 등록 → 파일에 섞이면 가려져야 한다
    path = board.write(home, b)
    assert path == home / "board.html"
    html = path.read_text(encoding="utf-8")
    assert html.count("</script>") == 2  # 데이터가 스크립트를 끊지 못한다
    assert FAKE_TOKEN not in html
    assert not re.search(r"(src|href)=[\"']https?://", html) and "@import" not in html
    assert "innerHTML" not in html
    assert find_leaks(html) == []
    raw = html.split('<script id="board-data" type="application/json">', 1)[1].split("</script>")[0]
    assert json.loads(raw)["project"] == "proj"


def test_template_without_data_waits_for_host() -> None:
    html = board.template()
    assert board.DATA_MARK in html
    assert "ui/initialize" in html and "ui/notifications/tool-result" in html


def test_defer_keeps_verdict_but_hides_from_today(home: Path) -> None:
    on = TODAY + timedelta(days=10)  # 7일 확인 기한이 모두 지남
    before, _ = board.load(home, on)
    assert before is not None and before.today[0].label == "확인할 때"
    target = before.today[0].concept
    with pytest.raises(ValueError):
        board.defer(home, target, "  ", on)
    board.defer(home, target, "일정 때문에 이번 주는 구현 먼저", on + timedelta(days=2))
    after, _ = board.load(home, on)
    assert after is not None
    assert target not in [i.concept for i in after.today]
    assert after.pace.walk == before.pace.walk  # 판정은 그대로
    assert "⏸ 미룸" in after.pace.reason
    x = next(x for x in after.deadlines if x.debt.name == target)
    assert x.deferred is not None and x.deferred.why == "일정 때문에 이번 주는 구현 먼저"
    assert "⏸ 미룸: 일정 때문에" in pace.render(after)
    # 미룬 날이 지나면 다시 오늘에 올라온다
    later, _ = board.load(home, on + timedelta(days=3))
    assert later is not None and target in [i.concept for i in later.today]


def test_cli_today_writes_board_and_defer(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--home", str(home), "today", "--on", "2026-12-05"]) == 0
    out = capsys.readouterr().out
    assert "따라가나" in out and f"🖼 상황판: {home / 'board.html'}" in out
    assert main(["--home", str(home), "defer", "Checkpoint", "--why", "내일 하자"]) == 0
    assert "⏸ 미룸: Checkpoint" in capsys.readouterr().out
    assert main(["--home", str(home), "defer", "Checkpoint", "--why", " "]) == 4


def _run(home: Path, body: Any) -> Any:
    from mcp import Client

    async def go() -> Any:
        async with Client(build_server(home)) as c:
            return await body(c)

    return asyncio.run(go())


def test_mcp_today_carries_board(home: Path) -> None:
    async def body(c: Any) -> tuple[Any, Any, Any]:
        tools = {t.name: t for t in (await c.list_tools()).tools}
        res = await c.call_tool("today", {})
        ui = await c.read_resource(BOARD_URI)
        return tools, res, ui

    tools, res, ui = _run(home, body)
    assert sorted(tools) == sorted(TOOL_NAMES) and len(tools) <= 5
    meta: dict[str, Any] = dict(tools["today"].meta or {})
    ui_meta: dict[str, Any] = meta.get("ui") or {}
    assert ui_meta.get("resourceUri") == BOARD_URI
    text = "\n".join(getattr(x, "text", "") for x in res.content)
    assert "따라가나" in text and "언제까지" in text  # 글만으로도 된다
    # 터미널 같은 앱(MCP Apps 협상 없음)은 글만: 모델이 JSON을 읽지 않게 structuredContent 없음
    assert res.structured_content is None
    meta: dict[str, Any] = dict(res.meta or {})
    data: dict[str, Any] = {"board": meta["brainware/board"]}  # 화면 데이터는 _meta에
    assert data["board"]["project"] == "proj"
    page = ui.contents[0]
    assert "text/html" in page.mime_type and "Brainware 상황판" in page.text
    assert find_leaks(text) == [] and find_leaks(data) == []
    assert (home / "board.html").is_file()


def test_mcp_defer(home: Path) -> None:
    async def body(c: Any) -> Any:
        return await c.call_tool(
            "today", {"defer_concept": "Checkpoint", "defer_why": "오늘은 회의"}
        )

    res = _run(home, body)
    text = "\n".join(getattr(x, "text", "") for x in res.content)
    assert "⏸ 미룸 기록: Checkpoint — 오늘은 회의" in text
    assert board.defers(home)  # 기록에 남았다


def test_fake_adapter_drives_board() -> None:
    """AC-A1: 어느 도구도 아닌 마크다운 할 일 목록만으로 상황판 데이터와 그림이 나온다."""
    docs, proj = plain_adapter(PLAIN_TODO, PLAIN_NOTES)
    g = build_graph(build_concepts(docs, proj.debts), docs, proj.debts)
    b = pace.board(proj, g, [], [], date(2026, 11, 25))
    d = pace.to_dict(b)
    assert d["project"] == "todo" and d["works"]
    assert "따라가나" in pace.render(b)
    assert '"project": "todo"' in board.data_json(b)


def test_prompts_are_slash_commands(home: Path) -> None:
    """MCP 프롬프트 = Claude Code의 /mcp__bw__today 등. 도구 수(5)에는 들지 않는다."""

    async def body(c: Any) -> tuple[list[str], Any, int]:
        names = [p.name for p in (await c.list_prompts()).prompts]
        got = await c.get_prompt("today", {})
        tools = len((await c.list_tools()).tools)
        return names, got, tools

    names, got, tools = _run(home, body)
    assert set(names) == {"today", "review", "defer"} and tools <= 5
    msg = got.messages[0].content
    assert "today" in getattr(msg, "text", "")


def test_apps_host_gets_structured_and_no_repeat(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MCP Apps를 협상한 앱: structuredContent도 주고, 그림을 다시 옮겨 적지 말라는 안내를 앞에."""
    from brainware.surfaces import mcp_server

    def always(ctx: Any) -> bool:
        return True

    monkeypatch.setattr(mcp_server, "client_supports_apps", always)

    async def body(c: Any) -> Any:
        return await c.call_tool("today", {})

    res = _run(home, body)
    text = "\n".join(getattr(x, "text", "") for x in res.content)
    assert text.startswith("(사용자 화면에 이 상황판이 그림으로 떠 있다.")
    sc: dict[str, Any] = dict(res.structured_content or {})
    assert sc["board"]["project"] == "proj"


# --- P13 지나온 길 (AC-E1) ------------------------------------------------------


def test_show_has_trail(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--home", str(home), "show", "Checkpoint"]) == 0
    out = capsys.readouterr().out
    trail = out.split("지나온 길", 1)[1]
    assert "🧠 생김" in trail and "❓ 물음" in trail and "체크포인터 설정하다가" in trail
    assert "  —  " in trail  # 날짜만 아는 것은 시각을 쓰지 않는다
    assert find_leaks(out) == []


def test_board_data_has_timelines(home: Path) -> None:
    b, _ = board.load(home, TODAY)
    assert b is not None
    d = pace.to_dict(b)
    lines: dict[str, Any] = d["timelines"]  # type: ignore[assignment]
    assert "Checkpoint" in lines
    kinds = [e["kind"] for e in lines["Checkpoint"]]
    assert "생김" in kinds and "물음" in kinds
    for e in lines["Checkpoint"]:
        assert set(e) == {"at", "exact", "kind", "icon", "what", "who", "why"}
        assert len(e["what"]) <= 60
    html = board.html(b)
    assert 'id: "trail"' in html and "지나온 길" in html


def test_mcp_show_concept_has_trail(home: Path) -> None:
    async def body(c: Any) -> Any:
        return await c.call_tool("show_concept", {"name": "Checkpoint"})

    res = _run(home, body)
    text = "\n".join(getattr(x, "text", "") for x in res.content)
    assert "지나온 길" in text and "🧠 생김" in text
    assert find_leaks(text) == []


def test_trail_text_is_redacted(home: Path, tmp_path: Path) -> None:
    """사건 글(카드의 물음 줄)에 토큰이 섞여도 show · MCP · 로컬 화면이 쓰는 글에서 가려진다."""
    token = "ntn_FAKE_TOKEN_trail_1a2b3c4d"
    card = next((tmp_path / "proj").rglob("D-001 *.md"))
    card.write_text(
        card.read_text(encoding="utf-8").replace("체크포인터 설정하다가", f"설정하다가 {token}"),
        encoding="utf-8",
    )
    Secret(token)
    text = board.concept_text(home, "Checkpoint")
    assert "지나온 길" in text and token not in text and "설정하다가" in text


# --- P15 주변 지도 ----------------------------------------------------------------


def test_near_map_is_only_the_neighborhood(home: Path) -> None:
    from brainware.adapters import load_graph
    from brainware.graph.show import NEAR_LIMIT, find, neighborhood

    g = load_graph(home)
    c, _ = find(g, "Checkpoint")
    assert c is not None
    m = neighborhood(g, c.key)
    near: list[dict[str, Any]] = m["near"]  # type: ignore[assignment]
    assert m["center"] == "Checkpoint" and len(near) <= NEAR_LIMIT
    assert len(near) == min(m["total"], NEAR_LIMIT)  # type: ignore[call-overload]
    for x in near:
        assert set(x) == {"name", "debt", "doc", "kinds", "strength", "strong", "guess", "why"}
        assert x["kinds"] and all(len(w) <= 90 for w in x["why"])
    b, _ = board.load(home, TODAY)
    assert b is not None and "Checkpoint" in b.maps
    d = pace.to_dict(b)
    assert "Checkpoint" in d["maps"]  # type: ignore[operator]
    html = board.html(b)
    assert "nearMap" in html and "주변 지도" in html
    assert find_leaks(json.dumps(d["maps"], ensure_ascii=False)) == []


def _docs_graph() -> Any:
    from brainware.core.model import Doc
    from brainware.graph.concepts import build_concepts
    from brainware.graph.edges import build_graph

    docs = [Doc(ref="A.md", title="A", source="노트", area="n", tags=["t"],
                links=[f"B{i}" for i in range(15)])]  # fmt: skip
    docs += [Doc(ref=f"B{i}.md", title=f"B{i}", source="노트", area="n") for i in range(15)]
    docs[1].tags = ["t"]  # B0은 A와 🔗 + 🗂 (같은 태그)
    docs.append(Doc(ref="Z.md", title="Z", source="노트", area="n"))  # 아무와도 안 이어짐
    return build_graph(build_concepts(docs), docs)


def test_near_map_exact_neighbors_limit_and_order() -> None:
    from brainware.graph.show import NEAR_LIMIT, find, neighborhood

    g = _docs_graph()
    a, _ = find(g, "A")
    assert a is not None
    m = neighborhood(g, a.key)
    near: list[dict[str, Any]] = m["near"]  # type: ignore[assignment]
    names = [x["name"] for x in near]
    assert m["total"] == 15 and len(near) == NEAR_LIMIT  # 12에서 자른다
    assert names[0] == "B0" and set(names) <= {f"B{i}" for i in range(15)}  # 강한 연결이 먼저
    assert "Z" not in names
    assert near[0]["kinds"] == ["🔗", "🗂"] and near[0]["strong"]  # 늘 선언 순서
    z, _ = find(g, "Z")
    assert z is not None and neighborhood(g, z.key)["near"] == []  # 이웃 0개


def test_near_map_data_is_redacted(tmp_path: Path) -> None:
    token = "ntn_FAKE_TOKEN_near_9f8e7d6c"
    root = tmp_path / "vault"
    (root / "2. Study").mkdir(parents=True)
    (root / "2. Study" / "Checkpoint.md").write_text("# Checkpoint\n", encoding="utf-8")
    (root / "2. Study" / f"{token}.md").write_text("[[Checkpoint]]\n", encoding="utf-8")
    proj = make_project(tmp_path / "proj")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root), (root,))
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n\n[projects]\npaths = ["{proj}"]\n', encoding="utf-8"
    )
    Secret(token)
    b, _ = board.load(h, TODAY)
    assert b is not None
    assert any(token in str(x) for x in b.maps.get("Checkpoint", {}).get("near", []))  # type: ignore[union-attr]
    assert token not in board.data_json(b)
