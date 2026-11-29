"""W-003 AC-1 · AC-3 · AC-10: 초안은 기록에만, 결정과 만든 것은 기록으로 남는다."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware import audit
from brainware.config import VaultConfig
from brainware.workflows import notes


def _setup(tmp_path: Path, write_dir: str = "2. Study/Brainware") -> tuple[Path, VaultConfig]:
    root = tmp_path / "vault"
    (root / "2. Study" / "Brainware").mkdir(parents=True)
    (root / "2. Study" / "old.md").write_text("# old\n", encoding="utf-8")
    return tmp_path / "home", VaultConfig(root, ("2. Study",), (), write_dir=write_dir)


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
    assert list((v.path / "2. Study" / "Brainware").iterdir()) == []
    with pytest.raises(notes.NoteError, match="이미 정해졌다"):
        notes.approve_and_create(home, v, d.id, "terminal", (v.path,))


def test_approve_creates_and_records(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    body = "# Checkpointer\n\n상태를 저장한다.\n"
    d = notes.propose(home, "Checkpointer", body, (v.path,))
    done = notes.approve_and_create(home, v, d.id, "terminal", (v.path,))
    f = v.path / "2. Study" / "Brainware" / "Checkpointer.md"
    assert f.read_bytes() == body.encode("utf-8")
    assert done.status == notes.CREATED
    assert done.path == "2. Study/Brainware/Checkpointer.md"
    assert done.surface == "terminal" and len(done.sha256) == 64 and done.decided_at
    assert [x.id for x in notes.created(home)] == [d.id]


def test_existing_file_refused_and_recorded(tmp_path: Path) -> None:
    home, v = _setup(tmp_path)
    f = v.path / "2. Study" / "Brainware" / "T.md"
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
    """W-003 AC-9: 승인받아 만든 노트는 따로 세고, 그 밖의 변경만 판정에 든다."""
    home, v = _setup(tmp_path)
    before = audit.take_snapshot(v)
    d = notes.propose(home, "T", "# T\n", (v.path,))
    notes.approve_and_create(home, v, d.id, "terminal", (v.path,))
    made = {x.path: x.sha256 for x in notes.created(home)}
    res = audit.compare(before, audit.take_snapshot(v), made)
    assert res.made == ["2. Study/Brainware/T.md"] and res.change_count == 0
    assert "사람 승인으로 만든 노트 1" in audit.format_result(res, before, audit.take_snapshot(v))

    (v.path / "2. Study" / "Brainware" / "T.md").write_text("tampered", encoding="utf-8")
    (v.path / "2. Study" / "other.md").write_text("x", encoding="utf-8")
    res2 = audit.compare(before, audit.take_snapshot(v), made)
    assert res2.made == [] and res2.change_count == 2


def test_made_note_is_indexed_as_evidence(tmp_path: Path) -> None:
    """W-003 AC-11: 쓰기 폴더가 읽는 범위 안이면, 만든 노트가 다시 색인되어 개념의 노트가 된다."""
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
    assert any("2. Study/Brainware/Checkpointer.md" in m.ref for m in c.members)
