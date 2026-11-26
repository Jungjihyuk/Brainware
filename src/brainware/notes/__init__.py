"""노트 초안 → 사람 승인 → 새 노트 (ADR-014, W-003).

- AI가 내민 초안은 `~/.brainware/notes.jsonl`에만 쌓인다. 볼트는 그대로다.
- 만들기는 사람이 승인한 화면(`mcp` 승인 창 · `terminal`)에서만 부른다. 승인 확인은 그 화면이 하고,
  여기서는 초안이 아직 기다리는 중인지와 화면 이름을 확인한다.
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
from brainware.store.note_writer import NoteWriteError, check_name, create_note

LOG_REL = "notes.jsonl"
PROPOSED, APPROVED, DECLINED, CREATED, REFUSED = (
    "proposed",
    "approved",
    "declined",
    "created",
    "refused",
)
SURFACES = ("mcp", "terminal")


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
    return out


def drafts(home: Path) -> dict[str, NoteDraft]:
    """초안 번호 → 지금 상태."""
    return _fold(store.read_lines(log_path(home)))


def pending(home: Path) -> list[NoteDraft]:
    return [d for d in drafts(home).values() if d.status == PROPOSED]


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
    """초안을 기록에만 남긴다 (AC-1). 볼트에는 아무것도 쓰지 않는다."""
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
    home: Path, nid: str, kind: str, roots: tuple[Path, ...], **extra: str
) -> dict[str, Any]:
    def build(rows: list[dict[str, Any]]) -> dict[str, Any]:
        d = _fold(rows).get(nid)
        if d is None:
            raise NoteError(f"초안이 없다: {nid}")
        if d.status != PROPOSED:
            raise NoteError(f"{nid}는 이미 정해졌다 ({d.status})")
        return {"id": nid, "kind": kind, "at": _now(), **extra}

    return store.append_record(home, LOG_REL, build, roots)


def decline(home: Path, nid: str, surface: str, roots: tuple[Path, ...], reason: str = "") -> None:
    """만들지 않기로 한다 (AC-3)."""
    _decide(home, nid, DECLINED, roots, surface=surface, reason=reason or "사람이 거절")


def approve_and_create(
    home: Path, vault: VaultConfig, nid: str, surface: str, roots: tuple[Path, ...]
) -> NoteDraft:
    """사람이 승인한 화면에서만 부른다. 승인을 남기고 쓰기 관문으로 새 파일을 만든다.

    만들지 못하면(같은 이름 · 폴더 밖 · 설정 없음) `refused`를 남기고 NoteError.
    """
    if surface not in SURFACES:
        raise NoteError(f"승인할 수 없는 화면: {surface!r}")
    d = drafts(home).get(nid)
    if d is None:
        raise NoteError(f"초안이 없다: {nid}")
    name = file_name(d.title)
    rel = f"{vault.write_dir}/{name}" if vault.write_dir else name
    _decide(home, nid, APPROVED, roots, surface=surface, path=rel)
    try:
        create_note(vault, name, d.body)
    except NoteWriteError as e:
        store.append_record(
            home,
            LOG_REL,
            {"id": nid, "kind": REFUSED, "at": _now(), "path": rel, "reason": str(e)},
            roots,
        )
        raise NoteError(str(e)) from None
    sha = hashlib.sha256(d.body.encode("utf-8")).hexdigest()
    store.append_record(
        home,
        LOG_REL,
        {"id": nid, "kind": CREATED, "at": _now(), "path": rel, "sha256": sha, "surface": surface},
        roots,
    )
    return drafts(home)[nid]
