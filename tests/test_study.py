"""내 공부: Brainware에 직접 남긴 모름과 그것으로 만든 가상 프로젝트."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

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


def test_cli_unknown_and_known_work_without_any_project(tmp_path: Path) -> None:
    """프로젝트가 없어도 `brainware unknown` · `known` · `known --undo`가 기록만 바꾼다."""
    from brainware.interfaces.cli import main
    from brainware.status import events

    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text("", encoding="utf-8")

    def now() -> list[str]:
        return [u.name for u in study.unknowns(events.from_own(home)).values()]

    assert main(["--home", str(home), "unknown", "MoE"]) == 0
    assert now() == ["MoE"]
    assert main(["--home", str(home), "known", "MoE"]) == 0
    assert now() == []
    assert main(["--home", str(home), "known", "MoE", "--undo"]) == 0
    assert now() == ["MoE"]
    assert all(e.who == "cli" for e in events.from_own(home))


def test_timeline_shows_unknown_as_moreum() -> None:
    """저장 값은 옛 기록과 같고, 지나온 길에는 "모름"으로 보인다."""
    from brainware.core.model import kind_label
    from brainware.status import events

    assert UNKNOWN == "다시 배움"  # 옛 기록과 같은 저장 값
    assert kind_label(UNKNOWN) == "🌱 모름" and kind_label(KNOWN) == "🙆 이미 앎"
    out = events.render([ev(10, UNKNOWN, "MoE")])
    assert "🌱 모름  MoE  (cli)" in out and "다시 배움" not in out
