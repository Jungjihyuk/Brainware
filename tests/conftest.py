"""모든 시험의 바탕: 이 시험을 돌리는 세션(터미널 · 작업자 · SSH)의 환경 변수가 결과를 바꾸지 않게
지우고, 시험이 진짜 브라우저를 열지 않게 여는 함수를 막는다 (열어 보는 시험은 따로 바꿔 끼운다)."""

from __future__ import annotations

from typing import Any

import pytest

from brainware.interfaces import note_screen
from brainware.interfaces.surface import REMOTE_ENV, SESSION_ENV
from brainware.status import signal_rules

SESSION_VARS = ("CLAUDE_CODE_ENTRYPOINT", signal_rules.WORKER_ENV, SESSION_ENV, *REMOTE_ENV)


@pytest.fixture(autouse=True)
def _quiet_session(monkeypatch: pytest.MonkeyPatch) -> None:
    for k in SESSION_VARS:
        monkeypatch.delenv(k, raising=False)

    def no_browser(url: str) -> Any:
        raise AssertionError(f"시험이 진짜 브라우저를 열려고 했다: {url}")

    monkeypatch.setattr(note_screen, "open_browser", no_browser)
