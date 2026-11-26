"""설정: 기록 폴더(~/.brainware)와 볼트 경로 · 열린 범위.

설정 파일은 `$BRAINWARE_HOME/config.toml` (기본 `~/.brainware/config.toml`).
기록 폴더가 볼트(지식 저장소) 안을 가리키면 시작하지 않는다 (R1, AC-S3).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from brainware.sources.readonly import Scope, ScopeError, check_rel

DEFAULT_ALLOW = ("2. Study", "3. Projects")
DEFAULT_DENY = ("4. Work", "1. Life Canvas")


class UnsafeHomeError(RuntimeError):
    """기록 폴더가 지식 저장소 안에 있다."""


@dataclass(frozen=True)
class VaultConfig:
    path: Path
    allow: tuple[str, ...] = DEFAULT_ALLOW
    deny: tuple[str, ...] = DEFAULT_DENY
    write_dir: str = ""  # 승인한 새 노트를 만드는 폴더 (볼트 기준). 비면 만들기 꺼짐 (ADR-014)

    def __post_init__(self) -> None:
        scope = self.scope()  # 범위가 안전하지 않으면 시작하지 않는다 (ScopeError)
        if self.write_dir:
            check_rel(self.write_dir)
            if scope.is_denied(self.write_dir):
                raise ScopeError(f"쓰기 폴더 {self.write_dir!r} 가 닫힌 범위 안이다")

    def scope(self) -> Scope:
        return Scope(self.path, self.allow, self.deny)

    def write_root(self) -> Path | None:
        """승인한 새 노트를 만들 폴더. 설정에 없으면 None (만들기 꺼짐)."""
        return self.path / self.write_dir if self.write_dir else None

    def write_warning(self) -> str:
        """쓰기 폴더가 열린 범위 밖이면 경고 한 줄 (만든 노트가 증거로 잡히지 않는다)."""
        if self.write_dir and not self.scope().is_open(f"{self.write_dir}/_"):
            return (
                f"쓰기 폴더 {self.write_dir!r} 가 읽는 범위({', '.join(self.allow)}) 밖이라 "
                "만든 노트가 이해의 증거로 잡히지 않는다"
            )
        return ""


@dataclass(frozen=True)
class Config:
    home: Path
    vault: VaultConfig | None = None
    knowledge_roots: tuple[Path, ...] = field(default_factory=tuple)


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
            )
        k = data.get("knowledge")
        if isinstance(k, dict):
            kd: dict[str, object] = k  # pyright: ignore[reportUnknownVariableType]
            extra = tuple(Path(r).expanduser() for r in _str_tuple(kd.get("roots"), ()))
    roots = ((vault.path,) if vault else ()) + extra
    check_home_safe(home, roots)
    return Config(home=home, vault=vault, knowledge_roots=roots)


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
    )
    roots = (vault.path, *cfg.knowledge_roots)
    check_home_safe(cfg.home, roots)
    return Config(home=cfg.home, vault=vault, knowledge_roots=roots)
