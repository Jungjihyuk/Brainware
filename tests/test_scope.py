"""`Private` · `Diary`는 색인 · 화면 · 도구 응답 어디에도 나오지 않는다."""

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
from vault_defaults import DIARY, NOTES, PRIVATE, PROJECTS, TOML

ALLOW = (NOTES, PROJECTS)
DENY = (PRIVATE, DIARY)


def make_vault(root: Path) -> Path:
    files = {
        f"{NOTES}/LangGraph/State.md": f"# State\n[[{PRIVATE}/plan]] 링크는 글자일 뿐\n",
        f"{PROJECTS}/p.md": "# P\n",
        f"{PRIVATE}/plan.md": "SECRET-WORK-7f3a\n",
        f"{PRIVATE}/sub/deep.md": "SECRET-WORK-7f3a\n",
        f"{DIARY}/diary.md": "SECRET-DIARY-91c2\n",
        "0. Inbox/i.md": "inbox\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    # 열린 범위 안에서 닫힌 범위를 가리키는 링크들
    (root / f"{NOTES}/work-link.md").symlink_to(root / f"{PRIVATE}/plan.md")
    (root / f"{NOTES}/work-dir").symlink_to(root / PRIVATE, target_is_directory=True)
    (root / f"{PROJECTS}/diary-dir").symlink_to(root / DIARY)
    return root


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    return make_vault(tmp_path / "vault")


def test_walk_only_open_files(vault: Path) -> None:
    files = [p.as_posix() for p in Scope(vault, ALLOW, DENY).iter_files()]
    assert files == [f"{NOTES}/LangGraph/State.md", f"{PROJECTS}/p.md"]


@pytest.mark.parametrize(
    ("allow", "deny"),
    [
        ((f"{NOTES}/../{PRIVATE}",), DENY),  # '..' 우회
        (("/abs/path",), DENY),
        ((".",), DENY),  # 볼트 전체
        (("",), DENY),
        ((PRIVATE,), DENY),  # 닫힌 범위를 열려 함
        ((PRIVATE.lower(),), DENY),  # 대소문자 우회
        ((f"{PRIVATE}/sub",), DENY),  # 닫힌 범위 안쪽
        ((NOTES,), (f"{NOTES}/private",)),  # 열린 범위가 닫힌 범위를 품음 → 설정 실수로 거부
    ],
)
def test_unsafe_scope_refused(
    tmp_path: Path, allow: tuple[str, ...], deny: tuple[str, ...]
) -> None:
    with pytest.raises(ScopeError):
        Scope(tmp_path, allow, deny)


def test_vault_config_refuses_unsafe_scope(tmp_path: Path) -> None:
    with pytest.raises(ScopeError):
        VaultConfig(tmp_path, (f"{NOTES}/../{PRIVATE}",))


def test_config_file_scope_refused(tmp_path: Path, vault: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}", "{PRIVATE}"]\ndeny = ["{PRIVATE}"]\n',
        encoding="utf-8",
    )
    with pytest.raises(ScopeError):
        start(home)


@pytest.mark.parametrize(
    "rel",
    [
        f"{PRIVATE}/plan.md",
        f"{PRIVATE.upper()}/plan.md",
        f"{DIARY}/diary.md",
        f"{NOTES}/../{PRIVATE}/plan.md",
        f"{NOTES}/work-link.md",  # 링크를 풀면 닫힌 범위
        f"{NOTES}/work-dir/plan.md",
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
    home.mkdir()  # 읽을 · 닫을 폴더는 설정에서 (기본값 없음)
    (home / "config.toml").write_text(f'[vault]\npath = "{vault}"\n{TOML}', encoding="utf-8")
    assert main(["--home", str(home), "audit", "snapshot", "--vault", str(vault)]) == 0
    assert main(["--home", str(home), "audit", "compare", "--vault", str(vault)]) == 0
    assert find_leaks(capsys.readouterr().out) == []
    stored = (home / "audit" / "snapshot.json").read_text(encoding="utf-8")
    assert find_leaks(stored) == []
    assert json.loads(stored)["vault"]["files"]


def test_leak_helper_detects(vault: Path) -> None:
    assert find_leaks({"x": f"path {PRIVATE.lower()}/plan.md"}) == [PRIVATE]
