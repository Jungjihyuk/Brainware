"""설정: 기록 폴더(~/.brainware)와 볼트 경로 · 열린 범위.

설정 파일은 `$BRAINWARE_HOME/config.toml` (기본 `~/.brainware/config.toml`).
기록 폴더가 볼트(지식 저장소) 안을 가리키면 시작하지 않는다 (R1, AC-S3).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_ALLOW = ("2. Study", "3. Projects")
DEFAULT_DENY = ("4. Work", "1. Life Canvas")


class UnsafeHomeError(RuntimeError):
    """기록 폴더가 지식 저장소 안에 있다."""


@dataclass(frozen=True)
class VaultConfig:
    path: Path
    allow: tuple[str, ...] = DEFAULT_ALLOW
    deny: tuple[str, ...] = DEFAULT_DENY


@dataclass(frozen=True)
class Config:
    home: Path
    vault: VaultConfig | None = None
    knowledge_roots: tuple[Path, ...] = field(default_factory=tuple)


def default_home() -> Path:
    env = os.environ.get("BRAINWARE_HOME")
    return Path(env).expanduser() if env else Path.home() / ".brainware"


def _is_within(child: Path, parent: Path) -> bool:
    child_r = child.expanduser().resolve()
    parent_r = parent.expanduser().resolve()
    return child_r == parent_r or parent_r in child_r.parents


def check_home_safe(home: Path, knowledge_roots: tuple[Path, ...]) -> None:
    """기록 폴더가 어떤 지식 저장소 안(또는 그 자체)이면 거부한다."""
    for root in knowledge_roots:
        if _is_within(home, root):
            raise UnsafeHomeError(
                f"기록 폴더 {home} 가 지식 저장소 {root} 안에 있어 시작하지 않는다"
            )


def _str_tuple(value: object, default: tuple[str, ...]) -> tuple[str, ...]:
    if isinstance(value, list):
        items: list[object] = value  # pyright: ignore[reportUnknownVariableType]
        return tuple(str(x) for x in items)
    return default


def load_config(home: Path | None = None) -> Config:
    home = home or default_home()
    vault: VaultConfig | None = None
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
            )
    roots = (vault.path,) if vault else ()
    check_home_safe(home, roots)
    return Config(home=home, vault=vault, knowledge_roots=roots)
