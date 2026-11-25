"""`brainware show <개념>`: 한 개념과 이어진 것을 근거와 함께 글로 보여 준다 (AC-B3)."""

from __future__ import annotations

from collections import Counter

from brainware.graph.concepts import TOPIC, Concept, concept_key, loose_key
from brainware.graph.edges import Graph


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
    counts = Counter(m.source for m in c.members)
    lines = [
        f"🧩 {c.names[0]}" + (f"  (별칭: {', '.join(c.names[1:])})" if len(c.names) > 1 else ""),
        "  문서: " + " · ".join(f"{s} {n}" for s, n in counts.items()),
    ]
    lines += [
        f"    - [{m.source}] " + ("프로젝트가 쓰는 개념" if m.kind == TOPIC else m.ref)
        for m in c.members
    ]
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
    areas: Counter[str] = Counter()
    for c in graph.concepts.values():
        for m in c.members:
            areas[m.area] += 1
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


NEAR_LIMIT = 12


def neighborhood(graph: Graph, key: str, limit: int = NEAR_LIMIT) -> dict[str, object]:
    """깊이 보기 지도 (P15): 개념 하나와 그 주변만 (뇌 전체는 그리지 않는다).

    이름 · 근거 종류 · 세기 · 근거 글(한 줄씩)만 — 노트 본문은 없다 (정의서 7-8).
    """
    from brainware.graph.concepts import DEBT
    from brainware.graph.edges import Kind

    c = graph.concepts[key]
    every = graph.neighbors(key)
    near: list[dict[str, object]] = []
    for e in every[:limit]:
        o = graph.concepts[e.other(key)]
        near.append(
            {
                "name": o.names[0],
                "debt": any(m.kind == DEBT for m in o.members),
                "doc": o.has_doc,
                "kinds": [k.icon for k in Kind if k in e.kinds],  # 선언 순서로 (늘 같은 순서)
                "strength": e.strength,
                "strong": e.strong,
                "guess": e.guess,
                "why": [line if len(line) <= 90 else line[:89] + "…" for line in e.lines()],
            }
        )
    return {
        "center": c.names[0],
        "debt": any(m.kind == DEBT for m in c.members),
        "doc": c.has_doc,
        "total": len(every),
        "near": near,
    }
