"""다른 도구가 읽는 공개 출력: `brainware find` · `evidence --json`."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from brainware import index
from brainware.config import load_config
from brainware.core.model import Debt, Review
from brainware.interfaces import contract
from brainware.interfaces.cli import main
from brainware.interfaces.load import load_graph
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


def _rv(on: str, result: str, hint: bool = False) -> Review:
    d = date.fromisoformat(on)
    return Review("MoE", d, result == "correct", hint, d + timedelta(days=7), result == "partial")


def _ev(home: Path, reviews: list[Review], made: list[tuple[str, date, str]] | None = None,
        cards: list[Debt] | None = None) -> dict[str, Any]:  # fmt: skip
    cfg = load_config(home)
    return contract.evidence(cfg, load_graph(home), "MoE", reviews=reviews, made=made or [],
                             cards=cards or [])  # fmt: skip


def test_evidence_shape_and_seven_days(home: Path) -> None:
    reviews = [_rv("2026-12-01", "wrong"), _rv("2026-12-02", "correct", hint=True),
               _rv("2026-12-09", "correct")]  # fmt: skip
    made = [("MoE", date(2026, 12, 3), "https://example.invalid/moe")]
    data = _ev(home, reviews, made)
    assert data["schema"] == "brainware.evidence/1" and data["found"] is True
    assert data["note"]["ref"] == f"{NOTES}/MoE.md"
    assert [r["result"] for r in data["reviews"]] == ["wrong", "hint", "correct"]
    assert data["remembered"] == {"passed": True, "on": "2026-12-09"}
    assert data["made"] == [{"on": "2026-12-03", "link": "https://example.invalid/moe"}]


def test_first_day_pass_is_not_remembered_and_forgetting_reopens(home: Path) -> None:
    assert _ev(home, [_rv("2026-12-01", "correct")])["remembered"]["passed"] is False
    card = Debt(ref="p:D-1", id="D-1", name="MoE", project="p", source="도구",
                created=date(2026, 11, 30))  # fmt: skip
    assert _ev(home, [_rv("2026-12-01", "correct")], cards=[card])["remembered"]["passed"] is True
    late = [_rv("2026-12-01", "correct"), _rv("2026-12-08", "wrong")]
    assert _ev(home, late, cards=[card])["remembered"] == {"passed": False, "on": None}


def test_evidence_nothing_is_empty_and_ok(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = _json(home, capsys, "evidence", "없는 말")
    assert data == {"schema": "brainware.evidence/1", "concept": "없는 말", "found": False,
                    "note": None, "reviews": [], "remembered": {"passed": False, "on": None},
                    "made": [], "unknown": None}  # fmt: skip
    assert main(["--home", str(home), "evidence", "MoE"]) == 0
    assert "MoE" in capsys.readouterr().out


def test_evidence_has_unknown_left_in_brainware(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """프로젝트가 있어도 Brainware에 남긴 모름은 evidence에서 읽힌다 (칸만 더해서 같은 schema)."""
    from fake_lantern import make_project

    proj = make_project(tmp_path / "proj")
    cfg = home / "config.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + f'\n[projects]\npaths = ["{proj}"]\n',
                   encoding="utf-8")  # fmt: skip
    assert main(["--home", str(home), "unknown", "로라"]) == 0
    capsys.readouterr()
    data = _json(home, capsys, "evidence", "로라")  # 노트도 복습도 없는 모름
    assert data["schema"] == "brainware.evidence/1" and data["found"] is True
    assert data["note"] is None and data["unknown"]["since"] == date.today().isoformat()
    assert main(["--home", str(home), "known", "로라"]) == 0
    capsys.readouterr()
    assert _json(home, capsys, "evidence", "로라")["unknown"] is None
    assert main(["--home", str(home), "unknown", "MoE"]) == 0
    capsys.readouterr()
    moe = _json(home, capsys, "evidence", "MoE")
    assert moe["found"] is True and moe["unknown"] is not None
    assert main(["--home", str(home), "evidence", "MoE"]) == 0
    assert "🌱 모름:" in capsys.readouterr().out
