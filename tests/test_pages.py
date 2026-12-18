"""학습 대시보드를 프로젝트별 페이지로: 프로젝트마다 한 장, 최근 순, 신호는 그 프로젝트 것만."""

from __future__ import annotations

import asyncio
import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from brainware import index
from brainware.config import VaultConfig
from brainware.interfaces import dashboard
from brainware.interfaces.mcp_server import build_server
from brainware.status.pace import Dashboard
from fake_lantern import CARD, make_project
from vault_defaults import ALLOW, DENY, NOTES, TOML

TODAY = date(2026, 11, 25)
OTHER = "Vector Store"  # 두 번째 프로젝트에서만 물은 개념 (노트 없음)


def make_other(root: Path) -> Path:
    """할 일이 더 최근에 움직인 두 번째 프로젝트. 막힌 것은 OTHER 하나."""
    root.mkdir(parents=True)
    (root / "lantern.yaml").write_text(
        "project:\n  name: other-app\ndocs:\n  root: docs/\n", encoding="utf-8"
    )
    w = "W-001 검색 붙이기"
    cards = root / "docs" / "📒 부채" / "카드"
    cards.mkdir(parents=True)
    (cards / f"D-001 {OTHER}.md").write_text(
        CARD.format(
            id="D-001", name=OTHER, status="처음", aliases="[]", asks=1, work=w, explain=""
        ),  # fmt: skip
        encoding="utf-8",
    )
    d = root / "docs" / "2. 작업" / w
    d.mkdir(parents=True)
    (d / "할 일.md").write_text(
        "# 할 일\n- [ ] W-001-T01 색인 만들기 [크기:: 1h] [시작:: 2026-11-24 09:00]\n",
        encoding="utf-8",
    )
    return root


def _home(tmp_path: Path, projects: list[Path]) -> Path:
    root = tmp_path / "vault"
    p = root / NOTES / "LangGraph" / "Checkpoint.md"
    p.parent.mkdir(parents=True)
    p.write_text("# Checkpoint\n## SqliteSaver\n", encoding="utf-8")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root, ALLOW, DENY), (root,))
    paths = ", ".join(f'"{x}"' for x in projects)
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n{TOML}\n[projects]\npaths = [{paths}]\n', encoding="utf-8"
    )
    return h


@pytest.fixture
def two(tmp_path: Path) -> Path:
    return _home(tmp_path, [make_project(tmp_path / "proj"), make_other(tmp_path / "other")])


def _concepts(b: Dashboard) -> set[str]:
    """오늘 먼저 · 7일 안에 숙지에 나온 개념 이름."""
    return {i.concept for i in b.today} | {d.debt.name for d in b.deadlines}


def test_one_page_per_project_most_recent_first(two: Path) -> None:
    bs, _ = dashboard.pages(two, TODAY)
    assert [b.project for b in bs] == ["other", "proj"]
    first, _ = dashboard.load(two, TODAY)
    assert first is not None and first.project == "other"  # 1페이지 = 지금처럼 최근 프로젝트


def test_each_page_has_only_its_own_project_signals(two: Path) -> None:
    other, sample = dashboard.pages(two, TODAY)[0]
    assert OTHER in _concepts(other)
    assert OTHER not in _concepts(sample)  # 다른 프로젝트에서만 물은 개념은 섞이지 않는다
    assert {"Structured Output", "Interrupt"} & _concepts(sample)
    asked_in_proj = {"Structured Output", "Reducer", "Interrupt", "Prompt Template"}
    assert not asked_in_proj & _concepts(
        other
    )  # 노트에서만 나온 🏝 Checkpoint는 어디에나 나올 수 있다
    assert not any("proj에서" in i.reason for i in other.today)


def test_one_project_gives_one_page_as_before(tmp_path: Path) -> None:
    h = _home(tmp_path, [make_project(tmp_path / "proj")])
    bs, gaps = dashboard.pages(h, TODAY)
    b, gaps2 = dashboard.load(h, TODAY)
    assert [x.project for x in bs] == ["proj"]
    assert b is not None and dashboard.data_json(b) == dashboard.data_json(bs[0])
    assert len(gaps) == len(gaps2)


def test_no_project_and_no_unknown_gives_no_page(tmp_path: Path) -> None:
    h = _home(tmp_path, [])
    shutil.rmtree(tmp_path / "vault" / NOTES)  # 노트가 없어도 같다
    assert dashboard.pages(h, TODAY)[0] == []


def test_screen_dashboard_gets_every_page(two: Path) -> None:
    path = dashboard.write(two, dashboard.pages(two, TODAY)[0])
    raw = path.read_text(encoding="utf-8").split('type="application/json">', 1)[1]
    assert [x["project"] for x in json.loads(raw.split("</script>")[0])] == ["other", "proj"]
    data = dashboard.payload(dashboard.pages(two, TODAY)[0])  # 로컬 화면 /api/dashboard와 같은 모양
    assert data["dashboard"] == data["pages"][0]  # type: ignore[index]


def test_mcp_checkpoint_carries_every_page(two: Path) -> None:
    async def body(c: Any) -> Any:
        return await c.call_tool("checkpoint", {})

    from mcp import Client

    async def go() -> Any:
        async with Client(build_server(two)) as c:
            return await body(c)

    res = asyncio.run(go())
    text = "\n".join(getattr(x, "text", "") for x in res.content)
    assert "다른 프로젝트: proj (화면 대시보드에서 넘겨 본다)" in text  # MCP 글 응답도 한 줄
    meta: dict[str, Any] = dict(res.meta or {})
    assert [x["project"] for x in meta["brainware/pages"]] == ["other", "proj"]
    assert meta["brainware/dashboard"]["project"] == "other"  # 옛 화면은 1페이지를 그린다


def test_template_pages_inside_the_screen() -> None:
    html = dashboard.template()
    assert 'aria-label": "다음 프로젝트"' in html and 'aria-label": "이전 프로젝트"' in html
    assert "brainware/pages" in html  # MCP 화면은 페이지 목록을 받는다
    assert "PAGES.length < 2) return null" in html  # 한 장이면 단추가 없다
    assert "tools/call" not in html.split("function pager", 1)[1].split("function render", 1)[0]


def test_text_dashboard_names_the_other_projects(two: Path, tmp_path: Path) -> None:
    from brainware.interfaces.cli import main

    out = _cli(main, two)
    assert out.startswith("🏗 지금: other ·")  # 글은 1페이지만
    assert "다른 프로젝트: proj (화면 대시보드에서 넘겨 본다)" in out
    one = _home(tmp_path / "one", [make_project(tmp_path / "one" / "proj")])
    assert "다른 프로젝트" not in _cli(main, one)


def _cli(main: Any, home: Path) -> str:
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        main(["--home", str(home), "checkpoint", "--on", TODAY.isoformat()])
    return buf.getvalue()
