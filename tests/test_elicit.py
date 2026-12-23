"""Claude Code 안의 입력 창으로 묻기 (elicitation).

- 앱이 창을 띄울 수 있으면: 복습은 창에서 답(또는 모르겠어요)을 받고 채점은 AI가, 💡 연결은
  사람이 예를 눌러야 승인, 미룸은 이유를 창으로 받는다
- 앱이 창을 못 띄우면 지금처럼 대화로 (기존 시험 `test_mcp.py` · `test_dashboard.py`가 지킨다)
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import mcp_types as types
import pytest

from brainware.core.model import DEFERRED
from brainware.interfaces import dashboard
from brainware.interfaces.load import load_graph
from brainware.interfaces.mcp_server import build_server
from brainware.status import events
from brainware.workflows import links, review
from test_links import (  # 픽스처
    _index,  # pyright: ignore[reportPrivateUsage]
    _move_renamed,  # pyright: ignore[reportPrivateUsage]
    world,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)
from vault_defaults import NOTES

PROTOCOL = {"mode": "legacy"}


@pytest.fixture(autouse=True, params=["legacy", "auto"], ids=["옛 프로토콜", "2026-07-28"])
def _protocol(request: pytest.FixtureRequest) -> None:
    """모든 시험을 두 프로토콜로 (`tests/test_dashboard_open.py`와 같음)."""
    PROTOCOL["mode"] = request.param


def _questions(home: Path) -> list[str]:
    return [e["id"] for e in review.read_log(home) if e["type"] == "question"]


def _run(
    home: Path,
    answers: list[dict[str, Any] | None],
    body: Callable[[Any], Awaitable[Any]],
    mode: str = "",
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
        m: Any = mode or PROTOCOL["mode"]
        async with Client(build_server(home), elicitation_callback=on_elicit, mode=m) as c:
            return await body(c)

    return asyncio.run(go()), asked


def _text(res: Any) -> str:
    return "\n".join(getattr(x, "text", "") for x in res.content)


@pytest.fixture
def home(world: tuple[Path, Path, Path]) -> Path:  # noqa: F811
    vault, _, h = world
    (vault / NOTES / "AI" / "Checkpoint.md").write_text(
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
    res, asked = _run(home, [], lambda c: c.call_tool("review", {"concept": "Checkpoint"}))
    assert asked == [] and review.history(home) == []
    assert "thread_id로 이어 쓴다" in _text(res) and "AI 회사로" in _text(res)


def test_answer_in_dialog_then_ai_grades(home: Path) -> None:
    answers: list[dict[str, Any] | None] = [
        {"answer": "  ", "dont_know": False},  # 빈 답은 다시 묻는다
        {"answer": "thread_id로 이어 쓴다", "dont_know": False},
    ]
    res, asked = _run(home, answers, lambda c: c.call_tool("review", Q))
    text = _text(res)
    assert asked[0].startswith("🎯 Checkpoint") and "SqliteSaver" not in asked[0]  # 기준 숨김
    assert "답이 비어 있습니다" in asked[1].splitlines()[0]  # 뒤쪽 줄은 앱이 접을 수 있다
    assert len(asked[1].splitlines()) == len(asked[0].splitlines())
    assert "사용자의 답" in text and "SqliteSaver는 파일에" in text and "grade(" in text
    v = review.history(home, "Checkpoint")[-1]
    assert v.verdict is None  # 판정은 AI가 record_answer로 따로 남긴다
    (qid,) = _questions(home)  # 앱이 도구를 몇 번 다시 불러도 질문은 한 줄
    assert f"id {qid}" in text
    assert (v.question["question"], v.question["rubric"]) == (Q["question"], Q["rubric"])


def test_dont_know_is_recorded_once(home: Path) -> None:
    res, _ = _run(home, [{"answer": "", "dont_know": True}], lambda c: c.call_tool("review", Q))
    assert "모르겠어요 → 틀림으로 기록됨" in _text(res) and "정답에 들어갈 것" in _text(res)
    v = review.history(home, "Checkpoint")[-1]
    assert v.verdict is not None and v.verdict["result"] == "wrong" and not v.pending
    assert [e["type"] for e in review.read_log(home)] == ["question", "verdict"]


def test_review_dialog_closed_leaves_no_verdict(home: Path) -> None:
    res, _ = _run(home, [None], lambda c: c.call_tool("review", Q))
    assert "복습 창을 닫았다" in _text(res)
    assert review.history(home, "Checkpoint")[-1].verdict is None


def test_closed_question_goes_on_with_same_id(home: Path) -> None:
    """창을 닫은 뒤 같은 질문으로 다시 부르면 전의 질문이 이어진다."""
    _run(home, [None], lambda c: c.call_tool("review", Q))
    (qid,) = _questions(home)
    res, _ = _run(home, [{"answer": "답"}], lambda c: c.call_tool("review", Q))
    assert _questions(home) == [qid] and f"id {qid}" in _text(res)


@pytest.mark.parametrize(
    "env",
    [
        {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"},
        {"CLAUDE_CODE_ENTRYPOINT": "sdk-py", "SSH_CONNECTION": "x"},
        {"CLAUDE_CODE_ENTRYPOINT": "orca", "ORCA_TERMINAL_HANDLE": "structworker_1"},
    ],
    ids=["claude -p", "SSH 안의 SDK", "Orca 작업자"],
)
def test_review_goes_to_chat_when_nobody_can_answer(
    home: Path, env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    res, asked = _run(home, [], lambda c: c.call_tool("review", Q))
    assert asked == [] and f"질문 고정 · id {_questions(home)[0]}" in _text(res)


def test_review_goes_to_chat_without_dialog_support(home: Path) -> None:
    from mcp import Client

    async def go() -> Any:
        mode: Any = PROTOCOL["mode"]
        async with Client(build_server(home), mode=mode) as c:
            return await c.call_tool("review", Q)

    text = _text(asyncio.run(go()))
    assert f"질문 고정 · id {_questions(home)[0]}" in text


def test_empty_answers_stop_asking(home: Path) -> None:
    empty: list[dict[str, Any] | None] = [{"answer": "", "dont_know": False}] * 9
    res, asked = _run(home, empty, lambda c: c.call_tool("review", Q))
    assert len(asked) == 3 and "빈 답만 왔다" in _text(res)
    assert review.history(home, "Checkpoint")[-1].verdict is None


def test_answer_wins_over_dont_know(home: Path) -> None:
    res, _ = _run(
        home, [{"answer": "내 답", "dont_know": True}], lambda c: c.call_tool("review", Q)
    )
    assert "사용자의 답" in _text(res) and "내 답" in _text(res)


@pytest.mark.parametrize("bad", ["error", "empty"])
def test_broken_dialog_keeps_the_question(home: Path, bad: str) -> None:
    """창이 오류를 내거나 내용 없이 accept할 때.

    옛 프로토콜은 질문 id가 AI에게 가서 대화로 이어진다. 2026-07-28은 앱이나 SDK가 호출을
    끝내므로, 판정 없이 남은 질문이 다음 호출에서 이어진다.
    """
    from mcp import Client

    async def on_elicit(context: Any, params: Any) -> Any:
        if bad == "error":
            return types.ErrorData(code=-32000, message="x")
        return types.ElicitResult(action="accept", content=None)

    async def go() -> Any:
        mode: Any = PROTOCOL["mode"]
        async with Client(build_server(home), elicitation_callback=on_elicit, mode=mode) as c:
            return await c.call_tool("review", Q)

    if PROTOCOL["mode"] == "legacy":
        assert "질문 고정 · id q-" in _text(asyncio.run(go()))
    elif bad == "error":
        with pytest.raises(BaseExceptionGroup):
            asyncio.run(go())
    else:
        assert asyncio.run(go()).is_error
    (qid,) = _questions(home)
    assert review.history(home, "Checkpoint")[-1].verdict is None
    res, _ = _run(home, [{"answer": "답"}], lambda c: c.call_tool("review", Q))
    assert _questions(home) == [qid] and f"id {qid}" in _text(res)


def test_long_question_survives_every_round(home: Path) -> None:
    """긴 질문 · 여러 줄 질문도 빈 답 뒤 다시 물은 창의 답까지 이어진다. 위쪽 글은 네 줄 그대로."""
    q = {**Q, "question": "대화가 끊기면 어디서 이어지나? " * 8 + "\n이유도 쓰라."}
    answers: list[dict[str, Any] | None] = [{"answer": ""}, {"answer": "긴 답"}]
    res, asked = _run(home, answers, lambda c: c.call_tool("review", q))
    assert [len(x.splitlines()) for x in asked] == [4, 4] and "긴 답" in _text(res)
    assert len(_questions(home)) == 1


def test_dialog_text_is_masked(home: Path) -> None:
    from brainware.secret import Secret

    token = "ntn_FAKE_DIALOG_0123456789"
    Secret(token)
    q = {**Q, "question": f"이것은? {token}"}
    _, asked = _run(home, [None], lambda c: c.call_tool("review", q))
    assert token not in asked[0]


def _suggestion(world: tuple[Path, Path, Path]) -> tuple[Path, str]:  # noqa: F811
    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    return home, dashboard.suggestions(home, load_graph(home))[0].id


NOBODY = {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}


@pytest.mark.parametrize("supported", [True, False], ids=["창 지원", "창 미지원"])
def test_nobody_to_answer_approves_nothing(
    world: tuple[Path, Path, Path],  # noqa: F811
    supported: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """답할 사람이 없는 세션에서는 묻지 않고, 연결도 미룸도 기록하지 않는다."""
    from mcp import Client

    home, sid = _suggestion(world)
    for k, v in NOBODY.items():
        monkeypatch.setenv(k, v)
    asked: list[str] = []

    async def on_elicit(context: Any, params: Any) -> types.ElicitResult:
        asked.append(params.message)
        return types.ElicitResult(action="accept", content={"ok": True, "why": "x"})

    async def go() -> list[str]:
        kw: dict[str, Any] = {"mode": PROTOCOL["mode"]}
        if supported:
            kw["elicitation_callback"] = on_elicit
        async with Client(build_server(home), **kw) as c:
            return [
                _text(await c.call_tool("dashboard", a))
                for a in ({"link": sid}, {"defer": "Checkpoint"})
            ]

    link, defer = asyncio.run(go())
    assert asked == [] and links.approved(home) == {} and not dashboard.defers(home)
    assert f"brainware link --yes {sid}" in link and "미룸을 기록하지 못했다" in defer


@pytest.mark.parametrize("bad", ["error", "empty"])
def test_broken_link_dialog_approves_nothing(
    world: tuple[Path, Path, Path],  # noqa: F811
    bad: str,
) -> None:
    from mcp import Client

    home, sid = _suggestion(world)

    async def on_elicit(context: Any, params: Any) -> Any:
        if bad == "error":
            return types.ErrorData(code=-32000, message="x")
        return types.ElicitResult(action="accept", content=None)

    async def go() -> Any:
        mode: Any = PROTOCOL["mode"]
        async with Client(build_server(home), elicitation_callback=on_elicit, mode=mode) as c:
            return await c.call_tool("dashboard", {"link": sid})

    if PROTOCOL["mode"] == "legacy":
        assert "brainware link --yes" in _text(asyncio.run(go()))
    elif bad == "error":  # 앱이 호출을 끝낸다
        with pytest.raises(BaseExceptionGroup):
            asyncio.run(go())
    else:
        assert asyncio.run(go()).is_error
    assert links.approved(home) == {}


def test_pending_reviews_come_with_answer_and_note(home: Path) -> None:
    q = review.start_question(home, "Checkpoint", "무엇인가?", ["상태 저장"])
    review.record_answer(home, q["id"], "상태를 저장", "correct", judged_by="self", surface="tui")
    res, _ = _run(home, [], lambda c: c.call_tool("grade", {}))
    text = _text(res)
    assert q["id"] in text and "답: 상태를 저장" in text and "thread_id로 이어 쓴다" in text
    res, _ = _run(home, [], lambda c: c.call_tool("dashboard", {}))
    assert "AI 채점 대기 1개" in _text(res)
    grade = {"id": q["id"], "result": "partial", "note": "thread_id 빠짐"}
    _run(home, [], lambda c: c.call_tool("grade", grade))
    res, _ = _run(home, [], lambda c: c.call_tool("grade", {}))
    assert "채점 대기인 복습이 없다" in _text(res)


def test_link_needs_human_yes(world: tuple[Path, Path, Path]) -> None:  # noqa: F811
    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    sid = dashboard.suggestions(home, load_graph(home))[0].id
    # 사람이 아니요 → 승인되지 않는다 (AI가 link를 불러도)
    res, asked = _run(home, [{"ok": False}], lambda c: c.call_tool("dashboard", {"link": sid}))
    assert asked[0].startswith("💡 연결할까요?") and "사용자가 연결을 승인하지 않았다" in _text(res)
    assert links.approved(home) == {}
    res, asked = _run(home, [None], lambda c: c.call_tool("dashboard", {"link": sid}))  # 닫음
    assert len(asked) == 1 and "사용자가 연결을 승인하지 않았다" in _text(res)
    assert links.approved(home) == {}
    # 사람이 예 → 한 번만 승인
    res, asked = _run(home, [{"ok": True}], lambda c: c.call_tool("dashboard", {"link": sid}))
    assert len(asked) == 1 and _text(res).count("👍 연결 승인") == 1
    assert len(links.approved(home)) == 1


def test_unknown_link_is_not_asked(home: Path) -> None:
    res, asked = _run(home, [], lambda c: c.call_tool("dashboard", {"link": "L-000000"}))
    assert asked == [] and links.approved(home) == {} and "L-000000" in _text(res)


def test_defer_reason_from_dialog(home: Path) -> None:
    res, asked = _run(
        home,
        [{"why": "이번 주는 구현 먼저", "until": ""}],
        lambda c: c.call_tool("dashboard", {"defer": "Checkpoint"}),
    )
    assert asked[0].startswith("⏸ 「Checkpoint」을 미룰까요?")
    assert "⏸ 미룸 기록: Checkpoint — 이번 주는 구현 먼저" in _text(res)
    assert dashboard.defers(home)
    # 도구를 다시 불러도 한 번만 기록하고, 날짜를 비우면 내일까지
    assert len([e for e in events.from_own(home) if e.kind == DEFERRED]) == 1
    (row,) = dashboard.defers(home).values()
    assert row.until == date.today() + timedelta(days=1)


def test_defer_dialog_closed_or_not_needed(home: Path) -> None:
    res, asked = _run(home, [None], lambda c: c.call_tool("dashboard", {"defer": "Checkpoint"}))
    assert len(asked) == 1 and "사용자가 미루지 않았다" in _text(res)
    assert not dashboard.defers(home)
    args = {"defer": "Checkpoint", "why": "이미 말함"}
    _, asked = _run(home, [], lambda c: c.call_tool("dashboard", args))
    assert asked == [] and dashboard.defers(home)


def test_dialog_answers_are_not_model_arguments(home: Path) -> None:
    """창의 답은 사람만 채운다: 모델이 보는 인자 목록에 없다."""
    res, _ = _run(home, [], lambda c: c.list_tools())
    seen = {t.name: set(t.input_schema["properties"]) for t in res.tools}
    hidden = {"asked", "asked_link", "asked_defer", "pinned", "ctx"}
    assert not hidden & (seen["review"] | seen["dashboard"])
