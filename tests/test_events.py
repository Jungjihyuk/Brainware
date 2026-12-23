"""사건 기록과 타임라인.

- 초안과 같은 제목의 노트가 나중에 지식 저장소에 놓이면 📦 옮김, 막힌 것과 이어지면 🔗 연결
- 시각을 모르면 사건을 만들지 않는다 · 날짜만 알면 시각을 쓰지 않는다
- 복습 기록 · 자기 기록 · 초안의 git 기록 · 노트가 생긴 때를 읽는다 (닫힌 범위는 보지 않는다)
"""

from __future__ import annotations

import subprocess
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from brainware.adapters import obsidian
from brainware.core import model as k
from brainware.core.model import Debt, Doc, Event, Project, Task, local
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import Graph, build_graph
from brainware.graph.show import find
from brainware.interfaces.load import load_graph
from brainware.sources import lanternspec as ls
from brainware.status import events as ev
from brainware.status.events import load as load_events
from fake_lantern import make_project
from vault_defaults import NOTES, PRIVATE

T = "노드에 장기 기억 넣기"


def _graph(debts: list[Debt], docs: list[Doc]) -> Graph:
    return build_graph(build_concepts(docs, debts), docs, debts)


def _debt(**kw: object) -> Debt:
    base: dict[str, object] = {"ref": "p:D-005", "id": "D-005", "name": T, "project": "p",
                               "source": "도구", "works": ["W-005"]}  # fmt: skip
    base.update(kw)
    return Debt(**base)  # pyright: ignore[reportArgumentType]


DOC = Doc(ref=f"Study/{T}.md", title=T, source="노트", area="Study")


def test_draft_then_note_is_a_move_and_a_link() -> None:
    g = _graph([_debt(created=date(2026, 11, 25))], [DOC])
    raw = [
        Event(datetime(2026, 11, 25, 14, 15, 20), k.DRAFTED, "claude", T, refs=["p:D-005"]),
        Event(datetime(2026, 11, 25, 14, 15, 35), k.DOC_BORN, "", T, dst=DOC.ref, refs=[DOC.ref]),
        Event(datetime(2026, 11, 25, 14, 18), k.PLACED, "", T, dst=DOC.ref, refs=[DOC.ref]),
        Event(datetime(2026, 11, 25, 14, 22), k.DRAFT_GONE, "t", T, refs=["p:D-005"]),
        Event(datetime(2026, 11, 25), k.BORN, "도구", "막힌 것", refs=["p:D-005"], exact=False),
    ]
    events = raw + ev.derive(raw, g)
    c, _ = find(g, T)
    assert c is not None
    line = ev.for_concept(g, c.key, events)
    kinds = [e.kind for e in line]
    # 📄 노트 생김 · 자리 바뀜은 숨김
    assert kinds == [k.BORN, k.DRAFTED, k.MOVED, k.LINKED, k.DRAFT_GONE]
    moved = line[2]
    assert (
        moved.at == datetime(2026, 11, 25, 14, 18) and moved.exact
    )  # 처음 만든 때가 아니라 놓인 때
    assert moved.dst == DOC.ref and "p:D-005" in moved.refs
    # 막힌 것은 날짜만 알지만, 시각까지 아는 더 이른 초안(14:15)이 있어 연결 시각은 정확하다
    assert line[3].why == "이름이 같아 한 점" and line[3].exact
    text = ev.render(line)
    assert "📦 옮김" in text and "14:18" in text


def _move(*extra: Event) -> Event:
    g = _graph([_debt()], [DOC])
    raw = [
        Event(datetime(2026, 11, 25, 14, 15, 20), k.DRAFTED, "claude", T, refs=["p:D-005"]),
        *extra,
    ]
    return next(e for e in ev.derive(raw, g) if e.kind == k.MOVED)


BORN_WITH_DRAFT = Event(datetime(2026, 11, 25, 14, 15, 35), k.DOC_BORN, "", T, dst=DOC.ref,
                        refs=[DOC.ref])  # fmt: skip
GONE = Event(datetime(2026, 11, 25, 14, 22), k.DRAFT_GONE, "t", T, refs=["p:D-005"])


