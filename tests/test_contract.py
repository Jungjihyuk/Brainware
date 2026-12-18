"""다른 도구가 읽는 공개 출력: `brainware find` · `evidence --json`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from brainware import index
from brainware.config import load_config
from brainware.interfaces.cli import main
from vault_defaults import NOTES, PRIVATE

VAULT = {
    f"{NOTES}/MoE.md": "# MoE\n전문가 여럿 중 몇만 고른다\n",
    f"{NOTES}/모델/Gemma.md": "# Gemma\n## MoE와 Dense가 같이 있다\n",
    f"{PRIVATE}/MoE 비밀.md": "# MoE 비밀\n",
}


@pytest.fixture
def home(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    for rel, text in VAULT.items():
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text(text, encoding="utf-8")
    h = tmp_path / "home"
    h.mkdir()
    (h / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\ndeny = ["{PRIVATE}"]\n',
        encoding="utf-8",
    )
    cfg = load_config(h)
    assert cfg.vault is not None
    index.build(h, cfg.vault, cfg.knowledge_roots)
    return h


def _json(home: Path, capsys: pytest.CaptureFixture[str], *args: str) -> Any:
    assert main(["--home", str(home), *args, "--json"]) == 0
    return json.loads(capsys.readouterr().out)


def test_find_gives_notes_with_basis(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = _json(home, capsys, "find", "MoE", "--alias", "Mixture of Experts")
    assert data["schema"] == "brainware.find/1"
    assert data["query"] == "MoE" and data["aliases"] == ["Mixture of Experts"]
    (note,) = data["notes"]
    assert note["ref"] == f"{NOTES}/MoE.md" and note["title"] == "MoE"
    assert note["source"] == "obsidian" and note["state"] == "ok"
    assert note["basis"] in ("same_title", "same_concept")
    assert Path(note["file"]).read_text(encoding="utf-8").startswith("# MoE")


def test_find_part_only_from_heading(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = _json(home, capsys, "find", "Dense")
    assert [(n["title"], n["state"], n["basis"]) for n in data["notes"]] == [
        ("Gemma", "part", "heading_has")
    ]


def test_find_nothing_is_empty_and_ok(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = _json(home, capsys, "find", "없는 말")
    assert data["notes"] == [] and data["schema"] == "brainware.find/1"


def test_find_never_shows_closed_folders(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = json.dumps(_json(home, capsys, "find", "MoE 비밀"), ensure_ascii=False)
    assert PRIVATE not in out


def test_find_text_for_people(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--home", str(home), "find", "MoE"]) == 0
    assert "MoE" in capsys.readouterr().out
