"""노트 초안 → 사람 승인 → 새 노트.

- AI가 내민 초안은 `~/.brainware/notes.jsonl`에만 쌓인다. 볼트는 그대로다.
- 만들기는 사람이 고른 화면(`screen` 로컬 화면 · `app` 채팅 안 화면, 옛 기록의 `mcp` 승인 창 ·
  `terminal`)에서만 부른다. 사람의 버튼인지는 그 화면이 확인하고, 여기서는 초안이 아직 정해지지
  않았는지와 화면 이름을 본다.
- 사람은 저장 전에 제목 · 본문을 고치고 쓰기 폴더 아래 하위 폴더를 고를 수 있다 (`decide`).
  고친 것은 승인 줄에 남고, 만든 파일과 해시는 고친 본문이다. 만들지 못하면(같은 이름 등) 다시
  정할 수 있다.
- 실제로 파일을 만드는 곳은 `store.note_writer` 하나다. 만든 파일의 경로와 내용 해시를 남겨
  `audit compare`가 "승인받아 만든 파일"을 따로 셀 수 있게 한다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from brainware import store
from brainware.config import VaultConfig
from brainware.store.note_writer import (
    MAX_DEPTH,
    NoteWriteError,
    check_folder,
    check_name,
    create_note,
)

LOG_REL = "notes.jsonl"
PROPOSED, APPROVED, DECLINED, CREATED, REFUSED = (
    "proposed",
    "approved",
    "declined",
    "created",
    "refused",
)
SURFACES = ("screen", "app", "mcp", "terminal")
OPEN = (PROPOSED, REFUSED)  # 아직 정할 수 있는 상태 (만들지 못한 초안은 다시 정할 수 있다)


class NoteError(ValueError):
    """초안을 받거나 결정할 수 없다."""


@dataclass
class NoteDraft:
    id: str
    title: str
    body: str
    concept: str
    client: str
    at: str
    status: str = PROPOSED
    path: str = ""
    reason: str = ""
    surface: str = ""
    sha256: str = ""
    decided_at: str = ""
    folder: str = ""
    edited: bool = False

    @property
    def open(self) -> bool:
        """아직 저장 · 버리기를 정할 수 있나."""
        return self.status in OPEN


def log_path(home: Path) -> Path:
    return home / LOG_REL


def file_name(title: str) -> str:
    """제목 → 파일 이름 (`제목.md`). 폴더 구분 · 숨김 · 제어 문자가 있으면 NoteError."""
    try:
        return check_name(title.strip() + ".md")
    except NoteWriteError as e:
        raise NoteError(str(e)) from None


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _fold(rows: list[dict[str, Any]]) -> dict[str, NoteDraft]:
    out: dict[str, NoteDraft] = {}
    for r in rows:
        nid, kind = str(r.get("id", "")), str(r.get("kind", ""))
        if kind == PROPOSED:
            out[nid] = NoteDraft(
                id=nid,
                title=str(r.get("title", "")),
                body=str(r.get("body", "")),
                concept=str(r.get("concept", "")),
                client=str(r.get("client", "")),
                at=str(r.get("at", "")),
            )
        elif nid in out:
            d = out[nid]
            d.status, d.decided_at = kind, str(r.get("at", ""))
            d.path = str(r.get("path", d.path))
            d.reason = str(r.get("reason", d.reason))
            d.surface = str(r.get("surface", d.surface))
            d.sha256 = str(r.get("sha256", d.sha256))
            if kind == APPROVED:  # 사람이 고친 제목 · 본문 · 고른 하위 폴더
                d.title = str(r.get("title", d.title))
                d.body = str(r.get("body", d.body))
                d.folder = str(r.get("folder", ""))
                d.edited = d.edited or bool(r.get("edited", False))
    return out


def drafts(home: Path) -> dict[str, NoteDraft]:
    """초안 번호 → 지금 상태."""
    return _fold(store.read_lines(log_path(home)))


def pending(home: Path) -> list[NoteDraft]:
    return [d for d in drafts(home).values() if d.open]


def created(home: Path) -> list[NoteDraft]:
    return [d for d in drafts(home).values() if d.status == CREATED]


def propose(
    home: Path,
    title: str,
    body: str,
    roots: tuple[Path, ...],
    concept: str = "",
    client: str = "",
) -> NoteDraft:
    """초안을 기록에만 남긴다. 볼트에는 아무것도 쓰지 않는다."""
    file_name(title)
    if not body.strip():
        raise NoteError("노트 본문이 비어 있다")

    def build(rows: list[dict[str, Any]]) -> dict[str, Any]:
        n = sum(1 for r in rows if r.get("kind") == PROPOSED) + 1
        return {
            "id": f"N-{n:03d}",
            "kind": PROPOSED,
            "at": _now(),
            "title": title.strip(),
            "body": body,
            "concept": concept.strip(),
            "client": client,
        }

    row = store.append_record(home, LOG_REL, build, roots)
    return drafts(home)[str(row["id"])]


def _decide(
    home: Path, nid: str, kind: str, roots: tuple[Path, ...], **extra: Any
) -> dict[str, Any]:
    def build(rows: list[dict[str, Any]]) -> dict[str, Any]:
        d = _fold(rows).get(nid)
        if d is None:
            raise NoteError(f"초안이 없다: {nid}")
        if not d.open:
            raise NoteError(f"{nid}는 이미 정해졌다 ({d.status})")
        return {"id": nid, "kind": kind, "at": _now(), **extra}

    return store.append_record(home, LOG_REL, build, roots)


def decline(home: Path, nid: str, surface: str, roots: tuple[Path, ...], reason: str = "") -> None:
    """만들지 않기로 한다."""
    _decide(home, nid, DECLINED, roots, surface=surface, reason=reason or "사람이 거절")


def folders(vault: VaultConfig) -> list[str]:
    """쓰기 폴더 아래 하위 폴더 (두 단계까지). 숨김 · 링크 · 닫힌 범위는 뺀다. 읽기만 한다."""
    root = vault.write_root()
    if root is None or not root.is_dir():
        return []
    root = root.resolve()
    vault_r = vault.path.resolve()
    out: list[str] = []

    def walk(d: Path, rel: tuple[str, ...]) -> None:
        if len(rel) >= MAX_DEPTH:
            return
        for c in sorted(d.iterdir(), key=lambda p: p.name):
            if c.name.startswith(".") or c.is_symlink() or not c.is_dir():
                continue
            if vault.scope().is_denied(c.resolve().relative_to(vault_r)):
                continue
            out.append("/".join((*rel, c.name)))
            walk(c, (*rel, c.name))

    walk(root, ())
    return out


def where(vault: VaultConfig, title: str, folder: str = "") -> str:
    """저장될 볼트 기준 경로 (`쓰기폴더/하위/제목.md`). 이름 · 폴더가 안 되면 NoteError."""
    try:
        parts = check_folder(folder)
    except NoteWriteError as e:
        raise NoteError(str(e)) from None
    return "/".join(p for p in (vault.write_dir, *parts, file_name(title)) if p)


def decide(
    home: Path,
    vault: VaultConfig,
    nid: str,
    surface: str,
    roots: tuple[Path, ...],
    *,
    title: str | None = None,
    body: str | None = None,
    folder: str = "",
) -> NoteDraft:
    """사람이 화면에서 저장을 눌렀을 때만 부른다. 고친 제목 · 본문 · 하위 폴더로 새 파일을 만든다.

    승인 줄에 고친 것을 남기고 쓰기 관문으로 만든다. 만들지 못하면(같은 이름 · 폴더 밖 · 설정 없음)
    `refused`를 남기고 NoteError — 초안은 다시 정할 수 있다.
    """
    if surface not in SURFACES:
        raise NoteError(f"승인할 수 없는 화면: {surface!r}")
    d = drafts(home).get(nid)
    if d is None:
        raise NoteError(f"초안이 없다: {nid}")
    if not d.open:
        raise NoteError(f"{nid}는 이미 정해졌다 ({d.status})")
    new_title = d.title if title is None else title.strip()
    new_body = d.body if body is None else body
    if not new_body.strip():
        raise NoteError("노트 본문이 비어 있다")
    rel = where(vault, new_title, folder)
    sub = "/".join(check_folder(folder))
    extra: dict[str, Any] = {"surface": surface, "path": rel}
    if sub:
        extra["folder"] = sub
    if (new_title, new_body) != (d.title, d.body):
        extra |= {"edited": True, "title": new_title, "body": new_body}
    _decide(home, nid, APPROVED, roots, **extra)
    try:
        create_note(vault, file_name(new_title), new_body, folder=sub)
    except NoteWriteError as e:
        store.append_record(
            home,
            LOG_REL,
            {"id": nid, "kind": REFUSED, "at": _now(), "path": rel, "reason": str(e)},
            roots,
        )
        raise NoteError(str(e)) from None
    sha = hashlib.sha256(new_body.encode("utf-8")).hexdigest()
    store.append_record(
        home,
        LOG_REL,
        {"id": nid, "kind": CREATED, "at": _now(), "path": rel, "sha256": sha, "surface": surface},
        roots,
    )
    return drafts(home)[nid]


def approve_and_create(
    home: Path, vault: VaultConfig, nid: str, surface: str, roots: tuple[Path, ...]
) -> NoteDraft:
    """고치지 않고 쓰기 폴더 바로 안에 만든다 (`decide`의 짧은 꼴)."""
    return decide(home, vault, nid, surface, roots)
