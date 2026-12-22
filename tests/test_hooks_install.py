"""brainware hooks install · uninstall · status: 전역 ~/.claude/settings.json에, 승인 뒤에만,
Brainware 줄만, 원본 보관. 등록 프로젝트 settings.local.json의 옛 줄은 빼기만 한다."""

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
OURS = {"UserPromptSubmit": f"{CMD} hook prompt", "Stop": f"{CMD} hook stop"}


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """가짜 HOME(전역 설정에 다른 앱 훅)과 등록 프로젝트 둘 (하나는 옛 Brainware 줄)."""
    user = tmp_path / "user"
    (user / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(user))
    cs.default_path().write_text(json.dumps(OTHER, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")  # fmt: skip
    old = tmp_path / "old"
    local = cs.project_path(old)
    local.parent.mkdir(parents=True)
    local.write_text(json.dumps(cs.plan_install({"model": "x"}, CMD).settings), encoding="utf-8")
    clean = tmp_path / "clean"
    clean.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(f'[projects]\npaths = ["{old}", "{clean}"]\n',
                                      encoding="utf-8")  # fmt: skip
    return {"home": home, "user": user, "old": old, "clean": clean}


def test_install_needs_approval_and_keeps_other_hooks(world: dict[str, Path]) -> None:
    """승인 전에는 아무것도 안 쓰고, 승인 뒤 전역 설정에 Brainware 줄 · 옛 프로젝트 줄은 뺀다."""
    home, old = world["home"], world["old"]
    before = cs.default_path().read_text(encoding="utf-8")
    asked: list[str] = []
    out = hooks.install(home, command=CMD, confirm=lambda q: asked.append(q) or False)
    assert "쓰지 않았습니다" in out and len(asked) == 1
    assert cs.default_path().read_text(encoding="utf-8") == before
    assert f"+ UserPromptSubmit: {CMD} hook prompt" in asked[0]
    assert f"프로젝트 {old} (옛 Brainware 줄 빼기)" in asked[0] and f"- Stop: {CMD}" in asked[0]
    out = hooks.install(home, command=CMD, confirm=lambda _: True)
    data = cs.read(cs.default_path())
    assert cs.installed(data) == OURS
    assert cs.plan_uninstall(data).settings == OTHER  # 다른 키 · 다른 훅은 값 그대로
    assert cs.read(cs.project_path(old)) == {"model": "x"}
    assert not cs.project_path(world["clean"]).exists()
    assert len(list((home / "backup").iterdir())) == 2 and "원본 보관" in out


def test_install_warns_first_when_the_command_lives_in_a_git_worktree(
    world: dict[str, Path], tmp_path: Path
) -> None:
    """작업 폴더 판은 브랜치를 따라 바뀐다고 먼저 알리고, 승인 없이는 쓰지 않는다."""
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    (repo / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")  # worktree는 .git이 파일
    exe = repo / ".venv" / "bin" / "brainware"
    before = cs.default_path().read_text(encoding="utf-8")
    asked: list[str] = []
    out = hooks.install(world["home"], command=str(exe), confirm=lambda q: asked.append(q) or False)
    assert asked[0].startswith(f"! 이 명령은 git 작업 폴더 {repo} 안의 판")
    assert "uv tool install brainware" in asked[0] and "쓰지 않았습니다" in out
    assert cs.default_path().read_text(encoding="utf-8") == before
    assert hooks.worktree_note(CMD) == "" and hooks.worktree_of("uvx --from brainware x") is None
    tool = world["user"] / ".local" / "share" / "uv" / "tools" / "brainware" / "bin" / "brainware"
    assert hooks.worktree_of(str(tool)) is None


def test_install_with_another_brainware_replaces_the_old_lines(world: dict[str, Path]) -> None:
    """작업 폴더 판으로 켰던 훅을 설치본으로 다시 install하면 옛 줄을 빼고 새 줄로 바꾼다."""
    home = world["home"]
    hooks.install(home, command="/repo/.venv/bin/brainware", yes=True)
    asked: list[str] = []
    hooks.install(home, command=CMD, confirm=lambda q: asked.append(q) or True)
    assert "- Stop: /repo/.venv/bin/brainware hook stop" in asked[0]
    assert f"+ Stop: {CMD} hook stop" in asked[0]
    data = cs.read(cs.default_path())
    assert cs.installed(data) == OURS
    assert cs.plan_uninstall(data).settings == OTHER


def test_install_twice_changes_nothing_and_uninstall_removes_only_ours(
    world: dict[str, Path],
) -> None:
    home = world["home"]
    hooks.install(home, command=CMD, yes=True)
    once = cs.default_path().read_text(encoding="utf-8")
    assert "이미 설치돼 있습니다" in hooks.install(home, command=CMD, yes=True)
    assert cs.default_path().read_text(encoding="utf-8") == once
    hooks.uninstall(home, yes=True)
    assert cs.read(cs.default_path()) == OTHER
    assert "설치돼 있지 않습니다" in hooks.uninstall(home, yes=True)


def test_status_shows_global_state_and_project_leftovers(world: dict[str, Path]) -> None:
    home, old = world["home"], world["old"]
    out = hooks.status(home)
    assert f"전역 {cs.default_path()}: 꺼짐" in out and str(cs.project_path(old)) in out
    hooks.install(home, command=CMD, yes=True)
    out = hooks.status(home)
    assert f"전역 {cs.default_path()}: 켜짐" in out and "옛 Brainware 훅 줄" not in out


def test_refuses_other_files_and_knowledge_roots(tmp_path: Path) -> None:
    plan = cs.plan_install({}, CMD)
    with pytest.raises(UnsafeHomeError):
        cs.write(tmp_path / "notes.json", plan, tmp_path / "home")
    vault = tmp_path / "vault"
    with pytest.raises(UnsafeHomeError):
        cs.write(vault / ".claude" / "settings.local.json", plan, tmp_path / "home", (vault,))


def test_is_ours_only_matches_brainware_hook_commands() -> None:
    assert cs.is_ours("uvx --from brainware brainware hook prompt")
    assert cs.is_ours("/x/.venv/bin/brainware hook stop")
    assert not cs.is_ours("other-app hook prompt")
    assert not cs.is_ours("brainware checkpoint")


def test_cli_status_and_install_without_tty_needs_yes(
    world: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    home = world["home"]
    before = cs.default_path().read_text(encoding="utf-8")
    main(["--home", str(home), "hooks", "install", "--command", CMD])
    assert "--yes" in capsys.readouterr().out
    assert cs.default_path().read_text(encoding="utf-8") == before
    main(["--home", str(home), "hooks", "install", "--command", CMD, "--yes"])
    capsys.readouterr()
    main(["--home", str(home), "hooks", "status"])
    out = capsys.readouterr().out
    assert ": 켜짐" in out and "최근 7일: 게이트 지남 0" in out


def _fake_brainware(folder: Path, version: str) -> Path:
    """`--version`에 `brainware <판>`을 답하는 가짜 실행 파일과 옆의 brainware-mcp."""
    folder.mkdir(parents=True, exist_ok=True)
    exe = folder / "brainware"
    exe.write_text(f"#!/bin/sh\necho 'brainware {version}'\n", encoding="utf-8")
    exe.chmod(0o755)
    (folder / "brainware-mcp").write_text("#!/bin/sh\n", encoding="utf-8")
    return exe


def test_status_shows_hook_and_mcp_versions_and_what_to_fix(
    world: dict[str, Path], tmp_path: Path
) -> None:
    """훅 · Claude Code brainware 등록의 명령과 판, 남은 bw, 판 차이를 고칠 명령과 함께 보인다."""
    home, user, old = world["home"], world["user"], world["old"]
    secret = "ctx7sk-secret-token"
    tool = _fake_brainware(user / ".local" / "bin", "0.3.0")
    hook_exe = _fake_brainware(tmp_path / "older", "0.2.0")
    claude_json: dict[str, Any] = {
        "mcpServers": {
            "context7": {"command": "npx", "args": ["--api-key", secret], "env": {"K": secret}},
            "bw": {"command": "uv", "args": ["run", "--directory", "/repo", "brainware-mcp"]},
            "brainware": {"command": str(tool.with_name("brainware-mcp")), "args": [],
                          "env": {"TOKEN": secret}},
        },
        "projects": {"/x": {"mcpServers": {"other": {"command": secret}}}},
    }  # fmt: skip
    (user / ".claude.json").write_text(json.dumps(claude_json), encoding="utf-8")
    cs.project_mcp_path(old).write_text(json.dumps({"mcpServers": claude_json["mcpServers"]}),
                                        encoding="utf-8")  # fmt: skip
    hooks.install(home, command=str(hook_exe), yes=True)
    out = hooks.status(home)
    assert secret not in out
    assert f"훅 명령: {hook_exe} (판 0.2.0)" in out
    assert f"Claude Code 등록 brainware: {tool.with_name('brainware-mcp')} (판 0.3.0)" in out
    assert "! Claude Code에 옛 bw 등록이 남아 있습니다 — claude mcp remove bw -s user" in out
    assert f"! {cs.project_mcp_path(old)}에 옛 bw 등록이 남아 있습니다" in out
    assert "! 훅(판 0.2.0)과 MCP(판 0.3.0)의 판이 다릅니다" in out
    hooks.uninstall(home, yes=True)
    hooks.install(home, command=str(tool), yes=True)
    (user / ".claude.json").write_text(json.dumps({"mcpServers": {}}), encoding="utf-8")
    out = hooks.status(home)
    assert "판이 다릅니다" not in out and f"훅 명령: {tool} (판 0.3.0)" in out
    assert "! Claude Code에 brainware 등록이 없습니다 — claude mcp add brainware -s user --" in out


def test_status_names_a_worktree_registration(world: dict[str, Path]) -> None:
    """uv run --directory로 등록한 brainware는 작업 폴더 판이라고 알린다."""
    reg = {"brainware": {"command": "uv", "args": ["run", "--directory", "/repo", "brainware-mcp"]}}
    (world["user"] / ".claude.json").write_text(json.dumps({"mcpServers": reg}), encoding="utf-8")
    out = hooks.status(world["home"])
    assert (
        "(작업 폴더 /repo)" in out and "! brainware 등록이 작업 폴더 /repo의 판을 돌립니다" in out
    )


def _turn_on_plugin(user: Path, version: str = "0.3.1") -> str:
    """가짜 HOME에 플러그인 brainware@market을 설치하고 켠다."""
    key = "brainware@market"
    settings = cs.read(cs.default_path())
    settings["enabledPlugins"] = {key: True, "other@market": True}
    cs.default_path().write_text(json.dumps(settings), encoding="utf-8")
    listing = {"version": 2, "plugins": {key: [{"scope": "user", "version": version}]}}
    cs.installed_plugins_path().parent.mkdir(parents=True)
    cs.installed_plugins_path().write_text(json.dumps(listing), encoding="utf-8")
    return key


def test_install_writes_nothing_when_the_plugin_is_on(
    world: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """플러그인이 켜져 있으면 hooks install은 설정을 쓰지 않고 status를 안내한다."""
    monkeypatch.chdir(world["clean"])
    key = _turn_on_plugin(world["user"])
    before = cs.default_path().read_text(encoding="utf-8")
    out = hooks.install(world["home"], command=CMD, yes=True)
    assert f"플러그인 {key}이 켜져 있어" in out and "brainware hooks status" in out
    assert cs.default_path().read_text(encoding="utf-8") == before


def test_status_with_the_plugin_names_each_overlap_and_how_to_remove_it(
    world: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """플러그인이 켜졌으면 수동 등록 · 전역 훅 줄을 겹침으로 알리고, 없으면 플러그인 한 줄만."""
    home, user, old = world["home"], world["user"], world["old"]
    monkeypatch.chdir(world["clean"])
    hooks.install(home, command=CMD, yes=True)
    secret = "ctx7sk-secret-token"
    reg = {
        "context7": {"command": "npx", "args": ["--api-key", secret]},
        "bw": {"command": "uv", "args": ["run", "--directory", "/repo", "brainware-mcp"]},
        "brainware": {"command": "/x/brainware-mcp", "env": {"TOKEN": secret}},
    }
    (user / ".claude.json").write_text(json.dumps({"mcpServers": reg}), encoding="utf-8")
    key = _turn_on_plugin(user)
    out = hooks.status(home)
    assert secret not in out
    assert out.splitlines()[0] == f"플러그인 {key}: 켜짐 (판 0.3.1)"
    assert f"! 플러그인과 겹침: 전역 훅 줄 ({CMD}) — brainware hooks uninstall" in out
    assert "! 플러그인과 겹침: Claude Code 사용자 등록 brainware — " \
           "claude mcp remove brainware -s user" in out  # fmt: skip
    assert "! 플러그인과 겹침: Claude Code 사용자 등록 bw — claude mcp remove bw -s user" in out
    assert "등록이 없습니다" not in out and "판이 다릅니다" not in out
    cs.write(cs.default_path(), cs.plan_uninstall(cs.read(cs.default_path())), home)
    (user / ".claude.json").write_text(json.dumps({"mcpServers": {}}), encoding="utf-8")
    cs.project_path(old).unlink()
    lines = hooks.status(home).splitlines()
    assert lines[0] == f"플러그인 {key}: 켜짐 (판 0.3.1)"
    assert not [line for line in lines if line.startswith("!")]