def test_move_time_not_pushed_by_later_edit() -> None:
    # 옮긴 뒤 노트를 고쳐 ctime이 15:30으로 늦어졌다 → 그 시각을 믿지 않고 "늦어도 14:22"
    edited = Event(datetime(2026, 11, 25, 15, 30), k.PLACED, "", T, dst=DOC.ref, refs=[DOC.ref])
    m = _move(BORN_WITH_DRAFT, edited, GONE)
    assert (m.at, m.exact) == (GONE.at, False)
    # 초안이 빠진 기록도 없으면 놓인 때를 쓰되 정확하다고 하지 않는다
    m = _move(BORN_WITH_DRAFT, edited)
    assert (m.at, m.exact) == (edited.at, False)


def test_copied_note_uses_its_own_birth() -> None:
    # 복사: 새 파일이 초안보다 늦게 생겼다 → 그때가 옮긴 때 (ctime을 보지 않는다)
    copied = Event(datetime(2026, 11, 25, 16, 0), k.DOC_BORN, "", T, dst=DOC.ref, refs=[DOC.ref])
    m = _move(copied)
    assert (m.at, m.exact) == (copied.at, True)


def test_link_same_day_as_date_only_debt_is_not_exact() -> None:
    g = _graph([_debt()], [DOC])
    asked = Event(datetime(2026, 11, 25), k.ASKED, "ai", "물음", refs=["p:D-005"], exact=False)
    born = Event(datetime(2026, 11, 25, 9, 0), k.DOC_BORN, "", T, dst=DOC.ref, refs=[DOC.ref])
    link = next(e for e in ev.derive([asked, born], g) if e.kind == k.LINKED)
    assert link.at == born.at and not link.exact  # 막힌 것이 그날 9시보다 늦게 생겼을 수 있다
    # 노트가 그 전날부터 있었으면 연결은 막힌 것이 생긴 날 (날짜만)
    older = Event(datetime(2026, 11, 24, 9, 0), k.DOC_BORN, "", T, dst=DOC.ref, refs=[DOC.ref])
    link = next(e for e in ev.derive([asked, older], g) if e.kind == k.LINKED)
    assert (link.at, link.exact) == (asked.at, False)


def test_no_invented_times() -> None:
    # 막힌 것의 생긴 날이 없고 노트가 생긴 때도 모르면: 🧠 생김도 🔗 연결도 없다
    g = _graph([_debt()], [DOC])
    p = Project(Path("p"), "p", "도구", list(g.debts.values()))
    assert ev.from_project(p) == []
    assert ev.derive([], g) == []
    # 날짜만 아는 물음이 노트보다 늦으면, 연결도 날짜만 (시각 없음)
    asked = Event(datetime(2026, 11, 25), k.ASKED, "ai", "물음", refs=["p:D-005"], exact=False)
    born = Event(datetime(2026, 10, 1, 9, 0), k.DOC_BORN, "", T, dst=DOC.ref, refs=[DOC.ref])
    link = next(e for e in ev.derive([asked, born], g) if e.kind == k.LINKED)
    assert link.at == datetime(2026, 11, 25) and not link.exact
    assert "  —  " in ev.render([link])


def test_tasks_only_those_named_in_asks() -> None:
    debt = _debt()
    tasks = [
        Task("W-005-T02", "W-005", "물은 할 일", True, ["claude-opus-5-5"],
             started=datetime(2026, 11, 25, 14, 13), finished=datetime(2026, 11, 25, 14, 15)),
        Task("W-005-T01", "W-005", "다른 할 일", True, ["claude-opus-5-5"],
             finished=datetime(2026, 11, 25, 14, 10)),
    ]  # fmt: skip
    g = _graph([debt], [])
    p = Project(Path("p"), "p", "도구", [debt], tasks)
    asked = Event(datetime(2026, 11, 25), k.ASKED, "claude-opus-5-5", "왜?", why="W-005-T02",
                  refs=["p:D-005", "W-005-T02"], exact=False)  # fmt: skip
    c, _ = find(g, T)
    assert c is not None
    line = ev.for_concept(g, c.key, ev.from_project(p) + [asked])
    assert [(e.kind, e.why) for e in line] == [
        (k.ASKED, "W-005-T02"),
        (k.STARTED, "W-005-T02"),
        (k.FINISHED, "W-005-T02"),
    ]


