"""Claude Code 훅 입구: 표준 입력의 JSON을 받아 판정하고 표준 출력에 JSON을 낸다.

- `brainware hook prompt` (입력 훅): 사람이 보는 세션에서 사람이 직접 한 짧은 말이면 (Orca가 붙인
  묶음은 걷어 내고 잰다) `additionalContext`에 "개념 질문이고 확실할 때만 답 끝에 한 줄로 물어라"
  지시와 묻지 말 목록(거절 · 이미 앎 · 이미 물음), 등록 프로젝트 이름 · 작업 폴더 프로젝트를 넣는다.
  물을지 · 어떤 개념인지 · 어느 프로젝트에 남길지는 메인 모델이 정한다.
  게이트 · 거절 · 놓침은 `signals.jsonl`에 남긴다.
- `brainware hook stop` (끝내기 훅): 답에 "남길까요?" 줄이 있으면 그 「개념」을 물음으로 남긴다
  (등록 밖 세션에서도).
  질문이 없어도 다시 쓰게 하지 않는다. 사용자 화면에는 따로 표시하지 않는다.
- `brainware hooks install · uninstall · status`: 사용자 전역 `~/.claude/settings.json`에 두 훅을
  켜고 끈다 (등록 프로젝트 `settings.local.json`의 옛 줄은 빼기만). 바꿀 내용을 먼저 보여 주고
  승인받은 뒤에만 쓴다.
- 플러그인 `brainware`가 켜져 있으면 훅은 플러그인이 붙인다. 전역 설정에 남은 Brainware 훅 줄이
  불리면 아무것도 하지 않고 끝난다 (지시 · 기록이 두 번 되지 않게). 플러그인 훅은 명령 앞의
  `BRAINWARE_HOOK=plugin`으로 알아본다. `hooks install`은 플러그인이 켜져 있으면 쓰지 않는다.
- 무엇이 실패하든 아무것도 내지 않고 0으로 끝난다 — 대화를 막지 않는다.
- 재료는 기록 폴더의 파일(설정 · 기록)과 등록 프로젝트의 아는 기술 목록만 읽는다.
  볼트 원본 · Notion · 그래프 계산은 하지 않는다.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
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

__all__ = [
    "allowed",
    "from_plugin",
    "install",
    "launcher",
    "on_prompt",
    "on_stop",
    "run",
    "shadowed",
    "status",
    "uninstall",
]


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


def from_plugin(env: Mapping[str, str] | None = None) -> bool:
    """플러그인이 붙인 훅인가 (명령 앞의 `BRAINWARE_HOOK=plugin`)."""
    env = os.environ if env is None else env
    return env.get(cs.PLUGIN_HOOK_ENV, "") == "plugin"


def shadowed(payload: Mapping[str, Any], env: Mapping[str, str] | None = None) -> bool:
    """전역 설정의 훅 줄인데 플러그인이 켜져 있어 플러그인 훅이 같은 일을 하는가."""
    if from_plugin(env):
        return False
    cwd = payload.get("cwd")
    return bool(cs.enabled_plugin(cs.plugin_settings_paths(Path(str(cwd)) if cwd else None)))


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
    if not prompt.strip() or not session or not allowed(env) or shadowed(payload, env):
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
    if not session or not allowed(env) or shadowed(payload, env):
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


def worktree_of(command: str) -> Path | None:
    """훅 명령의 실행 파일이 git 작업 폴더 안이면 그 폴더 (브랜치를 따라 판이 바뀐다)."""
    words = command.split()
    exe = Path(words[0]) if words else None
    if exe is None or not exe.is_absolute():
        return None
    above_home = {Path.home(), *Path.home().parents}  # 홈 폴더를 통째로 git에 둔 경우는 빼고
    return next((d for d in exe.parents if d not in above_home and (d / ".git").exists()), None)


def worktree_note(command: str) -> str:
    """작업 폴더 판이면 알리는 한 줄 (아니면 빈 글)."""
    root = worktree_of(command)
    if root is None:
        return ""
    return (
        f"! 이 명령은 git 작업 폴더 {root} 안의 판이라 브랜치를 바꾸면 훅도 바뀝니다 — "
        "고정 설치본: uv tool install brainware 뒤 ~/.local/bin/brainware hooks install"
    )


Confirm = Callable[[str], bool]


@dataclass
class _Target:
    """설정 파일 하나와 바꿀 계획. `root`가 있으면 그 등록 프로젝트의 옛 줄 빼기."""

    path: Path
    plan: cs.Plan
    root: str = ""


def _leftovers(home: Path) -> list[_Target]:
    """등록 프로젝트 `settings.local.json`에 남은 옛 Brainware 줄을 빼는 계획."""
    out: list[_Target] = []
    for r in registered_projects(home):
        path = cs.project_path(Path(r))
        plan = cs.plan_uninstall(cs.read(path))
        if plan.changed:
            out.append(_Target(path, plan, str(r)))
    return out


def _show(targets: list[_Target]) -> str:
    lines: list[str] = []
    for t in targets:
        where = f"프로젝트 {t.root} (옛 Brainware 줄 빼기)" if t.root else "사용자 전역 설정"
        lines.append(f"{where}\n  설정 파일: {t.path}")
        lines += [f"  + {event}: {cmd}" for event, cmd in t.plan.added]
        lines += [f"  - {event}: {cmd}" for event, cmd in t.plan.removed]
    return "\n".join(lines)


def _apply(
    targets: list[_Target],
    home: Path,
    roots: tuple[Path, ...],
    yes: bool,
    confirm: Confirm,
    nothing: str,
    note: str = "",
) -> str:
    if not targets:
        return "\n".join(filter(None, [note, f"바꿀 것이 없습니다 — {nothing}"]))
    shown = "\n".join(filter(None, [note, _show(targets)]))
    if not yes and not confirm(f"{shown}\n이대로 쓸까요? 다른 훅과 설정은 그대로 둡니다 [y/N] "):
        return f"{shown}\n쓰지 않았습니다"
    done: list[str] = []
    for t in targets:
        backup = cs.write(t.path, t.plan, home, roots)
        done.append(f"✔ {t.path}" + (f" (원본 보관: {backup})" if backup else ""))
    return "\n".join([shown, *done, "새로 여는 Claude Code 세션부터 적용됩니다"])


def install(
    home: Path,
    *,
    command: str = "",
    yes: bool = False,
    confirm: Confirm = lambda _: False,
    roots: tuple[Path, ...] = (),
) -> str:
    """전역 설정에 두 훅을 더하고 등록 프로젝트의 옛 줄을 뺄 계획을 보여 주고, 승인받으면 쓴다.
    플러그인 `brainware`가 켜져 있으면 쓰지 않는다 (플러그인이 훅을 붙인다)."""
    plugin = cs.enabled_plugin(cs.plugin_settings_paths(Path.cwd()))
    if plugin:
        return (f"플러그인 {plugin}이 켜져 있어 훅을 이미 붙입니다 — 쓰지 않았습니다. "
                "겹치는 등록 · 훅 줄은 brainware hooks status로 보세요")  # fmt: skip
    path = cs.default_path()
    command = command or launcher()
    plan = cs.plan_install(cs.read(path), command)
    targets = ([_Target(path, plan)] if plan.changed else []) + _leftovers(home)
    note = worktree_note(command)
    return _apply(targets, home, roots, yes, confirm, "이미 설치돼 있습니다", note)


def uninstall(
    home: Path,
    *,
    yes: bool = False,
    confirm: Confirm = lambda _: False,
    roots: tuple[Path, ...] = (),
) -> str:
    """전역 설정과 등록 프로젝트에서 Brainware 훅 줄만 뺄 계획을 보여 주고, 승인받으면 쓴다."""
    path = cs.default_path()
    plan = cs.plan_uninstall(cs.read(path))
    targets = ([_Target(path, plan)] if plan.changed else []) + _leftovers(home)
    return _apply(targets, home, roots, yes, confirm, "설치돼 있지 않습니다")


ADD_MCP = f"claude mcp add {cs.MCP_NAME} -s user -- ~/.local/bin/brainware-mcp"


def version_of(exe: str) -> str:
    """실행 파일에 `--version`을 물어 판을 읽는다 (5초, 못 읽으면 빈 글)."""
    try:
        done = subprocess.run(
            [exe, "--version"], capture_output=True, text=True, timeout=5, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    words = done.stdout.split()
    return words[-1] if done.returncode == 0 and len(words) == 2 else ""


def _pinned(words: list[str]) -> str:
    """`uvx --from brainware==0.3.0 …`처럼 명령에 적힌 판."""
    return next((w.split("==", 1)[1] for w in words if w.startswith("brainware==")), "")


def _where(words: list[str], exe: Path | None) -> tuple[str, Path | None]:
    """명령이 부르는 판과, 작업 폴더 판이면 그 폴더."""
    if "--directory" in words[:-1]:  # uv run --directory <폴더> — 그 폴더의 지금 브랜치
        root = Path(words[words.index("--directory") + 1]).expanduser()
        return "", root
    root = worktree_of(" ".join(words))
    return (_pinned(words) or (version_of(str(exe)) if exe else "")), root


def _label(version: str, root: Path | None) -> str:
    return f"작업 폴더 {root}" if root else (f"판 {version}" if version else "판 모름")


def _hook_line(home: Path) -> tuple[list[str], str]:
    have = cs.installed(cs.read(cs.default_path()))
    if not have:
        return [], ""
    exe = next(iter(have.values())).rsplit(" hook ", 1)[0]
    words = exe.split()
    version, root = _where(words, Path(words[0]) if Path(words[0]).is_absolute() else None)
    lines = [f"훅 명령: {exe} ({_label(version, root)})"]
    if root:
        lines.append(worktree_note(exe) or f"! 훅이 작업 폴더 {root}의 판을 부릅니다")
    return lines, "" if root else version


def _mcp_lines(home: Path) -> tuple[list[str], str]:
    try:
        found = cs.mcp_commands(cs.user_mcp_path())
    except (OSError, ValueError):
        return [f"Claude Code 등록: {cs.user_mcp_path()}를 읽지 못했습니다"], ""
    lines: list[str] = []
    version = ""
    argv = found.get(cs.MCP_NAME)
    if argv:
        exe = Path(argv[0]).expanduser()
        sibling = exe.with_name("brainware") if exe.name == "brainware-mcp" else None
        version, root = _where(argv, sibling if exe.is_absolute() else None)
        lines.append(f"Claude Code 등록 {cs.MCP_NAME}: {' '.join(argv)} ({_label(version, root)})")
        if root:
            lines.append(f"! {cs.MCP_NAME} 등록이 작업 폴더 {root}의 판을 돌립니다 — "
                         f"claude mcp remove {cs.MCP_NAME} -s user 뒤 {ADD_MCP}")  # fmt: skip
            version = ""
    else:
        lines.append(f"! Claude Code에 {cs.MCP_NAME} 등록이 없습니다 — {ADD_MCP}")
    for old in cs.OLD_MCP_NAMES:
        if old in found:
            lines.append(f"! Claude Code에 옛 {old} 등록이 남아 있습니다 — "
                         f"claude mcp remove {old} -s user")  # fmt: skip
    for r in registered_projects(home):
        path = cs.project_mcp_path(Path(r))
        try:
            olds = [n for n in cs.mcp_commands(path) if n in cs.OLD_MCP_NAMES]
        except (OSError, ValueError):
            continue
        lines += [f"! {path}에 옛 {n} 등록이 남아 있습니다 — 그 파일에서 {n} 항목을 지우세요"
                  for n in olds]  # fmt: skip
    return lines, version


def _plugin_lines(home: Path, plugin: str) -> list[str]:
    """플러그인이 켜졌을 때: 플러그인 한 줄과, 겹치는 수동 등록 · 전역 훅 줄마다 지울 명령 한 줄."""
    version = cs.plugin_version(plugin)
    lines = [f"플러그인 {plugin}: 켜짐" + (f" (판 {version})" if version else "")]
    have = cs.installed(cs.read(cs.default_path()))
    if have:
        exe = next(iter(have.values())).rsplit(" hook ", 1)[0]
        lines.append(f"! 플러그인과 겹침: 전역 훅 줄 ({exe}) — brainware hooks uninstall")
    try:
        found = cs.mcp_commands(cs.user_mcp_path())
    except (OSError, ValueError):
        found = {}
        lines.append(f"Claude Code 등록: {cs.user_mcp_path()}를 읽지 못했습니다")
    lines += [f"! 플러그인과 겹침: Claude Code 사용자 등록 {name} — "
              f"claude mcp remove {name} -s user" for name in found]  # fmt: skip
    for r in registered_projects(home):
        path = cs.project_mcp_path(Path(r))
        try:
            olds = [n for n in cs.mcp_commands(path) if n in cs.OLD_MCP_NAMES]
        except (OSError, ValueError):
            continue
        lines += [f"! {path}에 옛 {n} 등록이 남아 있습니다 — 그 파일에서 {n} 항목을 지우세요"
                  for n in olds]  # fmt: skip
    return lines


def status(home: Path) -> str:
    """플러그인 또는 전역 훅 · 훅 · 등록의 명령과 판 · 겹침 · 남은 옛 줄 · 최근 7일."""
    plugin = cs.enabled_plugin(cs.plugin_settings_paths(Path.cwd()))
    if plugin:
        lines = _plugin_lines(home, plugin)
    else:
        have = cs.installed(cs.read(cs.default_path()))
        on = "켜짐" if len(have) == len(cs.EVENTS) else ("일부만" if have else "꺼짐")
        lines = [f"전역 {cs.default_path()}: {on}"]
        hook, hook_v = _hook_line(home)
        mcp, mcp_v = _mcp_lines(home)
        lines += hook + mcp
        if hook_v and mcp_v and hook_v != mcp_v:
            lines.append(f"! 훅(판 {hook_v})과 MCP(판 {mcp_v})의 판이 다릅니다 — "
                         "MCP와 같은 설치본으로 brainware hooks install을 다시 하세요")  # fmt: skip
    lines += [
        f"! {t.path}에 옛 Brainware 훅 줄이 남아 있습니다 — hooks install이 빼자고 합니다"
        for t in _leftovers(home)
    ]
    lines.append(signals.week_line(signal_log.read(home), datetime.now()))
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin, sys.stdout))
