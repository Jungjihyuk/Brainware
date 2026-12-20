"""사람이 허락한 템플릿 폴더 읽기. 이 모듈에는 쓰는 함수가 없다.

설정 `[vault] templates`에 사람이 적은 폴더 하나만, 보호할 폴더 안이어도 **바로 안의 `.md`**만
읽기 모드로 연다. 하위 폴더 · 링크(폴더 · 파일)는 따라가지 않고, 실제 위치가 그 폴더 안인지
다시 본다. `Scope`는 넓히지 않는다 — 보호할 폴더의 다른 곳은 그대로 닫혀 있다.

Obsidian 설정은 `.obsidian/templates.json` 파일 하나만 읽는다 (템플릿 폴더 후보를 찾으려고).
"""

from __future__ import annotations

import json
import os
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from brainware.sources.readonly import ScopeError, check_rel

MAX_BYTES = 64 * 1024  # 파일 하나의 크기 상한
MAX_FILES = 30  # 템플릿 · 가이드를 합친 파일 수 상한
GUIDE_WORDS = ("가이드", "guide", "사용법", "readme")
OBSIDIAN_SETTINGS = (".obsidian", "templates.json")


@dataclass(frozen=True)
class Template:
    """템플릿(또는 사용 가이드) 파일 하나 — 이름은 확장자를 뺀 파일 이름."""

    name: str
    text: str


@dataclass(frozen=True)
class TemplateSet:
    """템플릿 폴더에서 읽은 것: 템플릿 후보와 사용 가이드 (둘 다 이름순)."""

    folder: str
    templates: tuple[Template, ...] = ()
    guides: tuple[Template, ...] = ()

    def find(self, name: str) -> Template | None:
        """이름(확장자 없이, 대소문자 무시)으로 템플릿을 찾는다. 없으면 None."""
        key = name.strip().removesuffix(".md").casefold()
        return next((t for t in self.templates if t.name.casefold() == key), None)


def is_guide(name: str) -> bool:
    """파일 이름에 가이드 · guide · 사용법 · README가 들면 사용 가이드다."""
    low = name.casefold()
    return any(w in low for w in GUIDE_WORDS)


def _real_folder(vault: Path, rel: str) -> Path | None:
    """설정한 폴더의 실제 위치. 링크가 끼어 있거나 볼트 밖 · 폴더가 아니면 None."""
    parts = check_rel(rel)
    if any(x.startswith(".") for x in parts):
        return None
    root_r = vault.resolve()
    folder = vault / rel
    try:
        real = folder.resolve(strict=True)
        real_rel = real.relative_to(root_r)
    except (OSError, ValueError):
        return None

    # 경로에 링크가 하나라도 있으면 실제 위치의 이름이 적은 이름과 달라진다
    def norm(xs: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(unicodedata.normalize("NFC", x).casefold() for x in xs)

    if norm(real_rel.parts) != norm(parts) or not real.is_dir():
        return None
    return real


def _read_small(path: Path) -> str | None:
    """링크가 아닌 보통 파일을 64KB까지 읽는다. 넘거나 읽지 못하면 None."""
    try:
        with path.open("rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError:
        return None
    if len(data) > MAX_BYTES:
        return None
    return data.decode("utf-8", errors="replace")


def read_templates(vault: Path, rel: str) -> TemplateSet:
    """템플릿 폴더 바로 안의 `.md`를 읽어 템플릿과 사용 가이드로 나눈다.

    Args:
        vault: 볼트 뿌리.
        rel: 볼트 기준 템플릿 폴더 (설정 `[vault] templates`).

    Returns:
        이름순 템플릿 · 가이드. 폴더가 없거나 안전하지 않으면 빈 묶음.
    """
    try:
        real = _real_folder(vault, rel)
    except ScopeError:
        real = None
    if real is None:
        return TemplateSet(folder=rel)
    names: list[str] = []
    with os.scandir(real) as it:
        for e in it:
            if e.name.startswith(".") or not e.name.casefold().endswith(".md"):
                continue
            if e.is_symlink() or not e.is_file(follow_symlinks=False):
                continue
            names.append(e.name)
    templates: list[Template] = []
    guides: list[Template] = []
    for name in sorted(names)[:MAX_FILES]:
        p = real / name
        if p.resolve().parent != real:
            continue
        text = _read_small(p)
        if text is None:
            continue
        item = Template(name=name[: -len(".md")], text=text)
        (guides if is_guide(item.name) else templates).append(item)
    return TemplateSet(folder=rel, templates=tuple(templates), guides=tuple(guides))


def obsidian_template_folder(vault: Path) -> str:
    """`.obsidian/templates.json`의 템플릿 폴더 (볼트 기준). 없거나 읽지 못하면 빈 글.

    이 파일 하나만 연다 — `.obsidian`의 다른 파일은 보지 않는다. 링크면 열지 않는다.
    """
    folder = vault / OBSIDIAN_SETTINGS[0]
    path = folder / OBSIDIAN_SETTINGS[1]
    if folder.is_symlink() or path.is_symlink() or not path.is_file():
        return ""
    text = _read_small(path)
    if text is None:
        return ""
    try:
        data = json.loads(text)
    except ValueError:
        return ""
    value = data.get("folder") if isinstance(data, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if not isinstance(value, str):
        return ""
    return value.strip().strip("/")


NAME_WORDS = ("template", "템플릿")
NAME_DEPTH = 3  # 이름으로 찾을 때 볼트 아래 몇 단계까지 볼까


def _named_folders(vault: Path) -> list[str]:
    """이름에 Template · 템플릿이 든 폴더 (세 단계까지, 폴더 이름만, 숨김 · 링크 제외)."""
    found: list[str] = []
    level = [vault]
    for _ in range(NAME_DEPTH):
        nxt: list[Path] = []
        for d in level:
            try:
                with os.scandir(d) as it:
                    subs = [
                        e
                        for e in it
                        if not e.name.startswith(".")
                        and not e.is_symlink()
                        and e.is_dir(follow_symlinks=False)
                    ]
            except OSError:
                continue
            for e in subs:
                p = Path(e.path)
                name = unicodedata.normalize("NFC", e.name).casefold()
                if any(w in name for w in NAME_WORDS):
                    found.append(unicodedata.normalize("NFC", p.relative_to(vault).as_posix()))
                nxt.append(p)
        level = nxt
    return sorted(found)


def template_folder_candidates(vault: Path) -> list[str]:
    """`brainware init`이 보여 줄 템플릿 폴더 후보 (볼트 기준, 이름순). 파일은 열지 않는다.

    `.obsidian/templates.json`의 폴더가 볼트에 있으면 그것 하나, 없으면 이름에
    Template · 템플릿이 든 폴더 (세 단계까지). 템플릿 파일은 읽지 않는다.
    """
    rel = obsidian_template_folder(vault)
    if rel:
        try:
            if _real_folder(vault, rel) is not None:
                return [unicodedata.normalize("NFC", rel)]
        except ScopeError:
            pass
    return _named_folders(vault)
