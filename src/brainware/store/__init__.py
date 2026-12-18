"""Brainware 자기 기록 (~/.brainware). 코드에서 파일을 쓰는 곳은 이 모듈뿐이다.

쓰기 전에 기록 폴더가 지식 저장소 밖인지, 대상이 기록 폴더 안인지 확인하고, 토큰은 가린다.

- `save_record`: 통째로 바꾸는 기록(색인 등). 임시 파일에 쓰고 바꿔 끼운다
- `append_record`: 덧붙이기만 하는 기록(복습 등). 파일 잠금 안에서 한 줄씩 붙인다.
  여러 앱이 동시에 써도 줄이 섞이지 않는다
- `drop_record`: 더 쓰지 않는 기록 파일(옛 이름 등)을 지운다. 없으면 아무 일도 하지 않는다
"""

from __future__ import annotations

import fcntl
import json
import os
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from brainware.config import UnsafeHomeError, check_home_safe
from brainware.secret import redact


def _target(home: Path, rel: str, knowledge_roots: tuple[Path, ...]) -> Path:
    check_home_safe(home, knowledge_roots)
    home_r = home.expanduser().resolve()
    target = (home_r / rel).resolve()
    if home_r not in target.parents:
        raise UnsafeHomeError(f"기록 폴더 밖으로 쓰려 했다: {rel}")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def save_record(home: Path, rel: str, text: str, knowledge_roots: tuple[Path, ...]) -> Path:
    target = _target(home, rel, knowledge_roots)
    tmp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    tmp.write_text(redact(text), encoding="utf-8")
    tmp.replace(target)
    return target


def drop_record(home: Path, rel: str, knowledge_roots: tuple[Path, ...]) -> bool:
    """기록 폴더 안의 파일 하나를 지운다. 지웠으면 True, 없었으면 False."""
    target = _target(home, rel, knowledge_roots)
    if not target.is_file():
        return False
    target.unlink()
    return True


@contextmanager
def _locked(target: Path) -> Generator[None]:
    lock = target.with_name(target.name + ".lock")
    with lock.open("a", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


Builder = Callable[[list[dict[str, Any]]], dict[str, Any]]


def append_record(
    home: Path,
    rel: str,
    obj: dict[str, Any] | Builder,
    knowledge_roots: tuple[Path, ...],
) -> dict[str, Any]:
    """잠금 안에서 JSON 한 줄을 붙인다.

    `obj`가 함수면 잠금 안에서 지금까지의 줄들을 주고 부른다. 그 안에서 순서를 확인하고
    (어기면 예외 → 아무것도 쓰지 않음) 붙일 줄을 만든다.
    """
    target = _target(home, rel, knowledge_roots)
    with _locked(target):
        row = obj(read_lines(target)) if callable(obj) else obj
        line = redact(json.dumps(row, ensure_ascii=False))
        if "\n" in line:
            raise ValueError("기록 한 줄에 줄바꿈이 있다")
        with target.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())
    return row


def read_lines(target: Path) -> list[dict[str, Any]]:
    if not target.is_file():
        return []
    out: list[dict[str, Any]] = []
    for raw in target.read_text(encoding="utf-8").splitlines():
        if raw.strip():
            out.append(json.loads(raw))
    return out
