"""Notion을 읽기만 하며 색인하고, 같은 이름 · 별칭의 개념은 Obsidian과 한 점이 된다.

실제 Notion 대신 가짜 API(`fake_notion.py`)로 돈다. 실제 Notion 확인은 🧑 (토큰 필요).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware.adapters.notion import docs as notion_docs
from brainware.adapters.obsidian import docs as obs_docs
from brainware.graph.concepts import build_concepts, concept_key, loose_key, similar_pairs
from brainware.index import notion as notion_index
from brainware.interfaces import cli
from brainware.secret import Secret
from brainware.sources.notion import NotionClient
from brainware.sources.obsidian import Note
from fake_notion import FakeNotion, block, page, rt
from vault_defaults import NOTES

P1 = "11111111-1111-1111-1111-111111111111"
P2 = "22222222-2222-2222-2222-222222222222"
P3 = "33333333-3333-3333-3333-333333333333"
P4 = "44444444-4444-4444-4444-444444444444"
FAKE_TOKEN = "ntn_FAKE_NOTION_TOKEN_for_tests_77aa"


def make_fake() -> FakeNotion:
    pages = [
        page(P1, "체크포인트", "2026-11-01T00:00:00.000Z",
             Tags={"type": "multi_select", "multi_select": [{"name": "langgraph"}]}),
        page(P2, "LangGraph Interrupt", "2026-11-02T00:00:00.000Z",
             별칭={"type": "rich_text", "rich_text": [rt("중단과 재개, HITL")]}),
        page(P3, "Reducer 정리", "2026-11-03T00:00:00.000Z"),
        {**page(P4, "지운 페이지", "2026-11-04T00:00:00.000Z"), "archived": True},
    ]  # fmt: skip
    blocks = {
        P1: [
            block("b1", "heading_2", "SqliteSaver"),
            block("b2", "paragraph", "thread_id 로 이어 쓴다", children=True),
            {
                "object": "block",
                "id": "b3",
                "type": "paragraph",
                "has_children": False,
                "paragraph": {
                    "rich_text": [rt("관련: "), rt("LangGraph Interrupt", mention_page=True)]
                },
            },
        ],  # fmt: skip
        "b2": [block("b2a", "bulleted_list_item", "MemorySaver 는 시험용")],
        P2: [block("c1", "paragraph", "interrupt() 와 Command(resume=...)")],
        P3: [block("d1", "child_page", title="State 리듀서 예제")],
    }
    return FakeNotion(pages, blocks)


def client(fake: FakeNotion) -> NotionClient:
    return NotionClient(Secret(FAKE_TOKEN), transport=fake, min_interval=0)


def test_index_reads_pages_readonly(tmp_path: Path) -> None:
    fake = make_fake()
    pages, st = notion_index.build(tmp_path / "home", client(fake), ())
    assert (st.total, st.read, st.reused) == (3, 3, 0)
    assert {m for m, _ in fake.requests} <= {"GET", "POST"}
    assert all(p == "/v1/search" for m, p in fake.requests if m == "POST")
    cp = pages[P1]
    assert cp.title == "체크포인트" and cp.tags == ["langgraph"]
    assert cp.headings == ["SqliteSaver"]
    assert "memorysaver" in cp.terms  # 하위 블록까지 읽음
    assert cp.links == ["LangGraph Interrupt"]
    assert pages[P2].aliases == ["중단과 재개", "HITL"]
    assert pages[P3].links == ["State 리듀서 예제"]


def test_second_index_skips_unchanged(tmp_path: Path) -> None:
    home = tmp_path / "home"
    notion_index.build(home, client(make_fake()), ())
    fake = make_fake()
    fake.pages[2] = page(P3, "Reducer 정리", "2026-11-20T00:00:00.000Z")  # 세 번째 페이지만 고침
    _, st = notion_index.build(home, client(fake), ())
    assert (st.total, st.read, st.reused) == (3, 1, 2)
    block_reads = {p.split("/")[3] for m, p in fake.requests if m == "GET"}
    assert block_reads == {P3}


def test_removed_pages_counted(tmp_path: Path) -> None:
    home = tmp_path / "home"
    notion_index.build(home, client(make_fake()), ())
    fake = make_fake()
    fake.pages = fake.pages[:1]
    _, st = notion_index.build(home, client(fake), ())
    assert (st.total, st.removed) == (1, 2)


def test_live_last_edited_for_audit(tmp_path: Path) -> None:
    fake = make_fake()
    now = notion_index.live_last_edited(client(fake), {P1, P2, "gone"})
    assert now == {"gone": "없음", P1: "2026-11-01T00:00:00.000Z", P2: "2026-11-02T00:00:00.000Z"}


def test_rate_limit_waits() -> None:
    slept: list[float] = []
    c = NotionClient(Secret(FAKE_TOKEN), transport=make_fake(), min_interval=10, sleep=slept.append)
    list(c.search_pages())
    assert c.calls == 2 and len(slept) == 1


def test_no_token_in_notion_index(tmp_path: Path) -> None:
    home = tmp_path / "home"
    notion_index.build(home, client(make_fake()), ())
    assert FAKE_TOKEN not in (home / notion_index.INDEX_REL).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("📌 00-LangGraph-MOC", "LangGraph MOC"),
        ("01-Checkpoint", "checkpoint"),
        ("State_관리", "state 관리"),
        ("02. Reducer", "Reducer"),
    ],
)
def test_similar_names_not_merged_but_suggested(a: str, b: str) -> None:
    """똑같을 때만 합친다. 비슷하면 묻는다."""
    assert concept_key(a) != concept_key(b)
    notes = {
        "x.md": Note(path="x.md", title=a),
        "y.md": Note(path="y.md", title=b),
    }
    concepts = build_concepts(obs_docs(notes))
    assert len(concepts) == 2
    assert len(similar_pairs(concepts)) == 1


def test_concept_key_exact() -> None:
    assert concept_key("  체크  포인트 ") == concept_key("체크 포인트")
    import unicodedata

    assert concept_key(unicodedata.normalize("NFD", "상태")) == concept_key("상태")
    assert loose_key("State") != loose_key("Statement")


def test_obsidian_and_notion_merge(tmp_path: Path) -> None:
    pages, _ = notion_index.build(tmp_path / "home", client(make_fake()), ())
    notes = {
        f"{NOTES}/LangGraph/Checkpoint.md": Note(
            path=f"{NOTES}/LangGraph/Checkpoint.md", title="Checkpoint", aliases=["체크포인트"]
        ),
        f"{NOTES}/LangGraph/HITL.md": Note(path=f"{NOTES}/LangGraph/HITL.md", title="HITL"),
        f"{NOTES}/LangGraph/Send.md": Note(path=f"{NOTES}/LangGraph/Send.md", title="Send"),
    }
    concepts = build_concepts(obs_docs(notes) + notion_docs(pages))
    merged = sorted(sorted(m.title for m in c.members) for c in concepts.values() if c.merged)
    # 별칭 '체크포인트' ↔ Notion 제목, Obsidian 제목 'HITL' ↔ Notion 별칭
    assert merged == [["Checkpoint", "체크포인트"], ["HITL", "LangGraph Interrupt"]]
    alone = [c for c in concepts.values() if not c.merged]
    assert sorted(m.title for c in alone for m in c.members) == ["Reducer 정리", "Send"]


def test_cli_notion_without_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_notion_client", lambda: None)
    assert cli.main(["--home", str(tmp_path / "home"), "notion"]) == 5
    assert "🧑" in capsys.readouterr().out


def test_cli_notion_with_fake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = make_fake()
    monkeypatch.setattr(cli, "_notion_client", lambda: client(fake))
    home = str(tmp_path / "home")
    assert cli.main(["--home", home, "notion"]) == 0
    assert cli.main(["--home", home, "notion"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == [
        "Notion 색인: 문서 3 · 다시 읽음 3 · 그대로 0 · 사라짐 0",
        "Notion 색인: 문서 3 · 다시 읽음 0 · 그대로 3 · 사라짐 0",
    ]
    assert FAKE_TOKEN not in "\n".join(out)


def test_audit_includes_notion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    vault = tmp_path / "vault"
    (vault / NOTES).mkdir(parents=True)
    (vault / NOTES / "a.md").write_text("a", encoding="utf-8")
    home = str(tmp_path / "home")
    fake = make_fake()
    monkeypatch.setattr(cli, "_notion_client", lambda: client(fake))
    assert cli.main(["--home", home, "notion"]) == 0
    assert cli.main(["--home", home, "audit", "snapshot", "--vault", str(vault)]) == 0
    fake.pages[0] = page(P1, "체크포인트", "2026-12-01T00:00:00.000Z")  # 누가 Notion을 고침
    assert cli.main(["--home", home, "audit", "compare", "--vault", str(vault)]) == 1
    out = capsys.readouterr().out
    assert "Notion: 바뀜 1" in out and "판정: 변경 1: 실패" in out
