"""모든 선이 근거를 글로 말하고, 서로 다른 근거 두 가지 이상이면 강한 연결, 👻는 추정."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware import index
from brainware.adapters.obsidian import docs as obs_docs
from brainware.config import VaultConfig
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import MAX_GROUP, Edge, Graph, Kind, build_graph
from brainware.graph.show import render
from brainware.interfaces.cli import main
from brainware.interfaces.load import load_graph
from brainware.sources.obsidian import Note
from leak import find_leaks
from vault_defaults import ALLOW, DENY, NOTES, PRIVATE


def note(
    title: str,
    links: list[str] | None = None,
    tags: list[str] | None = None,
    terms: list[str] | None = None,
    meta: dict[str, str] | None = None,
) -> Note:
    return Note(
        path=f"{NOTES}/{title}.md",
        title=title,
        links=links or [],
        tags=tags or [],
        terms=terms or [],
        meta=meta or {},
    )


RARE = ["sqlitesaver", "thread_id", "checkpointer", "memorysaver"]


def sample() -> dict[str, Note]:
    notes = [
        note("LangGraph MOC", links=["State", "Checkpoint", "Interrupt"], meta={"type": "moc"}),
        note("Checkpoint", links=["State"], tags=["langgraph"], terms=RARE + ["common"]),
        note("State", tags=["langgraph"], terms=["reducer", "common"]),
        note("Interrupt", terms=RARE[:3] + ["common"]),
        note("Persistence", terms=RARE[:3]),
        note("Island", terms=["alone", "common"]),
    ]
    filler = [note(f"filler{i}", terms=["common"]) for i in range(300)]
    return {n.path: n for n in notes + filler}


@pytest.fixture
def graph() -> Graph:
    notes = sample()
    return build_graph(build_concepts(obs_docs(notes)), obs_docs(notes))


def edge(g: Graph, a: str, b: str) -> Edge:
    x, y = sorted((a, b))
    return g.edges[(x, y)]


def test_every_edge_has_text_evidence(graph: Graph) -> None:
    assert graph.edges
    for e in graph.edges.values():
        assert e.evidence and all(ev.text.strip() for ev in e.evidence)
        assert e.lines()


def test_link_evidence(graph: Graph) -> None:
    e = edge(graph, "Checkpoint", "State")
    assert Kind.LINK in e.kinds
    assert "「Checkpoint」에서 [[State]]" in " ".join(e.lines())


def test_group_evidence_moc_and_tag(graph: Graph) -> None:
    e = edge(graph, "Checkpoint", "Interrupt")
    assert any("MOC「LangGraph MOC」" in ev.text for ev in e.evidence if ev.kind == Kind.GROUP)
    e2 = edge(graph, "Checkpoint", "State")
    assert any(ev.text == "태그 #langgraph" for ev in e2.evidence)


def test_strong_needs_two_kinds(graph: Graph) -> None:
    cs = edge(graph, "Checkpoint", "State")  # 링크 + 같은 묶음(MOC, 태그)
    assert cs.strength == 2 and cs.strong
    ci = edge(graph, "Checkpoint", "Interrupt")  # 같은 묶음 + 드문 말
    assert ci.kinds == {Kind.GROUP, Kind.RARE} and ci.strong


def test_many_of_one_kind_is_not_strong() -> None:
    """한 근거가 많아도 강하지 않다."""
    notes = {
        n.path: n
        for n in [
            note("A", links=["B"], tags=["t1", "t2", "t3"]),
            note("B", links=["A"], tags=["t1", "t2", "t3"]),
        ]
    }
    g = build_graph(build_concepts(obs_docs(notes)), obs_docs(notes))
    e = edge(g, "A", "B")
    assert len(e.evidence) == 5 and e.strength == 2  # 링크 2개 + 태그 3개 → 근거 2가지
    notes2 = {
        n.path: n for n in [note("A", tags=["t1", "t2", "t3"]), note("B", tags=["t1", "t2", "t3"])]
    }
    g2 = build_graph(build_concepts(obs_docs(notes2)), obs_docs(notes2))
    e2 = edge(g2, "A", "B")
    assert len(e2.evidence) == 3 and not e2.strong


def test_rare_only_is_guess(graph: Graph) -> None:
    e = edge(graph, "Interrupt", "Persistence")
    assert e.kinds == {Kind.RARE} and e.guess and not e.strong
    assert "추정" in e.label()
    assert "sqlitesaver" in e.lines()[0]


def test_common_words_do_not_link(graph: Graph) -> None:
    assert not any("Island" in k for k in graph.edges)


def test_big_group_ignored() -> None:
    notes = {n.path: n for n in [note(f"n{i}", tags=["study/ai"]) for i in range(MAX_GROUP + 1)]}
    g = build_graph(build_concepts(obs_docs(notes)), obs_docs(notes))
    assert g.edges == {}


def test_render_text(graph: Graph) -> None:
    out = render(graph, "Checkpoint")
    assert out.startswith("🧩 Checkpoint")
    assert "💪 강한 연결 · 근거 2가지  State" in out
    assert "┊ 👻 추정" in out
    assert "🔗 직접 링크" in out and "🗂 같은 묶음" in out and "👻 드문 말이 겹침" in out


def test_render_unknown_and_similar(graph: Graph) -> None:
    assert render(graph, "없는개념") == "「없는개념」 개념이 없다."
    out = render(graph, "checkpoint")
    assert "똑같은 이름은 없다" in out and "Checkpoint" in out


def test_cli_show_from_vault(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "vault"
    files = {
        f"{NOTES}/LG/MOC.md": "---\ntype: moc\n---\n[[Checkpoint]] [[State]]\n",
        f"{NOTES}/LG/Checkpoint.md": "#langgraph\n[[State]]\n",
        f"{NOTES}/LG/State.md": "#langgraph\n리듀서\n",
        f"{PRIVATE}/State.md": "SECRET-WORK-7f3a [[Checkpoint]]\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    home = tmp_path / "home"
    index.build(home, VaultConfig(root, ALLOW, DENY), (root,))
    assert main(["--home", str(home), "show", "Checkpoint"]) == 0
    out = capsys.readouterr().out
    assert "💪 강한 연결 · 근거 2가지  State" in out
    assert find_leaks(out) == []
    assert len(load_graph(home).concepts) == 3
