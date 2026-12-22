"""Claude Code 설정에 Brainware 훅 줄만 더하고 뺀다.

사용자 전역 `~/.claude/settings.json`에 더한다 (Orca 봇처럼 작업 폴더가 프로젝트가 아닌 세션에도
닿게). 예전에 등록 프로젝트의 `.claude/settings.local.json`에 넣은 줄은 빼기만 한다.

기록 폴더 밖에 쓰는 곳이라:
- 바꿀 내용을 먼저 만들어 보여 주고(`plan_install` · `plan_uninstall`),
  사람이 승인한 뒤에만 쓴다(`write`)
- Brainware 줄(명령이 `brainware … hook prompt|stop`으로 끝나는 것)만 더하고 뺀다.
  다른 키 · 다른 훅은 값 그대로 둔다
- 쓰기 전 원본을 기록 폴더 `backup/`에 남긴다
- 대상은 `.claude` 폴더 안의 `settings.json` · `settings.local.json`뿐이며, 지식 저장소 안이면
  거부한다

MCP 등록(`~/.claude.json` · 프로젝트 `.mcp.json`)은 읽기만 한다 — `brainware` · 옛 `bw` 두 이름의
명령만 꺼내고, 다른 서버 · `env` 값은 꺼내지 않는다 (`hooks status`가 고칠 명령을 알려 줄 때).

Claude Code 플러그인 `brainware`가 켜져 있는지도 읽기만 한다 — 설정의 `enabledPlugins`
(사용자 · 프로젝트 · 프로젝트 로컬, 뒤가 앞을 이긴다)와
`~/.claude/plugins/installed_plugins.json`의 판.
플러그인이 켜져 있으면 MCP 서버와 훅은 플러그인이 붙이므로, 수동 등록 · 전역 훅 줄은 겹침이다.
"""

from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from brainware.config import UnsafeHomeError, check_home_safe

__all__ = [
    "EVENTS",
    "LOCAL_REL",
    "MCP_NAME",
    "OLD_MCP_NAMES",
    "PLUGIN_HOOK_ENV",
    "PLUGIN_NAME",
    "Plan",
    "default_path",
    "enabled_plugin",
    "installed",
    "installed_plugins_path",
    "is_ours",
    "mcp_commands",
    "plan_install",
    "plan_uninstall",
    "plugin_settings_paths",
    "plugin_version",
    "project_mcp_path",
    "project_path",
    "read",
    "user_mcp_path",
    "write",
]

EVENTS = {"UserPromptSubmit": "prompt", "Stop": "stop"}  # 훅 이벤트 → `brainware hook` 종류
TIMEOUT = 5  # 초
BACKUP_DIR = "backup"


LOCAL_REL = ".claude/settings.local.json"  # 프로젝트 뿌리에서 본 옛 훅 설정 파일
MCP_NAME = "brainware"  # Claude Code에 등록하는 MCP 서버 이름
OLD_MCP_NAMES = ("bw",)  # 예전 등록 이름 — 남아 있으면 지우라고 알린다
PLUGIN_NAME = "brainware"  # Claude Code 플러그인 이름 (설치 id는 `brainware@<마켓>`)
PLUGIN_HOOK_ENV = "BRAINWARE_HOOK"  # 플러그인 훅 명령이 `BRAINWARE_HOOK=plugin`으로 자기를 밝힌다


def plugin_settings_paths(cwd: Path | None = None) -> list[Path]:
    """플러그인 켜짐(`enabledPlugins`)을 읽는 설정 파일 — 뒤가 앞을 이긴다."""
    paths = [default_path()]
    if cwd is not None:
        paths += [cwd / ".claude" / "settings.json", cwd / LOCAL_REL]
    return paths


