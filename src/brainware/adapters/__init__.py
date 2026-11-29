"""어댑터: 도구마다 다른 형식을 핵심 모델(문서 · 부채 · 할 일)로 옮겨 준다 (AC-A1).

핵심(`core` · `graph` · `workflows` · `status`)은 도구 이름을 모른다. 새 도구를 붙이려면
여기에 어댑터 하나를 더한다. 원천은 모두 **읽기만** 한다.
그래프 · 사건처럼 위 층과 엮는 불러오기는 여기 두지 않는다 (`interfaces/load.py` ·
`status/events.load`, ADR-018).
"""

from __future__ import annotations

from pathlib import Path

from brainware.adapters import lanternspec, notion, obsidian
from brainware.core.model import Doc, Project

SOURCES = (obsidian.SOURCE, notion.SOURCE)  # 지식 저장소 이름 (화면에 "연결 전"을 보일 때)


def registered_projects(home: Path) -> list[Path]:
    """config.toml 의 [projects] paths."""
    import tomllib

    f = home / "config.toml"
    if not f.is_file():
        return []
    with f.open("rb") as fh:
        data = tomllib.load(fh)
    proj: object = data.get("projects")
    if not isinstance(proj, dict):
        return []
    pd: dict[str, object] = proj  # pyright: ignore[reportUnknownVariableType]
    paths = pd.get("paths", [])
    if not isinstance(paths, list):
        return []
    items: list[object] = paths  # pyright: ignore[reportUnknownVariableType]
    return [Path(str(p)).expanduser() for p in items]


def read_project(root: Path) -> Project:
    return lanternspec.read_project(root)


def load_docs(home: Path) -> list[Doc]:
    return obsidian.load(home) + notion.load(home)
