"""배포 때 CHANGELOG의 [Unreleased]를 버전 칸으로 옮기는 스크립트."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).parent.parent


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("changelog", ROOT / "scripts" / "changelog.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cl = _load()
R = cl.REPO
HEAD = "# 변경 이력\n\n설명.\n\n## [Unreleased]\n"


def test_first_release_gets_tag_link() -> None:
    """이전 버전이 없으면 첫 배포로 보고 태그 링크를 단다."""
    out = cl.stamp(HEAD + "\n### 추가\n\n- 뇌 지도\n", "0.1.0", "2026-12-01")
    assert out == (
        HEAD + "\n## [0.1.0] - 2026-12-01\n\n### 추가\n\n- 뇌 지도\n\n"
        f"[Unreleased]: {R}/compare/v0.1.0...HEAD\n[0.1.0]: {R}/releases/tag/v0.1.0\n"
    )


def test_next_release_moves_body_and_links() -> None:
    """다음 배포는 [Unreleased]를 옮기고 비교 링크를 이전 버전과 잇는다."""
    text = (
        HEAD + "\n### 수정\n\n- 고침\n\n## [0.1.0] - 2026-12-01\n\n- 처음\n\n"
        f"[Unreleased]: {R}/compare/v0.1.0...HEAD\n[0.1.0]: {R}/releases/tag/v0.1.0\n"
    )
    out = cl.stamp(text, "0.1.1", "2026-12-02")
    assert out == (
        HEAD + "\n## [0.1.1] - 2026-12-02\n\n### 수정\n\n- 고침\n\n"
        "## [0.1.0] - 2026-12-01\n\n- 처음\n\n"
        f"[Unreleased]: {R}/compare/v0.1.1...HEAD\n[0.1.1]: {R}/compare/v0.1.0...v0.1.1\n"
        f"[0.1.0]: {R}/releases/tag/v0.1.0\n"
    )


@pytest.mark.parametrize(
    ("text", "version", "why"),
    [
        (HEAD + "\n- 무엇\n", "1.0", "숫자 세 개"),
        ("# 변경 이력\n", "0.1.0", "칸이 없습니다"),
        (HEAD + "\n", "0.1.0", "비어 있습니다"),
        (HEAD + f"\n- 무엇\n\n[Unreleased]: {R}/compare/v0.2.0...HEAD\n", "0.1.9", "커야 합니다"),
    ],
)
def test_refuses(text: str, version: str, why: str) -> None:
    """틀린 버전 · 빈 칸 · 작아진 버전은 바꾸지 않고 멈춘다."""
    with pytest.raises(SystemExit, match=why):
        cl.stamp(text, version, "2026-12-01")
