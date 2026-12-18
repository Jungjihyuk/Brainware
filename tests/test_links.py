"""알아채기 → 제안 → 승인 → 연결.

- 노트 초안을 **이름을 바꿔** 지식 저장소로 옮겨도 내용 해시로 알아채 💡 연결 제안을 낸다
- 승인 한 번이면 🔗 승인한 연결 · 📝 앎 · 지나온 길 👍. 기록은 `~/.brainware/links.jsonl`에만
- 카드 · 볼트 · 프로젝트는 바뀌지 않는다 (지문 비교 변경 0). 거절하면 다시 묻지 않는다
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from brainware import audit, index
from brainware.config import VaultConfig, load_config
from brainware.graph.edges import Kind
from brainware.graph.project import classify
from brainware.graph.show import find
from brainware.interfaces import dashboard
from brainware.interfaces.cli import main
from brainware.interfaces.load import load_graph, load_projects
from brainware.status import pace
from brainware.workflows import links
from fake_lantern import make_project
from vault_defaults import NOTES

DRAFT = "# Structured Output\n\n모델이 정해진 형식(JSON 스키마)으로 답하게 하는 방법.\n"
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
    "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
}


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True,
                   env={**GIT_ENV, "HOME": str(root)})  # fmt: skip


@pytest.fixture
def world(tmp_path: Path) -> tuple[Path, Path, Path]:
    """볼트 · 시험 프로젝트(git, 노트 초안) · 기록 폴더. 초안은 아직 프로젝트에만 있다."""
    vault = tmp_path / "vault"
    (vault / NOTES / "AI").mkdir(parents=True)
    (vault / NOTES / "AI" / "Checkpoint.md").write_text("# Checkpoint\n", encoding="utf-8")
    proj = make_project(tmp_path / "proj")
    drafts = proj / "docs" / "📒 부채" / "노트 초안"
    drafts.mkdir(parents=True)
    (drafts / "Structured Output.md").write_text(DRAFT, encoding="utf-8")
    _git(proj, "init", "-q")
    _git(proj, "add", "-A")
    _git(proj, "commit", "-q", "-m", "feat: 초안 [W-002-T01]")
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\n\n[projects]\npaths = ["{proj}"]\n',
        encoding="utf-8",
    )
    return vault, proj, home


def _index(home: Path) -> None:
    cfg = load_config(home)
    assert cfg.vault is not None
    index.build(home, cfg.vault, cfg.knowledge_roots)


def _move_renamed(vault: Path, proj: Path) -> Path:
    """사람이 초안을 **다른 이름으로** 볼트에 옮긴다 (내용은 그대로)."""
    src = proj / "docs" / "📒 부채" / "노트 초안" / "Structured Output.md"
    dst = vault / NOTES / "AI" / "구조화된 출력 정리.md"
    dst.write_bytes(src.read_bytes())
    src.unlink()
    _git(proj, "commit", "-q", "-am", "docs: 초안을 볼트로 옮김")
    return dst


def test_renamed_move_is_noticed_and_one_approval_links(
    world: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    vault, proj, home = world
    _index(home)
    assert dashboard.suggestions(home, load_graph(home)) == []  # 아직 볼트에 없다

    _move_renamed(vault, proj)
    _index(home)
    before = audit.take_snapshot(VaultConfig(vault, (NOTES,), ()))
    cards_before = {p: p.read_bytes() for p in (proj / "docs").rglob("*.md")}

    g = load_graph(home)
    sugs = dashboard.suggestions(home, g)
    assert len(sugs) == 1
    s = sugs[0]
    assert (s.debt_tag, s.doc_title) == ("D-002", "구조화된 출력 정리")
    assert s.why.startswith("초안과 내용이 같다 (이름이 바뀜")
    # 학습 대시보드 오늘에 보인다: 💡 항목으로, 또는 같은 개념의 ⏳ · 🌱 이유 줄에 덧붙여
    # (가리지 않게)
    b, _ = dashboard.load(home)
    assert b is not None
    assert any(s.id in i.action or s.id in i.reason for i in b.today)
    assert s.id in pace.render(b) and b.suggestions == [s]

    # 승인 한 번 (CLI)
    assert main(["--home", str(home), "link", "--yes", s.id]) == 0
    assert "👍 연결 승인" in capsys.readouterr().out
    g = load_graph(home)
    c, _ = find(g, "Structured Output")
    assert c is not None
    assert any(
        Kind.LINK in e.kinds and any("승인한 연결" in ev.text for ev in e.evidence)
        for e in g.neighbors(c.key)
    )
    proj_view = next(p for p in load_projects(home))
    v = next(v for v in classify(proj_view, g, []) if v.card.id == "D-002")
    assert v.stage == "📝 앎" and v.note == "구조화된 출력 정리"
    assert dashboard.suggestions(home, g) == []  # 다시 묻지 않는다
    assert "👍 승인" in dashboard.concept_text(home, "Structured Output")  # 지나온 길

    # 원천은 그대로: 볼트 지문 변경 0, 카드 · 문서 바이트 그대로, 기록은 기록 폴더에만
    after = audit.take_snapshot(VaultConfig(vault, (NOTES,), ()))
    assert audit.compare(before, after).change_count == 0
    assert {p: p.read_bytes() for p in (proj / "docs").rglob("*.md")} == cards_before
    assert (home / "links.jsonl").is_file()


def test_reject_is_not_asked_again(world: tuple[Path, Path, Path]) -> None:
    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    s = dashboard.suggestions(home, load_graph(home))[0]
    dashboard.decide(home, s.id, False)
    assert dashboard.suggestions(home, load_graph(home)) == []
    assert links.approved(home) == {}
    with pytest.raises(ValueError):
        dashboard.decide(home, "L-000000", True)


def test_same_title_is_already_one_point(world: tuple[Path, Path, Path]) -> None:
    """같은 제목의 노트는 이미 한 점이라(이름 합치기) 제안할 것이 없다 — 내용이 달라도."""
    vault, _, home = world
    (vault / NOTES / "AI" / "Structured Output.md").write_text(
        DRAFT + "\n내가 덧붙인 줄\n", encoding="utf-8"
    )
    _index(home)
    # 이름이 같으면 이미 한 점이라 제안할 것이 없다 (이미 이어짐)
    assert dashboard.suggestions(home, load_graph(home)) == []


def test_mcp_link_yes(world: tuple[Path, Path, Path]) -> None:
    import asyncio

    from mcp import Client

    from brainware.interfaces.mcp_server import build_server

    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    sid = dashboard.suggestions(home, load_graph(home))[0].id

    async def go() -> str:
        async with Client(build_server(home)) as c:
            res = await c.call_tool("checkpoint", {"link": sid})
            return "\n".join(getattr(x, "text", "") for x in res.content)

    text = asyncio.run(go())
    assert "👍 연결 승인: Structured Output ↔ 노트 「구조화된 출력 정리」" in text
    assert links.approved(home)


def test_mcp_link_no(world: tuple[Path, Path, Path]) -> None:
    """묶인 인자 link + yes=false는 예전 link_no처럼 거절을 남긴다."""
    import asyncio

    from mcp import Client

    from brainware.interfaces.mcp_server import build_server

    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    sid = dashboard.suggestions(home, load_graph(home))[0].id

    async def go() -> str:
        async with Client(build_server(home)) as c:
            res = await c.call_tool("checkpoint", {"link": sid, "yes": False})
            return "\n".join(getattr(x, "text", "") for x in res.content)

    assert "✋ 연결 거절" in asyncio.run(go())
    assert links.approved(home) == {}
    assert dashboard.suggestions(home, load_graph(home)) == []  # 거절하면 다시 묻지 않는다


def test_undo_releases_link_and_asks_again(
    world: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    sid = dashboard.suggestions(home, load_graph(home))[0].id
    dashboard.decide(home, sid, True)
    assert links.approved(home)
    assert main(["--home", str(home), "link"]) == 0
    assert f"{sid}  👍 승인" in capsys.readouterr().out  # 정한 연결 목록
    assert main(["--home", str(home), "link", "--undo", sid]) == 0
    assert "↩ 되돌림" in capsys.readouterr().out
    assert links.approved(home) == {}
    assert [x.id for x in dashboard.suggestions(home, load_graph(home))] == [sid]  # 다시 제안


def test_nfd_file_name_is_matched(world: tuple[Path, Path, Path]) -> None:
    """macOS 볼트 파일 이름은 한글이 풀어 쓴 꼴(NFD)일 수 있다 — 그래도 알아채고 잇는다."""
    import unicodedata

    vault, proj, home = world
    src = proj / "docs" / "📒 부채" / "노트 초안" / "Structured Output.md"
    name = unicodedata.normalize("NFD", "구조화된 출력.md")
    (vault / NOTES / "AI" / name).write_bytes(src.read_bytes())
    _index(home)
    s = dashboard.suggestions(home, load_graph(home))[0]
    assert unicodedata.normalize("NFC", s.doc_title) == "구조화된 출력"
    dashboard.decide(home, s.id, True)
    g = load_graph(home)
    v = next(v for v in classify(next(iter(load_projects(home))), g, []) if v.card.id == "D-002")
    assert v.stage == "📝 앎"
    assert dashboard.suggestions(home, g) == []


def _thumbs(home: Path) -> list[tuple[str, str, str, str, list[str]]]:
    """지나온 길의 👍 사건: (글, 이유, 누가, 받는 문서, 닿는 것)."""
    from brainware.core.model import APPROVED
    from brainware.status import events

    g = load_graph(home)
    return [(e.what, e.why, e.who, e.dst, e.refs) for e in events.load(home, g)
            if e.kind == APPROVED]  # fmt: skip


def test_timeline_thumbs_keep_their_text(world: tuple[Path, Path, Path]) -> None:
    """승인 · 되돌림 · 거절의 👍 사건 글이 바꾸기 전과 같다 (기록 방식과 상관없이)."""
    from datetime import datetime, timedelta

    from brainware.core.model import APPROVED
    from brainware.status import events

    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    before = datetime.now() - timedelta(seconds=1)
    s = dashboard.suggestions(home, load_graph(home))[0]
    dashboard.decide(home, s.id, True, who="mcp")
    dashboard.undo(home, s.id)
    dashboard.decide(home, s.id, False)
    doc = f"{NOTES}/AI/구조화된 출력 정리.md"
    refs = [s.debt_ref, doc]
    assert _thumbs(home) == [
        ("노트 「구조화된 출력 정리」 연결 승인", s.why, "mcp", doc, refs),
        ("노트 「구조화된 출력 정리」 연결 되돌림", "", "사람", doc, refs),
        ("노트 「구조화된 출력 정리」 연결 거절", s.why, "사람", doc, refs),
    ]
    g = load_graph(home)
    got = [e for e in events.load(home, g) if e.kind == APPROVED]
    assert all(e.exact and before <= e.at <= datetime.now() for e in got)
    assert "👍 승인  노트 「구조화된 출력 정리」 연결 승인  (초안과 내용이 같다" in events.render(
        got
    )


def test_decisions_live_only_in_links_log(world: tuple[Path, Path, Path]) -> None:
    """승인 · 되돌림 · 거절은 links.jsonl에만, events.jsonl에는 아무것도 없다."""
    from brainware import store
    from brainware.status import events

    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    s = dashboard.suggestions(home, load_graph(home))[0]
    dashboard.decide(home, s.id, True)
    dashboard.undo(home, s.id)
    dashboard.decide(home, s.id, False)
    kinds = [r["kind"] for r in store.read_lines(links.log_path(home))]
    assert kinds == [links.YES, links.UNDO, links.NO]
    assert store.read_lines(events.log_path(home)) == []


def test_old_thumb_rows_are_not_doubled(world: tuple[Path, Path, Path]) -> None:
    """예전 버전이 events.jsonl에 남긴 👍 줄이 있어도 지나온 길에는 한 번만."""
    from datetime import datetime

    from brainware.core.model import APPROVED, Event
    from brainware.status import events

    vault, proj, home = world
    _move_renamed(vault, proj)
    _index(home)
    s = dashboard.suggestions(home, load_graph(home))[0]
    dashboard.decide(home, s.id, True)
    old = Event(datetime.now(), APPROVED, "사람", f"노트 「{s.doc_title}」 연결 승인",
                dst=s.doc_ref, why=s.why, refs=[s.debt_ref, s.doc_ref])  # fmt: skip
    events.record(home, old)  # 예전 버전이 하던 대로
    dashboard.defer(home, "Checkpoint", "이번 주는 바쁨", datetime.now().date())
    assert [t[0] for t in _thumbs(home)] == [f"노트 「{s.doc_title}」 연결 승인"]
    assert [e.kind for e in events.from_own(home)] == ["미룸"]  # 다른 사건은 그대로
