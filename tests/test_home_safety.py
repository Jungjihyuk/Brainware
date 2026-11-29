"""AC-S3: 기록 폴더가 볼트나 지식 저장소 안이면 시작을 거부한다."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware import audit
from brainware.config import UnsafeHomeError, check_home_safe, load_config, start
from brainware.interfaces.cli import main
from vault_defaults import TOML


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "MY_BRAIN"
    (v / "2. Study").mkdir(parents=True)
    (v / "2. Study" / "a.md").write_text("a\n", encoding="utf-8")
    return v


@pytest.mark.parametrize("rel", ["", "2. Study", "2. Study/deep/.brainware", "4. Work/x"])
def test_inside_refused(vault: Path, rel: str) -> None:
    with pytest.raises(UnsafeHomeError):
        check_home_safe(vault / rel, (vault,))


def test_symlink_into_vault_refused(vault: Path, tmp_path: Path) -> None:
    link = tmp_path / "innocent"
    link.symlink_to(vault / "2. Study")
    with pytest.raises(UnsafeHomeError):
        check_home_safe(link / ".brainware", (vault,))


def test_case_variant_refused(vault: Path) -> None:
    """macOS 파일 시스템은 대소문자를 가리지 않는다."""
    variant = vault.parent / "my_brain" / "2. study"
    with pytest.raises(UnsafeHomeError):
        check_home_safe(variant, (vault,))


def test_dotdot_refused(vault: Path, tmp_path: Path) -> None:
    with pytest.raises(UnsafeHomeError):
        check_home_safe(tmp_path / "other" / ".." / "MY_BRAIN" / "x", (vault,))


def test_home_containing_vault_refused(vault: Path) -> None:
    with pytest.raises(UnsafeHomeError):
        check_home_safe(vault.parent, (vault,))


def test_sibling_ok(vault: Path, tmp_path: Path) -> None:
    check_home_safe(tmp_path / "MY_BRAIN_home", (vault,))  # 이름이 비슷해도 밖이면 된다
    check_home_safe(tmp_path / "home", (vault,))


def _write_config(home: Path, body: str) -> None:
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.toml").write_text(body, encoding="utf-8")


def test_config_vault_checked(vault: Path) -> None:
    home = vault / "2. Study" / ".bw"
    _write_config(
        home,
        f'[vault]\npath = "{vault}"\n{TOML}',
    )
    with pytest.raises(UnsafeHomeError):
        load_config(home)


def test_config_extra_knowledge_roots(tmp_path: Path) -> None:
    kb = tmp_path / "kb"
    home = kb / ".bw"
    _write_config(home, f'[knowledge]\nroots = ["{kb}"]\n')
    with pytest.raises(UnsafeHomeError):
        load_config(home)


def test_env_home_checked(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = vault / "2. Study" / ".bw"
    _write_config(
        home,
        f'[vault]\npath = "{vault}"\n{TOML}',
    )
    monkeypatch.setenv("BRAINWARE_HOME", str(home))
    with pytest.raises(UnsafeHomeError):
        start()


def test_cli_override_vault_checked(vault: Path) -> None:
    with pytest.raises(UnsafeHomeError):
        start(vault / ".bw", vault)


def test_cli_refuses_before_any_work(
    vault: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    called: list[str] = []

    def fake_snapshot(*a: object, **k: object) -> None:
        called.append("x")

    monkeypatch.setattr(audit, "take_snapshot", fake_snapshot)
    home = vault / "2. Study" / ".bw"
    for action in ("snapshot", "compare"):
        code = main(["--home", str(home), "audit", action, "--vault", str(vault)])
        assert code == 3
    assert called == []
    assert not home.exists()
    assert "거부" in capsys.readouterr().err


def test_ok_start(vault: Path, tmp_path: Path) -> None:
    cfg = start(tmp_path / "home", vault)
    assert cfg.vault is not None and cfg.vault.path == vault
