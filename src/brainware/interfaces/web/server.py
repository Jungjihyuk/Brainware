"""로컬 화면 서버.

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
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from brainware.config import VaultConfig

LOOPBACK = "127.0.0.1"
COOKIE = "bw_key"
HEADER = "X-Brainware-Key"
MAX_BODY = 64 * 1024


class NotLoopbackError(ValueError):
    """127.0.0.1 이 아닌 주소에 열려 했다."""


def _str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    items: list[Any] = value  # pyright: ignore[reportUnknownVariableType]
    return [str(x) for x in items]


def _index_html() -> bytes:
    return resources.files("brainware.interfaces.web").joinpath("index.html").read_bytes()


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
    def _note_pass(self) -> bool:
        """채팅 안 화면이 연 링크 `/note/<번호>?pass=…`: 표가 맞으면 열쇠 쿠키를 주고 연다.

        표는 초안마다 따로이고, 초안이 아직 정해지지 않았을 때만 쓸 수 있다.
        """
        split = urlsplit(self.path)
        given = parse_qs(split.query).get("pass")
        if not given or not split.path.startswith("/note/") or not self._host_ok():
            return False
        nid = unquote(split.path.rsplit("/", 1)[1])
        want = self.server.note_passes.get(nid, "")
        ok = bool(want) and hmac.compare_digest(want.encode(), given[0].encode())
        if ok and self.server.home is not None:
            from brainware.workflows import notes

            d = notes.drafts(self.server.home).get(nid)
            ok = d is not None and d.open
        if not ok:
            self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
            return True
        cookie = f"{COOKIE}={self.server.key}; HttpOnly; SameSite=Strict; Path=/"
        self._send(
            HTTPStatus.SEE_OTHER, b"", "text/plain", {"Location": split.path, "Set-Cookie": cookie}
        )
        return True

    def do_GET(self) -> None:  # noqa: N802
        if self._note_pass() or not self._guard():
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
        if path.startswith(("/note/", "/api/note/")) and self.server.home is not None:
            self._get_note(path)
            return
        if path == "/":  # 첫 화면은 학습 대시보드 (데이터는 /api/dashboard에서)
            from brainware.interfaces import dashboard

            self._send(
                HTTPStatus.OK, dashboard.template().encode("utf-8"), "text/html; charset=utf-8"
            )
        elif path == "/deep":  # 깊이 보기: 지도 · 개념 · 복습 카드
            self._send(HTTPStatus.OK, _index_html(), "text/html; charset=utf-8")
        elif path == "/api/dashboard" and self.server.home is not None:
            from brainware.interfaces import dashboard

            bs, _ = dashboard.pages(self.server.home)
            self._json(HTTPStatus.OK, dashboard.payload(bs))
        elif path == "/api/health":
            self._json(HTTPStatus.OK, {"ok": True})
        elif path == "/api/map" and self.server.home is not None:
            from brainware.graph.show import map_data
            from brainware.interfaces.load import load_graph

            area = parse_qs(urlsplit(self.path).query).get("area", [""])[0]
            self._json(HTTPStatus.OK, map_data(load_graph(self.server.home), area))
        elif path == "/api/concept" and self.server.home is not None:
            from brainware.interfaces import dashboard

            name = parse_qs(urlsplit(self.path).query).get("name", [""])[0]
            self._json(HTTPStatus.OK, {"text": dashboard.concept_text(self.server.home, name, 12)})
        elif path == "/api/review/log" and self.server.home is not None:
            from brainware.workflows import review

            views = review.history(self.server.home)
            self._json(
                HTTPStatus.OK,
                {"items": [{"text": review.format_view(v), "pending": v.pending} for v in views]},
            )
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def _get_note(self, path: str) -> None:
        """노트 초안 확인 화면 (`/note/N-001`) · 그 데이터 (`/api/note/N-001`)."""
        from brainware.interfaces import note_screen

        assert self.server.home is not None
        nid = unquote(path.rsplit("/", 1)[1])
        note = note_screen.find(self.server.home, self.server.vault, nid)
        if path.startswith("/api/"):
            if note is None:
                self._json(HTTPStatus.NOT_FOUND, {"error": f"초안이 없다: {nid}"})
            else:
                self._json(HTTPStatus.OK, {"note": note})
            return
        html = note_screen.page({"note": note} if note is not None else None)
        status = HTTPStatus.OK if note is not None else HTTPStatus.NOT_FOUND
        self._send(status, html.encode("utf-8"), "text/html; charset=utf-8")

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def _body(self) -> dict[str, Any] | None:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().casefold()
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = -1
        if ctype != "application/json" or not 0 < length <= MAX_BODY:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "JSON 본문이 필요하다"})
            return None
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "JSON을 읽지 못했다"})
            return None
        if not isinstance(data, dict):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "JSON 객체가 필요하다"})
            return None
        return data  # pyright: ignore[reportUnknownVariableType]

    def do_POST(self) -> None:  # noqa: N802
        if not self._guard():
            return
        path = urlsplit(self.path).path
        if path.startswith("/api/note/") and self.server.home is not None:
            body = self._body()
            if body is not None:
                from brainware.interfaces import note_screen

                out = note_screen.act(
                    self.server.home, self.server.vault, unquote(path.rsplit("/", 1)[1]),
                    "screen", self.server.knowledge_roots, body,
                )  # fmt: skip
                self._json(HTTPStatus.OK, out)
            return
        paths = ("/api/review/start", "/api/review/material", "/api/review/answer")
        if path not in paths or self.server.home is None:
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        body = self._body()
        if body is None:
            return
        from brainware.graph.show import find
        from brainware.interfaces.load import load_graph
        from brainware.workflows import material, review

        try:
            if path == "/api/review/start":
                graph = load_graph(self.server.home)
                name = str(body.get("concept", ""))
                c, _ = find(graph, name)
                q = review.start_for_concept(
                    self.server.home,
                    name,
                    graph,
                    sections=material.read(self.server.home, graph, c) if c is not None else [],
                    surface="web",
                    knowledge_roots=self.server.knowledge_roots,
                )
                out: dict[str, Any] = {
                    k: q[k] for k in ("id", "concept", "question", "rubric", "fixed")
                }
            elif path == "/api/review/material":  # 답한 뒤 견줄 노트의 절
                graph = load_graph(self.server.home)
                c, _ = find(graph, str(body.get("concept", "")))
                got = material.read(self.server.home, graph, c) if c is not None else []
                out = {"sections": [{"doc": s.doc, "heading": s.heading, "text": s.text}
                                    for s in got]}  # fmt: skip
            else:
                hints = _str_list(body.get("hints", []))
                v = review.record_answer(
                    self.server.home,
                    str(body.get("qid", "")),
                    str(body.get("answer", "")),
                    str(body.get("result", "")),
                    hints=hints,
                    judged_by="self",  # 로컬 화면에는 AI가 없다 → 내 판정 + 채점 대기
                    surface="web",
                    knowledge_roots=self.server.knowledge_roots,
                )
                out = {
                    k: v[k]
                    for k in ("result", "judged_by", "pending_ai", "next_due", "interval_days")
                }
        except review.ReviewError as e:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            return
        self._json(HTTPStatus.OK, out)

    def do_PUT(self) -> None:  # noqa: N802
        if self._guard():
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    do_PATCH = do_PUT  # noqa: N815
    do_DELETE = do_PUT  # noqa: N815


class BrainwareServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        host: str = LOOPBACK,
        port: int = 0,
        key: str | None = None,
        home: Path | None = None,
        knowledge_roots: tuple[Path, ...] = (),
        vault: VaultConfig | None = None,
    ) -> None:
        if host != LOOPBACK:
            raise NotLoopbackError(f"로컬 화면은 {LOOPBACK} 에서만 연다 (받은 값: {host})")
        super().__init__((host, port), _Handler)
        self.key = key or secrets.token_urlsafe(32)
        self.home = home
        self.knowledge_roots = knowledge_roots
        self.vault = vault
        self.note_passes: dict[str, str] = {}  # 초안 번호 → 채팅 안 화면이 브라우저로 넘길 표
        p = self.server_address[1]
        self.allowed_hosts = {f"{LOOPBACK}:{p}", f"localhost:{p}"}
        self.allowed_origins = {f"http://{LOOPBACK}:{p}", f"http://localhost:{p}"}

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    def url(self, with_key: bool = True) -> str:
        base = f"http://{LOOPBACK}:{self.port}/"
        return base + (f"?key={self.key}" if with_key else "")

    def url_for(self, path: str, with_key: bool = True) -> str:
        """이 화면의 한 주소. 열쇠는 브라우저에 넘길 때만 붙인다."""
        base = f"http://{LOOPBACK}:{self.port}{path}"
        return base + (f"?key={self.key}" if with_key else "")

    def start_background(self) -> threading.Thread:
        t = threading.Thread(target=self.serve_forever, daemon=True)
        t.start()
        return t
