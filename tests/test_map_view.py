"""채팅 안 지도 화면 데이터 — 점 · 그 사이 강한 선 · 점마다 확대 정보, 본문 없음."""

from __future__ import annotations

import json
from typing import Any, cast

import pytest

from brainware.adapters.obsidian import docs as obs_docs
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import Graph, build_graph
from brainware.graph.show import MAP_NODES, WHY_LINES, find, map_view
from test_graph import sample
from vault_defaults import NOTES


@pytest.fixture
def graph() -> Graph:
    notes = sample()
    return build_graph(build_concepts(obs_docs(notes)), obs_docs(notes))


def view(g: Graph, **kw: Any) -> dict[str, Any]:
    return cast(dict[str, Any], map_view(g, **kw))


def test_nodes_and_links_only_among_hubs(graph: Graph) -> None:
    d = view(graph)
    names = {n["name"] for n in d["nodes"]}
    assert names and len(names) <= MAP_NODES
    assert d["links"]
    for link in d["links"]:
        assert link["a"] in names and link["b"] in names


def test_every_node_has_details(graph: Graph) -> None:
    d = view(graph)
    details: dict[str, Any] = d["details"]
    for n in d["nodes"]:
        z = details[n["name"]]
        assert z["center"] == n["name"]
        assert "docs" in z and "near" in z
        for x in z["near"]:
            assert len(x["why"]) <= WHY_LINES


def test_limit_caps_nodes(graph: Graph) -> None:
    assert len(view(graph, limit=2)["nodes"]) <= 2


def test_focus_outside_hubs_gets_details(graph: Graph) -> None:
    c, _ = find(graph, "Island")
    assert c is not None
    d = view(graph, focus=c.key, limit=1)
    assert d["focus"] == c.names[0]
    assert c.names[0] in d["details"]


def test_area_filters_hubs(graph: Graph) -> None:
    assert view(graph, area="없는분야")["nodes"] == []
    assert view(graph, area=NOTES)["nodes"]


def test_no_note_body(graph: Graph) -> None:
    text = json.dumps(view(graph), ensure_ascii=False)
    assert "reducer" not in text  # 노트 본문 낱말은 실리지 않는다
