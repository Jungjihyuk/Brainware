"""`brainware show <개념>`: 한 개념과 이어진 것을 근거와 함께 글로 보여 준다 (AC-B3)."""

from __future__ import annotations

from pathlib import Path

from brainware.graph.concepts import Concept, build_concepts, concept_key, loose_key
from brainware.graph.edges import Graph, build_graph
from brainware.index import load as load_obsidian
from brainware.index import notion as notion_index
from brainware.sources.lanternspec import DebtCard, read_project
from brainware.sources.obsidian import Note

SOURCE_NAME = {"obsidian": "Obsidian", "notion": "Notion", "lanternspec": "LanternSpec"}


def project_cards(home: Path) -> list[tuple[str, DebtCard]]:
    """등록한 LanternSpec 프로젝트(`[projects] paths`)의 부채 카드 (F-002)."""
    from brainware.graph.project import registered_projects

    out: list[tuple[str, DebtCard]] = []
    for root in registered_projects(home):
        if root.is_dir():
            proj = read_project(root)
            out += [(proj.name, c) for c in proj.cards]
    return out


def load_graph(home: Path) -> Graph:
    raw = load_obsidian(home)
    notes = {k: Note.from_dict(v["note"]) for k, v in raw.get("entries", {}).items()}
    pages = notion_index.load(home)
    cards = project_cards(home)
    concepts = build_concepts(notes, pages, cards)
    return build_graph(concepts, notes, pages, cards)


def area_of(source: str, ref: str) -> str:
    """분야 이름: 볼트는 맨 위 두 폴더, Notion · LanternSpec은 원천 이름 (프로젝트)."""
    if source == "obsidian":
        parts = ref.split("/")
        return "/".join(parts[:2]) if len(parts) > 2 else parts[0]
    if source == "lanternspec":
        return f"LanternSpec {ref.split(':', 1)[0]}"
    return "Notion"


def find(graph: Graph, query: str) -> tuple[Concept | None, list[Concept]]:
    """똑같은 이름 · 별칭이면 그 개념, 아니면 비슷한 후보들."""
    key = concept_key(query)
    for c in graph.concepts.values():
        if any(concept_key(n) == key for n in c.names):
            return c, []
    lk = loose_key(query)
    cands = [c for c in graph.concepts.values() if lk and any(lk in loose_key(n) for n in c.names)]
    cands.sort(key=lambda c: (len(c.names[0]), c.names[0]))
    return None, cands[:10]


def render(graph: Graph, query: str, limit: int = 20) -> str:
    c, cands = find(graph, query)
    if c is None:
        if not cands:
            return f"「{query}」 개념이 없다."
        lines = [f"「{query}」와 똑같은 이름은 없다. 비슷한 개념:"]
        lines += [f"  - {x.names[0]}" for x in cands]
        return "\n".join(lines)
    counts = {s: sum(1 for m in c.members if m.source == s) for s in SOURCE_NAME}
    if not counts["lanternspec"]:
        del counts["lanternspec"]
    lines = [
        f"🧩 {c.names[0]}" + (f"  (별칭: {', '.join(c.names[1:])})" if len(c.names) > 1 else ""),
        "  문서: " + " · ".join(f"{SOURCE_NAME[s]} {n}" for s, n in counts.items()),
    ]
    lines += [f"    - [{SOURCE_NAME[m.source]}] {m.ref}" for m in c.members]
    edges = graph.neighbors(c.key)
    strong = sum(1 for e in edges if e.strong)
    guess = sum(1 for e in edges if e.guess)
    lines.append(f"이어진 것 {len(edges)}개 (강한 연결 {strong} · 추정 {guess})")
    for e in edges[:limit]:
        other = graph.concepts[e.other(c.key)]
        lines.append(f"  {e.label()}  {other.names[0]}")
        lines += [f"      {line}" for line in e.lines()]
    if len(edges) > limit:
        lines.append(f"  … 그 밖에 {len(edges) - limit}개")
    return "\n".join(lines)


def map_data(graph: Graph, area: str = "", limit: int = 30) -> dict[str, object]:
    """화면용 지도 (정의서 7-8: 이름과 숫자만, 본문 없음).

    분야별 문서 수, 강한 연결이 많은 개념과 그 이웃(이름 · 근거 가짓수 · 추정 여부).
    """
    from collections import Counter

    areas: Counter[str] = Counter()
    for c in graph.concepts.values():
        for m in c.members:
            areas[area_of(m.source, m.ref)] += 1
    degree: Counter[str] = Counter()
    for e in graph.edges.values():
        if area and not any(
            area.casefold() in m.ref.casefold()
            for k in (e.a, e.b)
            for m in graph.concepts[k].members
        ):
            continue
        if e.strong:
            degree[e.a] += 1
            degree[e.b] += 1
    hubs: list[dict[str, object]] = []
    for key, n in degree.most_common(limit):
        near = [
            {
                "name": graph.concepts[e.other(key)].names[0],
                "strength": e.strength,
                "guess": e.guess,
            }
            for e in graph.neighbors(key)[:8]
        ]
        hubs.append({"name": graph.concepts[key].names[0], "strong": n, "near": near})
    edges = list(graph.edges.values())
    return {
        "concepts": len(graph.concepts),
        "edges": len(edges),
        "strong": sum(e.strong for e in edges),
        "areas": [{"name": k, "count": v} for k, v in areas.most_common(12)],
        "hubs": hubs,
    }
