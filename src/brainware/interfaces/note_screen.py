"""노트 초안 확인 화면의 데이터와 결정 — 로컬 화면 · 채팅 안 화면이 함께 쓴다.

- `view`: 화면에 줄 초안 데이터 (제목 · 본문 · 상태 · 쓰기 폴더 · 하위 폴더 목록, 추천 위치와
  이유 · 형식 · 템플릿 이름 목록 · 속성 고르기 값).
- `act`: 화면에서 사람이 누른 저장 · 버리기를 `workflows.notes`로 넘기고 결과 종류를 돌려준다.
  템플릿 바꾸기(`action: template`)는 새 틀로 다시 만든 본문만 돌려준다 (기록하지 않는다).
  사람의 버튼인지는 부르는 쪽(로컬 화면의 열쇠 · 채팅 안의 일회용 표)이 이미 확인했다.
- `open_local`: 이 프로세스 안에서 로컬 화면을 한 번 켜 두고, 그 초안의 주소를 브라우저로 연다.
  열쇠는 브라우저에 넘기는 주소에만 있고, 돌려주는 주소에는 없다.
"""

from __future__ import annotations

import json
import threading
import webbrowser
from importlib import resources
from pathlib import Path, PurePosixPath
from typing import Any

from brainware.config import VaultConfig
from brainware.sources.templates import read_templates
from brainware.workflows import notes
from brainware.workflows.note_format import rebuild

DATA_MARK = "/*__NOTE_DATA__*/null"
TAKEN = "같은 이름"


def template() -> str:
    """화면 파일 (데이터 자리 그대로)."""
    return resources.files("brainware.interfaces.web").joinpath("note.html").read_text("utf-8")


def page(data: dict[str, Any] | None) -> str:
    """데이터를 넣은 화면. `</`를 끊어 데이터가 스크립트를 닫지 못하게 한다."""
    raw = "<\\/".join(json.dumps(data, ensure_ascii=False).split("</"))
    head, _, tail = template().partition(DATA_MARK)
    return head + raw + tail


def view(vault: VaultConfig | None, d: notes.NoteDraft) -> dict[str, Any]:
    """화면에 줄 초안 하나."""
    return {
        "id": d.id,
        "title": d.title,
        "body": d.body,
        "concept": d.concept,
        "client": d.client,
        "at": d.at,
        "status": d.status,
        "path": d.path,
        "folder": d.folder,
        "reason": d.reason,
        "write_dir": vault.write_dir if vault else "",
        "folders": notes.folders(vault) if vault and vault.write_dir and d.open else [],
        "suggested": d.suggested,
        "neighbors": [{"path": p, "title": PurePosixPath(p).stem} for p in d.neighbors],
        "format": d.format,
        "format_n": d.format_n,
        "template": d.template,
        "template_why": d.template_why,
        "templates": _template_names(vault) if d.open else [],
        "choices": {k: list(v) for k, v in d.choices.items()},
    }


def _template_names(vault: VaultConfig | None) -> list[str]:
    """화면의 템플릿 바꾸기 목록 (이름순). 템플릿 폴더 설정이 없으면 빈 목록."""
    if vault is None or not vault.templates:
        return []
    return [t.name for t in read_templates(vault.path, vault.templates).templates]


def switch_template(
    vault: VaultConfig | None, d: notes.NoteDraft, req: dict[str, Any]
) -> dict[str, Any]:
    """템플릿 바꾸기: 지금 화면의 본문을 새 템플릿 틀로 다시 만든다. 기록하지 않고 정하지 않는다."""
    name = str(req.get("template", "")).strip()
    found = None
    if vault is not None and vault.templates and name:
        found = read_templates(vault.path, vault.templates).find(name)
    if found is None:
        return {"outcome": "refused", "message": f"모르는 템플릿: {name}", "path": ""}
    body = str(req.get("body", "")) or d.body
    out = rebuild(body, found.text)
    return {
        "outcome": "template",
        "message": "",
        "path": "",
        "template": found.name,
        "body": out.body,
        "moved": out.moved,
        "dropped": list(out.dropped),
    }


