"""앱의 입력 창으로 사람에게 묻기 (elicitation).

앱이 지원하면 그 앱이 대화 화면 안에 자기 입력 칸을 띄운다 (Claude Code 등). 묻는 방식은 앱과 맺은
MCP 판에 따라 다르고, 그 차이는 `ask()` 한 곳에만 있다.

- 2026-07-28부터: 도구가 도는 중에는 물을 수 없다. 도구 본문 앞의 `Resolve` 함수가 `Elicit`을
  돌려주면 앱이 창을 띄우고, 답을 들고 도구를 **처음부터 다시** 부른다
- 그 앞의 판: 도는 중에 앱에 창을 요청하고 답을 기다린다

그래서 묻는 일은 모두 `Resolve` 함수에서 하고, 도구 본문은 `reply()`로 답을 읽는다.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any, cast

from mcp.server.elicitation import AcceptedElicitation
from mcp.server.mcpserver import Context, Elicit
from mcp.shared.exceptions import MCPError
from mcp_types.version import is_version_at_least
from pydantic import BaseModel, Field, create_model

from brainware.interfaces import surface
from brainware.secret import redact

ASK_BY_RESULT = "2026-07-28"  # 이 판부터 "입력이 필요하다"를 결과로 돌려준다
LINE_WIDTH = 56  # 60칸 터미널의 창에서 한 줄에 들어가는 폭 (한글은 두 칸)

TOGGLE = "스페이스바로 Yes · No 바꾸기"  # 터미널 창의 켜고 끄는 칸에 붙이는 안내


class AnswerForm(BaseModel):
    answer: str = Field(default="", description="노트를 보지 않고 쓴 답")
    dont_know: bool = Field(
        default=False, description=f"모르겠어요 — 정답과 노트를 본다 ({TOGGLE})"
    )


class ConfirmForm(BaseModel):
    ok: bool = Field(default=False, description=f"Yes면 연결한다 ({TOGGLE})")


class DeferForm(BaseModel):
    why: str = Field(description="미루는 이유 한 줄")
    until: str = Field(default="", description="이 날까지 미룬다 (YYYY-MM-DD, 비우면 내일)")


@dataclass(frozen=True)
class Reply:
    """창으로 물은 결과. `opened`가 거짓이면 창을 띄우지 못했고, `form`이 None이면 사람이 닫았다."""

    opened: bool
    form: Any = None


def can_ask(ctx: Context[Any] | None) -> bool:
    """앱이 입력 창(elicitation form)을 띄울 수 있다고 알렸나."""
    if ctx is None:
        return False
    try:
        caps = ctx.client_capabilities
    except Exception:  # noqa: BLE001
        return False
    el = getattr(caps, "elicitation", None) if caps is not None else None
    if el is None:
        return False
    return getattr(el, "form", None) is not None or getattr(el, "url", None) is None


def one_line(text: str) -> bool:
    """좁은 터미널에서도 한 줄에 다 보이는 글인가."""
    width = sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)
    return "\n" not in text and width <= LINE_WIDTH


def with_full_text[T: BaseModel](form: type[T], text: str) -> type[T]:
    """첫 칸의 설명 앞에 글 전체를 넣은 창.

    Claude Code는 설명이 화면 한 줄에 들어가면 줄바꿈 글자를 깨진 글자로 보이므로 한 줄로 잇는다.
    """
    name, info = next(iter(form.model_fields.items()))
    full = Field(info.default, description=f"{text} — {info.description}")
    fields: dict[str, Any] = {name: (info.annotation, full)}
    return create_model(form.__name__, __base__=form, **fields)


async def ask[T: BaseModel](
    ctx: Context[Any], msg: str, form: type[T], *full: str
) -> Elicit[T] | Reply:
    """창으로 묻는다 (`Resolve` 함수가 그대로 돌려줄 값). 띄울 수 없으면 `Reply(False)`.

    앱이 창을 지원하지 않거나 답할 사람이 없는 세션이면 묻지 않는다.

    Claude Code는 창 위쪽 글(`msg`)을 네 줄까지만 보이고 화면 폭을 넘는 줄은 자르지만, 칸의
    설명은 줄바꿈해 끝까지 보인다. 그래서 꼭 다 읽어야 하는 글은 `full`에 한 줄씩 주고, 한
    줄이라도 넘치면 첫 칸의 설명에 통째로 넣는다.
    """
    if not can_ask(ctx) or surface.unattended():
        return Reply(False)
    msg = redact(msg)
    if not all(one_line(x) for x in full):
        form = with_full_text(form, redact(" · ".join(" ".join(x.split()) for x in full)))
    if is_version_at_least(ctx.protocol_version or "", ASK_BY_RESULT):
        return Elicit(msg, form)
    try:
        res = await ctx.elicit(msg, form)
    except (MCPError, ValueError):  # 창 길이 없음 · 창 오류 · 내용 없는 accept
        return Reply(False)
    return Reply(True, res.data if isinstance(res, AcceptedElicitation) else None)


def reply(outcome: Any) -> Reply | None:
    """`Resolve`가 채운 값 → 창 결과. 물을 일이 없었으면 None."""
    if not isinstance(outcome, AcceptedElicitation):
        return Reply(True)  # 거절 · 닫음
    data = cast(Any, outcome).data
    return data if data is None or isinstance(data, Reply) else Reply(True, data)
