"""화면 대시보드를 기본 브라우저로 열지 정하고, 서버가 직접 연다.

여는 일은 모델에게 맡기지 않는다 — 다른 도구의 훅 · 지시가 끼어들 틈을 줄이려고 Brainware가 직접
열고, 결과 글 맨 앞에 "이미 처리했다, 다른 명령 · 도구로 열지 말라"를, 맨 끝에 사용자에게 전할
한 줄을 적는다. 결과 글 · 지시에는 다른 도구 이름 · 슬래시 명령 이름을 쓰지 않는다.

- 화면이 뜨는 앱(APP): 채팅 안 화면. 열지도 묻지도 않고 경로 줄도 없다
- 작업자 · SDK: 아무 줄도 없다
- 원격: 열지 않고 경로만
- 로컬: 한 대화에서 처음 한 번 — `config.toml [dashboard] open`이 ask면 입력 창으로 묻는다
- 알 수 없음: 열지 않고 다시 여는 말만

사용자가 열어 달라고 하면(`want`) 설정 · 이 대화에서 연 적과 상관없이 연다 (로컬 · 알 수 없음).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field

from brainware.config import OPEN_ALWAYS, OPEN_ASK, OPEN_NEVER, load_config
from brainware.interfaces import note_screen
from brainware.interfaces.surface import Kind, save_open

OPEN_TIMEOUT = 3.0  # 초. 브라우저를 여는 데 이보다 오래 걸리면 기다리지 않는다
ONCE = "once"
ASK_MESSAGE = "🖼 화면 대시보드를 기본 브라우저로 열까요?"
SAY_OPEN = "화면 대시보드 열어 줘"  # 다시 여는 말 (어느 설치 방식에서나 통한다)

# 모델에게 주는 줄 (사용자에게 보이지 않게 쓰라는 지시는 하지 않는다 — 짧게)
LEAD = (
    "(AI에게) 화면 대시보드는 Brainware가 이미 처리했다. 파일을 여는 다른 명령 · 다른 도구를 "
    "부르지 말고, 마지막 🖼 줄을 고치지 말고 그대로 전하라."
)
LEAD_SHOWN = " 화면을 열었으니 글 대시보드를 옮겨 적지 말고 판정 한 줄과 '오늘' 첫 항목만 말하라."
LEAD_TEXT = " 글 대시보드를 고치지 말고 그대로 보여라."

OPENED = "🖼 화면 대시보드를 기본 브라우저에 열었습니다."
ALREADY = (
    "🖼 화면 대시보드는 이 대화에서 이미 열어 두었습니다 — 브라우저 탭을 새로 고치면 지금 "
    f'내용입니다. 다시 열려면 "{SAY_OPEN}"라고 말씀하세요.'
)
NOT_OPENED = f'🖼 화면으로 보려면 "{SAY_OPEN}"라고 말씀하세요.'
FAILED = "🖼 화면 대시보드를 열지 못했습니다 — 파일: {path}"
REMOTE = "🖼 원격 세션이라 열지 않았습니다 (이 컴퓨터의 {path})"


class Outcome(Enum):
    NONE = "none"  # 화면 줄 없음 (작업자 · SDK)
    APP = "app"  # 채팅 안 화면
    OPENED = "opened"
    ALREADY = "already"
    NOT_OPENED = "not_opened"
    FAILED = "failed"
    REMOTE = "remote"


class OpenForm(BaseModel):
    choice: str = Field(
        title="화면 대시보드",
        json_schema_extra={
            "oneOf": [
                {"const": ONCE, "title": "이번만"},
                {"const": OPEN_ALWAYS, "title": "늘 열기"},
                {"const": OPEN_NEVER, "title": "열지 않기"},
            ]
        },
    )


@dataclass
class Seen:
    """대화마다 연 적 · 묻기를 닫은 적 (이 프로세스 메모리에만)."""

    opened: set[str] = field(default_factory=set[str])
    closed: set[str] = field(default_factory=set[str])


# 묻기: 고른 값("once" · "always" · "never"), 창을 닫음(None), 창을 띄울 수 없음("")
Ask = Callable[[], Awaitable[str | None]]


def setting(home: Path) -> str:
    try:
        return load_config(home).dashboard_open
    except Exception:  # noqa: BLE001 — 설정을 못 읽으면 묻는다
        return OPEN_ASK


async def open_file(path: Path) -> bool:
    """기본 브라우저로 연다. 실패 · 시간 넘김이면 False (도구가 멈추지 않게)."""
    try:
        return bool(
            await asyncio.wait_for(
                asyncio.to_thread(note_screen.open_browser, path.as_uri()), OPEN_TIMEOUT
            )
        )
    except (TimeoutError, OSError):
        return False


async def decide(
    kind: Kind,
    home: Path,
    path: Path,
    conv: str,
    seen: Seen,
    ask: Ask,
    *,
    want: bool = False,
    quiet: bool = False,
    roots: tuple[Path, ...] = (),
) -> Outcome:
    """이 세션 · 설정 · 대화에서 할 일을 정하고, 열어야 하면 연다.

    `quiet` = 미루기 · 연결 · 모름 남기기 같은 기록 호출: 묻지도 열지도 않고 지금 상태만 알린다.
    """
    if kind == Kind.APP:
        return Outcome.APP
    if kind in (Kind.WORKER, Kind.SDK):
        return Outcome.NONE
    if kind == Kind.REMOTE:
        return Outcome.REMOTE
    if not want:
        if kind == Kind.UNKNOWN:
            return Outcome.NOT_OPENED
        if conv in seen.opened:
            return Outcome.ALREADY
        if quiet:
            return Outcome.NOT_OPENED
        mode = setting(home)
        if mode == OPEN_NEVER or (mode == OPEN_ASK and conv in seen.closed):
            return Outcome.NOT_OPENED
        if mode == OPEN_ASK:
            choice = await ask()
            if choice in (OPEN_ALWAYS, OPEN_NEVER):
                save_open(home, choice, roots)
            if choice not in (ONCE, OPEN_ALWAYS):  # 열지 않기 · 창을 닫음 · 창 없음
                seen.closed.add(conv)
                return Outcome.NOT_OPENED
    if not await open_file(path):
        return Outcome.FAILED
    seen.opened.add(conv)
    return Outcome.OPENED


def lines(outcome: Outcome, path: Path) -> tuple[str, str]:
    """(맨 앞 지시, 맨 끝 한 줄). 화면 줄이 없는 경우는 둘 다 빈 글."""
    if outcome in (Outcome.NONE, Outcome.APP):
        return "", ""
    shown = outcome in (Outcome.OPENED, Outcome.ALREADY)
    lead = LEAD + (LEAD_SHOWN if shown else LEAD_TEXT)
    tail = {
        Outcome.OPENED: OPENED,
        Outcome.ALREADY: ALREADY,
        Outcome.NOT_OPENED: NOT_OPENED,
        Outcome.FAILED: FAILED.format(path=path),
        Outcome.REMOTE: REMOTE.format(path=path),
    }[outcome]
    return lead, tail
