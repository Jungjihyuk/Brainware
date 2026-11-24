"""로컬 화면 서버 (AC-S5).

- 127.0.0.1 에만 묶는다. 다른 주소는 거부한다
- 실행마다 새 열쇠를 만든다. 열쇠는 `?key=` (처음 한 번) · `X-Brainware-Key` 헤더 · 쿠키로 받는다
- Host 가 자기 주소가 아니면 403 (DNS 재바인딩 방지)
- Origin 이 있고 자기 출처가 아니면 403
- 열쇠가 없거나 틀리면 403
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Any
from urllib.parse import parse_qs, urlsplit

LOOPBACK = "127.0.0.1"
COOKIE = "bw_key"
HEADER = "X-Brainware-Key"


class NotLoopbackError(ValueError):
    """127.0.0.1 이 아닌 주소에 열려 했다."""


def _index_html() -> bytes:
    return resources.files("brainware.surfaces.web").joinpath("index.html").read_bytes()


class _Handler(BaseHTTPRequestHandler):
    server: BrainwareServer  # pyright: ignore[reportIncompatibleVariableOverride]
    server_version = "Brainware"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return  # 요청 주소(열쇠 포함)를 로그에 남기지 않는다

    # ---- 검사 ----
    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").casefold()
        return host in self.server.allowed_hosts

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        return origin.casefold() in self.server.allowed_origins

    def _given_key(self) -> tuple[str | None, bool]:
        """(열쇠, 주소로 받았나)"""
        q = parse_qs(urlsplit(self.path).query).get("key")
        if q:
            return q[0], True
        h = self.headers.get(HEADER)
        if h:
            return h, False
        raw = self.headers.get("Cookie")
        if raw:
            c = SimpleCookie()
            c.load(raw)
            if COOKIE in c:
                return c[COOKIE].value, False
        return None, False

    def _key_ok(self, given: str | None) -> bool:
        return given is not None and hmac.compare_digest(given, self.server.key)

    def _send(
        self, status: int, body: bytes, ctype: str, extra: dict[str, str] | None = None
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
        )
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, obj: Any) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json")

    def _guard(self) -> bool:
        if not self._host_ok() or not self._origin_ok():
            self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
            return False
        given, _ = self._given_key()
        if not self._key_ok(given):
            self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
            return False
        return True

    # ---- 요청 ----
    def do_GET(self) -> None:  # noqa: N802
        if not self._guard():
            return
        given, from_query = self._given_key()
        path = urlsplit(self.path).path
        if from_query:
            # 열쇠를 쿠키로 옮기고 주소에서 지운다 (기록 · 화면에 열쇠가 남지 않게)
            cookie = f"{COOKIE}={given}; HttpOnly; SameSite=Strict; Path=/"
            self._send(
                HTTPStatus.SEE_OTHER, b"", "text/plain", {"Location": path, "Set-Cookie": cookie}
            )
            return
        if path == "/":
            self._send(HTTPStatus.OK, _index_html(), "text/html; charset=utf-8")
        elif path == "/api/health":
            self._json(HTTPStatus.OK, {"ok": True})
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_POST(self) -> None:  # noqa: N802
        if not self._guard():
            return
        self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    do_PUT = do_POST  # noqa: N815
    do_PATCH = do_POST  # noqa: N815
    do_DELETE = do_POST  # noqa: N815


class BrainwareServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, host: str = LOOPBACK, port: int = 0, key: str | None = None) -> None:
        if host != LOOPBACK:
            raise NotLoopbackError(f"로컬 화면은 {LOOPBACK} 에서만 연다 (받은 값: {host})")
        super().__init__((host, port), _Handler)
        self.key = key or secrets.token_urlsafe(32)
        p = self.server_address[1]
        self.allowed_hosts = {f"{LOOPBACK}:{p}", f"localhost:{p}"}
        self.allowed_origins = {f"http://{LOOPBACK}:{p}", f"http://localhost:{p}"}

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    def url(self, with_key: bool = True) -> str:
        base = f"http://{LOOPBACK}:{self.port}/"
        return base + (f"?key={self.key}" if with_key else "")

    def start_background(self) -> threading.Thread:
        t = threading.Thread(target=self.serve_forever, daemon=True)
        t.start()
        return t
