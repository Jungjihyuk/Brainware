"""프로젝트 쪽(LanternSpec) 파일은 읽기만 한다: 모든 입구를 돌린 전후로 프로젝트 폴더가 같다.

카드 · 작업 · 아는 기술 · lantern.yaml의 주인은 프로젝트 쪽이다.
Brainware의 기록은 `~/.brainware`에만 남는다.
"""

from __future__ import annotations

import asyncio
import hashlib
import subprocess
from pathlib import Path
from typing import Any

import pytest

from brainware import index
from brainware.config import load_config
from brainware.interfaces import dashboard
from brainware.interfaces.cli import main
from brainware.interfaces.mcp_server import build_server
from fake_lantern import make_project
from vault_defaults import NOTES, PRIVATE

KNOWN = "---\nid: KNOWN-tech\n---\n# 🧠 아는 기술\n## 목록\n- Prompt Template — 2026-11-25\n"


def fingerprint(root: Path) -> dict[str, str]:
    """폴더 안 모든 파일의 경로 → 해시 (`.git` 포함, 빈 폴더 제외)."""
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.fixture
def world(tmp_path: Path) -> tuple[Path, Path]:
    vault = tmp_path / "vault"
    for rel, text in {f"{NOTES}/Checkpoint.md": "# Checkpoint\n## 이어 쓰기\n이전 상태\n",
                      f"{PRIVATE}/s.md": "# 비밀\n"}.items():  # fmt: skip
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text(text, encoding="utf-8")
    proj = make_project(tmp_path / "proj")
    (proj / "docs" / "📒 부채" / "아는 기술.md").write_text(KNOWN, encoding="utf-8")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-C", str(proj)]
    subprocess.run([*git, "init", "-q"], check=True, capture_output=True)
    subprocess.run([*git, "add", "."], check=True, capture_output=True)
    subprocess.run([*git, "commit", "-q", "-m", "docs: 시작 [W-001-T01]"], check=True,
                   capture_output=True)  # fmt: skip
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\ndeny = ["{PRIVATE}"]\n\n'
        f'[projects]\npaths = ["{proj}"]\n',
        encoding="utf-8",
    )
    cfg = load_config(home)
    assert cfg.vault is not None
    index.build(home, cfg.vault, cfg.knowledge_roots)
    return home, proj


def test_every_entry_leaves_the_project_as_it_was(
    world: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    home, proj = world
    before = fingerprint(proj)
    h = ["--home", str(home)]
    for args in (
        ["checkpoint"], ["checkpoint", "--line"], ["gaps"], ["project"],
        ["find", "Checkpoint", "--json"], ["evidence", "Checkpoint", "--json"],
        ["review", "Checkpoint", "--answer", "이전 상태를 잇는다", "--result", "correct"],
        ["known", "Reducer"], ["known", "Reducer", "--undo"],
        ["known", "Prompt Template", "--undo"],
        ["defer", "Interrupt", "--why", "다음 주에"], ["show", "Checkpoint"], ["log"],
        ["make", "Checkpoint"], ["link"], ["note"],
    ):  # fmt: skip
        main([*h, *args])
    dashboard.write(home, dashboard.pages(home)[0])

    async def mcp() -> None:
        from mcp import Client

        async with Client(build_server(home)) as c:
            await c.call_tool("checkpoint", {"known": "Structured Output"})
            await c.call_tool("brain_map", {"name": "Checkpoint"})
            await c.call_tool("review", {"concept": "Reducer"})
            await c.call_tool("document", {"title": "Reducer 정리", "body": "# Reducer\n합친다\n"})

    asyncio.run(mcp())
    capsys.readouterr()
    assert fingerprint(proj) == before
    assert (home / "dashboard.html").is_file()  # 기록은 Brainware 쪽에만 생겼다


def test_fingerprint_sees_a_change(tmp_path: Path) -> None:
    """지키는 테스트가 실제로 바뀐 것을 알아채는지 (빈 검사가 아닌지)."""
    proj = make_project(tmp_path / "p")
    before = fingerprint(proj)
    card: Any = next((proj / "docs" / "📒 부채" / "카드").iterdir())
    card.write_text(card.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert fingerprint(proj) != before
