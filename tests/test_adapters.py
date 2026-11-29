"""어댑터 경계 (AC-A1, P9).

- 핵심(`core` · `graph` · `gaps` · `review`)은 도구 이름을 모른다: 원천 · 어댑터 · 색인을 import하지
  않고, 코드의 글자 · 이름에 obsidian · notion · lanternspec이 없다 (설명글 · 주석은 뺀다).
- 가짜 어댑터 하나(평범한 마크다운 할 일 목록)만으로 지도 · 부족한 곳 · 프로젝트 보기가 돈다.
- LanternSpec 어댑터는 할 일의 시각 · 예정일 · 먼저와 부채의 날짜를 읽는다. 없으면 None.
"""

from __future__ import annotations

import ast
import re
from datetime import date, datetime
from pathlib import Path

from brainware.adapters import read_project
from brainware.core.model import Debt, Doc, Project, Task
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import Kind, build_graph
from brainware.graph.project import classify, project_signals
from brainware.sources.lanternspec import parse_tasks
from brainware.status.gaps import Signals, find_gaps

SRC = Path(__file__).resolve().parents[1] / "src" / "brainware"
CORE = ("core", "graph", "gaps", "review", "pace", "events")
TOOL = re.compile(r"obsidian|notion|lantern", re.IGNORECASE)
FORBIDDEN_IMPORTS = ("brainware.sources", "brainware.adapters", "brainware.index")


