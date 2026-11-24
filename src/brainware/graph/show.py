"""`brainware show <개념>`: 한 개념과 이어진 것을 근거와 함께 글로 보여 준다 (AC-B3)."""

from __future__ import annotations

from pathlib import Path

from brainware.graph.concepts import Concept, build_concepts, concept_key, loose_key
from brainware.graph.edges import Graph, build_graph
from brainware.index import load as load_obsidian
from brainware.index import notion as notion_index
from brainware.sources.obsidian import Note

SOURCE_NAME = {"obsidian": "Obsidian", "notion": "Notion"}


def load_graph(home: Path) -> Graph:
    raw = load_obsidian(home)
    notes = {k: Note.from_dict(v["note"]) for k, v in raw.get("entries", {}).items()}
    pages = notion_index.load(home)
    concepts = build_concepts(notes, pages)
    return build_graph(concepts, notes, pages)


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
