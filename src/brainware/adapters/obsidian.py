"""Obsidian 어댑터: 색인한 노트 → 핵심 `Doc`."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from brainware.core.model import Doc, Event
from brainware.index import load as load_index
from brainware.sources.obsidian import Note

SOURCE = "Obsidian"


def area(path: str) -> str:
    """분야 이름: 볼트의 맨 위 두 폴더."""
    parts = path.split("/")
    return "/".join(parts[:2]) if len(parts) > 2 else parts[0]


def doc(path: str, n: Note, sha256: str = "") -> Doc:
    is_moc = n.meta.get("type", "").casefold() == "moc" or "moc" in n.title.casefold()
    return Doc(
        ref=path,
        title=n.title,
        source=SOURCE,
        area=area(path),
        aliases=list(n.aliases),
        links=list(n.links),
        tags=list(n.tags),
        terms=list(n.terms),
        headings=list(n.headings),
        is_moc=is_moc,
        sha256=sha256,
    )


def docs(notes: dict[str, Note]) -> list[Doc]:
    return [doc(p, n) for p, n in notes.items()]


def load(home: Path) -> list[Doc]:
    raw = load_index(home)
    return [
        doc(k, Note.from_dict(v["note"]), str(v.get("sha256", "")))
        for k, v in raw.get("entries", {}).items()
    ]


def born_events(home: Path, docs: list[Doc]) -> list[Event]:
    """노트가 볼트에 생긴 시각 (파일 정보만 본다, 내용은 읽지 않는다 · 닫힌 범위는 열지 않는다)."""
    from brainware.config import load_config
    from brainware.status.events import DOC_BORN, PLACED

    vault = load_config(home).vault
    if vault is None:
        return []
    scope = vault.scope()
    out: list[Event] = []
    for d in docs:
        try:
            st = scope.stat(d.ref)
        except (OSError, PermissionError):
            continue
        born = getattr(st, "st_birthtime", None)  # macOS · BSD만 안다. 모르면 사건을 만들지 않는다
        if born is None:
            continue
        at = datetime.fromtimestamp(born)
        out.append(Event(at, DOC_BORN, "", d.title, dst=d.ref, why=area(d.ref), refs=[d.ref]))
        # 지금 자리에 놓인 때(ctime): 옮기거나 고쳐도 바뀐다. 같은 제목의 초안이 있을 때만 쓰인다
        placed = datetime.fromtimestamp(st.st_ctime)
        out.append(Event(placed, PLACED, "", d.title, dst=d.ref, refs=[d.ref]))
    return out


def text(home: Path, ref: str) -> str:
    """노트 하나의 본문 (복습할 때만, 읽기 모드 · `Scope`를 거쳐). 못 읽으면 빈 글."""
    from brainware.config import load_config

    vault = load_config(home).vault
    if vault is None:
        return ""
    try:
        return vault.scope().read_bytes(ref).decode("utf-8", errors="replace")
    except (OSError, PermissionError):
        return ""
