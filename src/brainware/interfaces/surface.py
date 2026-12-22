"""이 세션은 화면 대시보드를 어떻게 다루나 (한 곳에서 가른다).

판단 순서 (기획의 "세션 종류" 표):

1. 앱이 MCP Apps 화면을 그린다 → `APP` (채팅 안 화면, 열지도 묻지도 않음)
2. Orca가 일을 맡긴 작업자 → `WORKER` (사람이 보지 않음)
3. SSH · 원격 · 클라우드 → `REMOTE` (이 컴퓨터의 브라우저를 열면 안 됨)
4. `claude -p` · SDK → `SDK`
5. 사람이 보는 로컬 세션(터미널 · Desktop · VS Code · Orca 팀장) → `LOCAL`
6. 그 밖(환경 변수 없음 · 다른 앱) → `UNKNOWN`

터미널 프로그램(어느 앱이 띄운 칸인지)은 보지 않는다 — 그 안의 `claude`는 모두 `cli`다.
`SSH_AUTH_SOCK`은 로컬에도 있어 원격 표시로 쓰지 않는다.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from enum import Enum
from pathlib import Path

from brainware import store
from brainware.config import CONFIG_NAME, with_dashboard_open
from brainware.status import signal_rules

REMOTE_ENV = ("SSH_CONNECTION", "SSH_TTY", "CLAUDE_CODE_REMOTE")
SDK_PREFIX = "sdk-"
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"  # 대화 하나 (Claude Code가 MCP 서버 환경에 넣는다)


class Kind(Enum):
    APP = "app"
    WORKER = "worker"
    REMOTE = "remote"
    SDK = "sdk"
    LOCAL = "local"
    UNKNOWN = "unknown"


def kind(env: Mapping[str, str] | None = None, *, apps: bool = False) -> Kind:
    """세션 종류. `apps` = 앱이 MCP Apps(채팅 안 화면)를 협상했나."""
    env = os.environ if env is None else env
    if apps:
        return Kind.APP
    if env.get(signal_rules.WORKER_ENV, "").startswith(signal_rules.WORKER_HANDLE):
        return Kind.WORKER
    if any(env.get(k, "").strip() for k in REMOTE_ENV):
        return Kind.REMOTE
    entry = env.get("CLAUDE_CODE_ENTRYPOINT", "")
    if entry.startswith(SDK_PREFIX):
        return Kind.SDK
    if entry in signal_rules.ENTRYPOINTS:
        return Kind.LOCAL
    return Kind.UNKNOWN


def unattended(env: Mapping[str, str] | None = None) -> bool:
    """입력 창에 답할 사람이 없는 세션인가 (Orca 작업자 · `claude -p` · SDK).

    `kind()`는 화면이 뜨는 앱과 SSH를 먼저 가르므로, 그 안의 자동 실행도 놓치지 않게 따로 본다.
    """
    env = os.environ if env is None else env
    worker = env.get(signal_rules.WORKER_ENV, "").startswith(signal_rules.WORKER_HANDLE)
    return worker or env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith(SDK_PREFIX)


def conversation(env: Mapping[str, str] | None = None) -> str:
    """대화 열쇠: 세션 id, 없으면 이 프로세스 하나를 한 대화로 본다."""
    env = os.environ if env is None else env
    return env.get(SESSION_ENV, "").strip() or "process"


def save_open(home: Path, value: str, roots: tuple[Path, ...] = ()) -> Path:
    """`config.toml`의 `[dashboard] open`만 바꿔 저장한다 (기록 폴더 안, 다른 줄은 그대로)."""
    f = home / CONFIG_NAME
    text = f.read_text(encoding="utf-8") if f.is_file() else ""
    return store.save_record(home, CONFIG_NAME, with_dashboard_open(text, value), roots)
