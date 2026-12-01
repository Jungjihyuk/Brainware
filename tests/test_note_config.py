"""쓰기 폴더 설정 (기본값 없음, 안전하지 않으면 시작하지 않음)."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware.config import VaultConfig, load_config
from brainware.sources.readonly import ScopeError
from vault_defaults import NOTES, PRIVATE


def _write_cfg(home: Path, vault: Path, extra: str = "") -> None:
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\ndeny = ["{PRIVATE}"]\n{extra}',
        encoding="utf-8",
    )


def test_no_write_dir_means_off(tmp_path: Path) -> None:
    _write_cfg(tmp_path / "home", tmp_path / "vault")
    cfg = load_config(tmp_path / "home")
    assert cfg.vault is not None
    assert cfg.vault.write_root() is None
    assert cfg.vault.write_warning() == ""


def test_write_dir_read_from_config(tmp_path: Path) -> None:
    _write_cfg(tmp_path / "home", tmp_path / "vault", f'write_dir = "{NOTES}/Brainware"\n')
    cfg = load_config(tmp_path / "home")
    assert cfg.vault is not None
    assert cfg.vault.write_root() == tmp_path / "vault" / NOTES / "Brainware"
    assert cfg.vault.write_warning() == ""


@pytest.mark.parametrize("bad", ["../outside", "/abs/path", f"{NOTES}/../../x", f"{PRIVATE}/notes"])
def test_unsafe_write_dir_refused(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ScopeError):
        VaultConfig(tmp_path, (NOTES,), (PRIVATE,), write_dir=bad)


def test_write_dir_outside_allow_warns(tmp_path: Path) -> None:
    v = VaultConfig(tmp_path, (NOTES,), (PRIVATE,), write_dir="0. Inbox")
    assert "이해한 개념에 포함되지 않습니다" in v.write_warning()
