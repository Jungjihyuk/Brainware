"""brainware hooks install · uninstall · status: 등록 프로젝트의 settings.local.json에, 승인 뒤에만,
Brainware 줄만, 원본 보관. git에서 무시되지 않으면 .gitignore 한 줄을 따로 묻는다."""

from __future__ import annotations

import json
import subprocess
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
OURS = {"UserPromptSubmit": f"{CMD} hook prompt", "Stop": f"{CMD} hook stop"}


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def _repo(root: Path, ignore: str | None) -> Path:
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    if ignore is not None:
        (root / ".gitignore").write_text(ignore, encoding="utf-8")
    return root


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """가짜 사용자 폴더(HOME)와 등록 프로젝트 둘: 무시되는 저장소 · 무시되지 않는 저장소."""
    user = tmp_path / "user"
    (user / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(user))
    ignored = _repo(tmp_path / "ignored", ".claude/\n")
    local = cs.project_path(ignored)
    local.parent.mkdir()
    local.write_text(json.dumps(OTHER, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    open_ = _repo(tmp_path / "open", "dist/")
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[projects]\npaths = ["{ignored}", "{open_}"]\n', encoding="utf-8"
    )
    return {"home": home, "user": user, "ignored": ignored, "open": open_}


def _settings(root: Path) -> dict[str, Any]:
    return cs.read(cs.project_path(root))


def test_install_needs_approval_and_keeps_other_hooks(world: dict[str, Path]) -> None:
    """승인 전에는 아무것도 안 쓰고, 승인 뒤 프로젝트 settings.local.json에만 Brainware 줄."""
    home, ignored = world["home"], world["ignored"]
    before = cs.project_path(ignored).read_text(encoding="utf-8")
    asked: list[str] = []
    out = hooks.install(home, command=CMD, confirm=lambda q: asked.append(q) or False)
    assert "쓰지 않았습니다" in out and len(asked) == 1
    assert cs.project_path(ignored).read_text(encoding="utf-8") == before
    assert not cs.project_path(world["open"]).exists()
    assert f"UserPromptSubmit: {CMD} hook prompt" in asked[0] and str(ignored) in asked[0]
    out = hooks.install(home, command=CMD, confirm=lambda q: "더할까요?" not in q)
    data = _settings(ignored)
    assert cs.installed(data) == OURS
    assert cs.plan_uninstall(data).settings == OTHER  # 다른 키 · 다른 훅은 값 그대로
    assert cs.read(cs.default_path()) == {}  # 전역 설정에는 쓰지 않는다
    [backup] = list((home / "backup").iterdir())
    assert backup.read_text(encoding="utf-8") == before and "원본 보관" in out


def test_open_repo_asks_for_gitignore_and_skips_when_refused(world: dict[str, Path]) -> None:
    """git에서 무시되지 않는 프로젝트: .gitignore 한 줄을 거절하면 그 프로젝트에는 쓰지 않는다."""
    home, open_ = world["home"], world["open"]
    asked: list[str] = []
    out = hooks.install(
        home, command=CMD, confirm=lambda q: asked.append(q) or "더할까요?" not in q
    )
    assert any(str(open_) in q and cs.LOCAL_REL in q for q in asked)
    assert "건너뜀" in out and not cs.project_path(open_).exists()
    assert (open_ / ".gitignore").read_text(encoding="utf-8") == "dist/"
    hooks.install(home, command=CMD, confirm=lambda _: True)
    assert (open_ / ".gitignore").read_text(encoding="utf-8") == f"dist/\n{cs.LOCAL_REL}\n"
    assert cs.installed(_settings(open_)) == OURS
    assert cs.git_state(open_) == cs.IGNORED


def test_tracked_settings_file_is_never_written(world: dict[str, Path]) -> None:
    home, open_ = world["home"], world["open"]
    f = cs.project_path(open_)
    f.parent.mkdir()
    f.write_text("{}\n", encoding="utf-8")
    _git(open_, "add", "-f", cs.LOCAL_REL)
    out = hooks.install(home, command=CMD, yes=True)
    assert "이미 git에 올라가 있어" in out and f.read_text(encoding="utf-8") == "{}\n"


def test_old_global_lines_are_offered_for_removal(world: dict[str, Path]) -> None:
    """전역 ~/.claude/settings.json의 옛 Brainware 줄은 빼자고 함께 보여 주고, 다른 것은 둔다."""
    home = world["home"]
    g = cs.default_path()
    g.write_text(json.dumps(cs.plan_install(OTHER, CMD).settings), encoding="utf-8")
    asked: list[str] = []
    hooks.install(home, command=CMD, confirm=lambda q: asked.append(q) or True)
    assert "사용자 전역 설정" in asked[0] and f"- Stop: {CMD} hook stop" in asked[0]
    assert cs.read(g) == OTHER


def test_install_twice_changes_nothing_and_uninstall_removes_only_ours(
    world: dict[str, Path],
) -> None:
    home, ignored, open_ = world["home"], world["ignored"], world["open"]
    hooks.install(home, command=CMD, yes=True)
    once = cs.project_path(ignored).read_text(encoding="utf-8")
    assert "이미 설치돼 있습니다" in hooks.install(home, command=CMD, yes=True)
    assert cs.project_path(ignored).read_text(encoding="utf-8") == once
    hooks.uninstall(home, yes=True)
    assert _settings(ignored) == OTHER and _settings(open_) == {}
    assert cs.LOCAL_REL in (open_ / ".gitignore").read_text(encoding="utf-8")  # 남겨 둔다
    assert "설치돼 있지 않습니다" in hooks.uninstall(home, yes=True)


def test_project_option_picks_one_registered_project(world: dict[str, Path]) -> None:
    home, ignored, open_ = world["home"], world["ignored"], world["open"]
    hooks.install(home, project=ignored, command=CMD, yes=True)
    assert cs.installed(_settings(ignored)) == OURS and not cs.project_path(open_).exists()
    with pytest.raises(ValueError, match="등록한 프로젝트가 아닙니다"):
        hooks.install(home, project=world["user"], command=CMD, yes=True)


def test_refuses_other_files_and_knowledge_roots(tmp_path: Path) -> None:
    plan = cs.plan_install({}, CMD)
    with pytest.raises(UnsafeHomeError):
        cs.write(tmp_path / "notes.json", plan, tmp_path / "home")
    vault = tmp_path / "vault"
    with pytest.raises(UnsafeHomeError):
        cs.write(vault / ".claude" / "settings.local.json", plan, tmp_path / "home", (vault,))
    with pytest.raises(UnsafeHomeError):
        cs.add_ignore(vault, tmp_path / "home", (vault,))


def test_is_ours_only_matches_brainware_hook_commands() -> None:
    assert cs.is_ours("uvx --from brainware brainware hook prompt")
    assert cs.is_ours("/x/.venv/bin/brainware hook stop")
    assert not cs.is_ours("other-app hook prompt")
    assert not cs.is_ours("brainware checkpoint")


def test_cli_status_and_install_without_tty_needs_yes(
    world: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    home, ignored = world["home"], world["ignored"]
    before = cs.project_path(ignored).read_text(encoding="utf-8")
    main(["--home", str(home), "hooks", "install", "--command", CMD])
    assert "--yes" in capsys.readouterr().out
    assert cs.project_path(ignored).read_text(encoding="utf-8") == before
    main(["--home", str(home), "hooks", "install", "--command", CMD, "--yes"])
    capsys.readouterr()
    main(["--home", str(home), "hooks", "status"])
    out = capsys.readouterr().out
    assert f"{ignored}: 켜짐" in out and "최근 7일: 게이트 지남 0" in out
    assert main(["--home", str(home), "hooks", "install", "--project", "/nowhere", "--yes"]) == 2
