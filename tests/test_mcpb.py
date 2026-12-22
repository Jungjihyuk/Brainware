"""Claude Desktop 묶음(.mcpb): 이름 · 설명 · 제작자 · 아이콘이 들어가고 서버와 어긋나지 않는다."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from PIL import Image

from brainware import __version__
from brainware.interfaces.mcp_server import TOOL_NAMES

ROOT = Path(__file__).parent.parent

SHORT_EN = (
    "Connects AI with your Second Brain so you can truly understand "
    "and keep up with what it builds."
)
SHORT_KO = "AI와 Second Brain을 연결해, AI가 만든 내용을 제대로 이해하며 따라가도록 돕습니다."


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_mcpb", ROOT / "scripts" / "build_mcpb.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bm = _load()


@pytest.fixture(scope="module")
def staged(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return bm.stage(tmp_path_factory.mktemp("mcpb") / "stage")


def _manifest(staged: Path) -> dict[str, Any]:
    return json.loads((staged / "manifest.json").read_text(encoding="utf-8"))


def test_manifest_shows_who_and_what(staged: Path) -> None:
    m = _manifest(staged)
    assert m["display_name"] == "Brainware Chat"
    assert m["name"] == "brainware"
    assert m["author"] == bm.author()  # pyproject의 제작자 이름만 (이메일 없음)
    assert set(m["author"]) == {"name"}
    assert m["description"] == SHORT_EN
    assert m["long_description"].startswith("AI works fast")
    assert m["server"]["type"] == "uv"
    assert (staged / m["server"]["entry_point"]).is_file()


def test_version_comes_from_pyproject(staged: Path) -> None:
    assert _manifest(staged)["version"] == bm.version() == __version__


def test_tools_match_the_server(staged: Path) -> None:
    assert [t["name"] for t in _manifest(staged)["tools"]] == list(TOOL_NAMES)


def test_korean_texts_are_bundled(staged: Path) -> None:
    m = _manifest(staged)
    pattern = m["localization"]["resources"]
    ko = json.loads((staged / pattern.replace("${locale}", "ko-KR")).read_text(encoding="utf-8"))
    assert ko["description"] == SHORT_KO
    assert "기존 노트는 절대 수정하지 않습니다." in ko["long_description"]
    assert "Chat 탭용" in ko["long_description"] and "`brainware`" in ko["long_description"]


def test_icons_are_square_pngs_of_each_size(staged: Path) -> None:
    m = _manifest(staged)
    with Image.open(staged / m["icon"]) as im:
        assert (im.format, im.size) == ("PNG", (512, 512))
    for icon in m["icons"]:
        side = int(icon["size"].split("x")[0])
        with Image.open(staged / icon["src"]) as im:
            assert (im.format, im.size) == ("PNG", (side, side))


def test_bundle_holds_no_tests_or_caches(staged: Path) -> None:
    names = {p.name for p in staged.rglob("*")}
    assert "tests" not in names
    assert not names & {".venv", "__pycache__", ".git", "docs"}
    assert (staged / "src" / "brainware" / "interfaces" / "web" / "dashboard.html").is_file()


def test_desktop_name_does_not_hide_the_claude_code_screen(staged: Path) -> None:
    """Desktop Code 탭은 Desktop 서버와 이름 열쇠가 같은 CLI 서버의 화면을 그리지 않는다."""
    m = _manifest(staged)
    assert not bm.clashes(m["display_name"])
    assert bm.desktop_key(m["display_name"]) == "brainware_chat"
    assert "Chat tab" in m["long_description"] and "`brainware`" in m["long_description"]
    for same in ("Brainware", "brainware", "BRAINWARE", "brainware-"):
        assert bm.clashes(same), same
    assert not bm.clashes("bw")
