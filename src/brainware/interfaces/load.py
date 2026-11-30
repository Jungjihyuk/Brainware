"""입구들이 함께 쓰는 불러오기: 어댑터 + 사람이 승인한 연결 + 그래프 (어댑터 · 연결 · 그래프보다 위 층이라 여기 둔다).

어댑터(`adapters/`)는 도구 형식만 옮기고, 위 층(`workflows`)의 기록과 엮는 일은 여기서 한다.
"""

from __future__ import annotations

from pathlib import Path

from brainware.adapters import load_docs, read_project, registered_projects
from brainware.core.model import Project
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import Graph, build_graph
from brainware.workflows.links import approved


def load_projects(home: Path) -> list[Project]:
    """등록한 프로젝트. 사람이 승인한 연결(`~/.brainware/links.jsonl`)을 막힌 것에 붙인다."""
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
