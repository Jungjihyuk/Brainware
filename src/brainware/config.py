"""설정: 기록 폴더(~/.brainware)와 볼트 경로 · 열린 범위.

설정 파일은 `$BRAINWARE_HOME/config.toml` (기본 `~/.brainware/config.toml`).
기록 폴더가 볼트(지식 저장소) 안을 가리키면 시작하지 않는다 (볼트에 쓰지 않으려고).
"""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from brainware.sources.readonly import Scope, ScopeError, check_rel

# 읽을 · 닫을 폴더는 사람이 고른다 (`brainware init`). 기본값은 비어 있다 — 읽을 폴더가
# 없으면 볼트를 읽지 않는다
DEFAULT_ALLOW: tuple[str, ...] = ()
DEFAULT_DENY: tuple[str, ...] = ()
CONFIG_NAME = "config.toml"
# 화면을 그리지 못하는 로컬 세션에서 화면 대시보드를 기본 브라우저로 열지 (`[dashboard] open`)
# ask = 대화마다 처음 한 번 묻는다 (기본) · always = 묻지 않고 처음 한 번 연다 · never = 열지 않는다
OPEN_ASK, OPEN_ALWAYS, OPEN_NEVER = "ask", "always", "never"
OPEN_VALUES = (OPEN_ASK, OPEN_ALWAYS, OPEN_NEVER)
INIT_HINT = "터미널에서 `brainware init`을 실행해 볼트 경로와 읽을 폴더를 골라 주세요"


class UnsafeHomeError(RuntimeError):
    """기록 폴더가 지식 저장소 안에 있다."""


@dataclass(frozen=True)
class VaultConfig:
    path: Path
    allow: tuple[str, ...] = DEFAULT_ALLOW
    deny: tuple[str, ...] = DEFAULT_DENY
    write_dir: str = ""  # 승인한 새 노트를 만드는 폴더 (볼트 기준). 비면 만들기 꺼짐
    # 사람이 허락한 템플릿 폴더 (볼트 기준). 보호할 폴더 안이어도 바로 안의 .md만 읽는다
    templates: str = ""

    def __post_init__(self) -> None:
        scope = self.scope()  # 범위가 안전하지 않으면 시작하지 않는다 (ScopeError)
        if self.templates:
            parts = check_rel(self.templates)
            if any(x.startswith(".") for x in parts):
                raise ScopeError(f"템플릿 폴더 '{self.templates}'는 숨김 폴더일 수 없습니다")
        if self.write_dir:
            check_rel(self.write_dir)
            if scope.is_denied(self.write_dir):
                raise ScopeError(f"쓰기 폴더 '{self.write_dir}'가 보호할 폴더 안에 있습니다")

    def scope(self) -> Scope:
        return Scope(self.path, self.allow, self.deny)

    def write_root(self) -> Path | None:
        """승인한 새 노트를 만들 폴더. 설정에 없으면 None (만들기 꺼짐)."""
        return self.path / self.write_dir if self.write_dir else None

    def write_warning(self) -> str:
        """쓰기 폴더가 읽을 폴더 밖이면 경고 한 줄 (만든 노트가 이해한 개념에 들어가지 않는다)."""
        if self.write_dir and not self.scope().is_open(f"{self.write_dir}/_"):
            return (
                f"쓰기 폴더 '{self.write_dir}'가 읽을 폴더({', '.join(self.allow)})에 "
                "들어 있지 않습니다. 이 폴더에 만든 노트는 Brainware가 읽지 않으므로, "
                "노트로 정리해도 이해한 개념에 포함되지 않습니다. "
                "읽을 폴더 안에 있는 폴더를 골라 주세요"
            )
        return ""


@dataclass(frozen=True)
class Config:
    home: Path
    vault: VaultConfig | None = None
    knowledge_roots: tuple[Path, ...] = field(default_factory=tuple)
    dashboard_open: str = OPEN_ASK


def default_home() -> Path:
    env = os.environ.get("BRAINWARE_HOME")
    return Path(env).expanduser() if env else Path.home() / ".brainware"


def _ident(p: Path) -> tuple[int, int] | None:
    try:
        st = p.stat()
    except OSError:
        return None
    return (st.st_dev, st.st_ino)


