"""`config.toml` `[dashboard] open`: 읽기 · 그 줄만 쓰기 · init이 값 지키기 · CLI."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from brainware.config import (
    VaultConfig,
    dashboard_open_in,
    load_config,
    render,
    with_dashboard_open,
)
from brainware.interfaces.cli import main
from brainware.interfaces.surface import save_open

BASE = """# 사람이 쓴 주석
[vault]
path = "/v"
allow = ["A"]
deny = []

[projects]
paths = ["/p"]
"""


def test_missing_or_unknown_value_is_ask(tmp_path: Path) -> None:
    assert load_config(tmp_path).dashboard_open == "ask"  # 설정 파일 없음
    assert dashboard_open_in({}) == "ask"
    assert dashboard_open_in({"dashboard": {"open": "sometimes"}}) == "ask"
    assert dashboard_open_in({"dashboard": {"open": " Always "}}) == "always"
    assert dashboard_open_in({"dashboard": "never"}) == "ask"


def test_write_keeps_everything_else() -> None:
    once = with_dashboard_open(BASE, "always")
    assert once.startswith(BASE.rstrip("\n") + "\n\n[dashboard]\n")
    assert dashboard_open_in(tomllib.loads(once)) == "always"
    twice = with_dashboard_open(once, "never")
    assert twice.count("[dashboard]") == 1 and twice.count("\nopen =") == 1
    assert twice.replace('open = "never"', 'open = "always"') == once  # 그 줄만 바뀐다
    assert "# 사람이 쓴 주석" in twice and 'paths = ["/p"]' in twice


def test_write_inside_existing_table_and_later_tables() -> None:
    text = BASE + "\n[dashboard]\n# 내 메모\n\n[knowledge]\nroots = []\n"
    got = with_dashboard_open(text, "never")
    assert '[dashboard]\nopen = "never"\n# 내 메모' in got and got.endswith("roots = []\n")
    with pytest.raises(ValueError):
        with_dashboard_open(text, "yes")


def test_save_open_and_load(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(BASE.replace("/v", str(tmp_path / "v")), "utf-8")
    save_open(home, "always")
    assert load_config(home).dashboard_open == "always"
    assert "# 사람이 쓴 주석" in (home / "config.toml").read_text("utf-8")


def test_render_keeps_chosen_value() -> None:
    vc = VaultConfig(path=Path("/v"), allow=("A",))
    assert dashboard_open_in(tomllib.loads(render(vc, dashboard_open="never"))) == "never"
    assert "[dashboard]" not in render(vc, dashboard_open="ask")
    assert "[dashboard]" not in render(vc)


def test_cli_set_open(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--home", str(tmp_path), "dashboard", "--set-open", "never"]) == 0
    assert "never" in capsys.readouterr().out
    assert load_config(tmp_path).dashboard_open == "never"
    assert main(["--home", str(tmp_path), "dashboard", "--set-open", "ask"]) == 0
    assert load_config(tmp_path).dashboard_open == "ask"
