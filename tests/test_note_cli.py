"""터미널 승인은 사람이 터미널에서 제목을 입력할 때만."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware.interfaces import cli
from brainware.workflows import notes
from vault_defaults import NOTES

NOTE = Path(NOTES) / "Brainware" / "Checkpointer.md"


@pytest.fixture
def world(tmp_path: Path) -> tuple[Path, Path]:
    vault = tmp_path / "vault"
    (vault / NOTES / "Brainware").mkdir(parents=True)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\ndeny = []\n'
        f'write_dir = "{NOTES}/Brainware"\n',
        encoding="utf-8",
    )
    notes.propose(home, "Checkpointer", "# Checkpointer\n", (vault,), client="mcp:claude-code")
    return home, vault


def _note(home: Path, *args: str) -> int:
    return cli.main(["--home", str(home), "note", *args])


def test_list_and_show(world: tuple[Path, Path], capsys: pytest.CaptureFixture[str]) -> None:
    home, _ = world
    assert _note(home) == 0
    assert "N-001  Checkpointer" in capsys.readouterr().out


def test_not_a_terminal_refused(world: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    home, vault = world
    monkeypatch.setattr(cli, "is_terminal", lambda: False)
    monkeypatch.setattr("builtins.input", lambda _="": "Checkpointer")
    assert _note(home, "N-001") == 2
    assert not (vault / NOTE).exists()
    assert notes.drafts(home)["N-001"].status == notes.PROPOSED


def test_pipe_is_not_terminal(world: tuple[Path, Path]) -> None:
    home, vault = world  # pytest의 표준 입력은 터미널이 아니다
    assert _note(home, "N-001") == 2
    assert not (vault / NOTE).exists()


def test_wrong_title_cancels(world: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    home, vault = world
    monkeypatch.setattr(cli, "is_terminal", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _="": "yes")
    assert _note(home, "N-001") == 1
    assert not (vault / NOTE).exists()


def test_typed_title_creates(
    world: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home, vault = world
    monkeypatch.setattr(cli, "is_terminal", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _="": "Checkpointer")
    assert _note(home, "N-001") == 0
    assert (vault / NOTE).read_text(encoding="utf-8") == "# Checkpointer\n"
    capsys.readouterr()
    assert cli.main(["--home", str(home), "log", "--notes"]) == 0
    out = capsys.readouterr().out
    assert "N-001  created" in out and "terminal" in out and NOTE.as_posix() in out


def test_no_declines_without_terminal(world: tuple[Path, Path]) -> None:
    home, vault = world
    assert _note(home, "N-001", "--no") == 0
    assert notes.drafts(home)["N-001"].status == notes.DECLINED
    assert not (vault / NOTE).exists()
