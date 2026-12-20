"""학습 대시보드: 데이터 한 벌을 세 가지로 그린다.

| 그림 | 어디서 |
|---|---|
| 글 | `brainware dashboard` · MCP `dashboard`의 글 결과 |
| 파일 | `~/.brainware/dashboard.html` — 돌 때마다 다시 쓴다. 서버 없이 브라우저 · ADE 탭에서 |
| 채팅 화면 | MCP Apps (`ui://brainware/dashboard.html`) — 같은 HTML이 도구 결과를 그린다 |

판단은 `pace`가 하고, 여기서는 불러 모으고 · 그리고 · 쓰기만 한다. 파일 쓰기는 `store`로만.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from importlib import resources
from pathlib import Path

from brainware import store
from brainware.core.model import DEFERRED, KNOWN, UNKNOWN, Debt, Event, Project, Topic
from brainware.core.text import concept_key, nfc
from brainware.graph.edges import Graph
from brainware.secret import redact
from brainware.status import events
from brainware.status.gaps import Gap, Mark
from brainware.status.learning import Unknown
from brainware.status.pace import Dashboard, Defer, dashboard, render, to_dict
from brainware.status.topics import Label
from brainware.workflows import links, review
from brainware.workflows.links import Suggestion

_MAP_ONLY = (Mark.EMPTY, Mark.ISLAND)  # 볼트 정리 거리: 뇌 지도에만 보인다
_REVIEW = (Mark.CONFUSED, Mark.DUE, Mark.NEVER_MADE)  # 사람의 복습 기록에서 나온 것

TIMELINE_LIMIT = 30  # 개념 하나의 타임라인에 보이는 사건 수 (최근 것부터)

LABELS_REL = "topics.jsonl"  # 사람 · AI가 붙인 쉬운 제목과 묶음 (원천은 그대로)
MAX_LABELS = 100
DASHBOARD_REL = "dashboard.html"
OLD_REL = "board.html"  # 바꾸기 전의 이름. 새 파일을 쓸 때 지운다
DATA_MARK = "/*__DASHBOARD_DATA__*/null"


def template() -> str:
    """학습 대시보드 HTML (바깥 스크립트 · 글꼴 없음).

    데이터가 없으면 MCP Apps · 로컬 서버에서 받는다.
    """
    return resources.files("brainware.interfaces.web").joinpath("dashboard.html").read_text("utf-8")


def defers(home: Path) -> dict[str, Defer]:
    """Brainware 자기 기록의 ⏸ 미룸 (같은 개념은 마지막 것)."""
    out: dict[str, Defer] = {}
    for e in sorted(events.from_own(home), key=lambda e: e.at):
        if e.kind != DEFERRED:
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
    ev = Event(at, DEFERRED, who, concept, dst=until.isoformat(), why=why.strip(), refs=[concept])
    events.record(home, ev, knowledge_roots)


def known(home: Path) -> set[str]:
    """사람이 "이미 알아요"라고 한 개념 (마지막 말이 이긴다)."""
    out: set[str] = set()
    for e in sorted(events.from_own(home), key=lambda e: e.at):
        if e.kind == KNOWN:
            out.add(concept_key(e.what))
        elif e.kind == UNKNOWN:
            out.discard(concept_key(e.what))
    return out


HIDDEN = "학습 대시보드에는 나오지 않고 `brainware evidence`로 읽힌다"


@dataclass
class Marked:
    """이미 앎 · 모름을 남긴 결과: 남긴 이름과, 지금 학습 대시보드에 보이지 않는지."""

    name: str
    hidden: bool = False  # 이미 앎인데 프로젝트 대시보드에 없는 개념이다
    project: str = ""  # 남긴 등록 프로젝트 뿌리. 없으면 학습 목록 몫


def set_known(
    home: Path,
    concept: str,
    yes: bool = True,
    *,
    who: str = "사람",
    knowledge_roots: tuple[Path, ...] = (),
    where: Path | None = None,
) -> Marked:
    """이미 앎(`yes`) 또는 모름(다시 배울 것)을 남긴다. 어느 개념이든 받는다.

    `where`(남긴 작업 폴더)가 등록한 프로젝트 안이면 가장 깊은 그 프로젝트 뿌리를 함께 적는다.
    모름이면 24시간 안에 Brainware 훅 지시 뒤 그 개념을 물었는지를 `rule`(`hook`)로 함께 적는다.

    프로젝트의 아는 기술 목록에 있는 것을 모름으로 바꾸려 하면 ValueError (주인은 프로젝트 쪽).
    """
    from brainware.adapters import registered_projects
    from brainware.status import signal_log
    from brainware.status.learning import LEARNING, owner
    from brainware.status.signals import rule_for

    b, _ = load(home)
    v = b.topic(concept) if b else None
    name = v.item.name if v else " ".join(nfc(concept).split())
    if not name:
        raise ValueError("개념 이름이 비었다")
    if v is not None and not yes and isinstance(v.item, Topic) and v.item.known:
        raise ValueError(
            f"「{name}」은 프로젝트 쪽({v.item.source})의 아는 기술 목록에 있어 여기서는 "
            "되돌리지 않는다. 모르는 것으로 바꾸려면 그 목록에서 빼 주세요"
        )
    kind = KNOWN if yes else UNKNOWN
    root = owner(registered_projects(home), where)
    now = datetime.now()
    rule = "" if yes else rule_for(signal_log.read(home), name, now)
    ev = Event(now, kind, who, name, refs=[name], project=root, rule=rule)
    events.record(home, ev, knowledge_roots)
    hidden = yes and b is not None and b.project != LEARNING and v is None
    return Marked(name, hidden=hidden, project=root)


def place(got: Marked) -> str:
    """모름이 들어간 곳 한 마디: 프로젝트 이름 또는 학습 목록."""
    from brainware.status.learning import LEARNING

    return f"프로젝트 {Path(got.project).name}" if got.project else LEARNING


def labels(home: Path, project: str) -> dict[str, Label]:
    out: dict[str, Label] = {}
    for r in store.read_lines(home / LABELS_REL):
        if r.get("project") == project and r.get("concept"):
            extra = r.get("aliases")
            al = [str(a) for a in extra] if isinstance(extra, list) else []  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            k = concept_key(str(r["concept"]))
            old = out.get(k, Label())  # 이번에 안 준 칸은 전의 것을 그대로
            out[k] = Label(
                str(r.get("title") or old.title), str(r.get("group") or old.group),
                al or old.aliases,
            )  # fmt: skip
    return out


def unlabelled(home: Path, b: Dashboard) -> list[str]:
    """쉬운 제목 · 묶음이 아직 없는 개념의 이름."""
    got = {k for k, v in labels(home, b.project).items() if v.title or v.group}
    return [v.item.name for v in b.topics if not got & v.keys]


def organize(
    home: Path,
    rows: list[dict[str, object]],
    *,
    who: str = "ai",
    knowledge_roots: tuple[Path, ...] = (),
) -> tuple[int, list[str]]:
    """개념에 쉬운 제목 · 묶음 · 다른 이름을 붙인다 (`~/.brainware`에만).

    이미 뽑힌 개념에만 붙는다 — 새 개념을 만들지 못한다. (붙인 수, 모르는 이름) 을 돌려준다.
    """
    b, _ = load(home)
    n, unknown = 0, list[str]()
    for r in rows[:MAX_LABELS]:
        name = str(r.get("concept", "")).strip()
        v = b.topic(name) if b else None
        if b is None or v is None:
            unknown.append(name)
            continue
        extra = r.get("aliases")
        al = [str(a)[:60] for a in extra][:6] if isinstance(extra, list) else []  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        row = {"project": b.project, "concept": v.item.name,
               "title": str(r.get("title") or "").strip()[:60],
               "group": str(r.get("group") or "").strip()[:30],
               "aliases": al, "who": who,
               "at": datetime.now().isoformat(timespec="seconds")}  # fmt: skip
        store.append_record(home, LABELS_REL, row, knowledge_roots)
        n += 1
    return n, unknown


def load(home: Path, today: date | None = None) -> tuple[Dashboard | None, list[object]]:
    """지금 프로젝트(1페이지)의 학습 대시보드와 부족한 곳 목록. 학습 대시보드가 없으면 None."""
    bs, gaps = pages(home, today)
    return (bs[0] if bs else None), gaps


def pages(home: Path, today: date | None = None) -> tuple[list[Dashboard], list[object]]:
    """등록한 프로젝트마다 학습 대시보드 한 장씩, 할 일이 최근에 움직인 순. 부족한 곳은 전체.

    1페이지 = 가장 최근에 할 일이 시작 · 끝난 프로젝트. 페이지마다 그 프로젝트 것만 보인다:
    막힌 것 · 개념 · 그 프로젝트에서 남긴 모름, 부족한 곳은 그 개념들의 것만 (빈 개념 · 외딴
    문서는 뇌 지도 몫이라 뺀다). 어느 프로젝트에도 속하지 않는 모름 · 복습이 있으면 마지막에
    "학습 목록" 한 장.
    등록한 프로젝트가 없으면 직접 남긴 모름으로 만든 "학습 목록" 한 장, 그것도 없으면 빈 목록.
    """
    from brainware.graph.project import project_signals
    from brainware.interfaces.load import load_graph, load_projects
    from brainware.status import learning
    from brainware.status.gaps import Signals, find_gaps
    from brainware.workflows import make

    today = today or date.today()
    graph = load_graph(home)
    reviews = review.signals_reviews(home)
    projects = load_projects(home)
    mine_events = events.from_own(home)
    made = make.made_on(home)

    def signals(ps: Sequence[Project]) -> Signals:
        sig = Signals(reviews=reviews, made=set(made))
        for p in ps:
            asked, uses = project_signals(p, today)
            sig.asked += asked
            sig.uses += uses
        return sig

    if not projects:
        own = learning.project(mine_events)
        gaps = find_gaps(graph, signals([own] if own else []), today)
        if own is None:
            return [], list(gaps)
        # 계산은 프로젝트와 같다. 모름이 🌱 물었지만 노트 없음으로도 세어진다
        b = dashboard(own, graph, reviews, gaps, today, defers(home), [], known(home), {}, made,
                  learning=True)  # fmt: skip
        return [_filled(b, home, graph, own.debts)], list(gaps)

    split = learning.by_project(mine_events)
    roots = {str(p.root.expanduser().resolve()): p for p in projects}
    projects = [_with_unknowns(p, split.get(r, {})) for r, p in roots.items()]
    gaps = find_gaps(graph, signals(projects), today)

    def last(p: Project) -> datetime:
        times = [t for x in p.tasks for t in (x.started, x.finished) if t]
        return max(times, default=datetime.min)

    ordered = sorted(projects, key=last, reverse=True)  # 같으면 등록 순서 그대로
    sugs_all = suggestions(home, graph)
    is_known, ds = known(home), defers(home)
    out: list[Dashboard] = []
    for p in ordered:
        points = [*p.debts, *p.topics]
        mine = {d.ref for d in points}  # 이 프로젝트의 막힌 것 · 개념만
        sugs = [x for x in sugs_all if x.debt_ref in mine]
        mine_gaps = _own_gaps(find_gaps(graph, signals([p]), today), _keys(points))
        b = dashboard(p, graph, reviews, mine_gaps, today, ds, sugs, is_known, labels(home, p.name),
                  made)  # fmt: skip
        out.append(_filled(b, home, graph, points))
    left = {k: u for r, found in split.items() if r not in roots for k, u in found.items()}
    rest = Project(Path("."), learning.LEARNING, learning.SOURCE, learning.debts(left))
    taken = _keys([d for p in projects for d in [*p.debts, *p.topics]])
    rest_keys = _keys(rest.debts)
    rest_gaps = [g for g in find_gaps(graph, signals([rest]), today)
                 if g.mark not in _MAP_ONLY and concept_key(g.concept) not in taken
                 and (g.mark in _REVIEW or concept_key(g.concept) in rest_keys)]  # fmt: skip
    if rest.debts or rest_gaps:
        b = dashboard(rest, graph, reviews, rest_gaps, today, ds, [], is_known, {}, made,
                  learning=True)  # fmt: skip
        out.append(_filled(b, home, graph, rest.debts))
    return out, list(gaps)


def _keys(points: Sequence[Debt]) -> set[str]:
    return {concept_key(n) for d in points for n in [d.name, *d.aliases]}


def _with_unknowns(p: Project, found: dict[str, Unknown]) -> Project:
    """그 프로젝트에서 남긴 모름을 막힌 것으로 더한다. 같은 개념의 카드 · 개념이 있으면 그쪽."""
    from dataclasses import replace

    from brainware.status import learning

    have = _keys([*p.debts, *p.topics])
    extra = learning.debts({k: u for k, u in found.items() if k not in have}, p.name)
    return replace(p, debts=[*p.debts, *extra]) if extra else p


def _own_gaps(gaps: Sequence[Gap], keys: set[str]) -> list[Gap]:
    """프로젝트 페이지의 부족한 곳: 그 프로젝트 개념의 것만, 빈 개념 · 외딴 문서는 빼고."""
    return [g for g in gaps if g.mark not in _MAP_ONLY and concept_key(g.concept) in keys]


def _filled(b: Dashboard, home: Path, graph: Graph, points: Sequence[Debt | Topic]) -> Dashboard:
    """그리는 쪽이 채우는 칸: 연결 전 저장소 · 지나온 길 · 주변 지도."""
    from brainware.adapters import SOURCES

    have = {d.source for d in graph.docs.values()}
    b.missing = [s for s in SOURCES if s not in have]
    b.timelines = timelines(home, graph, [d.ref for d in points])
    b.maps = maps(graph, [d.ref for d in points])
    return b


def maps(graph: Graph, refs: list[str]) -> dict[str, dict[str, object]]:
    """막힌 것마다 주변 지도. 열쇠는 막힌 것의 이름."""
    from brainware.graph.show import neighborhood

    out: dict[str, dict[str, object]] = {}
    for ref in refs:
        key = graph.doc_concept.get(ref)
        debt = graph.debts.get(ref)
        if key is not None and debt is not None:
            out.setdefault(debt.name, neighborhood(graph, key))
    return out


def suggestions(home: Path, graph: Graph) -> list[Suggestion]:
    """💡 연결 제안: 등록한 프로젝트들의 노트 초안 ↔ 지식 문서."""
    from brainware.adapters import lanternspec
    from brainware.interfaces.load import load_projects

    drafts = [
        d for p in load_projects(home) for d in lanternspec.drafts(p.root, p)
    ]  # fmt: skip
    return links.suggest(graph, drafts, links.decisions(home))


def decide(
    home: Path, sid: str, yes: bool, *, who: str = "사람", knowledge_roots: tuple[Path, ...] = ()
) -> Suggestion:
    """제안 번호(L-xxxxxx)로 승인 · 거절. 없으면 ValueError."""
    from brainware.interfaces.load import load_graph

    found = next((s for s in suggestions(home, load_graph(home)) if s.id == sid.strip()), None)
    if found is None:
        raise ValueError(f"그런 연결 제안이 없다: {sid} (`brainware link`로 목록)")
    links.decide(home, found, yes, who=who, knowledge_roots=knowledge_roots)
    return found


def undo(
    home: Path, sid: str, *, who: str = "사람", knowledge_roots: tuple[Path, ...] = ()
) -> Suggestion:
    """정한 연결(승인 · 거절)을 번호로 되돌린다. 없으면 ValueError."""
    from brainware.interfaces.load import load_graph

    found = next((s for s, _ in links.decided_links(home, load_graph(home)) if s.id == sid.strip()),
                 None)  # fmt: skip
    if found is None:
        raise ValueError(f"정한 연결 중에 그런 번호가 없다: {sid} (`brainware link`로 목록)")
    links.undo(home, found, who=who, knowledge_roots=knowledge_roots)
    return found


def timelines(home: Path, graph: Graph, refs: list[str]) -> dict[str, list[Event]]:
    """막힌 것마다 그 개념의 지나온 길. 열쇠는 막힌 것의 이름."""
    from brainware.status.events import load as load_events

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
    """개념 하나: 이어진 것과 근거 + 지나온 길 (터미널 `show` · MCP `brain_map` · 로컬 화면).

    사건 글(카드의 물음 줄 · 커밋 메시지)이 들어가므로 토큰은 여기서 가린다.
    """
    from brainware.graph.show import find
    from brainware.graph.show import render as render_concept
    from brainware.interfaces.load import load_graph
    from brainware.status.events import load as load_events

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


def data_json(b: Dashboard) -> str:
    """HTML 안에 넣을 데이터. `</script>`가 끊지 못하게 `<`를 바꾼다. 토큰은 가린다."""
    text = redact(json.dumps(to_dict(b), ensure_ascii=False))
    return text.translate({ord("<"): "\\u003c"})


def pages_json(bs: Sequence[Dashboard]) -> str:
    """HTML 안에 넣을 페이지 목록 (프로젝트마다 한 장, 1페이지가 먼저). 비면 `null`."""
    if not bs:
        return "null"
    return "[" + ",".join(data_json(b) for b in bs) + "]"


def payload(bs: Sequence[Dashboard]) -> dict[str, object]:
    """화면에 넘길 데이터: `dashboard`는 1페이지, `pages`는 전체 목록."""
    ps = [json.loads(data_json(b)) for b in bs]
    return {"dashboard": ps[0] if ps else None, "pages": ps}


def html(bs: Sequence[Dashboard]) -> str:
    out = template()
    if not bs:
        return out
    head, mark, tail = out.partition(DATA_MARK)
    return head + pages_json(bs) + tail if mark else out


def write(home: Path, bs: Sequence[Dashboard], knowledge_roots: tuple[Path, ...] = ()) -> Path:
    """`~/.brainware/dashboard.html`을 다시 쓴다 (store를 거쳐 기록 폴더에만). 페이지 전부를 넣는다.

    옛 이름 `board.html`이 남아 있으면 지운다 (멈춘 옛 화면을 열지 않게).
    """
    path = store.save_record(home, DASHBOARD_REL, html(bs), knowledge_roots)
    store.drop_record(home, OLD_REL, knowledge_roots)
    return path


def text(b: Dashboard | None, gaps: list[object], others: Sequence[str] = ()) -> str:
    """글 대시보드 + (다른 프로젝트 이름 한 줄) + 부족한 곳 수 한 줄. 글은 1페이지만 그린다."""
    gs = [g for g in gaps if isinstance(g, Gap)]
    shown = [m for m in Mark if m not in _MAP_ONLY]  # 빈 개념 · 외딴 문서는 뇌 지도에서
    counts = " · ".join(f"{m.icon} {m.label} {sum(1 for g in gs if g.mark == m)}" for m in shown)
    counts += " (🕳 빈 개념 · 🏝 외딴 문서는 brain_map의 노트 정리 거리)"
    if b is None:
        from brainware.status.gaps import summary, today_list

        return (
            summary(gs, today_list(gs)) + "\n(프로젝트 기록 없이 노트 · 복습 기록으로 본다. "
            "따라가나 · 마감은 프로젝트 기록이 있을 때 나온다)"
        )
    more = (
        f"\n\n다른 프로젝트: {' · '.join(others)} (화면 대시보드에서 넘겨 본다)" if others else ""
    )
    return render(b) + more + f"\n\n부족한 곳: {counts}"
