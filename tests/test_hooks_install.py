"""brainware hooks install · uninstall · status: 승인 뒤에만, Brainware 줄만, 원본 보관."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from brainware.config import UnsafeHomeError
from brainware.interfaces import hooks
from brainware.interfaces.cli import main
from brainware.store import claude_settings as cs

OTHER: dict[str, Any] = {
    "model": "opus",
    "permissions": {"allow": ["Bash(ls:*)"]},
    "hooks": {
        "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "other-app prompt"}]}],
        "Elicitation": [{"matcher": "*", "hooks": [{"type": "command", "command": "printf '{}'"}]}],
    },
}
CMD = "/opt/bin/brainware"


@pytest.fixture
def paths(tmp_path: Path) -> tuple[Path, Path]:
    f = tmp_path / "user" / ".claude" / "settings.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps(OTHER, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return tmp_path / "home", f


def _others(data: dict[str, Any]) -> dict[str, Any]:
    """Brainware 줄을 뺀 나머지 (비교용)."""
    return cs.plan_uninstall(data).settings


def test_install_needs_approval_and_keeps_other_hooks(paths: tuple[Path, Path]) -> None:
    home, f = paths
    before = f.read_text(encoding="utf-8")
    asked: list[str] = []
    out = hooks.install(home, f, command=CMD, confirm=lambda q: asked.append(q) or False)
    assert f.read_text(encoding="utf-8") == before and "쓰지 않았습니다" in out
    assert (
        f"UserPromptSubmit: {CMD} hook prompt" in asked[0] and f"Stop: {CMD} hook stop" in asked[0]
    )
    out = hooks.install(home, f, command=CMD, confirm=lambda _: True)
    data = json.loads(f.read_text(encoding="utf-8"))
    assert cs.installed(data) == {
        "UserPromptSubmit": f"{CMD} hook prompt",
        "Stop": f"{CMD} hook stop",
    }
    assert _others(data) == OTHER  # 다른 키 · 다른 훅은 값 그대로
    assert data["hooks"]["UserPromptSubmit"][0] == OTHER["hooks"]["UserPromptSubmit"][0]
    [backup] = list((home / "backup").iterdir())
    assert backup.read_text(encoding="utf-8") == before and "원본 보관" in out


def test_install_twice_changes_nothing_and_uninstall_removes_only_ours(
    paths: tuple[Path, Path],
) -> None:
    home, f = paths
    hooks.install(home, f, command=CMD, yes=True)
    once = f.read_text(encoding="utf-8")
    assert "이미 설치돼 있습니다" in hooks.install(home, f, command=CMD, yes=True)
    assert f.read_text(encoding="utf-8") == once
    hooks.uninstall(home, f, yes=True)
    assert json.loads(f.read_text(encoding="utf-8")) == OTHER
    assert "설치돼 있지 않습니다" in hooks.uninstall(home, f, yes=True)


def test_uninstall_drops_empty_groups(tmp_path: Path) -> None:
    f = tmp_path / ".claude" / "settings.json"
    hooks.install(tmp_path / "home", f, command="uvx --from brainware brainware", yes=True)
    assert set(json.loads(f.read_text(encoding="utf-8"))["hooks"]) == {"UserPromptSubmit", "Stop"}
    hooks.uninstall(tmp_path / "home", f, yes=True)
    assert json.loads(f.read_text(encoding="utf-8")) == {}


def test_refuses_other_files_and_knowledge_roots(tmp_path: Path) -> None:
    plan = cs.plan_install({}, CMD)
    with pytest.raises(UnsafeHomeError):
        cs.write(tmp_path / "notes.json", plan, tmp_path / "home")
    vault = tmp_path / "vault"
    with pytest.raises(UnsafeHomeError):
        cs.write(vault / ".claude" / "settings.json", plan, tmp_path / "home", (vault,))


def test_is_ours_only_matches_brainware_hook_commands() -> None:
    assert cs.is_ours("uvx --from brainware brainware hook prompt")
    assert cs.is_ours("/x/.venv/bin/brainware hook stop")
    assert not cs.is_ours("other-app hook prompt")
    assert not cs.is_ours("brainware checkpoint")


def test_cli_status_and_install_without_tty_needs_yes(
    paths: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    home, f = paths
    before = f.read_text(encoding="utf-8")
    main(["--home", str(home), "hooks", "install", "--settings", str(f), "--command", CMD])
    assert "--yes" in capsys.readouterr().out and f.read_text(encoding="utf-8") == before
    main(["--home", str(home), "hooks", "install", "--settings", str(f), "--command", CMD, "--yes"])
    main(["--home", str(home), "hooks", "status", "--settings", str(f)])
    assert f"Stop: {CMD} hook stop" in capsys.readouterr().out
