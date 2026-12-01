"""공개 저장소 · PyPI 묶음에 개인 이름(볼트 폴더 · 사람 이름 · 개인 경로)이 없다."""

from __future__ import annotations

from pathlib import Path

from personal import found, name_hash

ROOT = Path(__file__).parent.parent


def test_finder_knows_names_only_byname_hash() -> None:
    """찾는 쪽은 해시만 든다: 일반 이름은 걸리지 않고, 해시가 맞는 글만 걸린다."""
    assert found("Notes · Projects · Locked Room · Secret Diary · vault · 민수 · Minsu Kim") == 0
    assert name_hash("Notes") != name_hash("notes ")


def test_no_personal_names_in_public_files() -> None:
    """src · tests · README에 개인 이름이 하나도 없다."""
    files = [*sorted((ROOT / "src").rglob("*.py")), *sorted((ROOT / "src").rglob("*.html"))]
    files += [*sorted((ROOT / "tests").rglob("*.py")), ROOT / "README.md"]
    bad = [str(p.relative_to(ROOT)) for p in files if found(p.read_text(encoding="utf-8"))]
    assert not bad, "개인 이름이 든 파일: " + ", ".join(bad)
