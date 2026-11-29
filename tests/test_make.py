"""W-002: 10분 만들기 기록 — 고정(AC-3) · 끝냄(AC-5) · 링크 없으면 거절(AC-6) · 한 파일에만."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware.workflows import make
from vault_defaults import ALLOW, DENY, TOML


def test_start_fixes_and_returns_same_open_task(tmp_path: Path) -> None:
    t = make.start(tmp_path, "Checkpoint", "대화 두 개를 따로 저장", ["thread_id 둘", "다시 읽힘"])
    assert t["id"].startswith("m-") and t["fixed"]
    again = make.start(tmp_path, "Checkpoint", "다른 과제", ["x"])
    assert again["id"] == t["id"] and again["task"] == "대화 두 개를 따로 저장"
    assert make.open_task(tmp_path, "Checkpoint") == t
    assert {p.name for p in tmp_path.iterdir()} <= {make.LOG_REL, make.LOG_REL + ".lock"}


def test_start_needs_task_and_criteria(tmp_path: Path) -> None:
    with pytest.raises(make.MakeError):
        make.start(tmp_path, "State", "과제", ["  "])
    with pytest.raises(make.MakeError):
        make.start(tmp_path, "State", " ", ["기준"])
    assert make.read_log(tmp_path) == []


def test_finish_records_one_line(tmp_path: Path) -> None:
    t = make.start(tmp_path, "State", "리듀서 하나 만들기", ["합쳐진다"])
    d = make.finish(tmp_path, t["id"], "~/code/reducer.py", "생각보다 쉬움", surface="mcp")
    assert d["concept"] == "State" and d["link"] == "~/code/reducer.py"
    assert d["feeling"] == "생각보다 쉬움" and d["without_ai"] is True and d["at"]
    (m,) = make.made(tmp_path)
    assert m.task == "리듀서 하나 만들기" and m.surface == "mcp"
    assert make.open_task(tmp_path, "State") is None  # 끝나면 열린 과제가 아니다
    assert "State" in make.made_on(tmp_path)


def test_finish_refuses_without_link_or_twice(tmp_path: Path) -> None:
    t = make.start(tmp_path, "State", "과제", ["기준"])
    with pytest.raises(make.MakeError, match="결과 링크"):
        make.finish(tmp_path, t["id"], "  ")
    assert make.made(tmp_path) == []  # 거절되면 기록이 남지 않는다
    with pytest.raises(make.MakeError, match="고정된 과제가 없다"):
        make.finish(tmp_path, "m-없음", "link")
    make.finish(tmp_path, t["id"], "link")
    with pytest.raises(make.MakeError, match="이미 끝낸"):
        make.finish(tmp_path, t["id"], "link2")


def test_is_make_id() -> None:
    assert make.is_make_id(" m-abc") and not make.is_make_id("q-abc")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    from brainware import index
    from brainware.config import VaultConfig

    root = tmp_path / "vault"
    note = root / "2. Study" / "LangGraph" / "Checkpoint.md"
    note.parent.mkdir(parents=True)
    note.write_text("# Checkpoint\n## thread_id\n스레드마다 상태를 따로 둔다\n", encoding="utf-8")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root, ALLOW, DENY), (root,))
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n{TOML}',
        encoding="utf-8",
    )
    return h


def test_cli_make_without_task_prints_material_and_ask(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """W-002 AC-4: 고정된 과제가 없으면 노트 절과 AI에게 붙여 넣을 부탁 문장."""
    from brainware.interfaces.cli import main

    assert main(["--home", str(home), "make", "Checkpoint"]) == 0
    out = capsys.readouterr().out
    assert "아직 고정된 과제가 없다" in out and "스레드마다 상태를 따로 둔다" in out
    assert "AI에게 붙여 넣을 부탁" in out and "make=true" in out
    assert make.read_log(home) == []  # 보여 주기만, 기록 없음


def test_cli_make_done_and_log(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """W-002 AC-5 · 6 · 7: 터미널에서 끝냄 · 링크 없으면 거절 · MCP에서 끝낸 것도 목록에."""
    from brainware.interfaces.cli import main

    t = make.start(home, "Checkpoint", "대화 두 개 저장", ["둘 다 읽힘"], surface="mcp")
    assert main(["--home", str(home), "make", "Checkpoint"]) == 0
    assert t["id"] in capsys.readouterr().out  # 열린 과제를 보여 준다
    assert main(["--home", str(home), "make", "--done", t["id"]]) == 4
    assert "결과 링크" in capsys.readouterr().out and make.made(home) == []
    assert main(["--home", str(home), "make", "--done", t["id"], "--link", "~/a.py",
                 "--note", "됐다"]) == 0  # fmt: skip
    assert "🛠 만듦 기록: Checkpoint" in capsys.readouterr().out
    t2 = make.start(home, "State", "리듀서", ["합쳐짐"], surface="mcp")
    make.finish(home, t2["id"], "https://example.invalid/r", surface="mcp")
    assert main(["--home", str(home), "make", "--log"]) == 0
    out = capsys.readouterr().out
    assert "🛠 Checkpoint · ~/a.py · 「됐다」  (terminal" in out
    assert "🛠 State · https://example.invalid/r  (mcp" in out


def test_made_clears_never_made_gap_and_shows_in_trail(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """W-002 AC-8 · AC-9: 만듦 기록이 있으면 '🛠 만든 적 없음'이 사라지고 지나온 길에 🛠 줄."""
    from brainware.interfaces.cli import main
    from brainware.workflows import review

    q = review.start_question(home, "Checkpoint", "질문", ["기준"])
    review.record_answer(home, q["id"], "답", "correct", judged_by="ai")
    assert main(["--home", str(home), "gaps"]) == 0
    assert "🛠 만든 적 없음 1개" in capsys.readouterr().out

    t = make.start(home, "Checkpoint", "대화 두 개 저장", ["둘 다 읽힘"])
    make.finish(home, t["id"], "~/made/checkpoint.py", "됐다")
    assert main(["--home", str(home), "gaps"]) == 0
    assert "🛠 만든 적 없음 0개" in capsys.readouterr().out
    assert main(["--home", str(home), "show", "Checkpoint"]) == 0
    out = capsys.readouterr().out
    line = next(x for x in out.splitlines() if "🛠" in x and "만듦" in x)
    assert "~/made/checkpoint.py" in line  # 결과 링크 (날짜는 위의 날짜 줄)
    assert make.made(home)[0].on.isoformat() in out


def test_full_round_leaves_vault_unchanged(home: Path, tmp_path: Path) -> None:
    """W-002 AC-12: 시작부터 끝냄까지 한 바퀴 돌아도 원천 지문 차이 0 (볼트에 쓰지 않는다)."""
    import asyncio

    from mcp import Client

    from brainware import audit
    from brainware.config import load_config
    from brainware.interfaces.mcp_server import build_server

    vault = load_config(home).vault
    assert vault is not None
    before = audit.take_snapshot(vault)

    async def go() -> str:
        async with Client(build_server(home)) as c:
            await c.call_tool("review", {"concept": "Checkpoint", "make": True})
            fixed = await c.call_tool(
                "review",
                {"concept": "Checkpoint", "make": True, "question": "과제", "rubric": ["기준"]},
            )
            mid = next(
                w for w in getattr(fixed.content[0], "text", "").split() if w.startswith("m-")
            )
            done = await c.call_tool("grade", {"id": mid, "answer": "~/x.py"})
            return getattr(done.content[0], "text", "")

    assert "🛠 만듦 기록" in asyncio.run(go())
    res = audit.compare(before, audit.take_snapshot(vault))
    assert res.change_count == 0
