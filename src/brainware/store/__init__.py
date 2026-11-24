"""Brainware 자기 기록 (~/.brainware). 코드에서 파일을 쓰는 곳은 이 모듈뿐이다 (R1, AC-S2).

쓰기 전에 기록 폴더가 지식 저장소 밖인지, 대상이 기록 폴더 안인지 확인한다.
"""

from __future__ import annotations

from pathlib import Path

from brainware.config import UnsafeHomeError, check_home_safe


def save_record(home: Path, rel: str, text: str, knowledge_roots: tuple[Path, ...]) -> Path:
    check_home_safe(home, knowledge_roots)
    home_r = home.expanduser().resolve()
    target = (home_r / rel).resolve()
    if home_r not in target.parents:
        raise UnsafeHomeError(f"기록 폴더 밖으로 쓰려 했다: {rel}")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(target)
    return target
