"""변경 감사(지문) 도구 · 기록 폴더 거부 테스트 (가짜 볼트, 네트워크 없음)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from brainware import audit
from brainware.config import UnsafeHomeError, VaultConfig, check_home_safe
from brainware.interfaces.cli import main
from vault_defaults import ALLOW, DENY, DIARY, NOTES, PRIVATE, PROJECTS


def make_vault(root: Path) -> VaultConfig:
    files = {
        f"{NOTES}/LangGraph/LangGraph MOC.md": "# LangGraph\n[[Checkpoint]]\n",
        f"{NOTES}/LangGraph/Checkpoint.md": "# Checkpoint\n",
        f"{PROJECTS}/LanternSpec/정의서.md": "# 정의서\n",
        f"{PRIVATE}/secret.md": "work secret\n",
        f"{DIARY}/diary.md": "diary\n",
        "0. Inbox/note.md": "inbox\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return VaultConfig(path=root, allow=ALLOW, deny=DENY)


def test_snapshot_only_open_scope(tmp_path: Path) -> None:
    vault = make_vault(tmp_path / "vault")
    snap = audit.take_snapshot(vault)
    keys = set(snap["vault"]["files"])
    assert keys == {
        f"{NOTES}/LangGraph/LangGraph MOC.md",
        f"{NOTES}/LangGraph/Checkpoint.md",
        f"{PROJECTS}/LanternSpec/정의서.md",
    }
    assert not any(PRIVATE in k or "Life Canvas" in k for k in keys)


def test_compare_detects_no_change(tmp_path: Path) -> None:
    vault = make_vault(tmp_path / "vault")
    before = audit.take_snapshot(vault)
    after = audit.take_snapshot(vault)
    res = audit.compare(before, after)
    assert res.change_count == 0
    assert res.verdict == "변경 0"


def test_compare_detects_add_remove_change(tmp_path: Path) -> None:
    vault = make_vault(tmp_path / "vault")
    before = audit.take_snapshot(vault)
    (vault.path / f"{NOTES}/LangGraph/Checkpoint.md").write_text("# changed\n", encoding="utf-8")
    (vault.path / f"{PROJECTS}/LanternSpec/정의서.md").unlink()
    (vault.path / f"{NOTES}/new.md").write_text("new\n", encoding="utf-8")
    # 닫힌 범위의 변경은 지문에 나오지 않는다 (열지 않으므로)
    (vault.path / f"{PRIVATE}/secret.md").write_text("changed\n", encoding="utf-8")
    res = audit.compare(before, audit.take_snapshot(vault))
    assert res.added == [f"{NOTES}/new.md"]
    assert res.removed == [f"{PROJECTS}/LanternSpec/정의서.md"]
    assert res.changed == [f"{NOTES}/LangGraph/Checkpoint.md"]
    assert res.verdict.startswith("변경 3")


def test_compare_notion_last_edited(tmp_path: Path) -> None:
    vault = make_vault(tmp_path / "vault")
    before = audit.take_snapshot(vault, {"p1": "2026-01-01T00:00:00Z", "p2": "x"})
    after = audit.take_snapshot(vault, {"p1": "2026-01-02T00:00:00Z", "p2": "x"})
    res = audit.compare(before, after)
    assert res.notion_checked
    assert res.notion_changed == ["p1"]


def test_commit_change_needs_human(tmp_path: Path) -> None:
    root = tmp_path / "vault"
    vault = make_vault(root)
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "a"], check=True)
    before = audit.take_snapshot(vault)
    assert before["vault"]["commit"]
    subprocess.run([*git, "commit", "-qm", "b", "--allow-empty"], check=True)
    res = audit.compare(before, audit.take_snapshot(vault))
    assert not res.commit_same
    assert res.verdict.startswith("사람 확인 필요")


def test_snapshot_does_not_write_into_vault(tmp_path: Path) -> None:
    vault = make_vault(tmp_path / "vault")
    before = sorted(p for p in vault.path.rglob("*"))
    home = tmp_path / "home"
    audit.save_snapshot(home, audit.take_snapshot(vault), (vault.path,))
    assert sorted(p for p in vault.path.rglob("*")) == before
    assert (home / "audit" / "snapshot.json").is_file()


@pytest.mark.parametrize("inside", ["", NOTES, f"{PRIVATE}/x"])
def test_home_inside_vault_refused(tmp_path: Path, inside: str) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    with pytest.raises(UnsafeHomeError):
        check_home_safe(vault / inside, (vault,))


def test_home_outside_vault_ok(tmp_path: Path) -> None:
    (tmp_path / "vault").mkdir()
    check_home_safe(tmp_path / "home", (tmp_path / "vault",))


def test_cli_snapshot_compare(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    vault = make_vault(tmp_path / "vault")
    home = str(tmp_path / "home")
    assert main(["--home", home, "audit", "snapshot", "--vault", str(vault.path)]) == 0
    assert main(["--home", home, "audit", "compare", "--vault", str(vault.path)]) == 0
    assert "판정: 변경 0" in capsys.readouterr().out


def test_cli_refuses_home_in_vault(tmp_path: Path) -> None:
    vault = make_vault(tmp_path / "vault")
    home = vault.path / NOTES / ".brainware"
    code = main(["--home", str(home), "audit", "snapshot", "--vault", str(vault.path)])
    assert code == 3
    assert not home.exists()
