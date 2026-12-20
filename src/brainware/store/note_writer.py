"""볼트에 새 노트를 만드는 유일한 관문.

- 사람이 승인한 노트만 이 함수로 온다 (승인 확인은 부르는 쪽 `notes`가 한다)
- 설정의 쓰기 폴더 안에만, **없을 때만** 새 파일을 만든다 (`O_CREAT | O_EXCL`)
- 쓰기 폴더는 이미 있어야 한다 (만들지 않는다). 그 아래 하위 폴더는 두 단계까지 만들 수 있다 —
  조각마다 이름 검사, 링크 아닌 폴더인지, 실제 위치가 쓰기 폴더 안 · 닫힌 범위 밖인지 확인하고,
  만들지 못하면 이번에 새로 만든 빈 폴더는 지운다
- 링크를 푼 실제 위치도 볼트 안 · 닫힌 범위 밖이어야 한다
- 기존 파일을 고치거나 지우거나 덮어쓰는 길은 없다
"""

from __future__ import annotations

import os
import stat
import unicodedata
from pathlib import Path

from brainware.config import VaultConfig
from brainware.secret import redact

MAX_NAME = 200
MAX_DEPTH = 2  # 쓰기 폴더 아래 하위 폴더 단계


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


def check_folder(folder: str) -> tuple[str, ...]:
    """쓰기 폴더 아래 하위 폴더 (`a/b`)를 조각으로. 절대 경로 · `..` · 숨김 · 너무 깊으면 거부."""
    f = unicodedata.normalize("NFC", folder.strip())
    if not f:
        return ()
    if f.startswith(("/", "~")) or "\\" in f:
        raise NoteWriteError(f"하위 폴더는 쓰기 폴더 기준 상대 이름만: {folder!r}")
    parts = tuple(check_name(p) for p in f.strip("/").split("/"))
    if len(parts) > MAX_DEPTH:
        raise NoteWriteError(f"하위 폴더는 {MAX_DEPTH}단계까지: {folder!r}")
    return parts


def _subfolder(vault: VaultConfig, root: Path, parts: tuple[str, ...], made: list[Path]) -> Path:
    d = root
    for part in parts:
        d = d / part
        try:
            os.mkdir(d, 0o755)
            made.append(d)
        except FileExistsError:
            pass
        if not stat.S_ISDIR(os.lstat(d).st_mode):  # 링크 · 파일이면 따라가지 않는다
            raise NoteWriteError(f"폴더가 아니거나 링크다: {'/'.join(parts)}")
    real = d.resolve()
    if real != root and root not in real.parents:
        raise NoteWriteError(f"쓰기 폴더 밖이다: {'/'.join(parts)}")
    if vault.scope().is_denied(real.relative_to(vault.path.resolve())):
        raise NoteWriteError(f"닫힌 범위다: {'/'.join(parts)}")
    return d


def create_note(vault: VaultConfig, name: str, text: str, folder: str = "") -> Path:
    """쓰기 폴더(또는 그 아래 하위 폴더)에 새 파일을 만든다. 같은 이름이 있으면 NoteWriteError."""
    root = _write_root(vault)
    parts = check_folder(folder)
    fname = check_name(name)
    made: list[Path] = []
    try:
        d = _subfolder(vault, root, parts, made)
        target = d / fname
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(target, flags, 0o644)
        except FileExistsError:
            raise NoteWriteError(f"같은 이름의 파일이 있어 만들지 않았다: {target.name}") from None
    except NoteWriteError:
        for m in reversed(made):  # 이번에 만든 빈 폴더만 지운다
            try:
                m.rmdir()
            except OSError:
                pass
        raise
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(redact(text))
    return target
