"""Claude Code 플러그인 · 마켓 파일: 판 하나로 MCP와 훅을 함께 고정하고, 내 컴퓨터 경로가 없다."""

from __future__ import annotations

import importlib.util
import json
import shutil
import tomllib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from brainware.store import claude_settings as cs

ROOT = Path(__file__).parent.parent
PLUGIN = ROOT / "plugin"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "plugin_version", ROOT / "scripts" / "plugin_version.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pv = _load()


def _json(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _project_version() -> str:
    return str(tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"])


def test_marketplace_lists_brainware_from_the_plugin_folder() -> None:
    """마켓 파일: 이름 · 주인 · brainware 항목 하나가 ./plugin을 가리키고, 판은 적지 않는다."""
    market = _json(ROOT / ".claude-plugin" / "marketplace.json")
    assert market["name"] and market["owner"]["name"]
    (entry,) = [p for p in market["plugins"] if p["name"] == cs.PLUGIN_NAME]
    assert entry["source"] == "./plugin" and "version" not in entry


def test_plugin_holds_one_mcp_server_and_two_hooks() -> None:
    """plugin.json 이름 brainware, MCP 서버 brainware 하나, 훅은 입력 · 끝내기 둘."""
    assert _json(PLUGIN / ".claude-plugin" / "plugin.json")["name"] == cs.PLUGIN_NAME
    assert list(_json(PLUGIN / ".mcp.json")) == ["brainware"]
    events = _json(PLUGIN / "hooks" / "hooks.json")["hooks"]
    assert sorted(events) == sorted(cs.EVENTS)


def test_every_pin_matches_the_package_version() -> None:
    """plugin.json · .mcp.json · hooks.json(두 줄)의 판이 pyproject 판과 같다."""
    found = pv.pins()
    assert [len(v) for v in found.values()] == [1, 1, 2]
    assert {v for vs in found.values() for v in vs} == {_project_version()}


def test_commands_call_the_pinned_package_and_no_local_path() -> None:
    """MCP는 uvx --from brainware==판, 훅은 BRAINWARE_HOOK=plugin을 붙여 같은 판을 부른다."""
    v = _project_version()
    server = _json(PLUGIN / ".mcp.json")["brainware"]
    assert [server["command"], *server["args"]] == [
        "uvx",
        "--from",
        f"brainware=={v}",
        "brainware-mcp",
    ]
    events = _json(PLUGIN / "hooks" / "hooks.json")["hooks"]
    for event, kind in cs.EVENTS.items():
        (group,) = events[event]
        (hook,) = group["hooks"]
        assert hook["command"] == (
            f"{cs.PLUGIN_HOOK_ENV}=plugin uvx --from brainware=={v} brainware hook {kind}"
        )
        assert cs.is_ours(hook["command"]) and 0 < hook["timeout"] <= 10
    for path in [*PLUGIN.rglob("*.json"), ROOT / ".claude-plugin" / "marketplace.json"]:
        text = path.read_text("utf-8")
        assert "/Users/" not in text and "~/" not in text and "/home/" not in text, path


def test_set_version_moves_every_pin_together(tmp_path: Path) -> None:
    """배포 때 판 하나로 네 곳이 함께 바뀌고, 다시 해도 같다."""
    shutil.copytree(PLUGIN, tmp_path / "plugin")
    changed = pv.set_version("9.8.7", tmp_path)
    assert len(changed) == 3
    assert {v for vs in pv.pins(tmp_path).values() for v in vs} == {"9.8.7"}
    assert pv.set_version("9.8.7", tmp_path) == []
    with pytest.raises(SystemExit):
        pv.set_version("v1", tmp_path)


def test_readme_installs_with_the_marketplace_name() -> None:
    """README의 설치 명령이 마켓 파일의 이름을 쓴다 (이름을 바꾸면 둘이 함께 바뀌어야 한다)."""
    name = _json(ROOT / ".claude-plugin" / "marketplace.json")["name"]
    readme = (ROOT / "README.md").read_text("utf-8")
    assert f"claude plugin install {cs.PLUGIN_NAME}@{name}" in readme
    assert "claude plugin marketplace add Jungjihyuk/Brainware" in readme
    assert "uvx --from brainware brainware init" in readme
