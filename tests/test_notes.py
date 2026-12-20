"""초안은 기록에만, 결정과 만든 것은 기록으로 남는다."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware import audit
from brainware.config import VaultConfig
from brainware.workflows import notes
from vault_defaults import NOTES


def _setup(tmp_path: Path, write_dir: str = f"{NOTES}/Brainware") -> tuple[Path, VaultConfig]:
    root = tmp_path / "vault"
    (root / NOTES / "Brainware").mkdir(parents=True)
    (root / NOTES / "old.md").write_text("# old\n", encoding="utf-8")
    return tmp_path / "home", VaultConfig(root, (NOTES,), (), write_dir=write_dir)


def test_propose_touches_only_record(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    before = audit.take_snapshot(v)
    d = notes.propose(home, "Checkpointer", "# Checkpointer\n", (v.path,), concept="LangGraph")
    after = audit.take_snapshot(v)
    assert audit.compare(before, after).change_count == 0
    assert d.id == "N-001" and d.status == notes.PROPOSED
    assert [x.id for x in notes.pending(home)] == ["N-001"]
    assert (home / "notes.jsonl").is_file()


@pytest.mark.parametrize("title", ["", "../x", "a/b", ".hidden"])
def test_bad_title_refused(tmp_path: Path, title: str) -> None:
    home, v = _setup(tmp_path)
    with pytest.raises(notes.NoteError):
        notes.propose(home, title, "body", (v.path,))


def test_empty_body_refused(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    with pytest.raises(notes.NoteError, match="비어"):
        notes.propose(home, "T", "  ", (v.path,))


def test_decline_records_and_creates_nothing(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    d = notes.propose(home, "T", "body\n", (v.path,))
    notes.decline(home, d.id, "mcp", (v.path,))
    assert notes.drafts(home)[d.id].status == notes.DECLINED
    assert list((v.path / NOTES / "Brainware").iterdir()) == []
    with pytest.raises(notes.NoteError, match="이미 정해졌다"):
        notes.approve_and_create(home, v, d.id, "terminal", (v.path,))


def test_approve_creates_and_records(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    body = "# Checkpointer\n\n상태를 저장한다.\n"
    d = notes.propose(home, "Checkpointer", body, (v.path,))
    done = notes.approve_and_create(home, v, d.id, "terminal", (v.path,))
    f = v.path / NOTES / "Brainware" / "Checkpointer.md"
    assert f.read_bytes() == body.encode("utf-8")
    assert done.status == notes.CREATED
    assert done.path == f"{NOTES}/Brainware/Checkpointer.md"
    assert done.surface == "terminal" and len(done.sha256) == 64 and done.decided_at
    assert [x.id for x in notes.created(home)] == [d.id]


def test_existing_file_refused_and_recorded(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    f = v.path / NOTES / "Brainware" / "T.md"
    f.write_bytes(b"keep")
    d = notes.propose(home, "T", "new\n", (v.path,))
    with pytest.raises(notes.NoteError, match="같은 이름"):
        notes.approve_and_create(home, v, d.id, "mcp", (v.path,))
    assert f.read_bytes() == b"keep"
    assert notes.drafts(home)[d.id].status == notes.REFUSED


def test_unknown_surface_refused(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    d = notes.propose(home, "T", "b\n", (v.path,))
    with pytest.raises(notes.NoteError, match="화면"):
        notes.approve_and_create(home, v, d.id, "ai", (v.path,))
    assert notes.drafts(home)[d.id].status == notes.PROPOSED


def test_no_write_dir_refused(tmp_path: Path) -> None:
    home, v = _setup(tmp_path, write_dir="")
    d = notes.propose(home, "T", "b\n", (v.path,))
    with pytest.raises(notes.NoteError, match="꺼져"):
        notes.approve_and_create(home, v, d.id, "terminal", (v.path,))


def test_audit_counts_made_notes_apart(tmp_path: Path) -> None:
    """승인받아 만든 노트는 따로 세고, 그 밖의 변경만 판정에 든다."""
    home, v = _setup(tmp_path)
    before = audit.take_snapshot(v)
    d = notes.propose(home, "T", "# T\n", (v.path,))
    notes.approve_and_create(home, v, d.id, "terminal", (v.path,))
    made = {x.path: x.sha256 for x in notes.created(home)}
    res = audit.compare(before, audit.take_snapshot(v), made)
    assert res.made == [f"{NOTES}/Brainware/T.md"] and res.change_count == 0
    assert "사람 승인으로 만든 노트 1" in audit.format_result(res, before, audit.take_snapshot(v))

    (v.path / NOTES / "Brainware" / "T.md").write_text("tampered", encoding="utf-8")
    (v.path / NOTES / "other.md").write_text("x", encoding="utf-8")
    res2 = audit.compare(before, audit.take_snapshot(v), made)
    assert res2.made == [] and res2.change_count == 2


def test_made_note_is_indexed_as_evidence(tmp_path: Path) -> None:
    """쓰기 폴더가 읽는 범위 안이면, 만든 노트가 다시 색인되어 개념의 노트가 된다."""
    from brainware import index
    from brainware.graph.show import find
    from brainware.interfaces.load import load_graph

    home, v = _setup(tmp_path)
    index.build(home, v, (v.path,))
    assert find(load_graph(home), "Checkpointer")[0] is None

    body = "#langgraph\n# Checkpointer\n\n그래프 상태를 단계마다 저장한다.\n"
    d = notes.propose(home, "Checkpointer", body, (v.path,))
    notes.approve_and_create(home, v, d.id, "mcp", (v.path,))
    index.build(home, v, (v.path,))
    c, _ = find(load_graph(home), "Checkpointer")
    assert c is not None
    assert any(f"{NOTES}/Brainware/Checkpointer.md" in m.ref for m in c.members)


# --- 화면에서 고치기 · 하위 폴더 · 한 번만 정하기 ----------------------------------


def test_edited_title_body_and_folder_are_what_gets_made(tmp_path: Path) -> None:
    """고친 제목 · 본문 · 하위 폴더 그대로 파일이 생기고, 승인 줄과 해시가 고친 것이다."""
    import hashlib

    home, v = _setup(tmp_path)
    d = notes.propose(home, "MCP Apps", "# MCP Apps\n처음\n", (v.path,))
    body = "# MCP Apps\n\n고친 본문 — 화면에서.\n"
    done = notes.decide(home, v, d.id, "screen", (v.path,), title="MCP Apps 정리", body=body,
                        folder="MCP/확장")  # fmt: skip
    f = v.path / NOTES / "Brainware" / "MCP" / "확장" / "MCP Apps 정리.md"
    assert f.read_bytes() == body.encode("utf-8")
    assert done.status == notes.CREATED and done.edited and done.folder == "MCP/확장"
    assert done.path == f"{NOTES}/Brainware/MCP/확장/MCP Apps 정리.md"
    assert done.sha256 == hashlib.sha256(body.encode("utf-8")).hexdigest()
    with pytest.raises(notes.NoteError, match="이미 정해졌다"):  # 한 번만
        notes.decide(home, v, d.id, "screen", (v.path,))


def test_name_taken_then_renamed_can_be_saved(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    (v.path / NOTES / "Brainware" / "T.md").write_bytes(b"original")
    d = notes.propose(home, "T", "body\n", (v.path,))
    with pytest.raises(notes.NoteError, match="같은 이름"):
        notes.decide(home, v, d.id, "app", (v.path,))
    assert notes.drafts(home)[d.id].open and [x.id for x in notes.pending(home)] == [d.id]
    done = notes.decide(home, v, d.id, "app", (v.path,), title="T2")
    assert done.status == notes.CREATED and done.path.endswith("/T2.md")
    assert (v.path / NOTES / "Brainware" / "T.md").read_bytes() == b"original"


def test_bad_folder_refused_before_anything_recorded(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    d = notes.propose(home, "T", "body\n", (v.path,))
    with pytest.raises(notes.NoteError):
        notes.decide(home, v, d.id, "screen", (v.path,), folder="../밖")
    assert notes.drafts(home)[d.id].status == notes.PROPOSED
    assert list((v.path / NOTES / "Brainware").iterdir()) == []


def test_folders_lists_two_levels_without_hidden_links_or_closed(tmp_path: Path) -> None:
    _, v = _setup(tmp_path)
    base = v.path / NOTES / "Brainware"
    for rel in ("MCP/확장/깊음", "AI", ".obsidian"):
        (base / rel).mkdir(parents=True)
    (base / "Link").symlink_to(v.path / NOTES)
    assert notes.folders(v) == ["AI", "MCP", "MCP/확장"]
    assert notes.where(v, "X", "MCP") == f"{NOTES}/Brainware/MCP/X.md"


TPL = "---\ntags:\nstarted: {{date}}\nprogress:\n---\n# {{title}}\n\n## 개념\n\n## 실습\n"


def test_template_draft_is_fitted_recorded_and_saved_with_vars_filled(tmp_path: Path) -> None:
    """템플릿 초안: 틀에 맞춰 남기고, 저장할 때 변수를 채우고, 해시는 채운 글의 것."""
    import hashlib
    import json
    from datetime import datetime

    from brainware.workflows.note_format import from_template

    home, v = _setup(tmp_path)
    body = "---\nprogress: 50% - 진행중\n---\n# {{title}}\n\n## 개념\n뜻 <% tp.x %>\n"
    d = notes.propose(
        home, "MCP Apps", body, (v.path,), concept="MCP",
        shape=from_template("02 실습", TPL), suggested="AI", neighbors=(f"{NOTES}/AI/a.md",),
        template_why="실습이 있어서", choices={"progress": ("50% - 진행중",), "tags": ()},
    )  # fmt: skip
    assert d.format == "template" and d.template == "02 실습" and d.template_why == "실습이 있어서"
    assert d.suggested == "AI" and d.neighbors == (f"{NOTES}/AI/a.md",)
    assert d.choices == {"progress": ("50% - 진행중",)}  # 빈 목록은 남기지 않는다
    assert d.body.startswith("---\ntags:\nstarted: {{date}}\nprogress: 50% - 진행중\n---\n")
    assert "## 실습" in d.body  # 빠진 소제목을 더함
    when = datetime(2026, 12, 20, 9, 5)
    done = notes.decide(home, v, d.id, "screen", (v.path,), now=when)
    made = (v.path / done.path).read_text(encoding="utf-8")
    assert "started: 2026-12-20\n" in made and "# MCP Apps\n" in made and "<% tp.x %>" in made
    assert "{{" not in made
    assert done.sha256 == hashlib.sha256(made.encode("utf-8")).hexdigest()
    assert "{{date}}" in done.body  # 기록의 본문은 변수를 채우기 전 글
    row = json.loads((home / "notes.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert row["format"] == "template" and "format_n" not in row


def test_neighbor_format_records_count_and_switched_template(tmp_path: Path) -> None:
    from brainware.workflows.note_format import from_neighbors

    home, v = _setup(tmp_path)
    nb = ["---\nprogress: x\n---\n본문\n"] * 3
    d = notes.propose(home, "T", "# T\n\n본문\n", (v.path,), shape=from_neighbors(nb))
    assert d.format == "neighbors" and d.format_n == 3 and d.template == ""
    assert d.body == "---\nprogress:\n---\n본문\n"
    done = notes.decide(home, v, d.id, "screen", (v.path,), template="01 개념")
    assert done.template == "01 개념" and done.status == notes.CREATED


def test_no_shape_saves_body_as_before(tmp_path: Path) -> None:
    """템플릿도 이웃도 없으면 전처럼 본문만으로 저장된다."""
    home, v = _setup(tmp_path)
    body = "# T\n\n본문\n"
    d = notes.propose(home, "T", body, (v.path,))
    assert (d.format, d.suggested, d.neighbors, d.choices) == ("", "", (), {})
    done = notes.approve_and_create(home, v, d.id, "terminal", (v.path,))
    assert (v.path / done.path).read_text(encoding="utf-8") == body