def test_reviews_become_events_in_local_time() -> None:
    at = datetime(2026, 11, 25, 5, 0, tzinfo=UTC)
    rows = [
        {"type": "question", "id": "q1", "concept": T, "question": "설명해 보세요",
         "asked_by": "brainware", "surface": "cli", "at": at.isoformat()},
        {"type": "verdict", "qid": "q1", "concept": T, "result": "partial", "hints": ["h"],
         "judged_by": "self", "surface": "web", "next_due": "2026-11-26", "at": at.isoformat()},
        {"type": "grade", "qid": "q1", "result": "correct", "surface": "mcp", "at": at.isoformat()},
        {"type": "question", "at": "날짜 아님"},
    ]  # fmt: skip
    out = ev.from_reviews(rows)
    assert [e.kind for e in out] == [k.QUESTION, k.VERDICT, k.GRADE]
    assert out[0].at == local(at) and out[0].at.tzinfo is None
    assert "힌트 1" in out[1].what and "2026-11-26" in out[1].what
    assert out[2].refs == [T]  # 채점에는 개념 이름이 없어도 질문에서 찾는다


def test_own_record_roundtrip(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    e = Event(datetime(2026, 11, 25, 14, 20), k.SUGGESTED, "Brainware", "연결할까요?",
              dst=DOC.ref, refs=["p:D-005", DOC.ref])  # fmt: skip
    ev.record(home, e)
    assert ev.from_own(home) == [e]
    assert (home / "events.jsonl").is_file()


GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
    "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
}


def _git(root: Path, *args: str) -> None:
    env = {**GIT_ENV, "HOME": str(root)}
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


def test_draft_history_from_git(tmp_path: Path) -> None:
    root = make_project(tmp_path / "proj")
    drafts = root / "docs" / "📒 부채" / "노트 초안"
    drafts.mkdir(parents=True)
    _git(root, "init", "-q")
    (drafts / "Checkpoint.md").write_text("초안\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "feat: 초안 [W-001-T03]")
    (drafts / "Checkpoint.md").unlink()
    _git(root, "commit", "-q", "-am", "docs: 옮김")
    hist = ls.draft_history(root)
    assert [(d.change, d.title) for d in hist] == [("A", "Checkpoint"), ("D", "Checkpoint")]
    assert "W-001-T03" in hist[0].subject
    assert ls.draft_history(tmp_path / "없는 곳") == []


def test_card_ask_lines(tmp_path: Path) -> None:
    root = make_project(tmp_path / "proj")
    card = ls.read_project(root).cards[0]
    assert card.asks and card.asks[0].on == date(2026, 11, 20)
    assert card.asks[0].text == "체크포인터 설정하다가"


@pytest.fixture
def vault_home(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    (vault / NOTES).mkdir(parents=True)
    (vault / PRIVATE).mkdir(parents=True)
    (vault / NOTES / "Checkpoint.md").write_text("# Checkpoint\n", encoding="utf-8")
    (vault / PRIVATE / "비밀.md").write_text("# 비밀\n", encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\ndeny = ["{PRIVATE}"]\n', encoding="utf-8"
    )
    return home


# 파일이 생긴 시각은 macOS만 알려 준다. 모르는 OS(리눅스)에서는 그 사건을 만들지 않는다
KNOWS_BORN = hasattr(Path(__file__).stat(), "st_birthtime")


def test_note_born_time_only_in_open_scope(vault_home: Path) -> None:
    docs = [
        Doc(f"{NOTES}/Checkpoint.md", "Checkpoint", "노트", NOTES),
        Doc(f"{PRIVATE}/비밀.md", "비밀", "노트", PRIVATE),  # 닫힌 범위: 보지도 않는다
    ]
    out = obsidian.born_events(vault_home, docs)
    if not KNOWS_BORN:
        assert out == []
        return
    assert {e.dst for e in out} == {f"{NOTES}/Checkpoint.md"}
    assert {e.kind for e in out} == {k.DOC_BORN, k.PLACED}


def test_load_events_end_to_end(vault_home: Path, tmp_path: Path) -> None:
    from brainware import index
    from brainware.config import load_config

    cfg = load_config(vault_home)
    assert cfg.vault is not None
    index.build(vault_home, cfg.vault, cfg.knowledge_roots)
    proj = make_project(tmp_path / "proj")
    with (vault_home / "config.toml").open("a", encoding="utf-8") as f:
        f.write(f'\n[projects]\npaths = ["{proj}"]\n')
    g = load_graph(vault_home)
    events = load_events(vault_home, g)
    c, _ = find(g, "Checkpoint")
    assert c is not None
    kinds = {e.kind for e in ev.for_concept(g, c.key, events)}
    assert {k.BORN, k.ASKED} <= kinds
    assert (k.LINKED in kinds) == KNOWS_BORN  # 같은 이름의 노트와 한 점 → 연결
    assert all("비밀" not in e.what for e in events)
