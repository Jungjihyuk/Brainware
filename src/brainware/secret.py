"""토큰 다루기 (토큰 값은 화면 · 기록 · 오류 어디에도 나오지 않게).

- 토큰은 `Secret`으로만 들고 다닌다. 글자로 바꾸면(`str` · `repr` · f-string) 가려지고,
  JSON으로 바꿀 수 없다
- 값을 꺼내는 곳은 Notion 관문의 헤더 한 곳뿐이다 (`reveal`)
- 출력하는 곳(기록 · 화면 · 로그)은 `redact`를 거친다. 지금 들고 있는 토큰 값이 섞여 있으면 가린다
- Notion 토큰은 macOS 키체인에서 읽기만 한다
"""

from __future__ import annotations

import logging
import subprocess
import threading
from collections.abc import Callable

MASK = "<가림>"
KEYCHAIN_SERVICE = "brainware-notion"

_live: set[str] = set()
_lock = threading.Lock()


class Secret:
    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        if not value:
            raise ValueError("빈 토큰")
        self._value = value
        with _lock:
            _live.add(value)

    def reveal(self) -> str:
        return self._value

    def __str__(self) -> str:
        return MASK

    def __repr__(self) -> str:
        return f"Secret({MASK})"

    def __format__(self, spec: str) -> str:
        return MASK

    def __reduce__(self) -> str | tuple[object, ...]:
        raise TypeError("Secret 은 저장하거나 복사할 수 없다")


def redact(text: str) -> str:
    with _lock:
        values = sorted(_live, key=len, reverse=True)
    for v in values:
        text = MASK.join(text.split(v))
    return text


def redact_bytes(data: bytes) -> bytes:
    return redact(data.decode("utf-8", errors="surrogateescape")).encode(
        "utf-8", errors="surrogateescape"
    )


class RedactFilter(logging.Filter):
    """로그에 토큰이 섞이면 가린다."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        return True


def install_log_filter(logger: logging.Logger | None = None) -> None:
    target = logger or logging.getLogger()
    if not any(isinstance(f, RedactFilter) for f in target.filters):
        target.addFilter(RedactFilter())
    for h in target.handlers:
        if not any(isinstance(f, RedactFilter) for f in h.filters):
            h.addFilter(RedactFilter())


Runner = Callable[[list[str]], subprocess.CompletedProcess[str]]


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def notion_token_from_keychain(runner: Runner = _run) -> Secret | None:
    """키체인에서 읽기만 한다. 없으면 None. 오류 내용(토큰이 섞일 수 있음)은 버린다."""
    try:
        out = runner(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"])
    except OSError:
        return None
    value = out.stdout.strip() if out.returncode == 0 else ""
    return Secret(value) if value else None
