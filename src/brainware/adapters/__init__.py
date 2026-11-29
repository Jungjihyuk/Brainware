"""어댑터: 도구마다 다른 형식을 핵심 모델(문서 · 부채 · 할 일)로 옮겨 준다 (AC-A1).

핵심(`core` · `graph` · `gaps` · `review` …)은 도구 이름을 모른다. 새 도구를 붙이려면
여기에 어댑터 하나를 더한다. 원천은 모두 **읽기만** 한다.
"""

from __future__ import annotations

from pathlib import Path

from brainware.adapters import lanternspec, notion, obsidian
from brainware.core.model import Doc, Event, Project
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import Graph, build_graph

SOURCES = (obsidian.SOURCE, notion.SOURCE)  # 지식 저장소 이름 (화면에 "연결 전"을 보일 때)


def registered_projects(home: Path) -> list[Path]:
    """config.toml 의 [projects] paths."""
    import tomllib

    f = home / "config.toml"
    if not f.is_file():
        return []
    with f.open("rb") as fh:
        data = tomllib.load(fh)
    proj: object = data.get("projects")
    if not isinstance(proj, dict):
        return []
    pd: dict[str, object] = proj  # pyright: ignore[reportUnknownVariableType]
    paths = pd.get("paths", [])
    if not isinstance(paths, list):
        return []
    items: list[object] = paths  # pyright: ignore[reportUnknownVariableType]
    return [Path(str(p)).expanduser() for p in items]


def read_project(root: Path) -> Project:
    return lanternspec.read_project(root)


def load_docs(home: Path) -> list[Doc]:
    return obsidian.load(home) + notion.load(home)


def load_projects(home: Path) -> list[Project]:
    """등록한 프로젝트. 사람이 승인한 연결(P14, `~/.brainware/links.jsonl`)을 막힌 것에 붙인다."""
    from brainware.workflows.links import approved

    ok = approved(home)
    projects = [read_project(r) for r in registered_projects(home) if r.is_dir()]
    for p in projects:
        for d in [*p.debts, *p.topics]:
            d.links = list(ok.get(d.ref, []))
    return projects


def load_graph(home: Path) -> Graph:
    docs = load_docs(home)
    debts = [d for p in load_projects(home) for d in [*p.debts, *p.topics]]
    return build_graph(build_concepts(docs, debts), docs, debts)


def load_events(home: Path, graph: Graph) -> list[Event]:
    """사건을 원천에서 다시 모은다: 할 일 · 막힌 것 · 물음 · 초안 · 노트가 생긴 때 · 복습 · 제안."""
    from brainware.status import events as ev
    from brainware.workflows.review import read_log

    out: list[Event] = []
    for root in registered_projects(home):
        if not root.is_dir():
            continue
        p = read_project(root)
        out += ev.from_project(p) + lanternspec.events(root, p)
    # 노트가 생긴 때는 막힌 것과 닿은 노트 · 초안과 같은 제목의 노트만 본다 (전부 훑지 않는다)
    titles = {e.what for e in out if e.kind == ev.DRAFTED}
    near: set[str] = set()
    for c in graph.concepts.values():
        if any(m.kind != "doc" for m in c.members):
            near |= {m.ref for m in c.members}
            for m in c.members:
                near |= set(ev.noted_docs(graph, m.ref))
    docs = [d for r, d in graph.docs.items() if r in near or d.title in titles]
    out += obsidian.born_events(home, [d for d in docs if d.source == obsidian.SOURCE])
    from brainware.workflows import make

    out += ev.from_reviews(read_log(home)) + ev.from_makes(make.read_log(home)) + ev.from_own(home)
    return out + ev.derive(out, graph)
