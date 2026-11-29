"""AC-S5: 로컬 화면은 127.0.0.1에서만 열리고, 열쇠 없는 요청과 다른 출처의 요청을 거절한다."""

from __future__ import annotations

import http.client
import socket
from collections.abc import Iterator
from pathlib import Path

import pytest

from brainware.config import UnsafeHomeError
from brainware.interfaces.cli import main
from brainware.interfaces.web.server import BrainwareServer, NotLoopbackError
from vault_defaults import TOML

KEY = "test-key-0123456789abcdef"


@pytest.fixture
def srv() -> Iterator[BrainwareServer]:
    s = BrainwareServer(port=0, key=KEY)
    s.start_background()
    yield s
    s.shutdown()
    s.server_close()


def req(
    s: BrainwareServer,
    path: str = "/api/health",
    method: str = "GET",
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
    h = {"Host": f"127.0.0.1:{s.port}"}
    h.update(headers or {})
    conn.request(method, path, headers=h)
    r = conn.getresponse()
    body = r.read()
    conn.close()
    return r.status, {k.lower(): v for k, v in r.getheaders()}, body


def test_bound_to_loopback_only(srv: BrainwareServer) -> None:
    assert srv.server_address[0] == "127.0.0.1"


@pytest.mark.parametrize("host", ["0.0.0.0", "", "::", "192.168.0.10", "localhost"])
def test_other_bind_refused(host: str) -> None:
    with pytest.raises(NotLoopbackError):
        BrainwareServer(host=host, port=0)


def test_not_reachable_from_other_interface(srv: BrainwareServer) -> None:
    """127.0.0.1 이 아닌 내 주소로는 연결되지 않는다."""
    try:
        other = socket.gethostbyname(socket.gethostname())
    except OSError:
        pytest.skip("다른 주소 없음")
    if other.startswith("127."):
        pytest.skip("다른 주소 없음")
    with pytest.raises(OSError), socket.create_connection((other, srv.port), timeout=1):
        pass


def test_no_key_403(srv: BrainwareServer) -> None:
    assert req(srv)[0] == 403
    assert req(srv, "/")[0] == 403
    assert req(srv, "/", "POST")[0] == 403


def test_wrong_key_403(srv: BrainwareServer) -> None:
    assert req(srv, headers={"X-Brainware-Key": "wrong"})[0] == 403
    assert req(srv, "/api/health?key=wrong")[0] == 403
    assert req(srv, headers={"Cookie": "bw_key=wrong"})[0] == 403


def test_key_ok(srv: BrainwareServer) -> None:
    status, _, body = req(srv, headers={"X-Brainware-Key": KEY})
    assert status == 200 and b'"ok": true' in body
    assert req(srv, headers={"Cookie": f"bw_key={KEY}"})[0] == 200


def test_key_in_url_moves_to_cookie(srv: BrainwareServer) -> None:
    status, headers, _ = req(srv, f"/?key={KEY}")
    assert status == 303
    assert headers["location"] == "/"
    cookie = headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    status, headers, body = req(srv, "/", headers={"Cookie": cookie.split(";")[0]})
    assert status == 200 and b"Brainware" in body
    assert "frame-ancestors 'none'" in headers["content-security-policy"]


@pytest.mark.parametrize(
    "origin", ["http://evil.example", "http://127.0.0.1:1", "null", "https://127.0.0.1"]
)
def test_other_origin_403(srv: BrainwareServer, origin: str) -> None:
    h = {"X-Brainware-Key": KEY, "Origin": origin}
    assert req(srv, headers=h)[0] == 403
    assert req(srv, "/", "POST", headers=h)[0] == 403


def test_same_origin_ok(srv: BrainwareServer) -> None:
    for o in (f"http://127.0.0.1:{srv.port}", f"http://localhost:{srv.port}"):
        assert req(srv, headers={"X-Brainware-Key": KEY, "Origin": o})[0] == 200


@pytest.mark.parametrize("host", ["evil.example", "evil.example:80", "127.0.0.1:1", ""])
def test_other_host_403(srv: BrainwareServer, host: str) -> None:
    """DNS 재바인딩: 열쇠가 있어도 Host 가 다르면 거절."""
    assert req(srv, headers={"X-Brainware-Key": KEY, "Host": host})[0] == 403


def test_fresh_key_each_run() -> None:
    a, b = BrainwareServer(port=0), BrainwareServer(port=0)
    try:
        assert a.key != b.key and len(a.key) >= 40
    finally:
        a.server_close()
        b.server_close()


def test_web_refuses_home_in_vault(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    home = vault / ".bw"
    home.mkdir(parents=True)
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\n{TOML}',
        encoding="utf-8",
    )
    with pytest.raises(UnsafeHomeError):
        from brainware.config import start

        start(home)
    assert main(["--home", str(home), "web"]) == 3