def find(home: Path, vault: VaultConfig | None, nid: str) -> dict[str, Any] | None:
    """번호로 초안을 찾아 화면 데이터로. 없으면 None."""
    d = notes.drafts(home).get(nid)
    return None if d is None else view(vault, d)


def act(
    home: Path,
    vault: VaultConfig | None,
    nid: str,
    surface: str,
    roots: tuple[Path, ...],
    req: dict[str, Any],
) -> dict[str, Any]:
    """저장 · 버리기 하나. `{outcome, message, path, note}` — outcome은 화면의 결과 칸 종류."""
    action = str(req.get("action", ""))
    path = ""
    if action == "template":
        d = notes.drafts(home).get(nid)
        if d is None or not d.open:
            return {"outcome": "error", "message": f"정할 수 없는 초안: {nid}", "path": ""}
        return switch_template(vault, d, req) | {"note": view(vault, d)}
    try:
        if action == "discard":
            notes.decline(home, nid, surface, roots, reason="사람이 화면에서 버림")
            outcome, message = "declined", ""
        elif action == "save":
            if vault is None or not vault.write_dir:
                raise notes.NoteError("설정에 쓰기 폴더가 없어 만들기가 꺼져 있다")
            title, body, folder = (str(req.get(k, "")) for k in ("title", "body", "folder"))
            path = notes.where(vault, title, folder) if title.strip() else ""
            tpl = str(req.get("template", "")).strip() or None
            done = notes.decide(home, vault, nid, surface, roots,
                                title=title, body=body, folder=folder, template=tpl)  # fmt: skip
            outcome, message, path = "created", "", done.path
        else:
            return {"outcome": "error", "message": f"모르는 동작: {action!r}", "path": ""}
    except notes.NoteError as e:
        d = notes.drafts(home).get(nid)
        message = str(e)
        if d is None or not d.open:
            outcome = "error"
        else:
            outcome = "taken" if TAKEN in message else "refused"
    out: dict[str, Any] = {"outcome": outcome, "message": message, "path": path}
    if (note := find(home, vault, nid)) is not None:
        out["note"] = note
    return out


# ---- 로컬 화면: 이 프로세스에서 한 번 켜 둔다 ------------------------------------

_lock = threading.Lock()
_servers: dict[Path, Any] = {}


def open_browser(url: str) -> bool:
    """브라우저로 연다 (시험에서 바꿔 끼운다)."""
    try:
        return webbrowser.open(url)
    except webbrowser.Error:
        return False


def local_server(home: Path, vault: VaultConfig | None, roots: tuple[Path, ...]) -> Any:
    """이 home의 로컬 화면 (없으면 켠다). 127.0.0.1 · 실행마다 새 열쇠."""
    from brainware.interfaces.web.server import BrainwareServer

    with _lock:
        srv = _servers.get(home)
        if srv is None:
            srv = BrainwareServer(home=home, knowledge_roots=roots, vault=vault)
            srv.start_background()
            _servers[home] = srv
        return srv


def open_local(
    home: Path, vault: VaultConfig | None, roots: tuple[Path, ...], nid: str
) -> tuple[str, bool]:
    """그 초안의 로컬 화면을 브라우저로 연다. (열쇠 없는 주소, 열었나)"""
    srv = local_server(home, vault, roots)
    opened = open_browser(srv.url_for(f"/note/{nid}"))
    return srv.url_for(f"/note/{nid}", with_key=False), opened


def browser_link(home: Path, vault: VaultConfig | None, roots: tuple[Path, ...], nid: str) -> str:
    """채팅 안 화면이 막힐 때 열 로컬 화면 주소 (이 초안만 여는 표, 열쇠 없음)."""
    import secrets

    srv = local_server(home, vault, roots)
    token = srv.note_passes.setdefault(nid, secrets.token_urlsafe(32))
    return srv.url_for(f"/note/{nid}", with_key=False) + f"?pass={token}"
