"""AC-S4: `4. Work` · `1. Life Canvas`는 색인 · 화면 · 도구 응답 어디에도 나오지 않는다."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from brainware import audit
from brainware.config import VaultConfig, start
from brainware.interfaces.cli import main
from brainware.sources.readonly import Scope, ScopeError
from leak import find_leaks
from vault_defaults import TOML

ALLOW = ("2. Study", "3. Projects")
DENY = ("4. Work", "1. Life Canvas")


def make_vault(root: Path) -> Path:
    files = {
        "2. Study/LangGraph/State.md": "# State\n[[4. Work/plan]] 링크는 글자일 뿐\n",
        "3. Projects/p.md": "# P\n",
        "4. Work/plan.md": "SECRET-WORK-7f3a\n",
        "4. Work/sub/deep.md": "SECRET-WORK-7f3a\n",
        "1. Life Canvas/diary.md": "SECRET-DIARY-91c2\n",
        "0. Inbox/i.md": "inbox\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    # 열린 범위 안에서 닫힌 범위를 가리키는 링크들
    (root / "2. Study/work-link.md").symlink_to(root / "4. Work/plan.md")
    (root / "2. Study/work-dir").symlink_to(root / "4. Work", target_is_directory=True)
    (root / "3. Projects/diary-dir").symlink_to(root / "1. Life Canvas")
    return root


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    return make_vault(tmp_path / "vault")


def test_walk_only_open_files(vault: Path) -> None:
    files = [p.as_posix() for p in Scope(vault, ALLOW, DENY).iter_files()]
    assert files == ["2. Study/LangGraph/State.md", "3. Projects/p.md"]


@pytest.mark.parametrize(
    ("allow", "deny"),
    [
        (("2. Study/../4. Work",), DENY),  # '..' 우회
        (("/abs/path",), DENY),
        ((".",), DENY),  # 볼트 전체
        (("",), DENY),
        (("4. Work",), DENY),  # 닫힌 범위를 열려 함
        (("4. work",), DENY),  # 대소문자 우회
        (("4. Work/sub",), DENY),  # 닫힌 범위 안쪽
        (("2. Study",), ("2. Study/private",)),  # 열린 범위가 닫힌 범위를 품음 → 설정 실수로 거부
    ],
)
def test_unsafe_scope_refused(
    tmp_path: Path, allow: tuple[str, ...], deny: tuple[str, ...]
) -> None:
    with pytest.raises(ScopeError):
        Scope(tmp_path, allow, deny)


def test_vault_config_refuses_unsafe_scope(tmp_path: Path) -> None:
    with pytest.raises(ScopeError):
        VaultConfig(tmp_path, ("2. Study/../4. Work",))


def test_config_file_scope_refused(tmp_path: Path, vault: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["2. Study", "4. Work"]\ndeny = ["4. Work"]\n',
        encoding="utf-8",
    )
    with pytest.raises(ScopeError):
        start(home)


@pytest.mark.parametrize(
    "rel",
    [
        "4. Work/plan.md",
        "4. WORK/plan.md",
        "1. Life Canvas/diary.md",
        "2. Study/../4. Work/plan.md",
        "2. Study/work-link.md",  # 링크를 풀면 닫힌 범위
        "2. Study/work-dir/plan.md",
        "0. Inbox/i.md",  # 열린 범위 밖
        "/etc/hosts",
    ],
)
def test_read_refused(vault: Path, rel: str) -> None:
    with pytest.raises(PermissionError):
        Scope(vault, ALLOW, DENY).read_bytes(rel)


def test_denied_dirs_never_listed(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """닫힌 폴더는 나열(scandir/listdir)하지도 않는다."""
    import os

    opened: list[str] = []
    real_scandir = os.scandir

    def spy_scandir(path: Any = ".") -> Any:
        opened.append(str(os.fspath(path)))  # pyright: ignore[reportUnknownArgumentType]
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", spy_scandir)
    list(Scope(vault, ALLOW, DENY).iter_files())
    assert opened, "가로채기가 작동해야 한다"
    assert find_leaks(opened) == []


def test_snapshot_and_cli_output_have_no_denied(
    vault: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    v = VaultConfig(vault, ALLOW, DENY)
    snap = audit.take_snapshot(v)
    assert find_leaks(snap) == []
    home = tmp_path / "home"
    home.mkdir()  # 읽을 · 닫을 폴더는 설정에서 (기본값 없음, W-008)
    (home / "config.toml").write_text(f'[vault]\npath = "{vault}"\n{TOML}', encoding="utf-8")
    assert main(["--home", str(home), "audit", "snapshot", "--vault", str(vault)]) == 0
    assert main(["--home", str(home), "audit", "compare", "--vault", str(vault)]) == 0
    assert find_leaks(capsys.readouterr().out) == []
    stored = (home / "audit" / "snapshot.json").read_text(encoding="utf-8")
    assert find_leaks(stored) == []
    assert json.loads(stored)["vault"]["files"]


def test_leak_helper_detects(vault: Path) -> None:
    assert find_leaks({"x": "path 4. work/plan.md"}) == ["4. Work"]
