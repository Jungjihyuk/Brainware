"""쓰기 관문은 쓰기 폴더 바로 안에, 없을 때만 새 파일을 만든다."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware.config import VaultConfig
from brainware.store.note_writer import NoteWriteError, create_note
from vault_defaults import NOTES, PRIVATE


def _vault(root: Path, write_dir: str = f"{NOTES}/Brainware") -> VaultConfig:
    (root / NOTES / "Brainware").mkdir(parents=True)
    (root / PRIVATE).mkdir(parents=True)
    return VaultConfig(root, (NOTES,), (PRIVATE,), write_dir=write_dir)


def test_creates_new_note(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault")
    p = create_note(v, "Checkpointer.md", "# Checkpointer\n본문\n")
    assert p == (tmp_path / "vault" / NOTES / "Brainware" / "Checkpointer.md").resolve()
    assert p.read_text(encoding="utf-8") == "# Checkpointer\n본문\n"


def test_existing_file_untouched(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault")
    old = tmp_path / "vault" / NOTES / "Brainware" / "A.md"
    old.write_bytes(b"original")
    with pytest.raises(NoteWriteError, match="같은 이름"):
        create_note(v, "A.md", "new")
    assert old.read_bytes() == b"original"


@pytest.mark.parametrize(
    "name", ["../A.md", "x/A.md", "..", ".hidden.md", "", "a\nb.md", "a\\b.md"]
)
def test_bad_names_refused(tmp_path: Path, name: str) -> None:
    v = _vault(tmp_path / "vault")
    with pytest.raises(NoteWriteError):
        create_note(v, name, "x")
    assert list((tmp_path / "vault" / NOTES / "Brainware").iterdir()) == []


def test_no_write_dir_is_off(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault", write_dir="")
    with pytest.raises(NoteWriteError, match="꺼져"):
        create_note(v, "A.md", "x")


def test_missing_write_dir_not_created(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault", write_dir=f"{NOTES}/Nope")
    with pytest.raises(NoteWriteError, match="쓰기 폴더가 없다"):
        create_note(v, "A.md", "x")
    assert not (tmp_path / "vault" / NOTES / "Nope").exists()


def test_write_dir_symlink_outside_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "vault"
    (root / NOTES).mkdir(parents=True)
    (root / NOTES / "Link").symlink_to(outside)
    v = VaultConfig(root, (NOTES,), (), write_dir=f"{NOTES}/Link")
    with pytest.raises(NoteWriteError, match="볼트 밖"):
        create_note(v, "A.md", "x")
    assert list(outside.iterdir()) == []


def test_write_dir_symlink_into_closed_refused(tmp_path: Path) -> None:
    root = tmp_path / "vault"
    v0 = _vault(root)
    (root / NOTES / "Sneaky").symlink_to(root / PRIVATE)
    v = VaultConfig(root, v0.allow, v0.deny, write_dir=f"{NOTES}/Sneaky")
    with pytest.raises(NoteWriteError, match="닫힌 범위"):
        create_note(v, "A.md", "x")
    assert list((root / PRIVATE).iterdir()) == []


def test_target_symlink_not_followed(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault")
    secret = tmp_path / "secret.txt"
    secret.write_bytes(b"keep")
    (tmp_path / "vault" / NOTES / "Brainware" / "A.md").symlink_to(secret)
    with pytest.raises(NoteWriteError):
        create_note(v, "A.md", "overwrite?")
    assert secret.read_bytes() == b"keep"


# --- 하위 폴더 (쓰기 폴더 아래 두 단계까지) ------------------------------------


def test_subfolder_created_and_existing_reused(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault")
    base = tmp_path / "vault" / NOTES / "Brainware"
    p = create_note(v, "A.md", "a", folder="MCP/확장")
    assert p == (base / "MCP" / "확장" / "A.md").resolve() and p.read_text(encoding="utf-8") == "a"
    q = create_note(v, "B.md", "b", folder="MCP")
    assert q == (base / "MCP" / "B.md").resolve()


@pytest.mark.parametrize(
    "folder", ["..", "../x", "a/../../x", "/abs", "~/x", ".hidden", "a/.b", "a\\b", "a/b/c", "a\nb"]
)
def test_bad_subfolders_refused_and_nothing_left(tmp_path: Path, folder: str) -> None:
    v = _vault(tmp_path / "vault")
    with pytest.raises(NoteWriteError):
        create_note(v, "A.md", "x", folder=folder)
    assert list((tmp_path / "vault" / NOTES / "Brainware").iterdir()) == []
    assert not (tmp_path / "vault" / NOTES / "x").exists()


def test_subfolder_symlink_out_refused(tmp_path: Path) -> None:
    root = tmp_path / "vault"
    v = _vault(root)
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / NOTES / "Brainware" / "Out").symlink_to(outside)
    (root / NOTES / "Brainware" / "Shut").symlink_to(root / PRIVATE)
    for folder in ("Out", "Out/x", "Shut"):
        with pytest.raises(NoteWriteError):
            create_note(v, "A.md", "x", folder=folder)
    assert list(outside.iterdir()) == [] and list((root / PRIVATE).iterdir()) == []


def test_new_empty_folders_removed_when_name_taken(tmp_path: Path) -> None:
    """같은 이름이면 만들지 않고, 이번에 새로 만든 빈 폴더만 지운다 (원래 있던 폴더는 그대로)."""
    v = _vault(tmp_path / "vault")
    base = tmp_path / "vault" / NOTES / "Brainware"
    (base / "MCP").mkdir()
    (base / "MCP" / "A.md").write_bytes(b"original")
    with pytest.raises(NoteWriteError, match="같은 이름"):
        create_note(v, "A.md", "new", folder="MCP")
    assert (base / "MCP" / "A.md").read_bytes() == b"original"


def test_new_folders_removed_when_file_not_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """새 하위 폴더를 만든 뒤 파일을 만들지 못하면 그 폴더들을 지운다."""
    from brainware.store import note_writer

    v = _vault(tmp_path / "vault")
    base = tmp_path / "vault" / NOTES / "Brainware"

    def taken(*_: object) -> int:
        raise FileExistsError

    monkeypatch.setattr(note_writer.os, "open", taken)
    with pytest.raises(NoteWriteError, match="같은 이름"):
        create_note(v, "A.md", "x", folder="New/Deep")
    assert list(base.iterdir()) == []
