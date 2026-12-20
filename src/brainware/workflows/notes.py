"""노트 초안 → 사람 승인 → 새 노트.

- AI가 내민 초안은 `~/.brainware/notes.jsonl`에만 쌓인다. 볼트는 그대로다.
- 만들기는 사람이 고른 화면(`screen` 로컬 화면 · `app` 채팅 안 화면, 옛 기록의 `mcp` 승인 창 ·
  `terminal`)에서만 부른다. 사람의 버튼인지는 그 화면이 확인하고, 여기서는 초안이 아직 정해지지
  않았는지와 화면 이름을 본다.
- 사람은 저장 전에 제목 · 본문을 고치고 쓰기 폴더 아래 하위 폴더를 고를 수 있다 (`decide`).
  고친 것은 승인 줄에 남고, 만든 파일과 해시는 고친 본문이다. 만들지 못하면(같은 이름 등) 다시
  정할 수 있다.
- 초안은 남길 때 틀(템플릿 · 이웃 형식)에 맞추고, 추천 폴더 · 이웃 · 형식 · 고르기 값을 함께 남긴다.
  Obsidian 변수(날짜 · 시각 · 제목)는 저장할 때 채우고, 해시는 채운 뒤의 글로 매긴다.
- 실제로 파일을 만드는 곳은 `store.note_writer` 하나다. 만든 파일의 경로와 내용 해시를 남겨
  `audit compare`가 "승인받아 만든 파일"을 따로 셀 수 있게 한다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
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
from brainware.workflows.note_format import Shape, fill_vars, fit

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
    suggested: str = ""  # 추천한 하위 폴더 (비면 쓰기 폴더 바로 아래)
    neighbors: tuple[str, ...] = ()  # 추천 이유로 보인 이웃 노트 경로
    format: str = ""  # template · neighbors · 빈 값(형식 없음)
    format_n: int = 0  # 이웃 형식을 뽑은 이웃 노트 수
    template: str = ""  # 고른 템플릿 (화면에서 바꿨으면 바꾼 것)
    template_why: str = ""
    choices: dict[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])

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


def _list(v: Any) -> list[Any]:
    return list(v) if isinstance(v, list) else []  # pyright: ignore[reportUnknownArgumentType]


def _int(v: Any) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _choices(v: Any) -> dict[str, tuple[str, ...]]:
    """옛 줄 · 틀린 값은 빈 고르기 값으로 본다."""
    if not isinstance(v, dict):
        return {}
    items: dict[Any, Any] = v  # pyright: ignore[reportUnknownVariableType]
    return {str(k): tuple(str(x) for x in _list(xs)) for k, xs in items.items()}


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
                suggested=str(r.get("suggested", "")),
                neighbors=tuple(str(x) for x in _list(r.get("neighbors"))),
                format=str(r.get("format", "")),
                format_n=_int(r.get("format_n")),
                template=str(r.get("template", "")),
                template_why=str(r.get("template_why", "")),
                choices=_choices(r.get("choices")),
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
                d.template = str(r.get("template", d.template))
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
    *,
    shape: Shape | None = None,
    suggested: str = "",
    neighbors: tuple[str, ...] = (),
    template_why: str = "",
    choices: dict[str, tuple[str, ...]] | None = None,
) -> NoteDraft:
    """초안을 틀에 맞춰 기록에만 남긴다. 볼트에는 아무것도 쓰지 않는다.

    shape가 있으면 본문을 `note_format.fit`으로 맞추고 형식(template · neighbors)을 남긴다.
    추천 폴더 · 이웃 · 템플릿 이유 · 고르기 값은 화면이 다시 그리도록 함께 남긴다 (있을 때만).
    """
    file_name(title)
    if not body.strip():
        raise NoteError("노트 본문이 비어 있다")
    body = fit(body, shape).body
    more: dict[str, Any] = {}
    if suggested:
        more["suggested"] = suggested
    if neighbors:
        more["neighbors"] = list(neighbors)
    if shape is not None:
        more["format"] = shape.kind
        if shape.kind == "neighbors":
            more["format_n"] = shape.n
        if shape.name:
            more["template"] = shape.name
    if template_why.strip():
        more["template_why"] = template_why.strip()
    if choices:
        more["choices"] = {k: list(v) for k, v in choices.items() if v}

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
            **more,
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
    template: str | None = None,
    now: datetime | None = None,
) -> NoteDraft:
    """사람이 화면에서 저장을 눌렀을 때만 부른다. 고친 제목 · 본문 · 하위 폴더로 새 파일을 만든다.

    승인 줄에 고친 것(화면에서 바꾼 템플릿 포함)을 남기고, Obsidian 변수를 채운 글을 쓰기 관문으로
    만든다. 만든 줄의 해시는 채운 뒤의 글이다. 만들지 못하면(같은 이름 · 폴더 밖 · 설정 없음)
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
    if template is not None and template.strip() != d.template:
        extra["template"] = template.strip()
    _decide(home, nid, APPROVED, roots, **extra)
    text = fill_vars(new_body, new_title, now or datetime.now())
    try:
        create_note(vault, file_name(new_title), text, folder=sub)
    except NoteWriteError as e:
        store.append_record(
            home,
            LOG_REL,
            {"id": nid, "kind": REFUSED, "at": _now(), "path": rel, "reason": str(e)},
            roots,
        )
        raise NoteError(str(e)) from None
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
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
