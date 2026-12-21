"""Claude Code 훅 입구: 표준 입력의 JSON을 받아 판정하고 표준 출력에 JSON을 낸다.

- `brainware hook prompt` (입력 훅): 사람이 보는 세션에서 사람이 직접 한 짧은 말이면 (Orca가 붙인
  묶음은 걷어 내고 잰다) `additionalContext`에 "개념 질문이고 확실할 때만 답 끝에 한 줄로 물어라"
  지시와 묻지 말 목록(거절 · 이미 앎 · 이미 물음), 등록 프로젝트 이름 · 작업 폴더 프로젝트를 넣는다.
  물을지 · 어떤 개념인지 · 어느 프로젝트에 남길지는 메인 모델이 정한다.
  게이트 · 거절 · 놓침은 `signals.jsonl`에 남긴다.
- `brainware hook stop` (끝내기 훅): 답에 "남길까요?" 줄이 있으면 그 「개념」을 물음으로 남긴다
  (등록 밖 세션에서도).
  질문이 없어도 다시 쓰게 하지 않는다. 사용자 화면에는 따로 표시하지 않는다.
- `brainware hooks install · uninstall · status`: 등록 프로젝트의 `.claude/settings.local.json`에
  두 훅을 켜고 끈다 (전역 설정의 옛 줄은 빼기만). 바꿀 내용을 먼저 보여 주고 승인받은 뒤에만 쓴다.
- 무엇이 실패하든 아무것도 내지 않고 0으로 끝난다 — 대화를 막지 않는다.
- 재료는 기록 폴더의 파일(설정 · 기록)과 등록 프로젝트의 아는 기술 목록만 읽는다.
  볼트 원본 · Notion · 그래프 계산은 하지 않는다.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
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


def _known(home: Path, root: str, roots: list[Path]) -> list[str]:
    """이미 앎: 프로젝트의 아는 기술(작업 폴더 프로젝트, 없으면 등록 프로젝트 전부)을 먼저,
    그 뒤에 직접 남긴 것 (이름순). 못 읽는 프로젝트는 건너뛴다."""
    names: list[str] = []
    for r in [Path(root)] if root else roots:
        try:
            names += known_tech(r)
        except Exception:  # noqa: BLE001 — 프로젝트 문서를 못 읽어도 지시는 낸다
            pass
    return names + sorted(learning.known(events.from_own(home)))


def allowed(env: Mapping[str, str] | None = None) -> bool:
    """사람이 보는 세션인가: 터미널 · Desktop Code 탭 · VS Code · Orca (작업자 · SDK는 아니다)."""
    env = os.environ if env is None else env
    if env.get("CLAUDE_CODE_ENTRYPOINT", "") not in signal_rules.ENTRYPOINTS:
        return False
    return not env.get(signal_rules.WORKER_ENV, "").startswith(signal_rules.WORKER_HANDLE)


def on_prompt(
    home: Path,
    payload: dict[str, Any],
    roots: tuple[Path, ...] = (),
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """입력 훅 한 번: 게이트 → 거절 · 놓침 → 지시문(JSON). 지시가 없으면 빈 사전.

    사람이 보는 세션이 아니면 기록도 남기지 않고 바로 끝난다. 등록 프로젝트 밖이어도 끝내지 않고
    작업 폴더 프로젝트를 "없음"으로 둔다 (어느 프로젝트 이야기인지는 모델이 고른다).
    """
    prompt = str(payload.get("prompt", ""))
    session = str(payload.get("session_id", ""))
    if not prompt.strip() or not session or not allowed(env):
        return {}
    projects = registered_projects(home)
    root = learning.owner(projects, Path(str(payload.get("cwd") or ".")))
    now = datetime.now()
    text = signals.said(prompt)
    stop = signals.gate(text)
    if stop:
        signal_log.record(home, Signal(now, session, GATE, reason=stop, project=root), roots)
        return {}
    sigs = signal_log.read(home)
    last = signals.last_asked(sigs, session)
    if last and signal_rules.DECLINE.search(text):
        signal_log.record(home, Signal(now, session, DECLINED, last), roots)
        return {}
    if signal_rules.MISSED.search(text):
        signal_log.record(
            home, Signal(now, session, MISSED, prompt_hash=signal_log.fingerprint(text)), roots
        )
    signal_log.record(home, Signal(now, session, GATE, ask=True, project=root), roots)
    context = signals.directive(
        signals.declined(sigs),
        _known(home, root, projects),
        signals.session_asked(sigs, session),
        [Path(p).name for p in projects],
        Path(root).name if root else "",
    )
    return {
        "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context}
    }


def on_stop(
    home: Path,
    payload: dict[str, Any],
    roots: tuple[Path, ...] = (),
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """끝내기 훅 한 번: 답에 "남길까요?" 줄이 있으면 그 개념을 물음으로 남긴다. 막지 않는다.

    사람이 보는 세션이면 등록 프로젝트 밖(봇 대화 등)에서도 남긴다 — 다음 입력의 거절 판정과
    "이미 물음" 목록에 쓴다. 프로젝트 칸은 작업 폴더가 든 등록 프로젝트 (없으면 빈 값).
    """
    session = str(payload.get("session_id", ""))
    if not session or not allowed(env):
        return {}
    asked = signals.asked_in(str(payload.get("last_assistant_message", "")))
    if asked is None:
        return {}
    root = learning.owner(registered_projects(home), Path(str(payload.get("cwd") or ".")))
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


@dataclass
class _Target:
    """설정 파일 하나와 바꿀 계획. `root`가 비었으면 사용자 전역 설정(빼기만)."""

    path: Path
    plan: cs.Plan
    root: str = ""
    git: str = cs.NOT_REPO


def _roots(home: Path, project: Path | None) -> list[Path]:
    roots = [Path(r) for r in registered_projects(home)]
    if project is None:
        return roots
    want = project.expanduser().resolve()
    picked = [r for r in roots if r.expanduser().resolve() == want]
    if not picked:
        raise ValueError(f"등록한 프로젝트가 아닙니다: {project} (brainware init으로 먼저 등록)")
    return picked


def _old_global(path: Path) -> list[_Target]:
    plan = cs.plan_uninstall(cs.read(path))
    return [_Target(path, plan)] if plan.changed else []


def _show(targets: list[_Target]) -> str:
    lines: list[str] = []
    for t in targets:
        where = f"프로젝트 {t.root}" if t.root else "사용자 전역 설정 (옛 Brainware 줄 빼기)"
        lines.append(f"{where}\n  설정 파일: {t.path}")
        lines += [f"  + {event}: {cmd}" for event, cmd in t.plan.added]
        lines += [f"  - {event}: {cmd}" for event, cmd in t.plan.removed]
        if t.git == cs.OPEN:
            lines.append(
                f"  ! 이 파일이 git에서 무시되지 않습니다 — .gitignore에 {cs.LOCAL_REL} "
                "한 줄을 더할지 따로 묻습니다"
            )
    return "\n".join(lines)


def _write(t: _Target, home: Path, roots: tuple[Path, ...]) -> str:
    backup = cs.write(t.path, t.plan, home, roots)
    kept = f" (원본 보관: {backup})" if backup else ""
    return f"✔ {t.path}{kept}"


def install(
    home: Path,
    *,
    project: Path | None = None,
    command: str = "",
    yes: bool = False,
    confirm: Confirm = lambda _: False,
    roots: tuple[Path, ...] = (),
) -> str:
    """등록 프로젝트마다 settings.local.json에 두 훅을 더하고 전역의 옛 줄을 뺄 계획을 보여 주고,
    승인받으면 쓴다. git에서 무시되지 않는 프로젝트는 `.gitignore` 한 줄을 따로 묻는다."""
    launch = command or launcher()
    targets: list[_Target] = []
    notes: list[str] = []
    for r in _roots(home, project):
        path = cs.project_path(r)
        plan = cs.plan_install(cs.read(path), launch)
        if not plan.changed:
            continue
        git = cs.git_state(r)
        if git == cs.TRACKED:
            notes.append(f"건너뜀: {path}가 이미 git에 올라가 있어 쓰지 않습니다")
            continue
        targets.append(_Target(path, plan, str(r), git))
    targets += _old_global(cs.default_path())
    if not targets:
        return "\n".join([*notes, "바꿀 것이 없습니다 — 이미 설치돼 있습니다"])
    shown = "\n".join([_show(targets), *notes])
    if not yes and not confirm(f"{shown}\n이대로 쓸까요? 다른 훅과 설정은 그대로 둡니다 [y/N] "):
        return f"{shown}\n쓰지 않았습니다"
    done: list[str] = []
    for t in targets:
        if t.git == cs.OPEN:
            ask = (
                f"{t.root}: .gitignore에 {cs.LOCAL_REL} 한 줄을 더할까요? "
                "거절하면 이 프로젝트에는 쓰지 않습니다 [y/N] "
            )
            if not yes and not confirm(ask):
                done.append(f"건너뜀: {t.root} (.gitignore를 고치지 않기로 해 쓰지 않음)")
                continue
            backup = cs.add_ignore(Path(t.root), home, roots)
            kept = f" (원본 보관: {backup})" if backup else ""
            done.append(f"✔ {Path(t.root) / '.gitignore'}에 {cs.LOCAL_REL} 한 줄{kept}")
        done.append(_write(t, home, roots))
    return "\n".join([shown, *done, "새로 여는 Claude Code 세션부터 적용됩니다"])


def uninstall(
    home: Path,
    *,
    project: Path | None = None,
    yes: bool = False,
    confirm: Confirm = lambda _: False,
    roots: tuple[Path, ...] = (),
) -> str:
    """등록 프로젝트 · 전역 설정에서 Brainware 훅 줄만 뺄 계획을 보여 주고, 승인받으면 쓴다."""
    targets: list[_Target] = []
    for r in _roots(home, project):
        path = cs.project_path(r)
        plan = cs.plan_uninstall(cs.read(path))
        if plan.changed:
            targets.append(_Target(path, plan, str(r)))
    targets += _old_global(cs.default_path())
    if not targets:
        return "바꿀 것이 없습니다 — 설치돼 있지 않습니다"
    shown = _show(targets)
    if not yes and not confirm(f"{shown}\n이대로 쓸까요? 다른 훅과 설정은 그대로 둡니다 [y/N] "):
        return f"{shown}\n쓰지 않았습니다"
    return "\n".join([shown, *(_write(t, home, roots) for t in targets)])


def status(home: Path) -> str:
    """등록 프로젝트마다 설치 여부, 전역의 옛 줄, 최근 7일 한 줄."""
    lines: list[str] = []
    for r in _roots(home, None):
        have = cs.installed(cs.read(cs.project_path(r)))
        on = "켜짐" if len(have) == len(cs.EVENTS) else ("일부만" if have else "꺼짐")
        lines.append(f"{r}: {on}")
    if not lines:
        lines.append("등록한 프로젝트가 없습니다 — 훅은 등록 프로젝트에서만 켭니다")
    if cs.installed(cs.read(cs.default_path())):
        lines.append(
            f"! 전역 {cs.default_path()}에 옛 Brainware 훅 줄이 있습니다 — "
            "hooks install이 빼자고 합니다"
        )
    lines.append(signals.week_line(signal_log.read(home), datetime.now()))
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin, sys.stdout))