def enabled_plugin(paths: list[Path]) -> str:
    """켜진 `brainware@<마켓>` 설치 id (없으면 빈 글). 못 읽는 파일은 건너뛴다."""
    state: dict[str, bool] = {}
    for path in paths:
        try:
            raw: object = read(path).get("enabledPlugins")
        except (OSError, ValueError):
            continue
        if not isinstance(raw, dict):
            continue
        for key, on in cast("dict[str, object]", raw).items():
            if key.split("@", 1)[0] == PLUGIN_NAME and "@" in key:
                state[key] = on is True
    return next((k for k, on in state.items() if on), "")


def installed_plugins_path() -> Path:
    """Claude Code가 설치한 플러그인 목록."""
    return Path.home() / ".claude" / "plugins" / "installed_plugins.json"


def plugin_version(key: str) -> str:
    """설치된 플러그인의 판 (모르면 빈 글)."""
    try:
        raw: object = read(installed_plugins_path()).get("plugins")
    except (OSError, ValueError):
        return ""
    entries = cast("dict[str, object]", raw).get(key) if isinstance(raw, dict) else None
    if not isinstance(entries, list) or not entries:
        return ""
    first: object = cast("list[object]", entries)[0]
    return (
        str(cast("dict[str, object]", first).get("version", "")) if isinstance(first, dict) else ""
    )


def user_mcp_path() -> Path:
    """Claude Code 사용자 등록(`claude mcp add -s user`)이 사는 파일."""
    return Path.home() / ".claude.json"


def project_mcp_path(root: Path) -> Path:
    """프로젝트 등록(`.mcp.json`)."""
    return root / ".mcp.json"


def mcp_commands(path: Path) -> dict[str, list[str]]:
    """`brainware` · 옛 이름 등록의 명령(command + args)만. 다른 서버 · `env`는 읽지 않는다."""
    raw: object = read(path).get("mcpServers")
    servers = cast("dict[str, object]", raw) if isinstance(raw, dict) else {}
    out: dict[str, list[str]] = {}
    for name in (MCP_NAME, *OLD_MCP_NAMES):
        entry = servers.get(name)
        if not isinstance(entry, dict):
            continue
        e = cast("dict[str, object]", entry)
        args = e.get("args")
        rest = [str(a) for a in cast("list[object]", args)] if isinstance(args, list) else []
        out[name] = [str(e.get("command", "")), *rest]
    return out


def default_path() -> Path:
    """사용자 전역 설정 (Brainware 훅을 넣는 곳)."""
    return Path.home() / ".claude" / "settings.json"


def project_path(root: Path) -> Path:
    """등록 프로젝트의 옛 훅 설정 파일 (남은 Brainware 줄을 빼기만 하는 곳)."""
    return root / LOCAL_REL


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
    """Brainware 훅 두 줄을 더한 새 설정. 같은 명령이 이미 있으면 그대로 (두 번 해도 같음),
    다른 실행 파일을 부르는 옛 Brainware 줄이 있으면 빼고 새 줄로 바꾼다."""
    want = {event: f"{launcher} hook {kind}" for event, kind in EVENTS.items()}
    have = installed(settings)
    removed: list[tuple[str, str]] = []
    new = copy.deepcopy(settings)
    if any(have.get(e, want[e]) != want[e] for e in EVENTS):
        old = plan_uninstall(settings)
        new, removed, have = old.settings, old.removed, {}
    added: list[tuple[str, str]] = []
    for event, command in want.items():
        if event in have:
            continue
        _groups(new, event).append(
            {"hooks": [{"type": "command", "command": command, "timeout": TIMEOUT}]}
        )
        added.append((event, command))
    return Plan(new, added, removed)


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
    folder = home.expanduser().resolve() / BACKUP_DIR
    folder.mkdir(parents=True, exist_ok=True)
    n = 0
    backup = folder / f"{prefix}-{stamp}.{os.getpid()}.bak"
    while backup.exists():  # 같은 초에 여러 파일을 보관해도 덮어쓰지 않는다
        n += 1
        backup = folder / f"{prefix}-{stamp}.{os.getpid()}.{n}.bak"
    backup.write_bytes(target.read_bytes())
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
