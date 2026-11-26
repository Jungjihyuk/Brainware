"""볼트에 새 노트를 만드는 유일한 관문 (ADR-014, W-003).

- 사람이 승인한 노트만 이 함수로 온다 (승인 확인은 부르는 쪽 `notes`가 한다)
- 설정의 쓰기 폴더 **바로 안**에만, **없을 때만** 새 파일을 만든다 (`O_CREAT | O_EXCL`)
- 쓰기 폴더는 이미 있어야 한다 (만들지 않는다)
- 링크를 푼 실제 위치도 볼트 안 · 닫힌 범위 밖이어야 한다
- 기존 파일을 고치거나 지우거나 덮어쓰는 길은 없다
"""

from __future__ import annotations

import os
import unicodedata
from pathlib import Path

from brainware.config import VaultConfig
from brainware.secret import redact

MAX_NAME = 200


class NoteWriteError(ValueError):
    """새 노트를 만들지 않았다 (이유를 담는다)."""


def check_name(name: str) -> str:
    """파일 이름 하나만 받는다: 폴더 구분 · `..` · 숨김 · 제어 문자는 거부."""
    n = unicodedata.normalize("NFC", name.strip())
    if not n or n in (".", "..") or n.startswith("."):
        raise NoteWriteError(f"쓸 수 없는 파일 이름: {name!r}")
    if "/" in n or "\\" in n or any(unicodedata.category(c).startswith("C") for c in n):
        raise NoteWriteError(f"파일 이름에 폴더 구분이나 제어 문자가 있다: {name!r}")
    if len(n) > MAX_NAME:
        raise NoteWriteError(f"파일 이름이 너무 길다 ({len(n)}자)")
    return n


def _write_root(vault: VaultConfig) -> Path:
    root = vault.write_root()
    if root is None:
        raise NoteWriteError("설정에 쓰기 폴더(write_dir)가 없어 만들기가 꺼져 있다")
    if not root.is_dir():
        raise NoteWriteError(
            f"쓰기 폴더가 없다: {vault.write_dir} (Brainware는 폴더를 만들지 않는다)"
        )
    vault_r = vault.path.resolve()
    real = root.resolve()
    try:
        real_rel = real.relative_to(vault_r)
    except ValueError:
        raise NoteWriteError(f"쓰기 폴더의 실제 위치가 볼트 밖이다: {real}") from None
    if not real_rel.parts or vault.scope().is_denied(real_rel):
        raise NoteWriteError(f"쓰기 폴더의 실제 위치가 닫힌 범위다: {real_rel}")
    return real


def create_note(vault: VaultConfig, name: str, text: str) -> Path:
    """쓰기 폴더에 새 파일을 만든다. 같은 이름이 있으면 만들지 않고 NoteWriteError."""
    root = _write_root(vault)
    target = root / check_name(name)
    if target.parent != root:
        raise NoteWriteError(f"쓰기 폴더 밖이다: {name!r}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(target, flags, 0o644)
    except FileExistsError:
        raise NoteWriteError(f"같은 이름의 파일이 있어 만들지 않았다: {target.name}") from None
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(redact(text))
    return target