def _is_within(child: Path, parent: Path) -> bool:
    """child 가 parent 자체이거나 그 안인가.

    심볼릭 링크를 풀고, 대소문자를 가리지 않는 파일 시스템(macOS)과 하드 링크도 잡도록
    글자 비교(casefold)와 inode 비교를 함께 쓴다.
    """
    child_r = child.expanduser().resolve()
    parent_r = parent.expanduser().resolve()
    chain = [child_r, *child_r.parents]
    p_key = str(parent_r).casefold()
    if any(str(c).casefold() == p_key for c in chain):
        return True
    p_id = _ident(parent_r)
    return p_id is not None and any(_ident(c) == p_id for c in chain)


def check_home_safe(home: Path, knowledge_roots: tuple[Path, ...]) -> None:
    """기록 폴더가 지식 저장소 안(또는 그 자체)이거나, 지식 저장소를 품고 있으면 거부한다."""
    for root in knowledge_roots:
        if _is_within(home, root):
            raise UnsafeHomeError(
                f"기록 폴더 {home} 가 지식 저장소 {root} 안에 있어 시작하지 않는다"
            )
        if _is_within(root, home):
            raise UnsafeHomeError(
                f"기록 폴더 {home} 가 지식 저장소 {root} 를 품고 있어 시작하지 않는다"
            )


def _str_tuple(value: object, default: tuple[str, ...]) -> tuple[str, ...]:
    if isinstance(value, list):
        items: list[object] = value  # pyright: ignore[reportUnknownVariableType]
        return tuple(str(x) for x in items)
    return default


def load_config(home: Path | None = None) -> Config:
    home = home or default_home()
    vault: VaultConfig | None = None
    extra: tuple[Path, ...] = ()
    cfg_file = home / "config.toml"
    if cfg_file.is_file():
        with cfg_file.open("rb") as f:
            data = tomllib.load(f)
        v = data.get("vault")
        if isinstance(v, dict) and "path" in v:
            vd: dict[str, object] = v  # pyright: ignore[reportUnknownVariableType]
            vault = VaultConfig(
                path=Path(str(vd["path"])).expanduser(),
                allow=_str_tuple(vd.get("allow"), DEFAULT_ALLOW),
                deny=_str_tuple(vd.get("deny"), DEFAULT_DENY),
                write_dir=str(vd.get("write_dir", "") or "").strip(),
                templates=str(vd.get("templates", "") or "").strip(),
            )
        k = data.get("knowledge")
        if isinstance(k, dict):
            kd: dict[str, object] = k  # pyright: ignore[reportUnknownVariableType]
            extra = tuple(Path(r).expanduser() for r in _str_tuple(kd.get("roots"), ()))
        opened = dashboard_open_in(data)
    else:
        opened = OPEN_ASK
    roots = ((vault.path,) if vault else ()) + extra
    check_home_safe(home, roots)
    return Config(home=home, vault=vault, knowledge_roots=roots, dashboard_open=opened)


def dashboard_open_in(data: dict[str, object]) -> str:
    """읽은 설정의 `[dashboard] open`. 없거나 모르는 값이면 ask."""
    d = data.get("dashboard")
    if not isinstance(d, dict):
        return OPEN_ASK
    dd: dict[str, object] = d  # pyright: ignore[reportUnknownVariableType]
    v = str(dd.get("open", "")).strip().lower()
    return v if v in OPEN_VALUES else OPEN_ASK


DASHBOARD_COMMENT = (
    "# open = 터미널 등 화면이 뜨지 않는 곳에서 화면 대시보드를 기본 브라우저로 열지"
    " (ask 대화마다 처음 한 번 묻기 · always 늘 열기 · never 열지 않기)"
)


