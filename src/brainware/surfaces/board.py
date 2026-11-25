"""상황판 (2차 방향 P12, AC-D1): 데이터 한 벌을 세 가지로 그린다.

| 그림 | 어디서 |
|---|---|
| 글 | `brainware today` · MCP `what_to_grow`의 글 결과 |
| 파일 | `~/.brainware/board.html` — 돌 때마다 다시 쓴다. 서버 없이 브라우저 · ADE 탭에서 |
| 채팅 화면 | MCP Apps (`ui://brainware/board.html`) — 같은 HTML이 도구 결과를 그린다 |

판단은 `pace`가 하고, 여기서는 불러 모으고 · 그리고 · 쓰기만 한다. 파일 쓰기는 `store`로만.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from importlib import resources
from pathlib import Path

from brainware import events, review, store
from brainware.core.model import Event
from brainware.core.text import concept_key
from brainware.pace import Board, Defer, board, render, to_dict
from brainware.secret import redact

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
    return board(current, graph, reviews, gaps, today, defers(home)), list(gaps)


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
