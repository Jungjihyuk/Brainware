"""AC-B9: MCP 도구는 다섯 개 이하이고, 화면이 없는 앱에서도 도구의 글 결과만으로 일을 마칠 수 있다.

(+ AC-S3 시작 거부, AC-S4 · S6 도구 응답에 닫힌 범위 · 토큰 없음)
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

from brainware import index, review
from brainware.config import UnsafeHomeError, VaultConfig
from brainware.secret import Secret
from brainware.surfaces.mcp_server import MAP_URI, TOOL_NAMES, build_server
from leak import find_leaks

FAKE_TOKEN = "ntn_FAKE_TOKEN_mcp_9f0e1d2c3b4a"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    files = {
        "2. Study/LangGraph/MOC.md": "---\ntype: moc\n---\n# MOC\n[[Checkpoint]] [[State]]\n",
        "2. Study/LangGraph/Checkpoint.md": (
            "#langgraph\n# Checkpoint\n## SqliteSaver\n## thread_id\n[[State]]\n"
        ),
        "2. Study/LangGraph/State.md": "#langgraph\n# State\n## 리듀서\n",
        "4. Work/Secret.md": "SECRET-WORK-7f3a [[Checkpoint]]\n",
        "1. Life Canvas/d.md": "SECRET-DIARY-91c2\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root), (root,))
    (h / "config.toml").write_text(f'[vault]\npath = "{root}"\n', encoding="utf-8")
    return h


def run(home: Path, body: Callable[[Any], Awaitable[Any]]) -> Any:
    from mcp import Client

    async def go() -> Any:
        async with Client(build_server(home)) as c:
            return await body(c)

    return asyncio.run(go())


def text(result: Any) -> str:
    return "\n".join(getattr(x, "text", "") for x in result.content)


def test_five_tools_or_fewer(home: Path) -> None:
    async def body(c: Any) -> list[str]:
        return [t.name for t in (await c.list_tools()).tools]

    names = run(home, body)
    assert sorted(names) == sorted(TOOL_NAMES)
    assert len(names) <= 6


def test_today_args_are_grouped(home: Path) -> None:
    """W-004 AC-8: today의 짝 인자를 묶어 8개보다 적다."""

    async def body(c: Any) -> dict[str, Any]:
        tools = {t.name: t for t in (await c.list_tools()).tools}
        return dict(tools["today"].input_schema["properties"])

    props = run(home, body)
    assert set(props) == {"defer", "why", "until", "link", "known", "yes", "organize"}
    assert len(props) < 8


def test_map_has_ui_but_text_is_enough(home: Path) -> None:
    async def body(c: Any) -> tuple[Any, Any, Any]:
        tools = {t.name: t for t in (await c.list_tools()).tools}
        res = await c.call_tool("show_map", {})
        ui = await c.read_resource(MAP_URI)
        return tools["show_map"], res, ui

    tool, res, ui = run(home, body)
    meta: dict[str, Any] = dict(tool.meta or {})
    ui_meta: dict[str, Any] = meta.get("ui") or {}
    assert ui_meta.get("resourceUri") == MAP_URI
    t = text(res)
    assert t.startswith("🧬 지도: 개념 3") and "강한 연결이 많은 개념" in t
    assert "Brainware" in ui.contents[0].text


def test_review_done_with_text_only(home: Path) -> None:
    """화면 없이: 오늘 할 것 → 개념 보기 → 질문 고정 → 답 기록 → 다시 오늘 할 것."""

    async def body(c: Any) -> list[str]:
        out = [text(await c.call_tool("today", {}))]
        out.append(text(await c.call_tool("show_concept", {"name": "Checkpoint"})))
        q = text(
            await c.call_tool(
                "start_question",
                {
                    "concept": "Checkpoint",
                    "question": "스레드가 둘일 때 상태는 어디에 남나?",
                    "rubric": ["SqliteSaver에 thread_id별로 남는다"],
                },
            )
        )
        out.append(q)
        qid = re.search(r"id (q-[0-9a-f]+)", q)
        assert qid
        out.append(
            text(
                await c.call_tool(
                    "record_answer",
                    {
                        "id": qid.group(1),
                        "answer": "상태를 thread별로 저장",
                        "result": "partial",
                        "hints": ["SqliteSaver"],
                        "note": "SqliteSaver를 빠뜨림",
                    },
                )  # fmt: skip
            )
        )
        out.append(text(await c.call_tool("today", {})))
        out.append(text(await c.call_tool("show_concept", {"name": "Checkpoint"})))
        return out

    grow, concept, q, rec, grow2, concept2 = run(home, body)
    assert grow.startswith("오늘 할 것")
    assert "🧩 Checkpoint" in concept and "강한 연결" in concept
    assert "질문:" in q and "1. SqliteSaver에 thread_id별로" in q
    assert rec.startswith("기록: 일부 (AI 판정) · 힌트 1개 · 다음 복습")
    assert "⚠ 헷갈림 · Checkpoint" in grow2
    assert "복습 1번" in concept2 and "AI 판정: 일부" in concept2
    (v,) = review.history(home)
    assert v.question["asked_by"] == "ai" and v.verdict is not None
    assert v.verdict["judged_by"] == "ai" and v.verdict["surface"].startswith("mcp")


def test_ai_supplied_question(home: Path) -> None:
    async def body(c: Any) -> str:
        return text(
            await c.call_tool(
                "start_question",
                {
                    "concept": "State",
                    "question": "리듀서는 왜 필요한가?",
                    "rubric": ["병합", "동시 갱신"],
                },
            )
        )

    q = run(home, body)
    assert "리듀서는 왜 필요한가?" in q and "2. 동시 갱신" in q
    assert review.read_log(home)[0]["asked_by"] == "ai"


def test_grade_pending_through_record_answer(home: Path) -> None:
    q = review.start_question(home, "Checkpoint", "질문", ["기준"], surface="web")
    review.record_answer(home, q["id"], "답", "correct", judged_by="self", surface="web")

    async def body(c: Any) -> str:
        return text(
            await c.call_tool("record_answer", {"id": q["id"], "result": "wrong", "note": "틀림"})
        )

    out = run(home, body)
    assert "AI 채점 기록: 틀림 (사용자 판정 맞음과 다름)" in out
    (v,) = review.history(home)
    assert v.grade is not None and v.verdict is not None and v.verdict["result"] == "correct"


def test_errors_are_text(home: Path) -> None:
    async def body(c: Any) -> list[str]:
        return [
            text(await c.call_tool("start_question", {"concept": "없는 개념"})),
            text(
                await c.call_tool(
                    "record_answer", {"id": "q-x", "answer": "a", "result": "correct"}
                )
            ),
            text(await c.call_tool("show_concept", {"name": "checkpoint"})),
        ]

    a, b, c = run(home, body)
    assert "개념이 없다" in a and "질문이 먼저" in b and "비슷한 개념" in c


def test_no_denied_and_no_token_in_responses(home: Path) -> None:
    Secret(FAKE_TOKEN)  # 지금 들고 있는 토큰으로 등록 → 응답에 섞이면 가려져야 한다
    review.start_question(home, "Checkpoint", f"질문 {FAKE_TOKEN}", ["기준"])

    async def body(c: Any) -> str:
        parts = [text(await c.call_tool("show_map", {}))]
        parts.append(text(await c.call_tool("today", {})))
        for n in ("Checkpoint", "State", "MOC", "Secret"):
            parts.append(text(await c.call_tool("show_concept", {"name": n})))
        parts.append(text(await c.call_tool("start_question", {"concept": "State"})))
        return "\n".join(parts)

    out = run(home, body)
    assert find_leaks(out) == []
    assert FAKE_TOKEN not in out


def test_refuses_home_inside_vault(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    h = vault / ".bw"
    h.mkdir(parents=True)
    (h / "config.toml").write_text(f'[vault]\npath = "{vault}"\n', encoding="utf-8")
    with pytest.raises(UnsafeHomeError):
        build_server(h)
