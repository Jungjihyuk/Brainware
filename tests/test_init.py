"""W-008: 처음 쓰는 사람의 설정 — 안내 한 줄 · 설정 글 · 최상위 폴더 목록 · `brainware init`."""

from __future__ import annotations

from pathlib import Path

from brainware.config import (
    DEFAULT_ALLOW,
    DEFAULT_DENY,
    VaultConfig,
    load_config,
    render,
    setup_problem,
)
from brainware.sources.readonly import top_folders

SRC = Path(__file__).parent.parent / "src" / "brainware"
PERSONAL = ("2. Study", "3. Projects", "4. Work", "1. Life Canvas")


def _vault(tmp_path: Path) -> Path:
    v = tmp_path / "vault"
    for d in ("Notes", "Projects", "Private", ".obsidian", ".trash"):
        (v / d).mkdir(parents=True)
    (v / "Notes" / "a.md").write_text("# A\n", encoding="utf-8")
    (v / "loose.md").write_text("# 맨 위 파일\n", encoding="utf-8")
    (v / "link").symlink_to(v / "Notes")
    return v


def test_setup_problem_says_what_is_missing(tmp_path: Path) -> None:
    """AC-1 · AC-7: 설정 없음 · 볼트 없음 · 읽을 폴더 없음을 한 줄로, 다 있으면 빈 글."""
    home = tmp_path / "home"
    home.mkdir()
    assert "설정이 없다" in setup_problem(home) and "brainware init" in setup_problem(home)
    (home / "config.toml").write_text("[projects]\npaths = []\n", encoding="utf-8")
    assert "볼트 경로가 없다" in setup_problem(home)
    (home / "config.toml").write_text(f'[vault]\npath = "{tmp_path}"\n', encoding="utf-8")
    assert "읽을 폴더가 없어" in setup_problem(home)
    (home / "config.toml").write_text("[vault\n", encoding="utf-8")
    assert "읽지 못했다" in setup_problem(home)
    (home / "config.toml").write_text(
        f'[vault]\npath = "{tmp_path}"\nallow = ["Notes"]\n', encoding="utf-8"
    )
    assert setup_problem(home) == ""


def test_render_round_trips_through_load(tmp_path: Path) -> None:
    """설정 글을 다시 읽으면 같은 값이다 (따옴표 · 한글 · 띄어쓰기 포함)."""
    v = _vault(tmp_path)
    vc = VaultConfig(v, ("Notes", '이름 "따옴표"'), ("Private",), write_dir="Notes/새 노트")
    home = tmp_path / "home"
    home.mkdir()
    text = render(vc, projects=[str(tmp_path / "p q")], knowledge=[])
    (home / "config.toml").write_text(text, encoding="utf-8")
    got = load_config(home)
    assert got.vault == vc
    assert "[knowledge]" not in text and 'paths = ["' in text


def test_top_folders_lists_names_only(tmp_path: Path) -> None:
    """AC-2: 최상위 폴더 이름만, 숨김 · 링크 · 파일은 빠진다."""
    assert top_folders(_vault(tmp_path)) == ["Notes", "Private", "Projects"]


def test_no_personal_folder_defaults() -> None:
    """AC-8: 코드에 지혁 님 볼트의 폴더 이름이 기본값 · 예시로 남아 있지 않다."""
    assert DEFAULT_ALLOW == () and DEFAULT_DENY == ()
    text = "\n".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.py"))
    assert not [name for name in PERSONAL if name in text]
