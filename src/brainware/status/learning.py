"""학습 목록: 사람이 Brainware에 직접 남긴 "모름"과, 그것으로 만든 가상 프로젝트.

- 모름 = 그 개념의 **마지막** 사건이 `다시 배움`(`UNKNOWN`)인 것. 뒤에 `이미 앎`이 오면 빠진다
- 남긴 날 = 모름이 된 지금 흐름의 첫 `다시 배움` 날. 마감은 학습 대시보드가 남긴 날 + 7일로 센다
- 기록은 `~/.brainware/events.jsonl`에만 있다. 프로젝트(LanternSpec 등)가 없을 때 학습 대시보드가
  이 가상 프로젝트를 그대로 그린다
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from brainware.core.model import KNOWN, UNKNOWN, Debt, Event, Project
from brainware.core.text import concept_key

LEARNING = "학습 목록"  # 가상 프로젝트 이름
SOURCE = "Brainware"


@dataclass
class Unknown:
    """모름 하나: 이름 · 남긴 날 · 남긴 곳."""

    name: str
    since: date
    who: str


def unknowns(events: list[Event]) -> dict[str, Unknown]:
    """개념 열쇠 → 모름 (마지막 말이 이긴다). 남긴 순서대로."""
    out: dict[str, Unknown] = {}
    for e in sorted(events, key=lambda e: e.at):
        if e.kind not in (KNOWN, UNKNOWN) or not e.what.strip():
            continue
        k = concept_key(e.what)
        if e.kind == KNOWN:
            out.pop(k, None)
        elif k not in out:
            out[k] = Unknown(e.what.strip(), e.at.date(), e.who)
    return out


def project(events: list[Event], root: Path = Path(".")) -> Project | None:
    """모름으로 만든 가상 프로젝트 "학습 목록". 모름이 없으면 None."""
    found = unknowns(events)
    if not found:
        return None
    debts = [
        Debt(
            ref=f"{SOURCE}:{k}",
            id="",
            name=u.name,
            project=LEARNING,
            source=SOURCE,
            created=u.since,
        )
        for k, u in found.items()
    ]
    return Project(root, LEARNING, SOURCE, debts)


def is_learning(p: Project) -> bool:
    return p.name == LEARNING and p.source == SOURCE
