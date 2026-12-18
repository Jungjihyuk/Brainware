"""터미널 대시보드 `brainware tui` (학습 대시보드의 네 번째 그림).

- 같은 데이터 한 벌: 따라가나 · 오늘 · 흐름도 · 지나온 길 · 언제까지가 그려진다
- 고르면 지나온 길이 바뀐다, `v`로 그 자리에서 복습 → 내 판정(채점 대기)이 기록에 남는다
- 원천에 쓰지 않는다 (기록 폴더의 reviews.jsonl만)
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import cast

import pytest
from textual.widgets import Button, Checkbox, Input, Label, Static, Tree

from brainware import index
from brainware.config import VaultConfig
from brainware.core.model import Section
from brainware.interfaces.tui import BrainwareTUI, ReviewScreen
from brainware.workflows import review
from fake_lantern import make_project
from vault_defaults import ALLOW, DENY, NOTES, TOML


@pytest.fixture
def home(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    (root / NOTES / "LangGraph").mkdir(parents=True)
    (root / NOTES / "LangGraph" / "Checkpoint.md").write_text(
        "# Checkpoint\n## SqliteSaver\n파일에 저장한다.\n## thread_id\nthread_id별로 남긴다.\n",
        encoding="utf-8",
    )
    proj = make_project(tmp_path / "proj")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root, ALLOW, DENY), (root,))
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n{TOML}\n[projects]\npaths = ["{proj}"]\n',
        encoding="utf-8",
    )
    return h


def _text(app: BrainwareTUI, wid: str) -> str:
    return str(app.query_one(wid, Static).render())


def test_dashboard_and_review_in_terminal(home: Path, tmp_path: Path) -> None:
    async def go() -> None:
        app = BrainwareTUI(home)
        async with app.run_test(size=(150, 46)) as pilot:
            await pilot.pause()
            assert app.dashboard is not None
            walk = _text(app, "#walk")
            assert app.dashboard.pace.walk.label in walk
            for part in ("내 노트에 없는 개념", "내가 남긴 부채", "복습에서 맞힌 개념"):
                assert part in walk
            trail = _text(app, "#trail")  # 고른 개념: 정리된 곳 · 지나온 길
            assert "정리된 곳" in trail and "지나온 길" in trail and "생김" in trail
            tree = cast("Tree[str]", app.query_one("#flow", Tree))
            assert tree.root.children  # 개념 지도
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
            await pilot.press("enter")  # 빈 답은 받지 않는다
            await pilot.pause()
            assert "답이 비어 있습니다" in str(screen.query_one("#say", Label).render())
            screen.query_one("#answer", Input).value = "체크포인터로 상태를 저장해 이어 쓴다"
            await pilot.press("enter")
            await pilot.pause()
            assert "thread_id별로 남긴다" in str(screen.query_one("#note_text", Static).render())
            # 처음 포커스는 판정이 아니라 체크 — Enter 한 번으로 맞음이 남지 않는다
            assert isinstance(app.focused, Checkbox) and not app.focused.value
            screen.query_one("#c0", Checkbox).value = True
            screen.query_one("#save", Button).press()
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

    assert "프로젝트 기록 없음" in asyncio.run(go())


@pytest.mark.parametrize("size", [(120, 40), (90, 30), (100, 24), (80, 24)])
def test_review_dialog_buttons_are_visible(home: Path, size: tuple[int, int]) -> None:
    """기준이 넷이고 노트가 길어도 단추 · 답칸이 창과 화면 안에 다 들어온다."""
    from textual.geometry import Region

    async def go() -> None:
        app = BrainwareTUI(home)
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            sections = [Section("Checkpoint", f"절 {i}", "긴 글 " * 120) for i in range(4)]
            q = {"id": "q-x", "concept": "Checkpoint",
                 "rubric": ["SqliteSaver", "thread_id", "이어 쓰기", "되돌아가기"],
                 "question": "「Checkpoint」에 대해 노트를 보지 않고 설명하세요." * 2}  # fmt: skip
            app.push_screen(ReviewScreen(home, q, (), sections))
            await pilot.pause()
            s = app.screen
            box = Region(0, 0, *size)

            def seen(wid: str) -> bool:
                r, card = s.query_one(wid).region, s.query_one("#card").region
                return r.height > 0 and card.contains_region(r) and box.contains_region(r)

            for wid in ("#answer", "#submit", "#hint", "#dunno"):
                assert seen(wid), wid
            s.query_one("#answer", Input).value = "답"
            await pilot.press("enter")
            await pilot.pause()
            for wid in ("#save", "#note"):
                assert s.query_one(wid).region.height > 0
            assert seen("#save")
            for i in range(4):  # 체크는 고르면 보이는 데로 온다
                s.query_one(f"#c{i}", Checkbox).focus()
                await pilot.pause(0.4)
                assert seen(f"#c{i}") and seen("#save"), i

    asyncio.run(go())


def test_double_press_records_once(home: Path) -> None:
    async def go() -> None:
        app = BrainwareTUI(home)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.selected = "Checkpoint"
            await pilot.press("v")
            await pilot.pause()
            app.screen.query_one("#hint", Button).press()
            app.screen.query_one("#dunno", Button).press()
            app.screen.query_one("#dunno", Button).press()
            await pilot.pause()
            app.screen.query_one("#save", Button).press()
            await pilot.pause()

    asyncio.run(go())
    (v,) = [x for x in review.history(home, "Checkpoint") if x.verdict]
    assert v.verdict is not None and v.verdict["hints"] == ["SqliteSaver"]


def test_dont_know_shows_note_and_records_wrong(home: Path) -> None:
    async def go() -> None:
        app = BrainwareTUI(home)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.selected = "Checkpoint"
            await pilot.press("v")
            await pilot.pause()
            app.screen.query_one("#dunno", Button).press()
            await pilot.pause()
            assert "파일에 저장한다" in str(app.screen.query_one("#note_text", Static).render())
            app.screen.query_one("#save", Button).press()
            await pilot.pause()
            assert not isinstance(app.screen, ReviewScreen)

    asyncio.run(go())
    v = review.history(home, "Checkpoint")[-1]
    assert v.verdict is not None and v.verdict["result"] == "wrong"
    assert v.verdict["answer"] == review.DONT_KNOW and not v.pending  # AI 채점을 기다리지 않는다


def test_closing_dialog_leaves_no_trail(home: Path) -> None:
    from brainware.status import events

    async def go() -> None:
        app = BrainwareTUI(home)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.selected = "Checkpoint"
            await pilot.press("v")
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()

    asyncio.run(go())
    assert events.from_reviews(review.read_log(home)) == []
