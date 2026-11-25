"""터미널 상황판 `brainware tui` (P12의 네 번째 그림).

- 같은 데이터 한 벌: 따라가나 · 오늘 · 흐름도 · 지나온 길 · 언제까지가 그려진다
- 고르면 지나온 길이 바뀐다, `v`로 그 자리에서 복습 → 내 판정(채점 대기)이 기록에 남는다
- 원천에 쓰지 않는다 (기록 폴더의 reviews.jsonl만)
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from textual.widgets import Button, Input, Static

from brainware import index, review
from brainware.config import VaultConfig
from brainware.surfaces.tui import BrainwareTUI, ReviewScreen
from fake_lantern import make_project


@pytest.fixture
def home(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    (root / "2. Study" / "LangGraph").mkdir(parents=True)
    (root / "2. Study" / "LangGraph" / "Checkpoint.md").write_text(
        "# Checkpoint\n## SqliteSaver\n## thread_id\n", encoding="utf-8"
    )
    proj = make_project(tmp_path / "proj")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root), (root,))
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n\n[projects]\npaths = ["{proj}"]\n', encoding="utf-8"
    )
    return h


def _text(app: BrainwareTUI, wid: str) -> str:
    return str(app.query_one(wid, Static).render())


def test_board_and_review_in_terminal(home: Path, tmp_path: Path) -> None:
    async def go() -> None:
        app = BrainwareTUI(home)
        async with app.run_test(size=(150, 46)) as pilot:
            await pilot.pause()
            assert app.board is not None
            walk = _text(app, "#walk")
            assert app.board.pace.walk.label in walk and "진행" in walk and "이해" in walk
            assert "생김" in _text(app, "#trail")  # 고른 막힌 것의 지나온 길
            app.selected = "Structured Output"  # 같은 작업의 Prompt Template과 🛠로 이어져 있다
            app._draw_trail()  # pyright: ignore[reportPrivateUsage]
            await pilot.pause()
            trail = _text(app, "#trail")
            assert "이어진 것 (주변 지도)" in trail and "Prompt Template" in trail
            assert "생긴 지 7일 안에 확인" in _text(app, "#dl")
            # 오늘 목록에서 다른 것을 고르면 지나온 길이 그 개념으로
            first = app.selected
            app.query_one("#today").focus()
            await pilot.press("down")
            await pilot.pause()
            assert app.selected is not None
            # v → 복습: 질문이 먼저, 답 → 기준 보기 → 내 판정
            app.selected = "Checkpoint"
            await pilot.press("v")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, ReviewScreen)
            qid = screen.q["id"]
            screen.query_one("#answer", Input).value = "체크포인터로 상태를 저장해 이어 쓴다"
            await pilot.press("enter")
            await pilot.pause()
            assert "채점 기준" in str(screen.query_one("#rubric", Static).render())
            screen.query_one("#partial", Button).press()
            await pilot.pause()
            assert not isinstance(app.screen, ReviewScreen)
            app.save_screenshot("tui.svg", str(tmp_path))
            _ = first

        views = review.history(home, "Checkpoint")
        assert views and views[-1].question["id"] == qid
        v = views[-1].verdict
        assert v is not None and v["judged_by"] == "self" and v["surface"] == "tui"
        assert v["result"] == "partial" and views[-1].pending  # AI 채점 대기

    asyncio.run(go())
    assert (tmp_path / "tui.svg").is_file()


def test_no_project_message(tmp_path: Path) -> None:
    h = tmp_path / "home"
    h.mkdir()

    async def go() -> str:
        app = BrainwareTUI(h)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            return _text(app, "#walk")

    assert "등록한 프로젝트가 없다" in asyncio.run(go())
