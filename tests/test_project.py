"""시험 프로젝트를 고르면 쓰인 개념이 아는 것 / 자라는 중 / 모르는 것으로 나뉘고,
"AI만 함"이 할 일의 작업자에서 계산된다. (가짜 LanternSpec 프로젝트)
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from brainware.adapters import read_project, registered_projects
from brainware.adapters.obsidian import docs as obs_docs
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import Graph, build_graph
from brainware.graph.project import (
    CARD_OPEN,
    CARD_PRACTICING,
    CARD_RESOLVED,
    classify,
    project_signals,
    render,
)
from brainware.interfaces.cli import main
from brainware.sources.lanternspec import docs_root, is_ai
from brainware.sources.obsidian import Note
from brainware.status.gaps import Mark, Review, Signals, find_gaps
from fake_lantern import make_project
from vault_defaults import PERSON, PERSON_EN


@pytest.fixture
def proj_root(tmp_path: Path) -> Path:
    return make_project(tmp_path / "sample-app")


def vault_graph() -> Graph:
    notes = {
        "a.md": Note(path="a.md", title="체크포인터"),  # 카드 D-001의 별칭과 같다
        "b.md": Note(path="b.md", title="Prompt Template"),
    }
    return build_graph(build_concepts(obs_docs(notes)), obs_docs(notes))


def test_read_cards_and_tasks(proj_root: Path) -> None:
    p = read_project(proj_root)
    assert [c.id for c in p.debts] == ["D-001", "D-002", "D-003", "D-004", "D-005"]
    d1 = p.debts[0]
    assert (d1.name, d1.status, d1.aliases, d1.works, d1.ask_count) == (
        "Checkpoint", "new", ["체크포인터"], ["W-001"], 1,
    )  # fmt: skip
    assert not d1.explained  # 안내 글 · {{…}}만 있으면 설명 없음
    assert p.debts[2].explained
    assert p.debts[1].status == "asked_again" and p.debts[3].status == "practicing"
    ids = [t.id for t in p.tasks]
    assert "W-001-T99" not in ids and len(ids) == 6
    t2 = next(t for t in p.tasks if t.id == "W-001-T02")
    assert t2.done and t2.workers == [PERSON] and t2.who == "사람"


def test_worker_kinds() -> None:
    for w in ("claude-opus-5-5", "gpt-5", "codex", "gemini-3-pro", "o3"):
        assert is_ai(w)
    for w in (PERSON, PERSON_EN, "openclaw-user"):
        assert not is_ai(w)


def test_classify_groups(proj_root: Path) -> None:
    views = {v.card.id: v for v in classify(read_project(proj_root), vault_graph(), [])}
    assert (views["D-001"].group, views["D-001"].stage) == ("아는 것", "🚀 씀")  # 민수이 T02
    assert f"W-001-T02({PERSON})" in views["D-001"].why
    # D-002의 작업: T01 · T02는 AI만, T03은 민수 + claude(함께) → 🚀 아님, AI만 함도 아님
    assert (views["D-002"].group, views["D-002"].stage) == ("모르는 것", "🌱 물음")
    assert not views["D-002"].ai_only
    assert (views["D-003"].group, views["D-003"].stage) == ("자라는 중", "📝 앎")  # 카드 설명
    # 카드가 "연습 중"이어도 만든 기록이 없으면 🛠가 아니다
    assert views["D-004"].stage != "🛠 만듦" and "카드는 연습 중" in views["D-004"].why
    assert (views["D-005"].group, views["D-005"].stage) == ("자라는 중", "📝 앎")  # 노트
    assert views["D-005"].note == "Prompt Template"


def test_made_record_is_made_stage(proj_root: Path) -> None:
    """만듦 기록이 있으면 🛠 만듦 · 자라는 중, 이유에 만든 날짜."""
    from brainware.graph.concepts import concept_key

    proj = read_project(proj_root)
    card = next(d for d in proj.debts if d.id == "D-004")
    made = {concept_key(card.name): date(2026, 11, 27)}
    views = {v.card.id: v for v in classify(proj, vault_graph(), [], made)}
    assert (views["D-004"].group, views["D-004"].stage) == ("자라는 중", "🛠 만듦")
    assert "2026-11-27에 만들었다" in views["D-004"].why


def test_remembered_from_review(proj_root: Path) -> None:
    reviews = [Review("Structured Output", date(2026, 11, 24), correct=True)]
    views = {v.card.id: v for v in classify(read_project(proj_root), vault_graph(), reviews)}
    assert (views["D-002"].group, views["D-002"].stage) == ("아는 것", "🔁 기억함")


def test_card_state_is_read_and_stage_comes_from_evidence(proj_root: Path) -> None:
    """카드 상태는 카드에 적힌 대로 읽고, 단계는 복습 증거로만 정한다 (해결 카드도 🌱일 수 있다)."""
    proj = read_project(proj_root)
    proj.debts[0].status, proj.debts[1].status = "resolved", "practicing"
    reviews = [Review("Structured Output", date(2026, 11, 24), correct=True)]
    views = {v.card.id: v for v in classify(proj, vault_graph(), reviews)}
    first, second = proj.debts[0].id, proj.debts[1].id
    assert views[first].card_state == CARD_RESOLVED and views[first].stage != "🔁 기억함"
    assert views[second].card_state == CARD_PRACTICING
    assert {v.card_state for v in views.values()} >= {CARD_OPEN}
    assert views["D-002"].remembered == date(2026, 11, 24)


def test_ai_only_from_workers(tmp_path: Path) -> None:
    root = make_project(tmp_path / "p")
    tf = root / "docs" / "2. 작업" / "W-002 AI 돌아보기" / "할 일.md"
    tf.write_text(
        tf.read_text(encoding="utf-8").replace(f"{PERSON}, claude-opus-5-5", "claude-opus-5-5"),
        encoding="utf-8",
    )
    views = {v.card.id: v for v in classify(read_project(root), vault_graph(), [])}
    assert views["D-002"].ai_only and views["D-005"].ai_only
    assert not views["D-001"].ai_only  # D-001이 걸린 첫 작업에는 사람이 한 할 일(T02)이 있다


def test_together_is_not_direct(tmp_path: Path) -> None:
    """함께 한 할 일만 있으면 🚀 씀이 아니다. 사람이 혼자 하면 🚀."""
    root = make_project(tmp_path / "p")
    tf = root / "docs" / "2. 작업" / "W-002 AI 돌아보기" / "할 일.md"
    tf.write_text(
        tf.read_text(encoding="utf-8").replace(f"{PERSON}, claude-opus-5-5", PERSON),
        encoding="utf-8",
    )
    views = {v.card.id: v for v in classify(read_project(root), vault_graph(), [])}
    assert views["D-002"].stage == "🚀 씀"


def test_signals_feed_gaps(proj_root: Path) -> None:
    root = proj_root
    tf = root / "docs" / "2. 작업" / "W-002 AI 돌아보기" / "할 일.md"
    tf.write_text(
        tf.read_text(encoding="utf-8").replace(f"{PERSON}, claude-opus-5-5", "claude-opus-5-5"),
        encoding="utf-8",
    )
    asked, uses = project_signals(read_project(root), date(2026, 11, 25))
    gaps = find_gaps(vault_graph(), Signals(asked=asked, uses=uses), date(2026, 11, 25))
    asked_names = sorted(g.concept for g in gaps if g.mark == Mark.ASKED_NO_NOTE)
    # 노트가 있는 것(Prompt Template, 별칭 '체크포인터'로 노트가 있는 Checkpoint)은 빠짐
    assert asked_names == ["Interrupt", "Reducer", "Structured Output"]
    ai_only = sorted(g.concept for g in gaps if g.mark == Mark.AI_ONLY)
    assert ai_only == ["Prompt Template", "Structured Output"]
    # 도구 번호는 본문이 아니라 꼬리표로
    asked = [g for g in gaps if g.mark == Mark.ASKED_NO_NOTE]
    assert any(
        g.tag == "D-002" and g.reason == "sample-app에서 물었지만 노트가 없다" for g in asked
    )
    assert all("D-0" not in g.reason for g in gaps)


def test_render_text(proj_root: Path) -> None:
    proj = read_project(proj_root)
    out = render(proj, classify(proj, vault_graph(), []))
    assert "아는 것 1" in out and "자라는 중 2" in out and "모르는 것 2" in out
    assert "[x] W-001-T01 상태 스키마 정하기 — AI만 (claude-opus-5-5)" in out
    assert f"[x] W-002-T03 리듀서 — 함께 ({PERSON}, claude-opus-5-5)" in out
    assert "[ ] W-001-T03 재개 흐름 — 기록 없음 (-)" in out


def test_docs_root_from_yaml(tmp_path: Path) -> None:
    (tmp_path / "lantern.yaml").write_text("docs:\n  root: 'my docs/'  # 주석\n", encoding="utf-8")
    assert docs_root(tmp_path) == tmp_path / "my docs/"
    assert docs_root(tmp_path / "none") == tmp_path / "none" / "docs/"


def test_cli_project_and_registered(
    proj_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    assert main(["--home", str(home), "project", str(proj_root)]) == 0
    assert "🏗 sample-app" in capsys.readouterr().out
    assert main(["--home", str(home), "project"]) == 4
    (home / "config.toml").write_text(f'[projects]\npaths = ["{proj_root}"]\n', encoding="utf-8")
    assert registered_projects(home) == [proj_root]
    assert main(["--home", str(home), "project"]) == 0
    assert main(["--home", str(home), "checkpoint"]) == 0
    out = capsys.readouterr().out
    assert "🌱 물었지만 노트 없음" in out
    assert main(["--home", str(home), "project", str(tmp_path)]) == 4  # lantern.yaml 없음
