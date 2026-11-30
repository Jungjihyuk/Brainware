"""토큰이 로그 · 기록(색인) · 화면 · 도구 응답에 없다.

가짜 토큰 문자열을 키체인에서 읽은 것처럼 넣고 모든 경로를 돌린 뒤, 나온 것 전체를 검색한다.
"""

from __future__ import annotations

import http.client
import json
import logging
import pickle
import subprocess
import traceback
from pathlib import Path
from typing import Any

import pytest

from brainware import secret, store
from brainware.interfaces.cli import main
from brainware.interfaces.web.server import BrainwareServer
from brainware.secret import MASK, Secret, notion_token_from_keychain, redact
from brainware.sources import notion_http
from vault_defaults import NOTES

FAKE = "ntn_FAKE_TOKEN_4f9c2a7e1b3d5f60_DO_NOT_LEAK"
PAGE = "0123456789abcdef0123456789abcdef"


def keychain_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    assert cmd[:2] == ["security", "find-generic-password"]  # 읽기 명령만
    return subprocess.CompletedProcess(cmd, 0, stdout=FAKE + "\n", stderr="")


@pytest.fixture
def token() -> Secret:
    t = notion_token_from_keychain(keychain_runner)
    assert t is not None and t.reveal() == FAKE
    return t


def test_secret_never_turns_into_text(token: Secret) -> None:
    for s in (str(token), repr(token), f"{token}", f"{token!r}", "%s" % (token,), format(token)):  # noqa: UP031
        assert FAKE not in s
    with pytest.raises(TypeError):
        json.dumps({"t": token})
    with pytest.raises(TypeError):
        pickle.dumps(token)


def test_keychain_missing_or_error() -> None:
    def missing(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 44, stdout="", stderr="not found " + FAKE)

    def no_security(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("security")

    assert notion_token_from_keychain(missing) is None
    assert notion_token_from_keychain(no_security) is None


def test_notion_errors_hide_token(token: Secret) -> None:
    def echoing_transport(
        method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> Any:
        raise RuntimeError(f"401 for {url} with headers {headers}")

    with pytest.raises(notion_http.NotionError) as ei:
        notion_http.request("GET", f"/v1/pages/{PAGE}", token, transport=echoing_transport)
    shown = "".join(traceback.format_exception(ei.value))
    assert FAKE not in shown and MASK in shown
    assert ei.value.__cause__ is None and ei.value.__suppress_context__


def test_refused_write_message_hides_token(token: Secret) -> None:
    with pytest.raises(notion_http.WriteRefusedError) as ei:
        notion_http.request("PATCH", f"/v1/pages/{PAGE}", token)
    assert FAKE not in str(ei.value)


def test_header_carries_token_only_to_transport(token: Secret) -> None:
    seen: dict[str, str] = {}

    def t(method: str, url: str, headers: dict[str, str], body: bytes | None) -> Any:
        seen.update(headers)
        return {"object": "page", "id": PAGE}

    out = notion_http.request("GET", f"/v1/pages/{PAGE}", token, transport=t)
    assert seen["Authorization"] == "Bearer " + FAKE
    assert FAKE not in json.dumps(out)


def test_full_sweep(
    token: Secret,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """모든 출력 경로를 돌리고 나온 것 전체를 검색한다.

    표준 출력 · 오류 · 로그 · 기록 폴더 · 화면 응답.
    """
    vault = tmp_path / "vault"
    (vault / NOTES).mkdir(parents=True)
    # 원천 문서 안에 우연히 토큰과 같은 글자가 있어도 기록에 남지 않아야 한다
    (vault / NOTES / "a.md").write_text(f"노트에 붙여 넣은 {FAKE}\n", encoding="utf-8")
    home = tmp_path / "home"
    caplog.set_level(logging.DEBUG)

    # 1) CLI
    assert main(["--home", str(home), "audit", "snapshot", "--vault", str(vault)]) == 0
    assert main(["--home", str(home), "audit", "compare", "--vault", str(vault)]) == 0
    assert main(["--home", str(vault / ".bw"), "audit", "snapshot", "--vault", str(vault)]) == 3

    # 2) 기록에 토큰을 넣으려 해도 가려진다
    store.save_record(home, "probe.json", json.dumps({"x": f"leak {FAKE}"}), (vault,))

    # 3) 로그 (뿌리 로거 · 이름 있는 로거)
    secret.install_log_filter()
    logging.getLogger("brainware.test").warning("notion 요청 실패: %s", "Bearer " + FAKE)

    # 4) 로컬 화면 응답
    srv = BrainwareServer(port=0, key="k" * 43)
    srv.start_background()
    bodies: list[str] = []
    try:
        for path in ("/", "/api/health", "/nope", f"/?key={FAKE}"):
            conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
            conn.request(
                "GET",
                path,
                headers={"Host": f"127.0.0.1:{srv.port}", "X-Brainware-Key": "k" * 43},
            )
            r = conn.getresponse()
            bodies.append(str(r.getheaders()) + r.read().decode("utf-8"))
            conn.close()
    finally:
        srv.shutdown()
        srv.server_close()

    # 5) Notion 오류
    def failing(method: str, url: str, headers: dict[str, str], body: bytes | None) -> Any:
        raise OSError(str(headers))

    try:
        notion_http.request("POST", "/v1/search", token, {"query": "x"}, transport=failing)
    except notion_http.NotionError as e:
        logging.getLogger("brainware.notion").error("%s", e)
        print(e)

    out = capsys.readouterr()
    written = [p.read_text(encoding="utf-8") for p in home.rglob("*") if p.is_file()]
    everything = "\n".join(
        [
            out.out,
            out.err,
            caplog.text,
            *[r.getMessage() for r in caplog.records],
            *written,
            *bodies,
        ]
    )
    assert everything.strip()
    assert FAKE not in everything
    assert MASK in "".join(written)  # 가린 흔적은 남는다


def test_redact_handles_multiple_and_overlap() -> None:
    a, b = Secret("abc-123-long-token"), Secret("abc-123")
    assert redact("x abc-123-long-token y abc-123 z") == f"x {MASK} y {MASK} z"
    assert a.reveal() and b.reveal()
