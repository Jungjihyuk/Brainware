"""Notion API 읽기 전용 관문 (Notion을 바꾸는 요청은 보내지 않는다).

허용: `GET` 전부, `POST /v1/search`, `POST /v1/databases/{id}/query`.
그 밖의 요청(PATCH · DELETE · 페이지 생성 · 블록 추가 등)은 보내기 전에 거부한다.
Notion을 부르는 코드는 모두 이 관문의 `request`를 거친다.
"""

from __future__ import annotations

import json
import re
import urllib.request
from collections.abc import Callable
from typing import Any

from brainware.secret import Secret, redact

API_BASE = "https://api.notion.com"
NOTION_VERSION = "2022-06-28"

_POST_ALLOWED = (
    re.compile(r"^/v1/search$"),
    re.compile(r"^/v1/databases/[0-9a-fA-F-]{32,36}/query$"),
)

Transport = Callable[[str, str, dict[str, str], bytes | None], Any]


class WriteRefusedError(RuntimeError):
    """읽기 전용 관문이 쓰기 요청을 거부했다."""


class NotionError(RuntimeError):
    """Notion 요청 실패. 메시지에서 토큰을 가리고, 원래 예외(헤더를 품을 수 있음)는 잇지 않는다."""


def is_allowed(method: str, path: str) -> bool:
    m = method.upper()
    if m == "GET":
        return True
    if m == "POST":
        return any(p.match(path) for p in _POST_ALLOWED)
    return False


def _urllib_transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> Any:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (https 고정)
        return json.loads(resp.read().decode("utf-8"))


def request(
    method: str,
    path: str,
    token: Secret,
    payload: dict[str, Any] | None = None,
    transport: Transport | None = None,
) -> Any:
    if not path.startswith("/v1/"):
        raise WriteRefusedError(f"Notion API 경로가 아니다: {path}")
    if not is_allowed(method, path):
        raise WriteRefusedError(f"읽기 전용: {method.upper()} {path} 는 보내지 않는다")
    headers = {
        "Authorization": "Bearer " + token.reveal(),
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    try:
        return (transport or _urllib_transport)(method.upper(), API_BASE + path, headers, body)
    except Exception as e:  # noqa: BLE001
        msg = redact(f"{type(e).__name__}: {e}")
        raise NotionError(f"Notion {method.upper()} {path} 실패: {msg}") from None
