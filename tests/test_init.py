"""W-008: 처음 쓰는 사람의 설정 — 안내 한 줄 · 설정 글 · 최상위 폴더 목록 · `brainware init`."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware.config import (
    DEFAULT_ALLOW,
    DEFAULT_DENY,
    VaultConfig,
    load_config,
    render,
    setup_problem,
)
from brainware.sources.readonly import top_folders

SRC = Path(__file__).parent.parent / "src" / "brainware"
PERSONAL = ("2. Study", "3. Projects", "4. Work", "1. Life Canvas")


def _vault(tmp_path: Path) -> Path:
    v = tmp_path / "vault"
    for d in ("Notes", "Projects", "Private", ".obsidian", ".trash"):
        (v / d).mkdir(parents=True)
    (v / "Notes" / "a.md").write_text("# A\n", encoding="utf-8")
    (v / "loose.md").write_text("# 맨 위 파일\n", encoding="utf-8")
    (v / "link").symlink_to(v / "Notes")
    return v


def test_setup_problem_says_what_is_missing(tmp_path: Path) -> None:
    """AC-1 · AC-7: 설정 없음 · 볼트 없음 · 읽을 폴더 없음을 한 줄로, 다 있으면 빈 글."""
    home = tmp_path / "home"
    home.mkdir()
    assert "설정이 없다" in setup_problem(home) and "brainware init" in setup_problem(home)
    (home / "config.toml").write_text("[projects]\npaths = []\n", encoding="utf-8")
    assert "볼트 경로가 없다" in setup_problem(home)
    (home / "config.toml").write_text(f'[vault]\npath = "{tmp_path}"\n', encoding="utf-8")
    assert "읽을 폴더가 없어" in setup_problem(home)
    (home / "config.toml").write_text("[vault\n", encoding="utf-8")
    assert "읽지 못했다" in setup_problem(home)
    (home / "config.toml").write_text(
        f'[vault]\npath = "{tmp_path}"\nallow = ["Notes"]\n', encoding="utf-8"
    )
    assert setup_problem(home) == ""


def test_render_round_trips_through_load(tmp_path: Path) -> None:
    """설정 글을 다시 읽으면 같은 값이다 (따옴표 · 한글 · 띄어쓰기 포함)."""
    v = _vault(tmp_path)
    vc = VaultConfig(v, ("Notes", '이름 "따옴표"'), ("Private",), write_dir="Notes/새 노트")
    home = tmp_path / "home"
    home.mkdir()
    text = render(vc, projects=[str(tmp_path / "p q")], knowledge=[])
    (home / "config.toml").write_text(text, encoding="utf-8")
    got = load_config(home)
    assert got.vault == vc
    assert "[knowledge]" not in text and 'paths = ["' in text


def test_top_folders_lists_names_only(tmp_path: Path) -> None:
    """AC-2: 최상위 폴더 이름만, 숨김 · 링크 · 파일은 빠진다."""
    assert top_folders(_vault(tmp_path)) == ["Notes", "Private", "Projects"]


def test_no_personal_folder_defaults() -> None:
    """AC-8: 코드에 지혁 님 볼트의 폴더 이름이 기본값 · 예시로 남아 있지 않다."""
    assert DEFAULT_ALLOW == () and DEFAULT_DENY == ()
    text = "\n".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.py"))
    assert not [name for name in PERSONAL if name in text]


def _script(*answers: str) -> tuple[list[str], object]:
    """정해 둔 답을 차례로 내는 input, 그리고 화면에 나온 글."""
    said: list[str] = []
    it = iter(answers)

    def ask(prompt: str) -> str:
        said.append(prompt)
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None

    return said, ask


def _files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_init_builds_config_from_answers(tmp_path: Path) -> None:
    """AC-2 · 3 · 4 · 6: 틀린 경로는 다시 묻고, 고른 대로 설정을 쓰고, 볼트는 그대로."""
    from brainware.interfaces import init

    v = _vault(tmp_path)
    before = _files(v)
    home = tmp_path / "home"
    out: list[str] = []
    _, ask = _script(str(tmp_path / "없음"), str(v / "loose.md"), str(v), "9", "1,3", "", "")
    assert init.run(home, ask, out.append) == 0  # type: ignore[arg-type]
    text = "\n".join(out)
    assert text.count("폴더가 아니다") == 2
    assert "  1. Notes\n  2. Private\n  3. Projects" in text and ".obsidian" not in text
    assert "읽을 폴더를 하나 이상" in text  # 9는 목록에 없다
    got = load_config(home)
    assert got.vault == VaultConfig(v.resolve(), ("Notes", "Projects"), ())
    assert "write_dir" not in (home / "config.toml").read_text(encoding="utf-8")
    assert "brainware index" in text
    assert _files(v) == before


def test_init_stops_without_writing(tmp_path: Path) -> None:
    """AC-4: 중간에 멈추면 설정 파일이 생기지 않는다."""
    from brainware.interfaces import init

    home = tmp_path / "home"
    _, ask = _script(str(tmp_path / "없음"))
    assert init.run(home, ask, lambda _: None) == 1  # type: ignore[arg-type]
    assert not (home / "config.toml").exists()


def test_init_keeps_existing_config_on_no(tmp_path: Path) -> None:
    """AC-5: 설정이 있으면 보여 주고, 아니요면 한 글자도 바꾸지 않는다."""
    from brainware.interfaces import init

    home = tmp_path / "home"
    home.mkdir()
    old = f'[vault]\npath = "{tmp_path}"\nallow = ["Notes"]\n'
    (home / "config.toml").write_text(old, encoding="utf-8")
    out: list[str] = []
    _, ask = _script("")
    assert init.run(home, ask, out.append) == 0  # type: ignore[arg-type]
    assert old.strip() in "\n".join(out) and "그대로 둔다" in "\n".join(out)
    assert (home / "config.toml").read_text(encoding="utf-8") == old


def test_init_overwrite_keeps_projects_and_checks_scope(tmp_path: Path) -> None:
    """다시 만들면 [projects]는 옮긴다. 겹치는 읽을 · 닫을 폴더와 닫힌 쓰기 폴더는 다시 묻는다."""
    from brainware.interfaces import init

    v = _vault(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{v}"\nallow = ["Notes"]\n\n[projects]\npaths = ["/p"]\n',
        encoding="utf-8",
    )
    out: list[str] = []
    _, ask = _script("y", str(v), "1", "1", "1,3", "2", "Private/x", "Notes/새 노트")
    assert init.run(home, ask, out.append) == 0  # type: ignore[arg-type]
    text = "\n".join(out)
    assert "겹친다" in text and "닫힌 범위" in text and "아직 없다" in text
    got = load_config(home)
    assert got.vault == VaultConfig(
        v.resolve(), ("Notes", "Projects"), ("Private",), "Notes/새 노트"
    )
    assert 'paths = ["/p"]' in (home / "config.toml").read_text(encoding="utf-8")
    assert not (v / "Notes" / "새 노트").exists()  # 볼트에 만들지 않는다


def test_init_refuses_home_inside_vault(tmp_path: Path, monkeypatch: object) -> None:
    """기록 폴더가 볼트 안이면 지금처럼 거부한다 (명령은 3으로 끝난다)."""
    import builtins

    import pytest

    from brainware.interfaces.cli import main

    v = _vault(tmp_path)
    _, ask = _script(str(v), "1", "", "")
    mp = pytest.MonkeyPatch()
    mp.setattr(builtins, "input", ask)
    try:
        assert main(["--home", str(v / "Notes" / ".bw"), "init"]) == 3
    finally:
        mp.undo()
    assert not (v / "Notes" / ".bw").exists()


def test_index_refuses_without_read_folders(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-7: 읽을 폴더가 없으면 색인하지 않고 init을 안내한다."""
    from brainware.interfaces.cli import main

    v = _vault(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(f'[vault]\npath = "{v}"\n', encoding="utf-8")
    assert main(["--home", str(home), "index"]) == 4
    out = capsys.readouterr().out
    assert "읽을 폴더가 없어" in out and "brainware init" in out
    assert not (home / "index").exists()


def _mcp_texts(home: Path) -> dict[str, str]:
    import asyncio

    from mcp import Client

    from brainware.interfaces.mcp_server import build_server

    calls = {
        "brain_map": {},
        "checkpoint": {},
        "review": {"concept": "A"},
        "grade": {},
        "document": {"title": "t", "body": "b"},
    }

    async def go() -> dict[str, str]:
        out: dict[str, str] = {}
        async with Client(build_server(home)) as c:
            for name, args in calls.items():
                res = await c.call_tool(name, args)
                out[name] = "\n".join(getattr(x, "text", "") for x in res.content)
        return out

    return asyncio.run(go())


def test_mcp_tools_point_to_init_without_config(tmp_path: Path) -> None:
    """AC-1: 설정이 없으면 다섯 도구 모두 첫 줄에 init 안내만, 빈 지도 · 상황판은 없다."""
    home = tmp_path / "home"
    home.mkdir()
    for name, text in _mcp_texts(home).items():
        first = text.splitlines()[0]
        assert first.startswith("⚙ 설정이 없다") and "brainware init" in first, name
        assert "지도: 개념" not in text and "오늘 할 것" not in text, name
    assert not (home / "board.html").exists() and not (home / "notes.jsonl").exists()


def test_mcp_brain_map_without_read_folders(tmp_path: Path) -> None:
    """AC-7: 볼트는 있고 읽을 폴더가 없으면 읽지 않고 그렇다고 알린다."""
    v = _vault(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(f'[vault]\npath = "{v}"\n', encoding="utf-8")
    assert _mcp_texts(home)["brain_map"].startswith("⚙ 읽을 폴더가 없어")


def test_readme_install_starts_with_init() -> None:
    """AC-8: README 설치 절은 `brainware init`으로 시작하고, 개인 폴더 이름 예시가 없다."""
    readme = (SRC.parent.parent / "README.md").read_text(encoding="utf-8")
    install = readme.split("## 설치", 1)[1].split("\n## ", 1)[0]
    assert install.index("brainware init") < install.index("brainware index")
    assert not [name for name in PERSONAL if name in install]
    assert "| 닫힌 폴더 | 설정에서 닫은 폴더" in readme
