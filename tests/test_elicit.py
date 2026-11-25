"""Claude Code 안의 입력 창으로 묻기 (F-004, elicitation).

- 앱이 창을 띄울 수 있으면: 복습은 창에서 답(또는 모르겠어요)을 받고 채점은 AI가, 💡 연결은
  사람이 예를 눌러야 승인, 미룸은 이유를 창으로 받는다
- 앱이 창을 못 띄우면 지금처럼 대화로 (기존 시험 `test_mcp.py` · `test_board.py`가 지킨다)
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import mcp_types as types
import pytest

from brainware import links, review
from brainware.adapters import load_graph
from brainware.surfaces import board
from brainware.surfaces.mcp_server import build_server
from test_links import (  # 픽스처
    _index,  # pyright: ignore[reportPrivateUsage]
    _move_renamed,  # pyright: ignore[reportPrivateUsage]
    world,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)


def _run(
    home: Path,
    answers: list[dict[str, Any] | None],
    body: Callable[[Any], Awaitable[Any]],
    mode: Any = "legacy",
) -> tuple[Any, list[str]]:
    """창마다 미리 정한 답을 돌려주는 가짜 앱. None이면 창을 닫는다(cancel)."""
    from mcp import Client

    asked: list[str] = []
    queue = list(answers)

    async def on_elicit(context: Any, params: Any) -> types.ElicitResult:
        asked.append(params.message)
        content = queue.pop(0)
        if content is None:
            return types.ElicitResult(action="cancel")
        return types.ElicitResult(action="accept", content=content)

    async def go() -> Any:
        async with Client(build_server(home), elicitation_callback=on_elicit, mode=mode) as c:
            return await body(c)

    return asyncio.run(go()), asked


def _text(res: Any) -> str:
    return "\n".join(getattr(x, "text", "") for x in res.content)


@pytest.fixture
def home(world: tuple[Path, Path, Path]) -> Path:  # noqa: F811
    vault, _, h = world
    (vault / "2. Study" / "AI" / "Checkpoint.md").write_text(
        "# Checkpoint\n## 이어 쓰기\nthread_id로 이어 쓴다.\n", encoding="utf-8"
    )
    _index(h)
    return h


Q: dict[str, Any] = {
    "concept": "Checkpoint",
    "question": "대화가 끊기면 어디서 이어지나?",
    "rubric": ["thread_id로 마지막 상태를 찾는다", "SqliteSaver는 파일에 남긴다"],
}


def test_material_first_then_nothing_recorded(home: Path) -> None:
    """질문 없이 부르면 AI에게 노트의 절을 주고 기록은 남기지 않는다. 창도 띄우지 않는다."""
    res, asked = _run(home, [], lambda c: c.call_tool("start_question", {"concept": "Checkpoint"}))
    assert asked == [] and review.history(home) == []
    assert "thread_id로 이어 쓴다" in _text(res) and "AI 회사로" in _text(res)


def test_answer_in_dialog_then_ai_grades(home: Path) -> None:
    answers: list[dict[str, Any] | None] = [
        {"answer": "  ", "dont_know": False},  # 빈 답은 다시 묻는다
        {"answer": "thread_id로 이어 쓴다", "dont_know": False},
    ]
    res, asked = _run(home, answers, lambda c: c.call_tool("start_question", Q))
    text = _text(res)
    assert asked[0].startswith("🎯 Checkpoint") and "SqliteSaver" not in asked[0]  # 기준 숨김
    assert "답이 비어 있습니다" in asked[1]
    assert "사용자의 답" in text and "SqliteSaver는 파일에" in text and "record_answer(" in text
    v = review.history(home, "Checkpoint")[-1]
    assert v.verdict is None  # 판정은 AI가 record_answer로 따로 남긴다


def test_dont_know_is_recorded_once(home: Path) -> None:
    res, _ = _run(
        home, [{"answer": "", "dont_know": True}], lambda c: c.call_tool("start_question", Q)
    )
    assert "모르겠어요 → 틀림으로 기록됨" in _text(res) and "정답에 들어갈 것" in _text(res)
    v = review.history(home, "Checkpoint")[-1]
    assert v.verdict is not None and v.verdict["result"] == "wrong" and not v.pending


def test_review_dialog_closed_leaves_no_verdict(home: Path) -> None:
    res, _ = _run(home, [None], lambda c: c.call_tool("start_question", Q))
    assert "복습 창을 닫았다" in _text(res)
    assert review.history(home, "Checkpoint")[-1].verdict is None


def test_no_back_channel_falls_back_to_chat(home: Path) -> None:
    """앱이 창을 띄울 수 있다고 해 놓고 길이 없으면 오류 대신 대화로 이어 간다."""
    res, asked = _run(home, [], lambda c: c.call_tool("start_question", Q), mode="auto")
    assert asked == [] and "질문 고정 · id q-" in _text(res)
    res, asked = _run(
        home, [],
        lambda c: c.call_tool("today", {"defer_concept": "Checkpoint"}), mode="auto",
    )  # fmt: skip
    assert asked == [] and "미룸을 기록하지 못했다" in _text(res)


def test_empty_answers_stop_asking(home: Path) -> None:
    empty: list[dict[str, Any] | None] = [{"answer": "", "dont_know": False}] * 9
    res, asked = _run(home, empty, lambda c: c.call_tool("start_question", Q))
    assert len(asked) == 3 and "빈 답만 왔다" in _text(res)
    assert review.history(home, "Checkpoint")[-1].verdict is None


def test_answer_wins_over_dont_know(home: Path) -> None:
    res, _ = _run(
        home, [{"answer": "내 답", "dont_know": True}], lambda c: c.call_tool("start_question", Q)
    )
    assert "사용자의 답" in _text(res) and "내 답" in _text(res)


@pytest.mark.parametrize("bad", ["error", "empty"])
def test_broken_dialog_falls_back_with_id(home: Path, bad: str) -> None:
    """창이 오류를 내거나 내용 없이 accept해도 질문 id가 AI에게 가서 대화로 이어진다."""
    from mcp import Client

    async def on_elicit(context: Any, params: Any) -> Any:
        if bad == "error":
            return types.ErrorData(code=-32000, message="x")
        return types.ElicitResult(action="accept", content=None)

    async def go() -> Any:
        async with Client(build_server(home), elicitation_callback=on_elicit, mode="legacy") as c:
            return await c.call_tool("start_question", Q)

    assert "질문 고정 · id q-" in _text(asyncio.run(go()))


def test_dialog_text_is_masked(home: Path) -> None:
    from brainware.secret import Secret

    token = "ntn_FAKE_DIALOG_0123456789"
    Secret(token)
    q = {**Q, "question": f"이것은? {token}"}
    _, asked = _run(home, [None], lambda c: c.call_tool("start_question", q))
    assert token not in asked[0]


def test_link_is_not_approved_without_dialog(world: tuple[Path, Path, Path]) -> None:  # noqa: F811
    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    sid = board.suggestions(home, load_graph(home))[0].id
    res, _ = _run(home, [], lambda c: c.call_tool("today", {"link_yes": sid}), mode="auto")
    assert links.approved(home) == {} and "brainware link --yes" in _text(res)


def test_pending_reviews_come_with_answer_and_note(home: Path) -> None:
    q = review.start_question(home, "Checkpoint", "무엇인가?", ["상태 저장"])
    review.record_answer(home, q["id"], "상태를 저장", "correct", judged_by="self", surface="tui")
    res, _ = _run(home, [], lambda c: c.call_tool("record_answer", {}))
    text = _text(res)
    assert q["id"] in text and "답: 상태를 저장" in text and "thread_id로 이어 쓴다" in text
    res, _ = _run(home, [], lambda c: c.call_tool("today", {}))
    assert "AI 채점 대기 1개" in _text(res)
    grade = {"id": q["id"], "result": "partial", "note": "thread_id 빠짐"}
    _run(home, [], lambda c: c.call_tool("record_answer", grade))
    res, _ = _run(home, [], lambda c: c.call_tool("record_answer", {}))
    assert "채점 대기인 복습이 없다" in _text(res)


def test_link_needs_human_yes(world: tuple[Path, Path, Path]) -> None:  # noqa: F811
    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    sid = board.suggestions(home, load_graph(home))[0].id
    # 사람이 아니요 → 승인되지 않는다 (AI가 link_yes를 불러도)
    res, asked = _run(home, [{"ok": False}], lambda c: c.call_tool("today", {"link_yes": sid}))
    assert asked[0].startswith("💡 연결할까요?") and "사용자가 연결을 승인하지 않았다" in _text(res)
    assert links.approved(home) == {}
    # 사람이 예 → 승인
    res, _ = _run(home, [{"ok": True}], lambda c: c.call_tool("today", {"link_yes": sid}))
    assert "👍 연결 승인" in _text(res) and links.approved(home)


def test_defer_reason_from_dialog(home: Path) -> None:
    res, asked = _run(
        home,
        [{"why": "이번 주는 구현 먼저", "until": ""}],
        lambda c: c.call_tool("today", {"defer_concept": "Checkpoint"}),
    )
    assert asked[0].startswith("⏸ 「Checkpoint」을 미룰까요?")
    assert "⏸ 미룸 기록: Checkpoint — 이번 주는 구현 먼저" in _text(res)
    assert board.defers(home)
