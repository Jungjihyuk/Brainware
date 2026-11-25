"""상황판 (2차 방향 P12, AC-D1): 데이터 한 벌을 세 가지로 그린다.

| 그림 | 어디서 |
|---|---|
| 글 | `brainware today` · MCP `today`의 글 결과 |
| 파일 | `~/.brainware/board.html` — 돌 때마다 다시 쓴다. 서버 없이 브라우저 · ADE 탭에서 |
| 채팅 화면 | MCP Apps (`ui://brainware/board.html`) — 같은 HTML이 도구 결과를 그린다 |

판단은 `pace`가 하고, 여기서는 불러 모으고 · 그리고 · 쓰기만 한다. 파일 쓰기는 `store`로만.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from importlib import resources
from pathlib import Path

from brainware import events, links, review, store
from brainware.core.model import Event
from brainware.core.text import concept_key
from brainware.graph.edges import Graph
from brainware.links import Suggestion
from brainware.pace import Board, Defer, board, render, to_dict
from brainware.secret import redact

TIMELINE_LIMIT = 30  # 개념 하나의 타임라인에 보이는 사건 수 (최근 것부터)

BOARD_REL = "board.html"
DATA_MARK = "/*__BOARD_DATA__*/null"


def template() -> str:
    """상황판 HTML (바깥 스크립트 · 글꼴 없음). 데이터가 없으면 MCP Apps · 로컬 서버에서 받는다."""
    return resources.files("brainware.surfaces.web").joinpath("board.html").read_text("utf-8")


def defers(home: Path) -> dict[str, Defer]:
    """Brainware 자기 기록의 ⏸ 미룸 (같은 개념은 마지막 것)."""
    out: dict[str, Defer] = {}
    for e in sorted(events.from_own(home), key=lambda e: e.at):
        if e.kind != events.DEFERRED:
            continue
        try:
            until = date.fromisoformat(e.dst)
        except ValueError:
            continue
        out[concept_key(e.what)] = Defer(e.why, until)
    return out


def defer(
    home: Path,
    concept: str,
    why: str,
    until: date,
    *,
    who: str = "사람",
    knowledge_roots: tuple[Path, ...] = (),
) -> None:
    """미룸(이유)을 남긴다. 판정은 그대로 두고, 그날까지 오늘 목록에서만 뺀다."""
    if not why.strip():
        raise ValueError("미룰 때는 이유를 한 줄 남긴다")
    at = datetime.now()
    ev = Event(
        at, events.DEFERRED, who, concept, dst=until.isoformat(), why=why.strip(), refs=[concept]
    )
    events.record(home, ev, knowledge_roots)


def load(home: Path, today: date | None = None) -> tuple[Board | None, list[object]]:
    """지금 프로젝트의 상황판과 부족한 곳 목록. 등록한 프로젝트가 없으면 상황판은 None.

    지금 프로젝트 = 가장 최근에 할 일이 시작 · 끝난 프로젝트.
    """
    from brainware.adapters import load_graph, load_projects
    from brainware.gaps import Signals, find_gaps
    from brainware.graph.project import project_signals

    today = today or date.today()
    graph = load_graph(home)
    reviews = review.signals_reviews(home)
    projects = load_projects(home)
    sig = Signals(reviews=reviews)
    for p in projects:
        asked, uses = project_signals(p, today)
        sig.asked += asked
        sig.uses += uses
    gaps = find_gaps(graph, sig, today)
    if not projects:
        return None, list(gaps)

    def last(p: object) -> datetime:
        from brainware.core.model import Project

        assert isinstance(p, Project)
        times = [t for x in p.tasks for t in (x.started, x.finished) if t]
        return max(times, default=datetime.min)

    current = max(projects, key=last)
    mine = {d.ref for d in current.debts}  # 지금 프로젝트의 막힌 것만
    sugs = [x for x in suggestions(home, graph) if x.debt_ref in mine]
    b = board(current, graph, reviews, gaps, today, defers(home), sugs)
    b.timelines = timelines(home, graph, [d.ref for d in current.debts])
    b.maps = maps(graph, [d.ref for d in current.debts])
    return b, list(gaps)


def maps(graph: Graph, refs: list[str]) -> dict[str, dict[str, object]]:
    """막힌 것마다 주변 지도 (P15). 열쇠는 막힌 것의 이름."""
    from brainware.graph.show import neighborhood

    out: dict[str, dict[str, object]] = {}
    for ref in refs:
        key = graph.doc_concept.get(ref)
        debt = graph.debts.get(ref)
        if key is not None and debt is not None:
            out.setdefault(debt.name, neighborhood(graph, key))
    return out


def suggestions(home: Path, graph: Graph) -> list[Suggestion]:
    """💡 연결 제안: 등록한 프로젝트들의 노트 초안 ↔ 지식 문서 (P14)."""
    from brainware.adapters import lanternspec, load_projects

    drafts = [
        d for p in load_projects(home) for d in lanternspec.drafts(p.root, p)
    ]  # fmt: skip
    return links.suggest(graph, drafts, links.decisions(home))


def decide(
    home: Path, sid: str, yes: bool, *, who: str = "사람", knowledge_roots: tuple[Path, ...] = ()
) -> Suggestion:
    """제안 번호(L-xxxxxx)로 승인 · 거절. 없으면 ValueError."""
    from brainware.adapters import load_graph

    found = next((s for s in suggestions(home, load_graph(home)) if s.id == sid.strip()), None)
    if found is None:
        raise ValueError(f"그런 연결 제안이 없다: {sid} (`brainware link`로 목록)")
    links.decide(home, found, yes, who=who, knowledge_roots=knowledge_roots)
    return found


def undo(
    home: Path, sid: str, *, who: str = "사람", knowledge_roots: tuple[Path, ...] = ()
) -> Suggestion:
    """정한 연결(승인 · 거절)을 번호로 되돌린다. 없으면 ValueError."""
    from brainware.adapters import load_graph

    found = next((s for s, _ in links.decided_links(home, load_graph(home)) if s.id == sid.strip()),
                 None)  # fmt: skip
    if found is None:
        raise ValueError(f"정한 연결 중에 그런 번호가 없다: {sid} (`brainware link`로 목록)")
    links.undo(home, found, who=who, knowledge_roots=knowledge_roots)
    return found


def timelines(home: Path, graph: Graph, refs: list[str]) -> dict[str, list[Event]]:
    """막힌 것마다 그 개념의 지나온 길 (P13). 열쇠는 막힌 것의 이름."""
    from brainware.adapters import load_events

    all_events = load_events(home, graph)
    out: dict[str, list[Event]] = {}
    for ref in refs:
        key = graph.doc_concept.get(ref)
        debt = graph.debts.get(ref)
        if key is None or debt is None:
            continue
        out.setdefault(debt.name, events.for_concept(graph, key, all_events)[-TIMELINE_LIMIT:])
    return out


def concept_text(home: Path, name: str, limit: int = 15, graph: Graph | None = None) -> str:
    """개념 하나: 이어진 것과 근거 + 지나온 길 (터미널 `show` · MCP `show_concept` · 로컬 화면).

    사건 글(카드의 물음 줄 · 커밋 메시지)이 들어가므로 토큰은 여기서 가린다 (AC-S6).
    """
    from brainware.adapters import load_events, load_graph
    from brainware.graph.show import find
    from brainware.graph.show import render as render_concept

    graph = graph or load_graph(home)
    out = render_concept(graph, name, limit=limit)
    c, _ = find(graph, name)
    if c is None:
        return redact(out)
    line = events.for_concept(graph, c.key, load_events(home, graph))
    if line:
        out += "\n\n지나온 길\n" + events.render(line, limit=TIMELINE_LIMIT)
    else:
        out += "\n\n지나온 길: 시각을 아는 사건이 아직 없다"
    return redact(out)


def data_json(b: Board) -> str:
    """HTML 안에 넣을 데이터. `</script>`가 끊지 못하게 `<`를 바꾼다. 토큰은 가린다."""
    text = redact(json.dumps(to_dict(b), ensure_ascii=False))
    return text.translate({ord("<"): "\\u003c"})


def html(b: Board | None) -> str:
    out = template()
    if b is None:
        return out
    head, mark, tail = out.partition(DATA_MARK)
    return head + data_json(b) + tail if mark else out


def write(home: Path, b: Board | None, knowledge_roots: tuple[Path, ...] = ()) -> Path:
    """`~/.brainware/board.html`을 다시 쓴다 (store를 거쳐 기록 폴더에만)."""
    return store.save_record(home, BOARD_REL, html(b), knowledge_roots)


def text(b: Board | None, gaps: list[object]) -> str:
    """글 상황판 + 부족한 곳 수 한 줄."""
    from brainware.gaps import Gap, Mark

    gs = [g for g in gaps if isinstance(g, Gap)]
    counts = " · ".join(f"{m.icon} {m.label} {sum(1 for g in gs if g.mark == m)}" for m in Mark)
    if b is None:
        from brainware.gaps import summary, today_list

        return summary(gs, today_list(gs)) + "\n(등록한 프로젝트가 없어 따라가나 · 마감은 없다)"
    return render(b) + f"\n\n부족한 곳: {counts}"
