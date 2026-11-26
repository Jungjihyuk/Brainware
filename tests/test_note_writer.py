"""W-003 AC-6 · AC-7: 쓰기 관문은 쓰기 폴더 바로 안에, 없을 때만 새 파일을 만든다."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware.config import VaultConfig
from brainware.store.note_writer import NoteWriteError, create_note


def _vault(root: Path, write_dir: str = "2. Study/Brainware") -> VaultConfig:
    (root / "2. Study" / "Brainware").mkdir(parents=True)
    (root / "4. Work").mkdir(parents=True)
    return VaultConfig(root, ("2. Study",), ("4. Work",), write_dir=write_dir)


def test_creates_new_note(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault")
    p = create_note(v, "Checkpointer.md", "# Checkpointer\n본문\n")
    assert p == (tmp_path / "vault" / "2. Study" / "Brainware" / "Checkpointer.md").resolve()
    assert p.read_text(encoding="utf-8") == "# Checkpointer\n본문\n"


def test_existing_file_untouched(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault")
    old = tmp_path / "vault" / "2. Study" / "Brainware" / "A.md"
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
    assert list((tmp_path / "vault" / "2. Study" / "Brainware").iterdir()) == []


def test_no_write_dir_is_off(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault", write_dir="")
    with pytest.raises(NoteWriteError, match="꺼져"):
        create_note(v, "A.md", "x")


def test_missing_write_dir_not_created(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault", write_dir="2. Study/Nope")
    with pytest.raises(NoteWriteError, match="쓰기 폴더가 없다"):
        create_note(v, "A.md", "x")
    assert not (tmp_path / "vault" / "2. Study" / "Nope").exists()


def test_write_dir_symlink_outside_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "vault"
    (root / "2. Study").mkdir(parents=True)
    (root / "2. Study" / "Link").symlink_to(outside)
    v = VaultConfig(root, ("2. Study",), (), write_dir="2. Study/Link")
    with pytest.raises(NoteWriteError, match="볼트 밖"):
        create_note(v, "A.md", "x")
    assert list(outside.iterdir()) == []


def test_write_dir_symlink_into_closed_refused(tmp_path: Path) -> None:
    root = tmp_path / "vault"
    v0 = _vault(root)
    (root / "2. Study" / "Sneaky").symlink_to(root / "4. Work")
    v = VaultConfig(root, v0.allow, v0.deny, write_dir="2. Study/Sneaky")
    with pytest.raises(NoteWriteError, match="닫힌 범위"):
        create_note(v, "A.md", "x")
    assert list((root / "4. Work").iterdir()) == []


def test_target_symlink_not_followed(tmp_path: Path) -> None:
    v = _vault(tmp_path / "vault")
    secret = tmp_path / "secret.txt"
    secret.write_bytes(b"keep")
    (tmp_path / "vault" / "2. Study" / "Brainware" / "A.md").symlink_to(secret)
    with pytest.raises(NoteWriteError):
        create_note(v, "A.md", "overwrite?")
    assert secret.read_bytes() == b"keep"
