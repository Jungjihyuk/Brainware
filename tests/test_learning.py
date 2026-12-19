"""학습 목록: Brainware에 직접 남긴 모름과 그것으로 만든 가상 프로젝트."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest

from brainware.core.model import KNOWN, UNKNOWN, Event
from brainware.status import learning
from vault_defaults import ALLOW, DENY, NOTES, TOML


def ev(day: int, kind: str, what: str, who: str = "cli") -> Event:
    return Event(datetime(2026, 12, day, 10), kind, who, what, refs=[what])


def test_last_word_wins_and_since_is_first_of_the_run() -> None:
    events = [ev(1, UNKNOWN, "MoE"), ev(3, UNKNOWN, "MoE"), ev(4, KNOWN, "양자화"),
              ev(5, UNKNOWN, "양자화"), ev(6, KNOWN, "양자화"), ev(8, KNOWN, "MoE"),
              ev(10, UNKNOWN, "MoE", "claude-code"), ev(11, UNKNOWN, "KV 캐시")]  # fmt: skip
    got = learning.unknowns(events)
    assert [(u.name, u.since, u.who) for u in got.values()] == [
        ("MoE", date(2026, 12, 10), "claude-code"),
        ("KV 캐시", date(2026, 12, 11), "cli"),
    ]


def test_project_from_unknowns() -> None:
    p = learning.project([ev(10, UNKNOWN, "MoE")])
    assert p is not None and learning.is_learning(p)
    (d,) = p.debts
    assert (d.name, d.created, d.project, d.source) == (
        "MoE",
        date(2026, 12, 10),
        "학습 목록",
        "Brainware",
    )
    assert p.tasks == [] and p.works == {}
    assert learning.project([ev(1, UNKNOWN, "MoE"), ev(2, KNOWN, "MoE")]) is None
    assert learning.project([]) is None


def test_cli_unknown_and_known_work_without_any_project(tmp_path: Path) -> None:
    """프로젝트가 없어도 `brainware unknown` · `known` · `known --undo`가 기록만 바꾼다."""
    from brainware.interfaces.cli import main
    from brainware.status import events

    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text("", encoding="utf-8")

    def now() -> list[str]:
        return [u.name for u in learning.unknowns(events.from_own(home)).values()]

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


# --- 프로젝트가 없을 때의 "학습 목록" 페이지 --------------------------------------------


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """프로젝트 없음 · 볼트에 양자화 노트, MoE가 소제목에만, 빈 개념 · 외딴 문서도 있다."""
    from brainware import index
    from brainware.config import VaultConfig

    root = tmp_path / "vault"
    files = {
        f"{NOTES}/양자화.md": "# 양자화\n## INT8\n",
        f"{NOTES}/Gemma.md": "# Gemma\n## MoE 구조\n[[양자화]]\n",
        f"{NOTES}/외딴.md": "# 외딴\n혼자 있는 문서\n",
        f"{NOTES}/가.md": "# 가\n[[없는 개념]]\n",
        f"{NOTES}/나.md": "# 나\n[[없는 개념]]\n",
    }
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root, ALLOW, DENY), (root,))
    (h / "config.toml").write_text(f'[vault]\npath = "{root}"\n{TOML}', encoding="utf-8")
    return h


def _leave(home: Path, *items: tuple[int, str]) -> None:
    from brainware.status import events

    for day, name in items:
        events.record(home, ev(day, UNKNOWN, name))


TODAY = date(2026, 12, 12)


def test_no_project_and_three_unknowns_draw_learning_list(home: Path) -> None:
    """글 · 그림 데이터 · 채팅이 같은 학습 목록 판이고, 다섯 칸에 모름 3개가 나온다."""
    from brainware.interfaces import dashboard
    from brainware.status import pace

    _leave(home, (6, "양자화"), (10, "MoE"), (11, "KV 캐시"))
    b, gaps = dashboard.load(home, TODAY)
    assert b is not None and b.project == "학습 목록"
    assert b.learning is not None and (b.learning.count, b.learning.last) == (3, "KV 캐시")
    assert b.learning.last_on == date(2026, 12, 11)
    names = {"양자화", "MoE", "KV 캐시"}
    assert {v.item.name for v in b.topics} == names  # 개념 지도
    assert {r["concept"] for r in pace.due_rows(b)} == names  # 7일 안에 숙지
    assert {i.concept for i in b.today} == names  # 오늘 먼저
    assert sum(b.evidence.debts.values()) == 3  # 따라가나의 근거
    out = dashboard.text(b, gaps)
    for name in names:
        assert name in out
    d = pace.to_dict(b)
    assert {i["concept"] for i in d["items"]} == names  # type: ignore[union-attr]
    assert {t["concept"] for t in d["topics"]} == names  # type: ignore[union-attr]


def test_due_is_seven_days_after_left(home: Path) -> None:
    """2026-12-10에 남긴 MoE는 복습이 없으면 마감이 2026-12-17이다."""
    from brainware.interfaces import dashboard
    from brainware.status import pace

    _leave(home, (10, "MoE"))
    b, _ = dashboard.load(home, TODAY)
    assert b is not None
    (row,) = [r for r in pace.due_rows(b) if r["concept"] == "MoE"]
    assert row["on"] == "2026-12-17"


def test_unknowns_come_before_empty_concepts_and_islands(home: Path) -> None:
    """오늘 먼저 3가지가 모두 모름이다 (빈 개념 · 외딴 문서는 뒤)."""
    from brainware.interfaces import dashboard
    from brainware.status.gaps import Gap, Mark

    _leave(home, (6, "양자화"), (10, "MoE"), (11, "KV 캐시"))
    b, gaps = dashboard.load(home, TODAY)
    marks = {g.mark for g in gaps if isinstance(g, Gap)}
    assert Mark.EMPTY in marks and Mark.ISLAND in marks  # 볼트에 있지만
    assert b is not None and len(b.today) == 3
    assert {i.concept for i in b.today} == {"양자화", "MoE", "KV 캐시"}


def test_unknowns_without_notes_count_as_asked_no_note(home: Path) -> None:
    """노트가 없는 모름 2개(로라 · KV 캐시)와 노트가 있는 양자화 → 🌱는 2개."""
    from brainware.interfaces import dashboard
    from brainware.status.gaps import Gap, Mark

    _leave(home, (10, "로라"), (11, "KV 캐시"), (11, "양자화"))
    _, gaps = dashboard.load(home, TODAY)
    asked = [g.concept for g in gaps if isinstance(g, Gap) and g.mark == Mark.ASKED_NO_NOTE]
    assert sorted(asked) == ["KV 캐시", "로라"]


def test_no_project_and_no_unknowns_is_the_gaps_summary(home: Path) -> None:
    """모름도 없으면 지금처럼 학습 대시보드 없이 부족한 곳 요약."""
    from brainware.interfaces import dashboard

    b, gaps = dashboard.load(home, TODAY)
    assert b is None and gaps
    assert "프로젝트 기록 없이" in dashboard.text(b, gaps)


def test_learning_list_speaks_of_unknowns_not_project_work(home: Path) -> None:
    """글 · 그림 데이터 · 터미널이 프로젝트 말 대신 모름 말을 쓴다."""
    from brainware.interfaces import dashboard
    from brainware.status import pace

    _leave(home, (6, "양자화"), (10, "MoE"), (11, "KV 캐시"), (11, "로라"))
    b, gaps = dashboard.load(home, TODAY)
    assert b is not None
    out = dashboard.text(b, gaps)
    assert "🏗 지금: 학습 목록 · 모름 4개 · 최근 남긴 것 「로라」 (12-11)" in out
    assert "내가 남긴 모름  4개" in out and "내가 남긴 부채" not in out
    assert "개념 지도: 모름으로 남긴 개념 4개" in out and "필요한 개념" not in out
    assert "남긴 지 7일 안에 확인" in out and "생긴 지" not in out
    assert "할 일 0/0" not in out
    reasons = " ".join(i.reason for i in b.today)
    assert "모름으로 남겼지만 노트가 없다" in reasons and "학습 목록에서" not in out
    d = pace.to_dict(b)
    assert d["learning"] == {"count": 4, "last": "로라", "on": "2026-12-11"}


def test_project_dashboard_keeps_its_words(home: Path) -> None:
    """learning 없이 그리면(프로젝트 대시보드) learning이 비고 말이 그대로다."""
    from brainware.interfaces.load import load_graph
    from brainware.status import pace

    p = learning.project([ev(10, UNKNOWN, "MoE")])
    assert p is not None
    b = pace.dashboard(p, load_graph(home), [], [], TODAY)
    assert b.learning is None and pace.to_dict(b)["learning"] is None
    assert "내가 남긴 부채" in pace.render(b) and "필요한 개념" in pace.render(b)


def test_terminal_dashboard_header_for_learning_list(home: Path) -> None:
    import asyncio

    from textual.widgets import Static

    from brainware.interfaces.tui import BrainwareTUI

    _leave(home, (10, "MoE"))

    async def go() -> tuple[str, str]:
        app = BrainwareTUI(home)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            walk = str(app.query_one("#walk", Static).render())
            return app.sub_title, walk

    sub, walk = asyncio.run(go())
    assert sub.startswith("학습 목록 · 모름 1개 · 최근 남긴 것 「MoE」")
    assert "내가 남긴 모름" in walk and "내가 남긴 부채" not in walk


def test_unknowns_are_split_by_project_and_known_clears_everywhere() -> None:
    """모름은 남긴 프로젝트별로, 이미 앎은 모든 프로젝트에서 지운다. 옛 줄은 프로젝트 없음."""

    def at(day: int, kind: str, what: str, project: str = "") -> Event:
        return Event(datetime(2026, 12, day, 10), kind, "cli", what, refs=[what], project=project)

    got = learning.by_project([
        at(1, UNKNOWN, "MoE", "/p/a"), at(2, UNKNOWN, "MoE", "/p/b"), at(3, UNKNOWN, "KV 캐시"),
        at(4, UNKNOWN, "양자화", "/p/a"), at(5, KNOWN, "MoE"),
    ])  # fmt: skip
    assert {p: [u.name for u in us.values()] for p, us in got.items()} == {
        "/p/a": ["양자화"],
        "": ["KV 캐시"],
    }
    assert got["/p/a"]["양자화"].project == "/p/a"


def test_owner_is_deepest_registered_root(tmp_path: Path) -> None:
    outer, inner = tmp_path / "work", tmp_path / "work" / "app"
    (inner / "src").mkdir(parents=True)
    roots = [outer, inner]
    assert learning.owner(roots, inner / "src") == str(inner.resolve())
    assert learning.owner(roots, outer) == str(outer.resolve())
    assert learning.owner(roots, tmp_path) == ""
    assert learning.owner(roots, None) == ""


def test_set_known_records_project_from_where(tmp_path: Path) -> None:
    """작업 폴더가 등록한 프로젝트 안이면 그 뿌리를, 밖이면 아무것도 적지 않는다 (옛 줄 모양)."""
    import json

    from brainware.interfaces import dashboard
    from brainware.status import events

    home, proj = tmp_path / "home", tmp_path / "app"
    home.mkdir()
    (proj / "src").mkdir(parents=True)
    (home / "config.toml").write_text(f'[projects]\npaths = ["{proj}"]\n', encoding="utf-8")
    got = dashboard.set_known(home, "MoE", False, where=proj / "src")
    assert got.project == str(proj.resolve())
    dashboard.set_known(home, "KV 캐시", False, where=tmp_path)
    rows = [json.loads(x) for x in (home / "events.jsonl").read_text("utf-8").splitlines()]
    assert rows[0]["project"] == str(proj.resolve()) and "project" not in rows[1]
    split = learning.by_project(events.from_own(home))
    assert set(split) == {str(proj.resolve()), ""}


def test_cli_unknown_uses_current_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """터미널 `brainware unknown`은 지금 폴더가 든 등록 프로젝트 몫으로 남긴다."""
    from brainware.interfaces.cli import main
    from brainware.status import events

    home, proj = tmp_path / "home", tmp_path / "app"
    home.mkdir()
    (proj / "src").mkdir(parents=True)
    (home / "config.toml").write_text(f'[projects]\npaths = ["{proj}"]\n', encoding="utf-8")
    monkeypatch.chdir(proj / "src")
    assert main(["--home", str(home), "unknown", "MoE"]) == 0
    assert list(learning.by_project(events.from_own(home))) == [str(proj.resolve())]
