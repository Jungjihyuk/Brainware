"""Brainware 코드에 원천(볼트 · Notion)을 쓰는 경로가 없다.

1. 실행 중 가로채기: 파일 쓰기 · 지우기 · 옮기기 호출을 모두 기록하고, 볼트 안 대상은 0회여야 한다
2. 정적 검사: 파일을 쓰는 호출은 `brainware/store` 에만 있다
3. Notion 관문: 쓰기 메서드 · 경로는 보내기 전에 거부한다
"""

from __future__ import annotations

import ast
import builtins
import io
import os
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from brainware import audit
from brainware.config import VaultConfig
from brainware.interfaces.cli import main
from brainware.secret import Secret
from brainware.sources import notion_http
from vault_defaults import ALLOW, DENY, NOTES, PRIVATE, PROJECTS

SRC = Path(__file__).resolve().parents[1] / "src" / "brainware"
WRITE_MODES = set("wax+")


class WriteSpy:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def under(self, root: Path) -> list[tuple[str, str]]:
        r = str(root.resolve())
        return [c for c in self.calls if c[1].startswith(r)]


def _abs(p: Any) -> str:
    try:
        return str(Path(os.fsdecode(p)).resolve())
    except TypeError:
        return repr(p)


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> Iterator[WriteSpy]:
    s = WriteSpy()
    real_open = builtins.open
    real_os_open = os.open

    def fake_open(file: Any, mode: str = "r", *a: Any, **k: Any) -> Any:
        if not isinstance(file, int) and WRITE_MODES & set(mode):
            s.calls.append((f"open:{mode}", _abs(file)))
        return real_open(file, mode, *a, **k)

    def fake_os_open(path: Any, flags: int, *a: Any, **k: Any) -> int:
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            s.calls.append(("os.open", _abs(path)))
        return real_os_open(path, flags, *a, **k)

    def wrap(name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
        def inner(*a: Any, **k: Any) -> Any:
            if a:
                s.calls.append((name, _abs(a[0])))
            return fn(*a, **k)

        return inner

    monkeypatch.setattr(builtins, "open", fake_open)
    monkeypatch.setattr(io, "open", fake_open)
    monkeypatch.setattr(os, "open", fake_os_open)
    for name in ("remove", "unlink", "rename", "replace", "rmdir", "mkdir", "makedirs",
                 "symlink", "truncate", "chmod"):  # fmt: skip
        monkeypatch.setattr(os, name, wrap(f"os.{name}", getattr(os, name)))
    for name in ("rmtree", "move", "copy", "copy2", "copyfile"):
        monkeypatch.setattr(shutil, name, wrap(f"shutil.{name}", getattr(shutil, name)))
    yield s


def make_vault(root: Path) -> VaultConfig:
    for rel in (f"{NOTES}/a.md", f"{PROJECTS}/b.md", f"{PRIVATE}/c.md"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n", encoding="utf-8")
    return VaultConfig(path=root, allow=ALLOW, deny=DENY)


def test_spy_detects_vault_write(tmp_path: Path, spy: WriteSpy) -> None:
    """가로채기가 실제로 잡는지 대조 실험."""
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "x.md").write_text("y", encoding="utf-8")
    (vault / "x.md").unlink()
    kinds = {c[0] for c in spy.under(vault)}
    assert any(k.startswith("open:w") for k in kinds)
    assert "os.unlink" in kinds


def test_no_vault_writes_during_operations(tmp_path: Path, spy: WriteSpy) -> None:
    vault = make_vault(tmp_path / "vault")
    home = tmp_path / "home"
    spy.calls.clear()

    scope = vault.scope()
    for rel in scope.iter_files():
        scope.read_bytes(rel)
    snap = audit.take_snapshot(vault)
    audit.save_snapshot(home, snap, (vault.path,))
    audit.compare(audit.load_snapshot(home), audit.take_snapshot(vault))
    assert main(["--home", str(home), "audit", "snapshot", "--vault", str(vault.path)]) == 0
    assert main(["--home", str(home), "audit", "compare", "--vault", str(vault.path)]) == 0

    assert spy.under(vault.path) == []
    assert spy.under(home), "기록 폴더에는 썼어야 한다 (가로채기 작동 확인)"


# ---- 정적 검사 ----

WRITE_ATTRS = {
    "write_text", "write_bytes", "unlink", "rename", "replace", "rmdir", "mkdir",
    "makedirs", "touch", "rmtree", "remove", "symlink_to", "hardlink_to", "chmod",
    "truncate", "move", "copy", "copy2", "copyfile",
}  # fmt: skip
NOTE_WRITER = SRC / "store" / "note_writer.py"
# Claude Code 설정 파일 쓰기: 사람이 승인한 Brainware 훅 줄만 (기록 폴더 밖의 유일한 예외)
CLAUDE_SETTINGS = SRC / "store" / "claude_settings.py"
ALLOWED_WRITERS = {SRC / "store" / "__init__.py", NOTE_WRITER, CLAUDE_SETTINGS}


def _write_calls(tree: ast.AST) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in WRITE_ATTRS:
            # 문자열의 .replace 는 쓰기가 아니다
            if f.attr == "replace" and isinstance(f.value, ast.Constant):
                continue
            found.append((node.lineno, f.attr))
        name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        if name == "open":
            modes = [a for a in node.args[1:2]] + [
                k.value for k in node.keywords if k.arg == "mode"
            ]
            for m in modes:
                if not (isinstance(m, ast.Constant) and isinstance(m.value, str)):
                    found.append((node.lineno, "open(mode=?)"))
                elif WRITE_MODES & set(m.value):
                    found.append((node.lineno, f"open({m.value})"))
    return found


def test_file_writes_only_in_store() -> None:
    offenders: list[str] = []
    for py in sorted(SRC.rglob("*.py")):
        if py in ALLOWED_WRITERS:
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"))
        offenders += [f"{py.relative_to(SRC)}:{ln} {what}" for ln, what in _write_calls(tree)]
    assert offenders == []


def test_store_refuses_outside_home(tmp_path: Path) -> None:
    from brainware import store
    from brainware.config import UnsafeHomeError

    with pytest.raises(UnsafeHomeError):
        store.save_record(tmp_path / "home", "../escape.txt", "x", ())


# ---- Notion 관문 ----

PAGE = "0123456789abcdef0123456789abcdef"


class FakeTransport:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> Any:
        self.sent.append((method, url))
        return {"ok": True}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"/v1/pages/{PAGE}"),
        ("GET", f"/v1/blocks/{PAGE}/children"),
        ("POST", "/v1/search"),
        ("POST", f"/v1/databases/{PAGE}/query"),
    ],
)
def test_notion_reads_allowed(method: str, path: str) -> None:
    t = FakeTransport()
    notion_http.request(method, path, Secret("fake-token"), {}, transport=t)
    assert t.sent == [(method, notion_http.API_BASE + path)]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PATCH", f"/v1/pages/{PAGE}"),
        ("PATCH", f"/v1/blocks/{PAGE}/children"),
        ("DELETE", f"/v1/blocks/{PAGE}"),
        ("POST", "/v1/pages"),
        ("POST", "/v1/databases"),
        ("POST", "/v1/comments"),
        ("PUT", f"/v1/pages/{PAGE}"),
        ("POST", f"/v1/databases/{PAGE}/query/../../pages"),
        ("GET", "https://evil.example/v1/pages"),
    ],
)
def test_notion_writes_refused(method: str, path: str) -> None:
    t = FakeTransport()
    with pytest.raises(notion_http.WriteRefusedError):
        notion_http.request(method, path, Secret("fake-token"), {}, transport=t)
    assert t.sent == []


