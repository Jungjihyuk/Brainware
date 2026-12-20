"""Claude Code 설정에 Brainware 훅 줄만 더하고 뺀다.

등록 프로젝트의 `.claude/settings.local.json`(이 컴퓨터에만 · git에 올리지 않는 파일)에 더하고,
사용자 전역 `~/.claude/settings.json`에서는 옛 Brainware 줄을 빼기만 한다. 그 프로젝트에서
`settings.local.json`이 git에서 무시되지 않으면, 사람이 승인할 때만 `.gitignore`에 한 줄을 덧붙인다.

기록 폴더 밖에 쓰는 곳이라:
- 바꿀 내용을 먼저 만들어 보여 주고(`plan_install` · `plan_uninstall`),
  사람이 승인한 뒤에만 쓴다(`write` · `add_ignore`)
- Brainware 줄(명령이 `brainware … hook prompt|stop`으로 끝나는 것)만 더하고 뺀다.
  다른 키 · 다른 훅은 값 그대로 둔다
- 쓰기 전 원본을 기록 폴더 `backup/`에 남긴다
- 대상은 `.claude` 폴더 안의 `settings.json` · `settings.local.json`과 프로젝트 뿌리의 `.gitignore`
  뿐이며, 지식 저장소 안이면 거부한다
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from brainware.config import UnsafeHomeError, check_home_safe

__all__ = [
    "EVENTS",
    "IGNORED",
    "LOCAL_REL",
    "NOT_REPO",
    "OPEN",
    "TRACKED",
    "Plan",
    "add_ignore",
    "default_path",
    "git_state",
    "installed",
    "is_ours",
    "plan_install",
    "plan_uninstall",
    "project_path",
    "read",
    "write",
]

EVENTS = {"UserPromptSubmit": "prompt", "Stop": "stop"}  # 훅 이벤트 → `brainware hook` 종류
TIMEOUT = 5  # 초
BACKUP_DIR = "backup"


LOCAL_REL = ".claude/settings.local.json"  # 프로젝트 뿌리에서 본 훅 설정 파일
GIT_TIMEOUT = 5  # 초

# 프로젝트 저장소에서 훅 설정 파일의 처지
NOT_REPO = "저장소 아님"
IGNORED = "무시됨"
OPEN = "무시 안 됨"  # 그대로 쓰면 git에 올라갈 수 있다
TRACKED = "이미 올라감"


def default_path() -> Path:
    """사용자 전역 설정 (옛 Brainware 줄을 빼기만 하는 곳)."""
    return Path.home() / ".claude" / "settings.json"


def project_path(root: Path) -> Path:
    """등록 프로젝트의 훅 설정 파일."""
    return root / LOCAL_REL


def git_state(root: Path) -> str:
    """그 프로젝트에서 `settings.local.json`이 git에 어떤 처지인가 (읽기만 한다)."""

    def git(*args: str) -> int:
        done = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, timeout=GIT_TIMEOUT, check=False
        )
        return done.returncode

    try:
        if git("rev-parse", "--is-inside-work-tree") != 0:
            return NOT_REPO
        if git("ls-files", "--error-unmatch", LOCAL_REL) == 0:
            return TRACKED
        return IGNORED if git("check-ignore", "-q", LOCAL_REL) == 0 else OPEN
    except (OSError, subprocess.SubprocessError):
        return NOT_REPO


def is_ours(command: str) -> bool:
    """Brainware가 더한 훅 명령인가 (`brainware … hook prompt|stop`으로 끝남)."""
    words = command.split()
    return len(words) >= 3 and words[-2] == "hook" and words[-1] in EVENTS.values() and any(
        "brainware" in w for w in words[:-2]
    )  # fmt: skip


@dataclass
class Plan:
    """바꿀 내용: 새 설정과, 더하거나 뺄 줄 (이벤트, 명령)."""

    settings: dict[str, Any]
    added: list[tuple[str, str]]
    removed: list[tuple[str, str]]

    @property
    def changed(self) -> bool:
        return bool(self.added or self.removed)


def read(path: Path) -> dict[str, Any]:
    """설정 파일을 읽는다. 없으면 빈 사전, JSON 객체가 아니면 ValueError."""
    if not path.is_file():
        return {}
    data: Any = json.loads(path.read_text(encoding="utf-8") or "{}")
    if not isinstance(data, dict):
        raise ValueError(f"{path}가 JSON 객체가 아니다")
    return data  # pyright: ignore[reportUnknownVariableType]


def _groups(settings: dict[str, Any], event: str) -> list[dict[str, Any]]:
    hooks: dict[str, Any] = settings.setdefault("hooks", {})
    groups: list[dict[str, Any]] = hooks.setdefault(event, [])
    return groups


def _commands(group: dict[str, Any]) -> list[str]:
    hs: list[dict[str, Any]] = group.get("hooks") or []
    return [str(h.get("command", "")) for h in hs]


def installed(settings: dict[str, Any]) -> dict[str, str]:
    """이벤트 → 설치된 Brainware 명령 (없으면 빠짐)."""
    out: dict[str, str] = {}
    hooks: dict[str, Any] = settings.get("hooks") or {}
    for event in EVENTS:
        groups: list[dict[str, Any]] = hooks.get(event) or []
        for g in groups:
            for c in _commands(g):
                if is_ours(c):
                    out.setdefault(event, c)
    return out


def plan_install(settings: dict[str, Any], launcher: str) -> Plan:
    """Brainware 훅 두 줄을 더한 새 설정. 이미 있으면 그 이벤트는 그대로 (두 번 해도 같음)."""
    new = copy.deepcopy(settings)
    have = installed(new)
    added: list[tuple[str, str]] = []
    for event, kind in EVENTS.items():
        if event in have:
            continue
        command = f"{launcher} hook {kind}"
        _groups(new, event).append(
            {"hooks": [{"type": "command", "command": command, "timeout": TIMEOUT}]}
        )
        added.append((event, command))
    return Plan(new, added, [])


def plan_uninstall(settings: dict[str, Any]) -> Plan:
    """Brainware 훅 줄만 뺀 새 설정. 비게 된 묶음 · 이벤트 · hooks만 지운다."""
    new = copy.deepcopy(settings)
    removed: list[tuple[str, str]] = []
    hooks: dict[str, Any] = new.get("hooks") or {}
    for event in EVENTS:
        groups: list[dict[str, Any]] = hooks.get(event) or []
        if not groups:
            continue
        kept_groups: list[dict[str, Any]] = []
        for g in groups:
            hs: list[dict[str, Any]] = g.get("hooks") or []
            mine = [h for h in hs if is_ours(str(h.get("command", "")))]
            removed += [(event, str(h.get("command", ""))) for h in mine]
            if not mine:
                kept_groups.append(g)
            elif len(mine) < len(hs):
                kept_groups.append({**g, "hooks": [h for h in hs if h not in mine]})
        if kept_groups:
            hooks[event] = kept_groups
        else:
            hooks.pop(event, None)
    if "hooks" in new and not new["hooks"]:
        new.pop("hooks")
    return Plan(new, [], removed)


def _outside(target: Path, path: Path, knowledge_roots: tuple[Path, ...]) -> Path:
    for root in knowledge_roots:
        r = root.expanduser().resolve()
        if target == r or r in target.parents:
            raise UnsafeHomeError(f"지식 저장소 안이다: {path}")
    return target


def _check_target(path: Path, knowledge_roots: tuple[Path, ...]) -> Path:
    target = path.expanduser().resolve()
    if (
        target.name not in ("settings.json", "settings.local.json")
        or target.parent.name != ".claude"
    ):
        raise UnsafeHomeError(f"Claude Code 설정 파일이 아니다: {path}")
    return _outside(target, path, knowledge_roots)


def _backup(target: Path, home: Path, prefix: str) -> Path | None:
    if not target.is_file():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = home.expanduser().resolve() / BACKUP_DIR / f"{prefix}-{stamp}.{os.getpid()}.bak"
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_bytes(target.read_bytes())
    return backup


def add_ignore(root: Path, home: Path, knowledge_roots: tuple[Path, ...] = ()) -> Path | None:
    """승인받은 프로젝트의 `.gitignore` 끝에 `settings.local.json` 한 줄만 덧붙인다 (원본 보관)."""
    check_home_safe(home, knowledge_roots)
    target = _outside((root / ".gitignore").expanduser().resolve(), root, knowledge_roots)
    old = target.read_text(encoding="utf-8") if target.is_file() else ""
    if LOCAL_REL in old.splitlines():
        return None
    backup = _backup(target, home, "gitignore")
    sep = "" if not old or old.endswith("\n") else "\n"
    with target.open("a", encoding="utf-8") as f:
        f.write(f"{sep}{LOCAL_REL}\n")
    return backup


def write(
    path: Path, plan: Plan, home: Path, knowledge_roots: tuple[Path, ...] = ()
) -> Path | None:
    """승인받은 계획을 쓴다. 원본이 있으면 기록 폴더 `backup/`에 먼저 남기고 그 경로를 돌려준다."""
    check_home_safe(home, knowledge_roots)
    target = _check_target(path, knowledge_roots)
    backup = _backup(target, home, "claude-settings")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(plan.settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    return backup
