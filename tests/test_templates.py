"""템플릿 폴더 읽기: 사람이 적은 폴더 바로 안의 .md만, 링크 · 하위 폴더 · 큰 파일은 건너뛴다."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from brainware.config import VaultConfig, load_config, render
from brainware.sources.readonly import ScopeError
from brainware.sources.templates import (
    MAX_BYTES,
    MAX_FILES,
    is_guide,
    obsidian_template_folder,
    read_templates,
)
from vault_defaults import ALLOW, DENY, NOTES, PRIVATE

TPL = f"{PRIVATE}/Template"


def _vault(tmp_path: Path) -> Path:
    v = tmp_path / "vault"
    t = v / TPL
    t.mkdir(parents=True)
    (t / "02 실습 학습 노트.md").write_text("---\nstarted: {{date}}\n---\n## 실습\n", "utf-8")
    (t / "01 개념 노트.md").write_text("## 핵심\n", "utf-8")
    (t / "템플릿 사용 가이드.md").write_text("실습이면 02를 쓴다\n", "utf-8")
    (t / "sub").mkdir()
    (t / "sub" / "깊은.md").write_text("x", "utf-8")
    (t / "그림.png").write_bytes(b"\x89PNG")
    (t / ".숨김.md").write_text("x", "utf-8")
    (v / PRIVATE / "비밀.md").write_text("x", "utf-8")
    return v


def test_reads_only_direct_md_sorted_and_splits_guides(tmp_path: Path) -> None:
    v = _vault(tmp_path)
    got = read_templates(v, TPL)
    assert [t.name for t in got.templates] == ["01 개념 노트", "02 실습 학습 노트"]
    assert [g.name for g in got.guides] == ["템플릿 사용 가이드"]
    assert got.templates[1].text.startswith("---\nstarted: {{date}}")
    assert got.find("02 실습 학습 노트.md") is got.templates[1]
    assert got.find("없는 것") is None


def test_skips_links_and_big_files(tmp_path: Path) -> None:
    v = _vault(tmp_path)
    t = v / TPL
    (t / "링크.md").symlink_to(v / PRIVATE / "비밀.md")
    (t / "큰.md").write_text("x" * (MAX_BYTES + 1), "utf-8")
    names = [x.name for x in read_templates(v, TPL).templates]
    assert "링크" not in names and "큰" not in names


def test_linked_folder_is_refused(tmp_path: Path) -> None:
    v = _vault(tmp_path)
    (v / "Notes").mkdir()
    (v / "Notes" / "tpl").symlink_to(v / TPL, target_is_directory=True)
    assert read_templates(v, "Notes/tpl").templates == ()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.md").write_text("x", "utf-8")
    (v / "out").symlink_to(outside, target_is_directory=True)
    assert read_templates(v, "out").templates == ()


def test_missing_or_unsafe_folder_is_empty(tmp_path: Path) -> None:
    v = _vault(tmp_path)
    assert read_templates(v, "없는 폴더").templates == ()
    assert read_templates(v, "../vault").templates == ()
    assert read_templates(v, ".obsidian").templates == ()


def test_file_count_limit(tmp_path: Path) -> None:
    v = tmp_path / "vault"
    t = v / "T"
    t.mkdir(parents=True)
    for i in range(MAX_FILES + 5):
        (t / f"{i:02d}.md").write_text("x", "utf-8")
    assert len(read_templates(v, "T").templates) == MAX_FILES


@pytest.mark.parametrize(
    ("name", "guide"),
    [("템플릿 사용 가이드", True), ("README", True), ("Guide for notes", True),
     ("사용법", True), ("02 실습 학습 노트", False)],
)  # fmt: skip
def test_is_guide(name: str, guide: bool) -> None:
    assert is_guide(name) is guide


def test_obsidian_settings_folder(tmp_path: Path) -> None:
    v = tmp_path / "vault"
    (v / ".obsidian").mkdir(parents=True)
    assert obsidian_template_folder(v) == ""
    f = v / ".obsidian" / "templates.json"
    f.write_text(json.dumps({"folder": "/98. Template/"}), "utf-8")
    assert obsidian_template_folder(v) == "98. Template"
    f.write_text("{깨진", "utf-8")
    assert obsidian_template_folder(v) == ""
    f.write_text(json.dumps({"folder": 3}), "utf-8")
    assert obsidian_template_folder(v) == ""
    f.unlink()
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"folder": "X"}), "utf-8")
    f.symlink_to(other)
    assert obsidian_template_folder(v) == ""


def test_config_templates_round_trip_and_inside_deny(tmp_path: Path) -> None:
    v = _vault(tmp_path)
    vc = VaultConfig(v, ALLOW, DENY, templates=TPL)  # 보호할 폴더 안이어도 받는다
    home = tmp_path / "home"
    home.mkdir()
    text = render(vc)
    assert f'templates = "{TPL}"' in text
    (home / "config.toml").write_text(text, encoding="utf-8")
    assert load_config(home).vault == vc
    assert vc.scope().is_denied(f"{TPL}/x.md")  # 보호할 폴더 자체는 그대로 닫혀 있다


@pytest.mark.parametrize("bad", ["../x", "/abs", ".obsidian", "a/.hidden"])
def test_config_templates_refuses_unsafe(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ScopeError):
        VaultConfig(tmp_path, ALLOW, DENY, templates=bad)


def test_template_folder_candidates_open_only_settings_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """후보 찾기는 폴더 이름만 보고, 여는 파일은 `.obsidian/templates.json` 하나뿐이다."""
    import builtins
    import io

    from brainware.sources.templates import template_folder_candidates

    v = _vault(tmp_path)
    obs = v / ".obsidian"
    obs.mkdir()
    (obs / "templates.json").write_text('{"folder": "없음"}', "utf-8")
    (obs / "app.json").write_text("{}", "utf-8")
    opened: list[str] = []
    real = builtins.open

    def spy(file: object, *a: object, **k: object) -> object:
        opened.append(str(file))
        return real(file, *a, **k)  # type: ignore[call-overload]

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    assert template_folder_candidates(v) == [TPL]  # 설정 폴더가 없어 이름으로
    assert [Path(p).name for p in opened] == ["templates.json"]
    (v / NOTES).mkdir(exist_ok=True)
    (obs / "templates.json").write_text(f'{{"folder": "{NOTES}"}}', "utf-8")
    assert template_folder_candidates(v) == [NOTES]
