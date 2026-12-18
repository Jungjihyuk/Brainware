"""내 공부: Brainware에 직접 남긴 모름과 그것으로 만든 가상 프로젝트."""

from __future__ import annotations

from datetime import date, datetime

from brainware.core.model import KNOWN, UNKNOWN, Event
from brainware.status import study


def ev(day: int, kind: str, what: str, who: str = "cli") -> Event:
    return Event(datetime(2026, 12, day, 10), kind, who, what, refs=[what])


def test_last_word_wins_and_since_is_first_of_the_run() -> None:
    events = [ev(1, UNKNOWN, "MoE"), ev(3, UNKNOWN, "MoE"), ev(4, KNOWN, "양자화"),
              ev(5, UNKNOWN, "양자화"), ev(6, KNOWN, "양자화"), ev(8, KNOWN, "MoE"),
              ev(10, UNKNOWN, "MoE", "claude-code"), ev(11, UNKNOWN, "KV 캐시")]  # fmt: skip
    got = study.unknowns(events)
    assert [(u.name, u.since, u.who) for u in got.values()] == [
        ("MoE", date(2026, 12, 10), "claude-code"),
        ("KV 캐시", date(2026, 12, 11), "cli"),
    ]


def test_project_from_unknowns() -> None:
    p = study.project([ev(10, UNKNOWN, "MoE")])
    assert p is not None and study.is_study(p)
    (d,) = p.debts
    assert (d.name, d.created, d.project, d.source) == (
        "MoE",
        date(2026, 12, 10),
        "내 공부",
        "Brainware",
    )
    assert p.tasks == [] and p.works == {}
    assert study.project([ev(1, UNKNOWN, "MoE"), ev(2, KNOWN, "MoE")]) is None
    assert study.project([]) is None
