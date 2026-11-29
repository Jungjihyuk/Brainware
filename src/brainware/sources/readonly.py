"""원천(볼트) 읽기 전용 접근. 이 모듈에는 쓰는 함수가 없다 (R1).

열린 범위(allow) 안의 파일만 돌려주고, 닫힌 범위(deny)는 열지도 · 나열하지도 않는다 (AC-S4).
볼트를 읽는 코드는 모두 `Scope`를 거친다.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

SKIP_DIRS = {".git", ".obsidian", ".trash"}


class ScopeError(ValueError):
    """범위 설정이 안전하지 않다."""


def _parts(entry: str) -> tuple[str, ...]:
    p = PurePosixPath("/".join(entry.split("\\")))
    if p.is_absolute() or entry.strip() in ("", "."):
        raise ScopeError(f"범위는 볼트 안의 상대 경로여야 한다: {entry!r}")
    parts = tuple(x for x in p.parts if x != ".")
    if ".." in parts or not parts:
        raise ScopeError(f"범위에 '..' 를 쓸 수 없다: {entry!r}")
    return tuple(x.casefold() for x in parts)


def _starts_with(parts: tuple[str, ...], prefix: tuple[str, ...]) -> bool:
    return parts[: len(prefix)] == prefix


def check_rel(entry: str) -> tuple[str, ...]:
    """볼트 기준 상대 경로인지 확인하고 조각(소문자)을 돌려준다. 절대 경로 · `..` 는 ScopeError."""
    return _parts(entry)


@dataclass(frozen=True)
class Scope:
    root: Path
    allow: tuple[str, ...]
    deny: tuple[str, ...]

    def __post_init__(self) -> None:
        allow_p = [_parts(a) for a in self.allow]
        deny_p = [_parts(d) for d in self.deny]
        for a, a_raw in zip(allow_p, self.allow, strict=True):
            for d, d_raw in zip(deny_p, self.deny, strict=True):
                if _starts_with(a, d) or _starts_with(d, a):
                    raise ScopeError(f"열린 범위 {a_raw!r} 가 닫힌 범위 {d_raw!r} 와 겹친다")

    def is_open(self, rel: Path | str) -> bool:
        """볼트 기준 상대 경로가 열린 범위 안이고 닫힌 범위 밖인가 (글자로만 판단)."""
        try:
            parts = _parts(str(rel))
        except ScopeError:
            return False
        if any(_starts_with(parts, _parts(d)) for d in self.deny):
            return False
        return any(_starts_with(parts, _parts(a)) for a in self.allow)

    def is_denied(self, rel: Path | str) -> bool:
        """볼트 기준 상대 경로가 닫힌 범위 안인가 (글자로만 판단)."""
        parts = _parts(str(rel))
        return any(_starts_with(parts, _parts(d)) for d in self.deny)

    def _real_open(self, rel: Path) -> bool:
        """링크를 푼 실제 위치도 열린 범위 안인가."""
        root_r = self.root.resolve()
        try:
            real_rel = (self.root / rel).resolve().relative_to(root_r)
        except ValueError:
            return False
        return self.is_open(real_rel)

    def iter_files(self) -> Iterator[Path]:
        """열린 범위의 파일 경로(볼트 기준 상대 경로)를 정렬된 순서로 낸다.

        닫힌 범위로 들어가지 않고, 심볼릭 링크(파일 · 폴더)는 따라가지도 내지도 않는다.
        """
        seen: set[Path] = set()
        for top in sorted(self.allow):
            base = self.root / top
            rel_top = base.relative_to(self.root)
            if base.is_symlink() or not base.is_dir() or not self._real_open(rel_top):
                continue
            for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
                d = Path(dirpath)
                dirnames[:] = sorted(
                    n
                    for n in dirnames
                    if n not in SKIP_DIRS
                    and not (d / n).is_symlink()
                    and self.is_open((d / n).relative_to(self.root))
                )
                for name in sorted(filenames):
                    p = d / name
                    rel = p.relative_to(self.root)
                    if p.is_symlink() or not self.is_open(rel) or rel in seen:
                        continue
                    seen.add(rel)
                    yield rel

    def stat(self, rel: Path | str) -> os.stat_result:
        """열린 범위 파일의 크기 · 고친 시각 (내용은 읽지 않는다)."""
        rel_p = Path(rel)
        if not self.is_open(rel_p) or not self._real_open(rel_p):
            raise PermissionError(f"닫힌 범위라 열지 않는다: {rel}")
        return (self.root / rel_p).stat()

    def read_bytes(self, rel: Path | str) -> bytes:
        """열린 범위의 파일만 읽기 모드로 연다."""
        rel_p = Path(rel)
        if not self.is_open(rel_p) or not self._real_open(rel_p):
            raise PermissionError(f"닫힌 범위라 열지 않는다: {rel}")
        with (self.root / rel_p).open("rb") as f:
            return f.read()


def top_folders(root: Path) -> list[str]:
    """볼트 최상위 폴더 이름만 (숨김 · 링크 · 건너뛰는 폴더 제외). 파일을 열지 않는다.

    읽을 폴더를 고르기 전(`brainware init`)에만 쓴다. 이름 말고는 아무것도 보지 않는다.
    """
    out: list[str] = []
    for p in sorted(root.iterdir(), key=lambda x: x.name):
        if p.name.startswith(".") or p.name in SKIP_DIRS or p.is_symlink() or not p.is_dir():
            continue
        out.append(p.name)
    return out
