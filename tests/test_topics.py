"""새 학습 대시보드: 필요한 개념과 정리된 노트, AI가 막힌 것은 보이지 않는다."""

from __future__ import annotations

import asyncio
import json
import subprocess
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from brainware import index
from brainware.adapters import lanternspec
from brainware.config import load_config
from brainware.core.model import Doc, Project, Task, Topic
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import build_graph
from brainware.interfaces import dashboard
from brainware.interfaces.cli import main
from brainware.interfaces.load import load_graph, load_projects
from brainware.sources.lanternspec import first_commits
from brainware.status import pace
from brainware.status import topics as tp
from brainware.status.gaps import Review
from brainware.status.pace_rules import Walk, judge
from brainware.workflows import review
from fake_lantern import CARD, make_project
from leak import find_leaks
from vault_defaults import NOTES, PRIVATE

TODAY = date(2026, 11, 25)
ARCH = """# 📘 시스템 구조
## 부품
| 부품 | 하는 일 | 코드 위치 | 기술 |
|---|---|---|---|
| 그래프 | 잇기 | `src/graph.py` | LangGraph StateGraph · Command |
| 가격 | 읽기 | `src/prices.py` | RetryPolicy · error_handler |
| 기억 | 쌓기 | `src/memory.py` | LangGraph Store (SqliteStore) |
| 확인 | 묻기 | `src/ask.py` | interrupt |
| DB | 저장 | `src/store.py` | SQLite |
| 빈칸 | - | - | {{기술}} |

## 다른 표
| 이름 | 값 |
|---|---|
| 기술 아님 | x |
"""
KNOWN = """---
id: KNOWN-tech
---
# 🧠 아는 기술
## 목록
- SQLite (sqlite3) — 2026-11-25
"""
VAULT = {
    f"{NOTES}/LangGraph/01-개요.md": "# 개요\n## StateGraph 다루기\n## 되돌아가기\n",
    f"{NOTES}/LangGraph/Store.md": "# 다른 글\n",
    f"{NOTES}/그 밖/Checkpoint.md": "# Checkpoint\n",
    f"{NOTES}/장기 기억.md": "# 장기 기억\n",
    f"{PRIVATE}/Secret.md": "SECRET-WORK-7f3a\n",
}


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-C", str(root), *args],
        check=True, capture_output=True,
    )  # fmt: skip


