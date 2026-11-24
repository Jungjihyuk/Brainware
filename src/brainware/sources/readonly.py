"""원천(볼트) 읽기 전용 접근. 이 모듈에는 쓰는 함수가 없다 (R1).

열린 범위(allow) 안의 파일만 돌려주고, 닫힌 범위(deny)는 열지도 · 나열하지도 않는다.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

SKIP_DIRS = {".git", ".obsidian", ".trash"}


def _denied(rel: Path, deny: tuple[str, ...]) -> bool:
    return bool(rel.parts) and rel.parts[0] in deny


def iter_scope_files(root: Path, allow: tuple[str, ...], deny: tuple[str, ...]) -> Iterator[Path]:
    """열린 범위의 파일 경로(root 기준 상대 경로)를 정렬된 순서로 낸다.

    심볼릭 링크는 따라가지 않는다. deny에 걸리는 allow는 무시한다.
    """
    for top in sorted(allow):
        rel_top = Path(top)
        if _denied(rel_top, deny):
            continue
        base = root / rel_top
        if not base.is_dir() or base.is_symlink():
            continue
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                p = Path(dirpath) / name
                yield p.relative_to(root)


def read_bytes(path: Path) -> bytes:
    """읽기 모드로만 연다."""
    with path.open("rb") as f:
        return f.read()
