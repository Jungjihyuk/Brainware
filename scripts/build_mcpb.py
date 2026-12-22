"""Claude Desktop에 설치하는 묶음(.mcpb)을 만든다 — `make mcpb`가 부른다.

책임:
    - `scripts/mcpb/`의 manifest · 한국어 설명 · 시작점과 `pyproject.toml` · `src/brainware`를
      한 폴더(`build/mcpb/`)에 모으기 (버전은 `pyproject.toml`에서 채운다)
    - `assets/`의 아이콘 원본으로 크기별 PNG 만들기
    - 공식 도구(`npx @anthropic-ai/mcpb`)로 검사하고 `dist/brainware-<버전>.mcpb`로 묶기
    - Desktop 이름이 Claude Code 등록 `brainware`와 같은 이름 열쇠가 되면 멈추기 (Desktop Code 탭이
      같은 열쇠의 CLI 서버 화면을 그리지 않는다 — ADR-028)

하지 않는 일:
    - 서명 · 배포 · Desktop에 설치하기 (사람이 파일을 연다)
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "scripts" / "mcpb"
ICON = ROOT / "assets" / "brainware_app_icon.jpg"
STAGE = ROOT / "build" / "mcpb"
DIST = ROOT / "dist"
ICON_SIZES = (16, 32, 48, 64, 128, 256, 512, 1024)
MAIN_ICON = 512  # Desktop이 권하는 크기
TOP_FILES = ("pyproject.toml", "uv.lock", "README.md", "LICENSE")
MCPB = ["npx", "-y", "@anthropic-ai/mcpb@2"]
CLAUDE_CODE_NAME = "brainware"  # Claude Code에 등록하는 서버 이름 (README)


def desktop_key(name: str) -> str:
    """Desktop이 서버 이름을 견주는 열쇠: 영숫자 · `_` · `-` 밖은 `_`, 소문자, `-`·`_` 묶음은 `_`"""
    return re.sub(r"[-_]+", "_", re.sub(r"[^a-zA-Z0-9_-]", "_", name).lower())


def clashes(display_name: str, cli_name: str = CLAUDE_CODE_NAME) -> bool:
    """Desktop 이름이 Claude Code 서버 이름과 같은 열쇠이거나 도구 이름 앞(`mcp__…__`)이 겹치나."""
    a, b = desktop_key(display_name), desktop_key(cli_name)
    pa, pb = f"mcp__{a}__", f"mcp__{b}__"
    return a == b or pa.startswith(pb) or pb.startswith(pa)


def _project() -> dict[str, Any]:
    with (ROOT / "pyproject.toml").open("rb") as f:
        return tomllib.load(f)["project"]


def version() -> str:
    """`pyproject.toml`의 버전."""
    return str(_project()["version"])


def author() -> dict[str, str]:
    """`pyproject.toml`의 첫 제작자 — 이름만 (이메일은 넣지 않는다)."""
    return {"name": str(_project()["authors"][0]["name"])}


def manifest() -> dict[str, Any]:
    """묶음에 넣을 manifest: 원본에 버전 · 제작자 · 아이콘 목록을 채운다."""
    m: dict[str, Any] = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
    if clashes(str(m["display_name"])):
        raise SystemExit(
            f"✖ Desktop 이름 {m['display_name']!r}이 Claude Code 등록 {CLAUDE_CODE_NAME!r}와 "
            "겹칩니다 "
            "— Code 탭에서 화면이 사라집니다 (ADR-028)"
        )
    m["version"] = version()
    m["author"] = author()
    m["icon"] = "icon.png"
    m["icons"] = [{"src": f"icons/icon-{s}.png", "size": f"{s}x{s}"} for s in ICON_SIZES]
    return m


def _icons(dest: Path) -> None:
    src = Image.open(ICON).convert("RGB")
    (dest / "icons").mkdir()
    for size in ICON_SIZES:
        lanczos = Image.Resampling.LANCZOS
        im = src if size == src.width else src.resize((size, size), lanczos)  # pyright: ignore[reportUnknownMemberType]
        im.save(dest / "icons" / f"icon-{size}.png", optimize=True)
    shutil.copyfile(dest / "icons" / f"icon-{MAIN_ICON}.png", dest / "icon.png")


def stage(dest: Path = STAGE) -> Path:
    """묶을 파일을 `dest`에 모은다 (있던 것은 지운다). 테스트 · 가상 환경 · 캐시는 넣지 않는다."""
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "src").mkdir(parents=True)
    for name in TOP_FILES:
        shutil.copyfile(ROOT / name, dest / name)
    shutil.copytree(
        ROOT / "src" / "brainware",
        dest / "src" / "brainware",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copyfile(SOURCE / "server.py", dest / "src" / "server.py")
    shutil.copytree(SOURCE / "mcpb-resources", dest / "mcpb-resources")
    _icons(dest)
    text = json.dumps(manifest(), ensure_ascii=False, indent=2) + "\n"
    (dest / "manifest.json").write_text(text, encoding="utf-8")
    return dest


def main() -> int:
    """모으고 → 검사하고 → 묶는다. 만든 파일 경로를 알린다."""
    if shutil.which("npx") is None:
        print("✖ npx가 없습니다 — Node.js를 설치한 뒤 다시 (묶음을 만들 때만 필요)")
        return 1
    dest = stage()
    out = DIST / f"brainware-{version()}.mcpb"
    DIST.mkdir(exist_ok=True)
    for step in (["validate", str(dest / "manifest.json")], ["pack", str(dest), str(out)]):
        if subprocess.run([*MCPB, *step]).returncode != 0:
            print(f"✖ mcpb {step[0]} 실패")
            return 1
    print(f"✔ {out.relative_to(ROOT)} — 열거나 Claude Desktop 설정 → 확장 프로그램에 끌어다 놓기")
    return 0


if __name__ == "__main__":
    sys.exit(main())