@pytest.fixture
def home(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    for rel, text in VAULT.items():
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text(text, encoding="utf-8")
    proj = make_project(tmp_path / "proj")
    docs = proj / "docs"
    (docs / "3. 현재 상태").mkdir()
    (docs / "3. 현재 상태" / "시스템 구조.md").write_text(ARCH, encoding="utf-8")
    (docs / "📒 부채" / "아는 기술.md").write_text(KNOWN, encoding="utf-8")
    work = "W-002 AI 돌아보기"
    for cid, name, alias, session in (
        ("D-101", "노드 다시 시도와 대체 경로", '["RetryPolicy", "error_handler"]', "loop-x"),
        ("D-102", "장기 기억", '["SqliteStore"]', "loop-y"),
        ("D-103", "사람이 물은 것", "[]", "s-1"),
    ):
        text = CARD.format(id=cid, name=name, status="처음", aliases=alias, asks=1, work=work,
                           explain="")  # fmt: skip
        text = text.replace("last_asked:", f"last_session: {session}\nlast_asked:")
        (docs / "📒 부채" / "카드" / f"{cid} {name}.md").write_text(text, encoding="utf-8")
    drafts = docs / "📒 부채" / "노트 초안"
    drafts.mkdir()
    (drafts / "노드 다시 시도와 대체 경로.md").write_text("# 초안\n", encoding="utf-8")
    (proj / "src").mkdir()
    (proj / "src" / "graph.py").write_text("x = 1\n", encoding="utf-8")
    _git(proj, "init", "-q")
    _git(proj, "add", "src/graph.py")
    _git(proj, "commit", "-q", "-m", "feat: 그래프 [W-001-T02]")
    h = tmp_path / "home"
    h.mkdir()
    (h / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\ndeny = ["{PRIVATE}"]\n\n'
        f'[projects]\npaths = ["{proj}"]\n',
        encoding="utf-8",
    )
    cfg = load_config(h)
    assert cfg.vault is not None
    index.build(h, cfg.vault, cfg.knowledge_roots)
    return h


def _dashboard(home: Path, on: date = TODAY) -> pace.Dashboard:
    b, _ = dashboard.load(home, on)
    assert b is not None
    return b


def _view(b: pace.Dashboard, name: str) -> tp.TopicView:
    v = b.topic(name)
    assert v is not None, name
    return v


def test_topics_come_from_the_structure_doc(home: Path) -> None:
    (p,) = load_projects(home)
    names = {t.name: t for t in p.topics}
    assert set(names) == {
        "노드 다시 시도와 대체 경로", "장기 기억", "LangGraph StateGraph", "Command", "SQLite",
    }  # fmt: skip  # 빈칸 · 다른 표는 세지 않고, 사람이 남긴 Interrupt는 막힌 것으로
    assert {"RetryPolicy", "error_handler"} <= set(names["노드 다시 시도와 대체 경로"].aliases)
    assert "LangGraph Store" in names["장기 기억"].aliases
    sg = names["LangGraph StateGraph"]
    assert sg.family == "LangGraph" and names["Command"].family == "LangGraph"  # 같은 칸
    assert sg.works == ["W-001"] and sg.created is not None  # 코드가 처음 들어온 커밋
    assert names["SQLite"].known and names["SQLite"].created is None  # 날짜를 지어내지 않는다
    assert names["노드 다시 시도와 대체 경로"].draft


def test_ai_stuck_cards_are_never_shown(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (p,) = load_projects(home)
    ids = {d.id for d in p.debts}
    assert "D-103" in ids and not ids & {"D-101", "D-102"}
    b = _dashboard(home)
    data = json.dumps(pace.to_dict(b), ensure_ascii=False)
    for out in (pace.render(b), data, dashboard.concept_text(home, "장기 기억")):
        assert "D-101" not in out and "D-102" not in out and "막힌 것 「장기 기억」" not in out
    assert sum(b.evidence.debts.values()) == len(p.debts)
    assert b.evidence.debts["역량"] == 0  # 0개인 종류도 보인다
    assert "장기 기억" not in [x.debt.name for x in b.deadlines]
    assert main(["--home", str(home), "project"]) == 0
    assert "D-101" not in capsys.readouterr().out


def test_note_states(home: Path) -> None:
    b = _dashboard(home)
    assert _view(b, "LangGraph StateGraph").state == tp.PART  # 소제목에 있음
    assert _view(b, "장기 기억").state == tp.OK  # 같은 제목의 노트 (카드 이름)
    v = _view(b, "노드 다시 시도와 대체 경로")
    assert v.state == tp.NO and v.draft  # 초안은 노트가 아니다
    assert find_leaks(pace.render(b)) == []


def test_family_avoids_unrelated_notes() -> None:
    """짧은 이름(Send)이 다른 분야 노트와 맞지 않게: 묶음이 있으면 그 묶음을 말하는 노트만."""
    docs = [Doc(ref="네트워크/소켓.md", title="소켓", source="노트", area="n", headings=["Send"]),
            Doc(ref="lib/흐름.md", title="Graphy 흐름", source="노트", area="n",
                headings=["Send로 나누기"])]  # fmt: skip
    t = Topic(ref="p:concept:Send", id="", name="Graphy Send", project="p", source="도구",
              aliases=["Send"], family="Graphy")  # fmt: skip
    g = build_graph(build_concepts(docs, [t]), docs, [t])
    assert [n.title for n in tp.match(t, g)[1]] == ["Graphy 흐름"]


def test_find_notes_tells_the_basis_of_each_note() -> None:
    """이름 목록만으로도 찾고, 노트마다 왜 이었는지 근거가 붙는다. 개념 맞추기와 결과가 같다."""
    docs = [Doc(ref="s/MoE.md", title="MoE", source="노트", area="n"),
            Doc(ref="s/Gemma.md", title="Gemma", source="노트", area="n",
                headings=["MoE와 Dense"]),
            Doc(ref="s/MoE 정리 모음.md", title="MoE 정리 모음", source="노트", area="n"),
            Doc(ref="s/라우터.md", title="라우터", source="노트", area="n")]  # fmt: skip
    g = build_graph(build_concepts(docs, []), docs, [])
    state, notes = tp.find_notes(["MoE"], g)
    assert state == tp.OK and [(n.ref, n.basis) for n in notes] == [("s/MoE.md", tp.SAME_TITLE)]
    only = [d for d in docs if d.ref != "s/MoE.md"]
    g2 = build_graph(build_concepts(only, []), only, [])
    state, notes = tp.find_notes(["MoE"], g2)
    assert state == tp.PART and [(n.ref, n.basis) for n in notes] == [
        ("s/MoE 정리 모음.md", tp.TITLE_HAS)
    ]
    state, notes = tp.find_notes(["MoE"], g2, linked={"s/라우터.md"})
    assert [(n.ref, n.basis) for n in notes] == [("s/라우터.md", tp.LINKED)]
    rest = [d for d in only if d.title != "MoE 정리 모음"]
    g3 = build_graph(build_concepts(rest, []), rest, [])
    assert [(n.ref, n.basis) for n in tp.find_notes(["MoE"], g3)[1]] == [
        ("s/Gemma.md", tp.HEADING_HAS)
    ]
    assert tp.find_notes(["없는 말"], g3) == (tp.NO, [])


def test_human_debt_and_topic_are_one_row(home: Path) -> None:
    """사람이 남긴 막힌 것과 같은 기술은 한 번만 나온다."""
    b = _dashboard(home)
    assert [v.item.name for v in b.topics].count("Interrupt") == 1
    assert [r["concept"] for r in pace.due_rows(b)].count("Interrupt") == 1


def test_known_is_taken_out_and_can_be_undone(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _dashboard(home)
    assert "Command" in [r["concept"] for r in pace.due_rows(before)]
    assert main(["--home", str(home), "known", "Command"]) == 0
    b = _dashboard(home)
    assert _view(b, "Command").known and b.evidence.known == 2  # SQLite + interrupt
    assert "Command" not in [r["concept"] for r in pace.due_rows(b)]
    assert b.evidence.total == before.evidence.total - 1
    assert main(["--home", str(home), "known", "Command", "--undo"]) == 0
    assert not _view(_dashboard(home), "Command").known
    capsys.readouterr()
    assert main(["--home", str(home), "known", "없는 개념"]) == 0  # 프로젝트 밖 개념도 받는다
    assert dashboard.HIDDEN in capsys.readouterr().out  # 다만 프로젝트 대시보드에는 나오지 않는다


def test_due_is_seven_days_after_first_use_or_unknown(home: Path) -> None:
    (p,) = load_projects(home)
    born = next(t.created for t in p.topics if t.name == "Command")
    assert born is not None
    rows = {r["concept"]: r for r in pace.due_rows(_dashboard(home, born))}
    assert rows["Command"]["on"] == (born + timedelta(days=7)).isoformat()
    late = _dashboard(home, born + timedelta(days=9))
    assert _view(late, "Command").overdue and late.pace.walk == Walk.BEHIND
    assert "사람이 물은 것" in {r["concept"] for r in pace.due_rows(late)}  # 막힌 것도 한 표에


def test_review_result_moves_the_evidence(home: Path) -> None:
    q = review.start_question(home, "Command", "무엇?", ["멈춤"])
    review.record_answer(home, q["id"], "모름", "wrong")
    b = _dashboard(home)
    assert _view(b, "Command").result == "wrong" and b.evidence.wrong == 1
    q = review.start_question(home, "Command", "무엇?", ["멈춤"])
    review.record_answer(home, q["id"], "그래프를 멈춘다", "correct")
    b = _dashboard(home)
    assert _view(b, "Command").understood and b.evidence.correct == 1
    assert "Command" not in [r["concept"] for r in pace.due_rows(b)]


def test_hint_is_not_correct() -> None:
    t = Topic(ref="r", id="", name="A", project="p", source="s")
    v = tp.TopicView(t, "A", "g", tp.OK, review=Review("A", TODAY, correct=True, hint_used=True))
    assert v.result == "hint" and not v.understood and v.needed


@pytest.mark.parametrize(
    ("done_ai", "understood", "want"),
    [(8, 1, Walk.BEHIND), (3, 1, Walk.TOGETHER), (8, 6, Walk.TOGETHER)],
)
def test_behind_needs_both_ai_work_and_missing_records(
    done_ai: int, understood: int, want: Walk
) -> None:
    walk, reason = judge(overdue_used_soon=[], overdue=[], soon=[], opened=0, understood=0,
                         balance_before=0, balance_now=0, done=10, done_ai=done_ai, topics=10,
                         understood_topics=understood)  # fmt: skip
    assert walk == want
    if want == Walk.BEHIND:
        assert "10개 중 8개를 AI가" in reason


def test_labels_only_for_existing_topics(home: Path) -> None:
    n, missing = dashboard.organize(
        home,
        [{"concept": "Command", "title": "멈추고 묻기", "group": "흐름",
          "aliases": ["되돌아가기"]},
         {"concept": "지어낸 개념", "title": "x"}],
    )  # fmt: skip
    assert n == 1 and missing == ["지어낸 개념"]
    b = _dashboard(home)
    v = _view(b, "Command")
    assert (
        v.title == "멈추고 묻기" and v.group == "흐름" and v.state == tp.PART
    )  # 다른 이름으로 맞음
    assert "Command" not in dashboard.unlabelled(home, b) and dashboard.unlabelled(home, b)
    assert b.topic("지어낸 개념") is None
    assert "멈추고 묻기" in pace.render(b) and b.topics[-1].group == tp.OTHER


def test_same_data_in_text_and_screen(home: Path) -> None:
    b = _dashboard(home)
    d: dict[str, Any] = pace.to_dict(b)
    text = pace.render(b)
    for t in d["topics"]:
        assert t["title"] in text
    for r in d["dues"]:
        assert r["title"] in text
    e = d["evidence"]
    assert f"{e['no']} / {e['ok'] + e['part'] + e['no']}개" in text
    assert e["missing"] == ["Notion"] and "Notion은 연결 전" in text
    for it in d["items"]:
        assert it["reason"] in text and set(it) >= {"works", "state", "notes", "last", "title"}
    assert find_leaks(d) == []


def test_mcp_known_organize_and_review_with_spaces(home: Path) -> None:
    from mcp import Client

    from brainware.interfaces.mcp_server import build_server

    async def go() -> tuple[str, str, str]:
        async with Client(build_server(home)) as c:
            a = await c.call_tool("checkpoint", {"known": "Command"})
            u = await c.call_tool("checkpoint", {"known": "Command", "yes": False})
            assert "🌱 모름으로 남김: Command" in "\n".join(
                getattr(y, "text", "") for y in u.content
            )
            rows = [{"concept": "LangGraph StateGraph", "title": "그래프 뼈대", "group": "흐름"}]
            o = await c.call_tool("checkpoint", {"organize": rows})
            p = await c.get_prompt(
                "review",
                {"concept": "노드", "w2": "다시", "w3": "시도와", "w4": "대체", "w5": "경로"},
            )

            def text(x: Any) -> str:
                return "\n".join(getattr(y, "text", "") for y in x.content)

            return text(a), text(o), getattr(p.messages[0].content, "text", "")

    a, o, p = asyncio.run(go())
    assert "🙆 이미 아는 것으로: Command" in a and "쉬운 제목 · 묶음이 없는 개념" in a
    assert "🗂 개념 1개에" in o and "그래프 뼈대" in o
    assert "「노드 다시 시도와 대체 경로」" in p


def test_project_without_structure_doc_still_works(tmp_path: Path) -> None:
    proj = make_project(tmp_path / "p2")
    p = lanternspec.read_project(proj)
    assert p.topics == [] and len(p.debts) == 5


def test_approved_link_to_topic_draft(home: Path, tmp_path: Path) -> None:
    """AI 카드의 초안을 이름을 바꿔 옮겨도 연결 제안이 뜬다 (사람 카드와 똑같이)."""
    vault = tmp_path / "vault" / NOTES
    src = next((tmp_path / "proj").rglob("노트 초안/노드 다시 시도와 대체 경로.md"))
    (vault / "재시도 정리.md").write_bytes(src.read_bytes())
    cfg = load_config(home)
    assert cfg.vault is not None
    index.build(home, cfg.vault, cfg.knowledge_roots)
    (s,) = dashboard.suggestions(home, load_graph(home))
    assert s.debt_name == "노드 다시 시도와 대체 경로" and s.debt_tag == ""
    dashboard.decide(home, s.id, True)
    assert _view(_dashboard(home), s.debt_name).state == tp.PART


def test_current_work_topics_come_first() -> None:
    a = Topic(ref="a", id="", name="A", project="p", source="s", works=["W-1"])
    z = Topic(ref="z", id="", name="Z", project="p", source="s", works=["W-2"])
    p = Project(root=Path("p"), name="p", source="s", topics=[a, z],
                works={"W-1": "옛", "W-2": "새"},
                tasks=[Task(id="t", work="W-2", title="t", done=False)])  # fmt: skip
    g = build_graph(build_concepts([], [a, z]), [], [a, z])
    b = pace.dashboard(p, g, [], [], TODAY)
    assert [i.concept for i in b.today] == ["Z", "A"]
    assert all(not r["on"] for r in pace.due_rows(b))  # 처음 쓴 날을 모르면 날짜 없음


# --- 검토 뒤 더한 경우 --------------------------------------------------------------


def _proj(tmp_path: Path, tech: str = "", cards: list[tuple[str, str, str, str, int]] | None = None,
          code: str = "") -> Path:  # fmt: skip
    """(번호, 이름, 별칭, 대화, 물은 횟수) 카드와 기술 칸 하나짜리 프로젝트."""
    proj = tmp_path / "one"
    docs = proj / "docs"
    (docs / "📒 부채" / "카드").mkdir(parents=True)
    (docs / "3. 현재 상태").mkdir()
    (proj / "lantern.yaml").write_text("docs:\n  root: docs/\n", encoding="utf-8")
    if tech:
        row = (
            f"| 부품 | 일 | 코드 위치 | 기술 |\n|---|---|---|---|\n| 하나 | - | {code} | {tech} |\n"
        )
        (docs / "3. 현재 상태" / "시스템 구조.md").write_text(row, encoding="utf-8")
    for cid, name, alias, session, asks in cards or []:
        text = CARD.format(id=cid, name=name, status="처음", aliases=alias, asks=asks,
                           work="W-001 일", explain="")  # fmt: skip
        text = text.replace("last_asked:", f"last_session: {session}\nlast_asked:")
        (docs / "📒 부채" / "카드" / f"{cid} {name}.md").write_text(text, encoding="utf-8")
    return proj


def test_unpaired_ai_card_is_nowhere(tmp_path: Path) -> None:
    p = lanternspec.read_project(_proj(tmp_path, "", [("D-1", "순환 참조", "[]", "loop-1", 1)]))
    assert p.topics == [] and p.debts == []


def test_ai_card_date_is_not_used(tmp_path: Path) -> None:
    card = ("D-001", "다시 시도", '["RetryPolicy"]', "loop-1", 1)
    (t,) = lanternspec.read_project(_proj(tmp_path, "RetryPolicy", [card])).topics
    assert t.name == "다시 시도" and t.created is None  # 카드의 날짜는 처음 쓴 날이 아니다


def test_human_card_asked_again_by_loop_stays(tmp_path: Path) -> None:
    """`last_session`은 덮인다: 사람이 먼저 물은 카드를 무인 반복이 또 물어도 사람의 것이다."""
    proj = _proj(tmp_path, "", [("D-001", "JWT", "[]", "loop-1", 2)])
    assert [d.id for d in lanternspec.read_project(proj).debts] == ["D-001"]  # 하나만 앎 → 사람
    card = next((proj / "docs").rglob("D-001*.md"))
    _git(proj, "init", "-q")
    text = card.read_text("utf-8")
    for session in ("loop-0", "loop-1"):
        card.write_text(text.replace("loop-1", session), encoding="utf-8")
        _git(proj, "add", "-A")
        _git(proj, "commit", "-q", "-m", session)
    assert lanternspec.read_project(proj).debts == []  # 두 번 다 무인 반복
    card.write_text(text.replace("loop-1", "사람-대화"), encoding="utf-8")
    _git(proj, "commit", "-q", "-am", "사람")
    card.write_text(text, encoding="utf-8")
    _git(proj, "commit", "-q", "-am", "loop")
    assert len(lanternspec.read_project(proj).debts) == 1


def test_card_name_containing_tech_is_not_the_same(tmp_path: Path) -> None:
    proj = _proj(tmp_path, "SQLite · interrupt · Command", [
        ("D-001", "SQLite 잠금 오류", "[]", "s1", 1),
        ("D-002", "interrupt와 Command 차이", "[]", "s1", 1)])  # fmt: skip
    (proj / "docs" / "📒 부채" / "아는 기술.md").write_text(KNOWN, encoding="utf-8")
    p = lanternspec.read_project(proj)
    assert [t.name for t in p.topics] == ["SQLite", "interrupt", "Command"]
    assert [d.name for d in p.debts] == ["SQLite 잠금 오류", "interrupt와 Command 차이"]
    g = build_graph(build_concepts([], [*p.debts, *p.topics]), [], [*p.debts, *p.topics])
    vs = tp.views(p, g, [], TODAY)
    assert len(vs) == 5 and not next(v for v in vs if v.item.id == "D-001").known


def test_human_card_wins_and_one_row(tmp_path: Path) -> None:
    p = lanternspec.read_project(_proj(tmp_path, "RetryPolicy · retrypolicy", [
        ("D-001", "재시도 묶음", '["RetryPolicy"]', "loop-1", 1),
        ("D-002", "재시도 정책", '["RetryPolicy"]', "s1", 1)]))  # fmt: skip
    assert p.topics == [] and [d.name for d in p.debts] == ["재시도 정책"]


def test_structure_doc_link_out_of_project_is_not_read(tmp_path: Path) -> None:
    proj = _proj(tmp_path, "SQLite")
    secret = tmp_path / PRIVATE
    secret.mkdir()
    (secret / "s.md").write_text("| 기술 |\n|---|\n| SECRET-WORK-7f3a |\n", encoding="utf-8")
    for rel in ("3. 현재 상태/시스템 구조.md", "📒 부채/아는 기술.md", "📒 부채/카드/D-009 x.md"):
        f = proj / "docs" / rel
        f.unlink(missing_ok=True)
        f.symlink_to(secret / "s.md")
    p = lanternspec.read_project(proj)
    assert p.topics == [] and p.debts == []


def test_broken_bytes_do_not_kill_the_screens(tmp_path: Path) -> None:
    proj = _proj(tmp_path, "SQLite", code="`a.py`")
    arch = proj / "docs" / "3. 현재 상태" / "시스템 구조.md"
    arch.write_bytes(arch.read_bytes() + b"\n\xff\xfe\n")
    (proj / "a.py").write_text("x\n", encoding="utf-8")
    _git(proj, "init", "-q")
    _git(proj, "add", "a.py")
    msg = tmp_path / "m"
    msg.write_bytes(b"feat: \xff\xfe [W-001-T01]\n")
    _git(proj, "-c", "i18n.commitEncoding=latin1", "commit", "-q", "-F", str(msg))
    (t,) = lanternspec.read_project(proj).topics
    assert t.created is not None and t.works == ["W-001"]


def test_first_use_is_from_this_project_only(tmp_path: Path) -> None:
    proj = _proj(tmp_path, "SQLite", code="`src/a.py`")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x\n", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "src")
    _git(tmp_path, "commit", "-q", "-m", "feat: 다른 것 [W-777-T01]")
    (t,) = lanternspec.read_project(proj).topics
    assert t.created is None and t.works == []
    clone = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{tmp_path}", str(clone)],
                   check=True, capture_output=True)  # fmt: skip
    assert first_commits(clone) == {}  # 얕은 복제의 날짜는 믿지 않는다


def test_short_names_do_not_merge_notes(tmp_path: Path) -> None:
    (t,) = lanternspec.read_project(_proj(tmp_path, "Redux Store")).topics
    docs = [Doc(ref="x/Store.md", title="Store", source="노트", area="가게"),
            Doc(ref="r/Redux Store.md", title="Redux Store", source="노트", area="n")]  # fmt: skip
    g = build_graph(build_concepts(docs, [t]), docs, [t])
    assert g.doc_concept["x/Store.md"] != g.doc_concept["r/Redux Store.md"]
    assert tp.match(t, g) == (
        tp.OK,
        [tp.NoteRef("r/Redux Store.md", "Redux Store", "노트", tp.SAME_CONCEPT)],
    )
    g = build_graph(build_concepts(docs[:1], [t]), docs[:1], [t])
    assert tp.match(t, g) == (tp.NO, [])  # 다른 분야의 「Store」는 이 개념이 아니다


@pytest.mark.parametrize(
    ("cell", "want"),
    [
        ("LangGraph Store (SqliteStore, InMemoryStore)", ["LangGraph Store"]),
        ("— · 없음 · -", []),
        ("[[FastAPI]] · [uv](https://x.y) · `SQLite`", ["FastAPI", "uv", "SQLite"]),
        ("A, B", ["A", "B"]),
    ],
)
def test_tech_cell_is_split_well(tmp_path: Path, cell: str, want: list[str]) -> None:
    ts = lanternspec.read_project(_proj(tmp_path, cell)).topics
    assert [t.name for t in ts] == want


def test_review_of_the_merged_note_counts(tmp_path: Path) -> None:
    t = Topic(ref="p:concept:R", id="", name="RetryPolicy", project="p", source="s")
    docs = [Doc(ref="r.md", title="재시도", source="노트", area="n", aliases=["RetryPolicy"])]
    g = build_graph(build_concepts(docs, [t]), docs, [t])
    p = Project(root=Path("p"), name="p", source="s", topics=[t])
    (v,) = tp.views(p, g, [Review("재시도", TODAY, correct=True)], TODAY)
    assert v.understood


def test_known_debt_leaves_every_place(home: Path) -> None:
    assert "사람이 물은 것" in pace.render(_dashboard(home))
    dashboard.set_known(home, "사람이 물은 것")
    b = _dashboard(home)
    assert "사람이 물은 것" not in [r["concept"] for r in pace.due_rows(b)]
    assert "사람이 물은 것" not in [i.concept for i in b.today]
    with pytest.raises(ValueError, match="아는 기술 목록") as e:
        dashboard.set_known(home, "SQLite", False)
    assert "프로젝트 쪽(LanternSpec)" in str(e.value) and "빼 주세요" in str(e.value)
    assert _view(_dashboard(home), "SQLite").known  # 거절했으니 그대로 "이미 앎"


def test_labels_keep_old_values_and_show_the_real_name(home: Path) -> None:
    dashboard.organize(home, [{"concept": "Command", "title": "멈추고 묻기", "group": "흐름"}])
    dashboard.organize(home, [{"concept": "Command", "title": None, "group": "새 묶음"}])
    b = _dashboard(home)
    v = _view(b, "멈추고 묻기")  # 쉬운 제목으로도 찾는다
    assert v.title == "멈추고 묻기" and v.group == "새 묶음"
    assert "멈추고 묻기 (Command)" in pace.render(b)  # 명령에 쓸 원래 이름
    dashboard.organize(home, [{"concept": "Command", "aliases": ["Store"]}])  # 묶음 안 노트의 제목
    assert (
        _view(_dashboard(home), "Command").state == tp.PART
    )  # AI가 준 이름으로는 '있음'이 안 된다
    n, _ = dashboard.organize(home, [{"concept": "Command", "title": "x"}] * 300)
    assert n == dashboard.MAX_LABELS


def test_approved_link_on_human_debt_with_tech(tmp_path: Path) -> None:
    p = lanternspec.read_project(_proj(tmp_path, "JWT", [("D-001", "JWT", "[]", "s1", 1)]))
    docs = [Doc(ref="n/로그인.md", title="로그인 토큰", source="노트", area="n")]
    p.debts[0].links = ["n/로그인.md"]
    pts = [*p.debts, *p.topics]
    g = build_graph(build_concepts(docs, pts), docs, pts)
    (v,) = tp.views(p, g, [], TODAY)
    assert v.state == tp.PART and v.is_debt


def test_due_title_counts_only_seven_days() -> None:
    a = Topic(ref="a", id="", name="A", project="p", source="s", created=TODAY)
    z = Topic(ref="z", id="", name="Z", project="p", source="s")
    p = Project(root=Path("p"), name="p", source="s", topics=[a, z])
    g = build_graph(build_concepts([], [a, z]), [], [a, z])
    b = pace.dashboard(p, g, [], [], TODAY)
    assert pace.due_title(b) == "7일 안에 숙지할 개념 1개 (2026-12-02까지) · 그 밖 1개"


def test_git_history_is_read_once(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from brainware.sources import lanternspec as ls

    calls: list[str] = []
    real = ls._git  # pyright: ignore[reportPrivateUsage]

    def spy(root: Path, *args: str) -> str:
        calls.append(args[0])
        return real(root, *args)

    monkeypatch.setattr(ls, "_git", spy)
    ls._cache.clear()  # pyright: ignore[reportPrivateUsage]
    _dashboard(home)
    assert calls.count("log") <= 2 + len(ls.CARD_DIRS)  # 여러 번 불러도 한 번만 훑는다


def test_unknown_outside_the_project_leaves_the_project_dashboard_as_is(home: Path) -> None:
    """프로젝트 밖에서 남긴 모름은 프로젝트 페이지를 그대로 두고 마지막 학습 목록 페이지에 간다."""
    before = pace.to_dict(_dashboard(home))
    got = dashboard.set_known(home, "MoE", False)
    assert got.name == "MoE" and not got.hidden and got.project == ""
    after = _dashboard(home)
    assert after.learning is None and pace.to_dict(after) == before
    bs, _ = dashboard.pages(home)
    assert bs[-1].project == "학습 목록" and [x.concept for x in bs[-1].today] == ["MoE"]


def test_lanternspec_page_has_no_vault_tidy_gaps(home: Path) -> None:
    """LanternSpec 프로젝트 페이지도 빈 개념 · 외딴 문서는 오늘에 없다 (뇌 지도 몫)."""
    from brainware.status.gaps import Gap, Mark

    bs, gaps = dashboard.pages(home, TODAY)
    tidy = {g.concept for g in gaps if isinstance(g, Gap) and g.mark in (Mark.EMPTY, Mark.ISLAND)}
    assert bs and all(x.concept not in tidy or x.icon not in "🕳🏝" for b in bs for x in b.today)
    assert not [x for b in bs for x in b.today if x.icon in ("🕳", "🏝")]