def test_note_writer_only_creates_new_files() -> None:
    """볼트에 쓰는 곳은 note_writer 하나, 그 안에서도 새 파일 `os.open`(O_EXCL) 한 곳과
    쓰기 폴더 아래 하위 폴더 만들기 `os.mkdir` · 이번에 만든 빈 폴더 되돌리기 `rmdir`뿐이다."""
    tree = ast.parse(NOTE_WRITER.read_text(encoding="utf-8"))
    calls = _write_calls(tree)
    assert [what for _, what in calls] == ["mkdir", "open(mode=?)", "rmdir"]
    src = NOTE_WRITER.read_text(encoding="utf-8")
    assert "os.O_EXCL" in src and "os.O_CREAT" in src
    assert "O_TRUNC" not in src and "O_APPEND" not in src


# ---- 템플릿 폴더 읽기 가로채기 ----


def test_protected_reads_are_only_template_folder_and_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """보호할 폴더 · 숨김 폴더에서 읽는 것은 설정한 템플릿 폴더 바로 안 `.md`와
    `.obsidian/templates.json`뿐이다 (열기 · 나열 모두)."""
    from brainware.sources.templates import obsidian_template_folder, read_templates

    vault = make_vault(tmp_path / "vault")
    tpl = vault.path / PRIVATE / "Template"
    (tpl / "sub").mkdir(parents=True)
    (tpl / "노트.md").write_text("## A\n", encoding="utf-8")
    (tpl / "사용 가이드.md").write_text("g\n", encoding="utf-8")
    (tpl / "sub" / "깊은.md").write_text("x\n", encoding="utf-8")
    (tpl / "링크.md").symlink_to(vault.path / PRIVATE / "c.md")
    obs = vault.path / ".obsidian"
    obs.mkdir()
    (obs / "templates.json").write_text('{"folder": "x"}', encoding="utf-8")
    (obs / "app.json").write_text("{}", encoding="utf-8")
    vc = VaultConfig(vault.path, ALLOW, DENY, templates=f"{PRIVATE}/Template")

    seen: list[str] = []
    real_open = builtins.open
    real_scandir = os.scandir
    real_listdir = os.listdir

    def fake_open(file: Any, mode: str = "r", *a: Any, **k: Any) -> Any:
        if not isinstance(file, int):
            seen.append(_abs(file))
        return real_open(file, mode, *a, **k)

    def fake_scandir(path: Any = ".") -> Any:
        seen.append(_abs(path) + "/")
        return real_scandir(path)

    def fake_listdir(path: Any = ".") -> Any:
        seen.append(_abs(path) + "/")
        return real_listdir(path)  # pyright: ignore[reportUnknownVariableType]

    monkeypatch.setattr(builtins, "open", fake_open)
    monkeypatch.setattr(io, "open", fake_open)
    monkeypatch.setattr(os, "scandir", fake_scandir)
    monkeypatch.setattr(os, "listdir", fake_listdir)

    got = read_templates(vc.path, vc.templates)
    assert obsidian_template_folder(vc.path) == "x"
    for rel in vc.scope().iter_files():
        vc.scope().read_bytes(rel)

    assert [t.name for t in got.templates] == ["노트"]
    root = str(vault.path.resolve())
    protected = [
        s for s in seen
        if s.startswith(f"{root}/{PRIVATE}") or s.startswith(f"{root}/.")
        or any(s.startswith(f"{root}/{d}") for d in DENY)
    ]  # fmt: skip
    allowed = {
        str(tpl.resolve()) + "/",
        str((tpl / "노트.md").resolve()),
        str((tpl / "사용 가이드.md").resolve()),
        str((obs / "templates.json").resolve()),
    }
    assert protected, "가로채기가 작동해야 한다"
    assert set(protected) <= allowed