def with_dashboard_open(text: str, value: str) -> str:
    """설정 글의 `[dashboard] open` 줄만 바꾼다 (없으면 표를 끝에 더함). 다른 줄 · 주석은 그대로."""
    if value not in OPEN_VALUES:
        raise ValueError(f"open은 {' · '.join(OPEN_VALUES)} 중 하나입니다: {value!r}")
    line = f"open = {_toml(value)}"
    lines = text.splitlines()
    head = next((i for i, x in enumerate(lines) if x.strip() == "[dashboard]"), None)
    if head is None:
        body = text.rstrip("\n")
        return (body + "\n\n" if body else "") + f"[dashboard]\n{DASHBOARD_COMMENT}\n{line}\n"
    end = next(
        (i for i in range(head + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines)
    )
    for i in range(head + 1, end):
        if lines[i].split("=", 1)[0].strip() == "open" and "=" in lines[i]:
            lines[i] = line
            break
    else:
        lines.insert(head + 1, line)
    return "\n".join(lines) + "\n"


def start(home: Path | None = None, vault_override: Path | None = None) -> Config:
    """모든 화면(CLI · MCP · 로컬 화면)의 시작점. 위험하면 아무 일도 하기 전에 거부한다."""
    cfg = load_config(home)
    if vault_override is None:
        return cfg
    vault = VaultConfig(
        path=vault_override.expanduser(),
        allow=cfg.vault.allow if cfg.vault else DEFAULT_ALLOW,
        deny=cfg.vault.deny if cfg.vault else DEFAULT_DENY,
        write_dir=cfg.vault.write_dir if cfg.vault else "",
        templates=cfg.vault.templates if cfg.vault else "",
    )
    roots = (vault.path, *cfg.knowledge_roots)
    check_home_safe(cfg.home, roots)
    return Config(home=cfg.home, vault=vault, knowledge_roots=roots)


def setup_problem(home: Path | None = None) -> str:
    """설정이 모자라면 무엇이 모자란지와 할 일을 한 줄로. 괜찮으면 빈 글."""
    f = (home or default_home()) / CONFIG_NAME
    if not f.is_file():
        return f"⚙ 설정이 없습니다 ({f}). {INIT_HINT}."
    try:
        with f.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as e:
        return f"⚙ 설정 파일을 읽지 못했습니다 ({f}: {e}). {INIT_HINT}."
    v = data.get("vault")
    if not isinstance(v, dict) or "path" not in v:
        return f"⚙ 설정에 볼트 경로가 없습니다 ({f}). {INIT_HINT}."
    vd: dict[str, object] = v  # pyright: ignore[reportUnknownVariableType]
    if not _str_tuple(vd.get("allow"), DEFAULT_ALLOW):
        return f"⚙ 읽을 폴더가 없어 볼트를 읽지 않았습니다 ({f}). {INIT_HINT}."
    return ""


def _toml(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)  # JSON 글자열은 TOML 기본 글자열로도 맞다


def _toml_list(items: tuple[str, ...] | list[str]) -> str:
    return "[" + ", ".join(_toml(x) for x in items) + "]"


def render(
    vault: VaultConfig,
    projects: list[str] | None = None,
    knowledge: list[str] | None = None,
    dashboard_open: str = "",
) -> str:
    """설정 파일 글 (TOML). `brainware init`이 쓴다. 프로젝트 · 지식 저장소 경로는 그대로 옮긴다."""
    lines = [
        "# Brainware 설정 파일입니다. `brainware init`으로 다시 만들거나 직접 고쳐도 됩니다.",
        "# allow = 읽을 폴더 · deny = 보호할 폴더 (열지 않음)",
        "# write_dir = 승인한 새 노트를 만들 폴더",
        "# templates = 읽어도 되는 템플릿 폴더 (보호할 폴더 안이어도 바로 안의 .md만 읽음)",
        "[vault]",
        f"path = {_toml(str(vault.path))}",
        f"allow = {_toml_list(vault.allow)}",
        f"deny = {_toml_list(vault.deny)}",
    ]
    if vault.write_dir:
        lines.append(f"write_dir = {_toml(vault.write_dir)}")
    if vault.templates:
        lines.append(f"templates = {_toml(vault.templates)}")
    if projects:
        lines += ["", "[projects]", f"paths = {_toml_list(projects)}"]
    if knowledge:
        lines += ["", "[knowledge]", f"roots = {_toml_list(knowledge)}"]
    if dashboard_open in (OPEN_ALWAYS, OPEN_NEVER):  # 고른 값은 init을 다시 해도 남는다
        lines += ["", "[dashboard]", DASHBOARD_COMMENT, f"open = {_toml(dashboard_open)}"]
    return "\n".join(lines) + "\n"
