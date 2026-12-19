"""프로젝트 페이지는 그 프로젝트 것만: 그 프로젝트에서 남긴 모름 · 그 개념의 부족한 곳.

볼트 전체의 빈 개념 · 외딴 문서는 어느 프로젝트 페이지에도 없고, 어느 프로젝트에도 속하지 않는
모름은 마지막 학습 목록 페이지로 간다.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from brainware import index
from brainware.config import VaultConfig
from brainware.interfaces import dashboard
from brainware.status.gaps import Gap, Mark
from vault_defaults import ALLOW, DENY, NOTES, TOML

EMPTY = "2회차 컨설팅 로그"
DAY = date(2026, 12, 19)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    files = {
        f"{NOTES}/A.md": f"# A\n[[{EMPTY}]] [[Checkpoint]]\n",
        f"{NOTES}/B.md": f"# B\n[[{EMPTY}]] [[Checkpoint]]\n",
        f"{NOTES}/Checkpoint.md": "# Checkpoint\n## thread_id\n",
        f"{NOTES}/외딴.md": "# 외딴\n아무 링크 없음\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root, ALLOW, DENY), (root,))
    app = tmp_path / "app"
    (app / "src").mkdir(parents=True)
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n{TOML}\n[projects]\npaths = ["{app}"]\n', encoding="utf-8"
    )
    return h


def app(home: Path) -> Path:
    return home.parent / "app"


def test_vault_gaps_exist_but_empty_project_page_shows_nothing(home: Path) -> None:
    """볼트에 빈 개념 · 외딴 문서가 있어도 LanternSpec 없는 빈 프로젝트 페이지는 비어 있다."""
    from brainware.status import pace

    bs, gaps = dashboard.pages(home, DAY)
    marks = {(g.mark, g.concept) for g in gaps if isinstance(g, Gap)}
    assert (Mark.EMPTY, EMPTY) in marks and any(m == Mark.ISLAND for m, _ in marks)
    assert [b.project for b in bs] == ["app"]
    assert bs[0].today == [] and bs[0].deadlines == []
    assert EMPTY not in str(pace.to_dict(bs[0]))


def test_unknown_left_in_project_shows_only_there(home: Path) -> None:
    """그 프로젝트에서 남긴 모름만 그 페이지에. 노트가 있든 없든 오늘에 보인다."""
    dashboard.set_known(home, "Checkpoint", False, where=app(home) / "src")
    dashboard.set_known(home, "MoE", False, where=app(home))
    bs, _ = dashboard.pages(home, DAY)
    assert [b.project for b in bs] == ["app"]
    today = {x.concept: x for x in bs[0].today}
    assert set(today) == {"Checkpoint", "MoE"}
    assert today["MoE"].icon == Mark.ASKED_NO_NOTE.icon
    assert not any(x.icon in (Mark.EMPTY.icon, Mark.ISLAND.icon) for x in bs[0].today)


def test_unknown_outside_any_project_goes_to_learning_page(home: Path) -> None:
    """작업 폴더 없이(Desktop 채팅) · 등록 밖에서 남긴 모름은 학습 목록 페이지로."""
    dashboard.set_known(home, "MoE", False)
    dashboard.set_known(home, "KV 캐시", False, where=home.parent)
    bs, _ = dashboard.pages(home, DAY)
    assert [b.project for b in bs] == ["app", "학습 목록"]
    assert bs[0].today == []
    assert {x.concept for x in bs[1].today} >= {"MoE"}
    assert {d.debt.name for d in bs[1].deadlines} == {"MoE", "KV 캐시"}


def test_known_clears_unknown_in_every_project(home: Path) -> None:
    dashboard.set_known(home, "MoE", False, where=app(home))
    dashboard.set_known(home, "MoE", True)
    bs, _ = dashboard.pages(home, DAY)
    assert [b.project for b in bs] == ["app"] and bs[0].today == []


def test_empty_page_says_how_it_fills(home: Path) -> None:
    """처음 빈 페이지: 🤝 나란히 · 이유 한 줄 · 글과 화면 모두 채우는 방법 안내."""
    from brainware.status import pace

    (b,) = dashboard.pages(home, DAY)[0]
    assert b.empty and b.pace.walk.icon == "🤝" and b.pace.reason == pace.EMPTY_REASON
    assert pace.EMPTY_HINT in pace.render(b)
    assert pace.to_dict(b)["empty"] == pace.EMPTY_HINT


def test_items_say_whether_a_note_exists(home: Path) -> None:
    """오늘 항목 이름 옆에 노트 있음(위치) · 노트 없음. 빈 안내는 사라진다."""
    from brainware.status import pace

    dashboard.set_known(home, "Checkpoint", False, where=app(home))
    dashboard.set_known(home, "MoE", False, where=app(home))
    (b,) = dashboard.pages(home, DAY)[0]
    assert not b.empty
    out = pace.render(b)
    assert "Checkpoint (노트 있음: 「Checkpoint」)" in out and "MoE (노트 없음)" in out
    items = {i["concept"]: i for i in pace.to_dict(b)["items"]}  # type: ignore[union-attr]
    assert items["Checkpoint"]["has_note"] is True and items["MoE"]["has_note"] is False


def test_defer_works_for_project_unknown(home: Path) -> None:
    """남긴 모름도 미룸은 오늘에서만 빼고 판정 · 언제까지는 그대로 둔다 (review · document는
    개념 이름으로만 일해 프로젝트와 상관없다 — test_mcp가 본다)."""
    dashboard.set_known(home, "MoE", False, where=app(home))
    dashboard.set_known(home, "Checkpoint", False, where=app(home))
    dashboard.defer(home, "MoE", "이번 주는 다른 것", date(2099, 1, 1))
    (b,) = dashboard.pages(home, DAY)[0]
    assert [x.concept for x in b.today] == ["Checkpoint"]
    assert "MoE" in {d.debt.name for d in b.deadlines}  # 판정 · 언제까지는 그대로


def test_brain_map_lists_tidy_items(home: Path) -> None:
    """brain_map 글 · 지도 데이터에 노트 정리 거리 — 빈 개념이 먼저, 좁힌 지도는 그 범위만."""
    from brainware.interfaces.mcp_server import MAP_META, map_result

    r = map_result(home)
    out = "".join(getattr(c, "text", "") for c in r.content)
    assert "노트 정리 거리" in out and f"🕳 빈 개념 · {EMPTY}" in out and "🏝 외딴 문서 · 외딴" in out
    tidy = (r.meta or {})[MAP_META]["tidy"]
    assert [t["icon"] for t in tidy][:1] == ["🕳"] and len(tidy) <= 10
    near = map_result(home, "Checkpoint")
    shown = [t["concept"] for t in (near.meta or {})[MAP_META]["tidy"]]
    assert EMPTY in shown and "외딴" not in shown  # Checkpoint 이웃(A · B)이 말하는 것만
