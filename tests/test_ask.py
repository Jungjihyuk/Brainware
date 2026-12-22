"""입력 창으로 묻기 한 곳(`ask`): 판에 따라 다르게 묻고, 띄울 수 없으면 묻지 않는다."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import pytest
from mcp.server.elicitation import AcceptedElicitation, CancelledElicitation, DeclinedElicitation
from mcp.server.mcpserver import Elicit
from mcp.shared.exceptions import MCPError

from brainware.interfaces.ask import ConfirmForm, Reply, ask, can_ask, reply
from brainware.secret import Secret

FORM = SimpleNamespace(form=object(), url=None)
URL_ONLY = SimpleNamespace(form=None, url=object())
YES = AcceptedElicitation(data=ConfirmForm(ok=True))


class Ctx:
    """가짜 연결: 맺은 판 · 앱이 알린 능력 · 옛 방식으로 물었을 때의 답."""

    def __init__(self, version: str | None, elicitation: Any = FORM, answer: Any = YES) -> None:
        self.protocol_version = version
        self.client_capabilities = SimpleNamespace(elicitation=elicitation)
        self.answer = answer
        self.asked: list[str] = []

    async def elicit(self, msg: str, form: Any) -> Any:
        self.asked.append(msg)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def _ask(ctx: Any, msg: str = "할까요?") -> Any:
    return asyncio.run(ask(ctx, msg, ConfirmForm))


def test_new_version_returns_question_instead_of_asking() -> None:
    ctx = Ctx("2026-07-28")
    got = _ask(ctx)
    assert isinstance(got, Elicit)
    q = cast(Elicit[ConfirmForm], got)
    assert q.message == "할까요?" and q.schema is ConfirmForm
    assert ctx.asked == []


@pytest.mark.parametrize("version", ["2025-11-25", "2025-06-18"])
def test_old_version_asks_while_running(version: str) -> None:
    ctx = Ctx(version)
    assert _ask(ctx) == Reply(True, ConfirmForm(ok=True)) and ctx.asked == ["할까요?"]
    assert _ask(Ctx(version, answer=CancelledElicitation())) == Reply(True)
    for broken in (MCPError(-32000, "x"), ValueError("내용 없음")):
        assert _ask(Ctx(version, answer=broken)) == Reply(False)


@pytest.mark.parametrize("version", ["2025-11-25", "2026-07-28"])
def test_never_asks_when_nobody_can_answer(version: str, monkeypatch: pytest.MonkeyPatch) -> None:
    for el in (None, URL_ONLY):  # 앱이 입력 칸을 지원하지 않음
        ctx = Ctx(version, el)
        assert not can_ask(ctx) and _ask(ctx) == Reply(False) and ctx.asked == []  # pyright: ignore[reportArgumentType]
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")  # 답할 사람이 없음
    ctx = Ctx(version)
    assert _ask(ctx) == Reply(False) and ctx.asked == []


def test_question_text_is_masked() -> None:
    token = "ntn_FAKE_ASK_0123456789"
    Secret(token)
    assert token not in _ask(Ctx("2026-07-28"), f"이것은? {token}").message


def test_reply_reads_every_outcome() -> None:
    assert reply(YES) == Reply(True, ConfirmForm(ok=True))
    assert reply(DeclinedElicitation()) == reply(CancelledElicitation()) == Reply(True)
    kept = AcceptedElicitation[Any].model_construct(data=Reply(False))
    assert reply(kept) == Reply(False)
    assert reply(AcceptedElicitation[Any].model_construct(data=None)) is None
