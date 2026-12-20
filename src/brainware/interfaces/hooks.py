"""Claude Code 훅 입구: 표준 입력의 JSON을 받아 판정하고 표준 출력에 JSON을 낸다.

- `brainware hook prompt` (입력 훅): 사람이 보는 세션 · 등록 프로젝트에서 사람이 직접 한 짧은 말이면
  `additionalContext`에 "개념 질문이고 확실할 때만 답 끝에 한 줄로 물어라" 지시와 묻지 말 목록
  (거절 · 이미 앎 · 이미 물음)을 넣는다. 물을지 · 어떤 개념인지는 메인 모델이 정한다.
  게이트 · 거절 · 놓침은 `signals.jsonl`에 남긴다.
- `brainware hook stop` (끝내기 훅): 답에 "남길까요?" 줄이 있으면 그 「개념」을 물음으로 남긴다.
  질문이 없어도 다시 쓰게 하지 않는다. 사용자 화면에는 따로 표시하지 않는다.
- `brainware hooks install · uninstall · status`: 사용자 설정에 두 훅을 켜고 끈다. 바꿀 내용을 먼저
  보여 주고 승인받은 뒤에만 쓴다.
- 무엇이 실패하든 아무것도 내지 않고 0으로 끝난다 — 대화를 막지 않는다.
- 재료는 기록 폴더의 파일(설정 · 기록 · 색인)과 프로젝트의 아는 기술 목록만 읽는다.
  볼트 원본 · Notion · 그래프 계산은 하지 않는다.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import IO, Any

from brainware.adapters import registered_projects
from brainware.config import start
from brainware.sources.lanternspec import known_tech
from brainware.status import events, learning, signal_log, signal_rules, signals
from brainware.status.signal_log import ASKED, DECLINED, GATE, MISSED, Signal
from brainware.store import claude_settings as cs

__all__ = ["allowed", "install", "launcher", "on_prompt", "on_stop", "run", "status", "uninstall"]


def _known(home: Path, root: str) -> list[str]:
    """이미 앎: 직접 남긴 것 + 그 프로젝트의 아는 기술 (이름순, 못 읽으면 있는 것만)."""
    names = set(learning.known(events.from_own(home)))
    try:
        names |= set(known_tech(Path(root)))
    except Exception:  # noqa: BLE001 — 프로젝트 문서를 못 읽어도 지시는 낸다
        pass
    return sorted(names)


def allowed(env: Mapping[str, str] | None = None) -> bool:
    """사람이 보는 세션인가 (터미널 · Desktop Code 탭). Orca · SDK 등은 아니다."""
    env = os.environ if env is None else env
    return env.get("CLAUDE_CODE_ENTRYPOINT", "") in signal_rules.ENTRYPOINTS


def on_prompt(
    home: Path,
    payload: dict[str, Any],
    roots: tuple[Path, ...] = (),
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """입력 훅 한 번: 게이트 → 거절 · 놓침 → 지시문(JSON). 지시가 없으면 빈 사전.

    사람이 보는 세션 · 등록 프로젝트가 아니면 기록도 남기지 않고 바로 끝난다.
    """
    prompt = str(payload.get("prompt", ""))
    session = str(payload.get("session_id", ""))
    if not prompt.strip() or not session or not allowed(env):
        return {}
    root = learning.owner(registered_projects(home), Path(str(payload.get("cwd") or ".")))
    if not root:
        return {}
    now = datetime.now()
    stop = signals.gate(prompt)
    if stop:
        signal_log.record(home, Signal(now, session, GATE, reason=stop, project=root), roots)
        return {}
    sigs = signal_log.read(home)
    last = signals.last_asked(sigs, session)
    if last and signal_rules.DECLINE.search(prompt):
        signal_log.record(home, Signal(now, session, DECLINED, last), roots)
        return {}
    if signal_rules.MISSED.search(prompt):
        signal_log.record(
            home, Signal(now, session, MISSED, prompt_hash=signal_log.fingerprint(prompt)), roots
        )
    signal_log.record(home, Signal(now, session, GATE, ask=True, project=root), roots)
    text = signals.directive(
        signals.declined(sigs), _known(home, root), signals.session_asked(sigs, session)
    )
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}


def on_stop(
    home: Path,
    payload: dict[str, Any],
    roots: tuple[Path, ...] = (),
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """끝내기 훅 한 번: 답에 "남길까요?" 줄이 있으면 그 개념을 물음으로 남긴다. 막지 않는다."""
    session = str(payload.get("session_id", ""))
    if not session or not allowed(env):
        return {}
    root = learning.owner(registered_projects(home), Path(str(payload.get("cwd") or ".")))
    asked = signals.asked_in(str(payload.get("last_assistant_message", "")))
    if not root or asked is None:
        return {}
    signal_log.record(home, Signal(datetime.now(), session, ASKED, asked, project=root), roots)
    return {}


def run(kind: str, stdin: IO[str], stdout: IO[str], home: Path | None = None) -> int:
    """훅 한 번. 어떤 실패도 삼키고 0으로 끝난다 (출력 없음)."""
    try:
        payload: Any = json.loads(stdin.read() or "{}")
        if not isinstance(payload, dict):
            return 0
        cfg = start(home)
        data: dict[str, Any] = payload  # pyright: ignore[reportUnknownVariableType]
        handler = {"prompt": on_prompt, "stop": on_stop}.get(kind)
        out = handler(cfg.home, data, cfg.knowledge_roots) if handler else {}
        if out:
            stdout.write(json.dumps(out, ensure_ascii=False))
    except Exception:  # noqa: BLE001 — 훅은 대화를 막지 않는다
        return 0
    return 0


# --- 설치 ---------------------------------------------------------------------

UVX = "uvx --from brainware brainware"


def launcher() -> str:
    """지금 실행 중인 `brainware`를 부르는 방식: uvx로 실행 중이면 uvx, 아니면 실행 파일 경로."""
    if "/uv/archive-" in sys.prefix or "/.cache/uv/" in sys.prefix:
        return UVX
    exe = Path(sys.argv[0]).resolve() if sys.argv and sys.argv[0] else None
    if exe is not None and exe.name == "brainware" and exe.is_file():
        return str(exe)
    return shutil.which("brainware") or UVX


Confirm = Callable[[str], bool]


def _show(plan: cs.Plan, path: Path) -> str:
    lines = [f"설정 파일: {path}"]
    lines += [f"  + {event}: {cmd}" for event, cmd in plan.added]
    lines += [f"  - {event}: {cmd}" for event, cmd in plan.removed]
    return "\n".join(lines)


def _apply(plan: cs.Plan, path: Path, home: Path, roots: tuple[Path, ...], yes: bool,
           confirm: Confirm, what: str) -> str:  # fmt: skip
    if not plan.changed:
        return f"바꿀 것이 없습니다 — {what}"
    shown = _show(plan, path)
    if not yes and not confirm(f"{shown}\n이대로 쓸까요? 다른 훅과 설정은 그대로 둡니다 [y/N] "):
        return f"{shown}\n쓰지 않았습니다"
    backup = cs.write(path, plan, home, roots)
    kept = f"\n원본 보관: {backup}" if backup else ""
    return f"{shown}\n✔ 썼습니다. 새로 여는 Claude Code 세션부터 적용됩니다{kept}"


def install(home: Path, path: Path, *, command: str = "", yes: bool = False,
            confirm: Confirm = lambda _: False, roots: tuple[Path, ...] = ()) -> str:  # fmt: skip
    """두 훅을 더할 내용을 보여 주고, 승인받으면 쓴다. 결과 글을 돌려준다."""
    plan = cs.plan_install(cs.read(path), command or launcher())
    return _apply(plan, path, home, roots, yes, confirm, "이미 설치돼 있습니다")


def uninstall(home: Path, path: Path, *, yes: bool = False,
              confirm: Confirm = lambda _: False, roots: tuple[Path, ...] = ()) -> str:  # fmt: skip
    """Brainware 훅 줄만 뺄 내용을 보여 주고, 승인받으면 쓴다."""
    return _apply(
        cs.plan_uninstall(cs.read(path)), path, home, roots, yes, confirm, "설치돼 있지 않습니다"
    )


def status(home: Path, path: Path) -> str:
    """설치 여부와 최근 7일 한 줄 (게이트 지남 · 물음 · 비율 · 멈춤 · 거절)."""
    have = cs.installed(cs.read(path))
    lines = [f"설정 파일: {path}"]
    lines += [f"  {event}: {have.get(event, '(없음)')}" for event in cs.EVENTS]
    lines.append(signals.week_line(signal_log.read(home), datetime.now()))
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin, sys.stdout))