def _docstrings(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                ids.add(id(body[0].value))
    return ids


def test_core_does_not_know_tool_names() -> None:
    files = [p for pkg in CORE if (SRC / pkg).is_dir() for p in (SRC / pkg).rglob("*.py")]
    assert files
    bad: list[str] = []
    for f in files:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        docs = _docstrings(tree)
        for node in ast.walk(tree):
            where = f"{f.relative_to(SRC)}:{getattr(node, 'lineno', 0)}"
            if isinstance(node, ast.ImportFrom) and node.module:
                full = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
                if any(m.startswith(FORBIDDEN_IMPORTS) for m in full):
                    bad.append(f"{where} import {node.module}")
            elif isinstance(node, ast.Import):
                bad += [f"{where} import {a.name}" for a in node.names if TOOL.search(a.name)]
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if id(node) not in docs and TOOL.search(node.value):
                    bad.append(f"{where} 글자 {node.value[:40]!r}")
            elif isinstance(node, ast.Name | ast.arg | ast.Attribute):
                name = (
                    node.id
                    if isinstance(node, ast.Name)
                    else (node.arg if isinstance(node, ast.arg) else node.attr)
                )
                if TOOL.search(name):
                    bad.append(f"{where} 이름 {name}")
    assert bad == []


# --- 가짜 어댑터: 평범한 마크다운 할 일 목록 ---------------------------------------

PLAIN_TODO = """\
# 할 일
- [x] 로그인 화면 (@gpt-5.1-codex, 2026-11-20)
- [x] 세션 저장 (@claude-opus-5-5, 2026-11-21)
- [ ] 토큰 갱신

# 모르는 것
- ? 세션 쿠키 SameSite — 세션 저장 중에 물음
- ? JWT 갱신 토큰
"""

PLAIN_NOTES = {
    "세션 쿠키 SameSite": "SameSite=Lax 는 다른 사이트 요청에서 쿠키를 보내지 않는다. [[CSRF]]",
    "CSRF": "다른 사이트가 내 이름으로 요청을 보내는 공격. [[세션 쿠키 SameSite]]",
}


def plain_adapter(todo: str, notes: dict[str, str]) -> tuple[list[Doc], Project]:
    """어느 도구도 아닌 마크다운 할 일 목록과 노트 몇 개를 핵심 모델로 옮긴다."""
    docs = [
        Doc(
            ref=f"notes/{t}.md",
            title=t,
            source="메모",
            area="notes",
            links=re.findall(r"\[\[([^\]]+)\]\]", body),
            terms=[w.casefold() for w in re.findall(r"[\w가-힣]{2,}", body)],
        )
        for t, body in notes.items()
    ]
    tasks: list[Task] = []
    debts: list[Debt] = []
    for i, line in enumerate(todo.splitlines()):
        m = re.match(r"- \[( |x)\] (.+?)(?: \(@(\S+), (\S+)\))?$", line)
        if m:
            tasks.append(
                Task(
                    id=f"T{i}",
                    work="todo",
                    title=m.group(2),
                    done=m.group(1) == "x",
                    workers=[m.group(3)] if m.group(3) else [],
                    finished=datetime.fromisoformat(m.group(4)) if m.group(4) else None,
                )
            )
        q = re.match(r"- \? (.+?)(?: — .*)?$", line)
        if q:
            debts.append(
                Debt(
                    ref=f"todo:Q{i}",
                    id=f"Q{i}",
                    name=q.group(1),
                    project="todo",
                    source="메모",
                    works=["todo"],
                )  # fmt: skip
            )
    return docs, Project(root=Path("todo"), name="todo", source="메모", debts=debts, tasks=tasks)


def test_fake_adapter_runs_whole_core() -> None:
    docs, proj = plain_adapter(PLAIN_TODO, PLAIN_NOTES)
    graph = build_graph(build_concepts(docs, proj.debts), docs, proj.debts)
    # 부채 「세션 쿠키 SameSite」는 같은 이름의 노트와 한 점, CSRF와 🔗
    c = next(c for c in graph.concepts.values() if c.names[0] == "세션 쿠키 SameSite")
    assert c.has_doc and {m.kind for m in c.members} == {"doc", "debt"}
    assert any(Kind.LINK in e.kinds for e in graph.neighbors(c.key))
    # 프로젝트 보기: 노트가 있는 것은 📝, 없는 것은 🌱. 끝난 할 일은 모두 AI가 했다
    views = {v.card.name: v for v in classify(proj, graph, [])}
    assert views["세션 쿠키 SameSite"].stage == "📝 앎"
    assert views["JWT 갱신 토큰"].stage == "🌱 물음"
    assert views["JWT 갱신 토큰"].ai_only is True
    # 부족한 곳: 물었지만 노트 없음
    asked, uses = project_signals(proj, date(2026, 11, 25))
    gaps = find_gaps(graph, Signals(asked=asked, uses=uses))
    assert any(g.concept == "JWT 갱신 토큰" and g.mark.name == "ASKED_NO_NOTE" for g in gaps)


# --- LanternSpec 어댑터: 날짜 · 예정 · 먼저 ---------------------------------------

TASKS = """\
- [x] W-005-T01 쌓기 [크기:: 4h] [기준:: AC-1] [시작:: 2026-11-25 14:13] [한 사람:: claude-opus-5-5] [완료:: 2026-11-25 14:15]
- [ ] W-005-T02 알리기 [크기:: 1h] [먼저:: T01] [시작 예정:: 2026-12-01] [마감 예정:: 2026-12-03]
- [ ] W-005-T03 마무리 [먼저:: W-004-T02, T02]
"""  # noqa: E501


def test_task_schedule_is_read() -> None:
    t1, t2, t3 = parse_tasks(TASKS)
    assert t1.size == "4h" and t1.after == []
    assert t1.started == datetime(2026, 11, 25, 14, 13)
    assert t1.finished == datetime(2026, 11, 25, 14, 15)
    assert t1.planned_start is None and t1.due is None  # 사람이 적지 않은 예정일은 없다
    assert t2.after == ["W-005-T01"]
    assert (t2.planned_start, t2.due) == (date(2026, 12, 1), date(2026, 12, 3))
    assert t2.started is None and t2.finished is None
    assert t3.after == ["W-004-T02", "W-005-T02"]


def test_debt_dates_from_card(tmp_path: Path) -> None:
    cards = tmp_path / "docs" / "📒 부채" / "카드"
    cards.mkdir(parents=True)
    (cards / "D-001 노드 타입.md").write_text(
        "---\nid: D-001\nstatus: 처음\ncreated: 2026-11-20\nlast_asked: 2026-11-24\n"
        'work: ["[[W-001]]"]\n---\n# 📒 D-001 노드 타입\n',
        encoding="utf-8",
    )
    (cards / "D-002 날짜 없음.md").write_text(
        "---\nid: D-002\nstatus: 처음\n---\n# 📒 D-002 날짜 없음\n", encoding="utf-8"
    )
    proj = read_project(tmp_path)
    d1, d2 = proj.debts
    assert (d1.created, d1.last_asked) == (date(2026, 11, 20), date(2026, 11, 24))
    assert d1.ref == f"{tmp_path.resolve().name}:D-001" and d1.works == ["W-001"]
    assert (d2.created, d2.last_asked) == (None, None)


def test_review_rubric_uses_any_document_headings(tmp_path: Path) -> None:
    """복습 기준은 어느 원천의 문서든 그 제목줄로 만든다 (원천을 가리지 않는다, P9)."""
    from brainware.workflows.review import start_for_concept

    page = Doc(ref="p1", title="Interrupt", source="페이지", area="pages",
               headings=["언제 멈추나", "다시 이어 가기"])  # fmt: skip
    graph = build_graph(build_concepts([page]), [page])
    home = tmp_path / "home"
    home.mkdir()
    q = start_for_concept(home, "Interrupt", graph)
    assert q["rubric"] == ["언제 멈추나", "다시 이어 가기"]
