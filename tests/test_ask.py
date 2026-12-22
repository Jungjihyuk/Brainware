"""입력 창으로 묻기 한 곳(`ask`): 판에 따라 다르게 묻고, 띄울 수 없으면 묻지 않는다."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import pytest
from mcp.server.elicitation import AcceptedElicitation, CancelledElicitation, DeclinedElicitation
from mcp.server.mcpserver import Elicit
from mcp.shared.exceptions import MCPError

from brainware.interfaces.ask import AnswerForm, ConfirmForm, Reply, ask, can_ask, one_line, reply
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


def test_one_line_counts_korean_as_two() -> None:
    assert one_line("가" * 28) and not one_line("가" * 29)
    assert one_line("a" * 56) and not one_line("a" * 57) and not one_line("가\n나")


@pytest.mark.parametrize("version", ["2025-11-25", "2026-07-28"])
def test_long_text_goes_whole_into_first_field(version: str) -> None:
    """앱이 위쪽 글을 잘라도 첫 칸의 설명에서 끝까지 읽을 수 있다. 짧으면 두 번 보이지 않는다."""
    seen: list[Any] = []

    class Spy(Ctx):
        async def elicit(self, msg: str, form: Any) -> Any:
            seen.append(form)
            return YES

    def description(*full: str) -> str:
        got = asyncio.run(ask(cast(Any, Spy(version)), "할까요?", AnswerForm, *full))
        form = cast(type[AnswerForm], got.schema if isinstance(got, Elicit) else seen[-1])
        assert form(answer="답").answer == "답"
        assert list(form.model_json_schema()["properties"]) == ["answer", "dont_know"]
        assert "required" not in form.model_json_schema()
        return form.model_json_schema()["properties"]["answer"]["description"]

    long = "긴 질문 " * 40 + "끝"
    assert description("짧은 질문") == "노트를 보지 않고 쓴 답"
    assert description(long).startswith(long)
    assert description("첫 줄\n둘째 줄").startswith("첫 줄 둘째 줄 — ")
    assert description("짧음", long).startswith(f"짧음 · {long}")
    assert AnswerForm.model_fields["answer"].description == "노트를 보지 않고 쓴 답"


def test_toggle_fields_say_which_key_changes_them() -> None:
    for form, name in ((ConfirmForm, "ok"), (AnswerForm, "dont_know")):
        assert "스페이스바로 Yes · No" in (form.model_fields[name].description or "")
