"""로컬 확인 화면: 열쇠가 있어야 보고 정하고, 고친 대로 · 하위 폴더에 · 한 번만 저장한다."""

from __future__ import annotations

import hashlib
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from brainware.config import VaultConfig
from brainware.interfaces import cli, note_screen
from brainware.interfaces.web.server import BrainwareServer
from brainware.workflows import notes
from vault_defaults import NOTES, PRIVATE

KEY = "k" * 43
BODY = "# Checkpointer\n\n상태를 단계마다 저장한다.\n"


@pytest.fixture
def world(tmp_path: Path) -> tuple[Path, VaultConfig]:
    vault = tmp_path / "vault"
    (vault / NOTES / "Brainware" / "MCP").mkdir(parents=True)
    (vault / PRIVATE).mkdir(parents=True)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\ndeny = ["{PRIVATE}"]\n'
        f'write_dir = "{NOTES}/Brainware"\n',
        encoding="utf-8",
    )
    v = VaultConfig(vault, (NOTES,), (PRIVATE,), write_dir=f"{NOTES}/Brainware")
    notes.propose(home, "Checkpointer", BODY, (vault,), concept="LangGraph", client="mcp:x")
    return home, v


@pytest.fixture
def srv(world: tuple[Path, VaultConfig]) -> Iterator[BrainwareServer]:
    home, v = world
    s = BrainwareServer(port=0, key=KEY, home=home, vault=v, knowledge_roots=(v.path,))
    s.start_background()
    yield s
    s.shutdown()
    s.server_close()


def _req(
    s: BrainwareServer, path: str, body: dict[str, Any] | None = None, key: str | None = KEY,
    origin: str | None = None,
) -> tuple[int, str]:  # fmt: skip
    data = None if body is None else json.dumps(body).encode("utf-8")
    r = urllib.request.Request(f"http://127.0.0.1:{s.port}{path}", data=data)
    if body is not None:
        r.add_header("Content-Type", "application/json")
    if key:
        r.add_header("X-Brainware-Key", key)
    if origin:
        r.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(r) as resp:  # noqa: S310
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def _save(s: BrainwareServer, **kw: str) -> dict[str, Any]:
    body = {"action": "save", "title": "Checkpointer", "body": BODY, "folder": "", **kw}
    code, text = _req(s, "/api/note/N-001", body)
    assert code == 200, text
    return json.loads(text)


def test_page_and_data_need_key(srv: BrainwareServer) -> None:
    assert _req(srv, "/note/N-001", key=None)[0] == 403
    assert _req(srv, "/api/note/N-001", key="wrong")[0] == 403
    code, html = _req(srv, "/note/N-001")
    assert code == 200 and "Checkpointer" in html and note_screen.DATA_MARK not in html
    assert KEY not in html
    code, text = _req(srv, "/api/note/N-001")
    note = json.loads(text)["note"]
    assert note["status"] == "proposed" and note["folders"] == ["MCP"]
    assert note["write_dir"] == f"{NOTES}/Brainware"
    assert _req(srv, "/api/note/N-404")[0] == 404


def test_other_site_cannot_decide(srv: BrainwareServer, world: tuple[Path, VaultConfig]) -> None:
    _, v = world
    body = {"action": "save", "title": "Checkpointer", "body": BODY}
    assert _req(srv, "/api/note/N-001", body, key=None)[0] == 403
    assert _req(srv, "/api/note/N-001", body, origin="https://evil.example")[0] == 403
    assert list((v.path / NOTES / "Brainware").glob("*.md")) == []


def test_edited_save_into_new_subfolder(
    srv: BrainwareServer, world: tuple[Path, VaultConfig]
) -> None:
    home, v = world
    new = BODY + "\n## 내가 더한 것\n- 고쳤다\n"
    r = _save(srv, title="Checkpointer 정리", body=new, folder="MCP/확장")
    rel = f"{NOTES}/Brainware/MCP/확장/Checkpointer 정리.md"
    assert r["outcome"] == "created" and r["path"] == rel
    assert (v.path / rel).read_bytes() == new.encode("utf-8")
    d = notes.drafts(home)["N-001"]
    assert d.edited and d.surface == "screen"
    assert d.sha256 == hashlib.sha256(new.encode("utf-8")).hexdigest()
    again = _save(srv)
    assert again["outcome"] == "error" and "이미 정해졌다" in again["message"]
    assert r["note"]["status"] == "created" and again["note"]["folders"] == []


@pytest.mark.parametrize("folder", ["../밖", "/abs", f"../../{PRIVATE}", "a/b/c", ".obsidian"])
def test_bad_folder_refused_nothing_made(
    srv: BrainwareServer, world: tuple[Path, VaultConfig], folder: str
) -> None:
    home, v = world
    before = sorted(p.relative_to(v.path) for p in v.path.rglob("*"))
    r = _save(srv, folder=folder)
    assert r["outcome"] == "refused" and r["note"]["status"] in ("proposed", "refused")
    assert sorted(p.relative_to(v.path) for p in v.path.rglob("*")) == before
    assert notes.drafts(home)["N-001"].open


def test_link_folder_refused(srv: BrainwareServer, world: tuple[Path, VaultConfig]) -> None:
    _, v = world
    (v.path / NOTES / "Brainware" / "Shut").symlink_to(v.path / PRIVATE)
    assert _save(srv, folder="Shut")["outcome"] == "refused"
    assert list((v.path / PRIVATE).iterdir()) == []


def test_same_name_not_overwritten_then_rename(
    srv: BrainwareServer, world: tuple[Path, VaultConfig]
) -> None:
    _, v = world
    old = v.path / NOTES / "Brainware" / "Checkpointer.md"
    old.write_bytes(b"mine")
    r = _save(srv)
    assert r["outcome"] == "taken" and old.read_bytes() == b"mine"
    assert _save(srv, title="Checkpointer 2")["outcome"] == "created"


def test_discard_then_page_shows_declined(
    srv: BrainwareServer, world: tuple[Path, VaultConfig]
) -> None:
    home, v = world
    code, text = _req(srv, "/api/note/N-001", {"action": "discard"})
    assert code == 200 and json.loads(text)["outcome"] == "declined"
    assert notes.drafts(home)["N-001"].status == notes.DECLINED
    note = json.loads(_req(srv, "/api/note/N-001")[1])["note"]
    assert note["status"] == "declined"
    assert _save(srv)["outcome"] == "error"
    assert list((v.path / NOTES / "Brainware").glob("*.md")) == []


# ---- 터미널: brainware note N-001 은 화면을 열고 정해질 때까지 기다린다 ----------


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    got: list[str] = []

    def fake(url: str) -> bool:
        got.append(url)
        return True

    monkeypatch.setattr(note_screen, "open_browser", fake)
    monkeypatch.setattr(cli, "WAIT_STEP", 0.01)
    monkeypatch.setattr(cli, "is_terminal", lambda: True)
    yield got
    for s in note_screen._servers.values():  # pyright: ignore[reportPrivateUsage]
        s.shutdown()
        s.server_close()
    note_screen._servers.clear()  # pyright: ignore[reportPrivateUsage]


def test_cli_opens_screen_and_waits(
    world: tuple[Path, VaultConfig], opened: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    home, v = world

    def human() -> None:  # 사람이 화면에서 저장을 누른다 (열쇠 든 주소로)
        while not opened:
            threading.Event().wait(0.01)
        url = opened[0]
        port = int(url.split(":")[2].split("/")[0])
        key = url.split("?key=", 1)[1]
        body = json.dumps({"action": "save", "title": "Checkpointer", "body": BODY}).encode()
        r = urllib.request.Request(f"http://127.0.0.1:{port}/api/note/N-001", data=body)
        r.add_header("Content-Type", "application/json")
        r.add_header("X-Brainware-Key", key)
        urllib.request.urlopen(r).read()  # noqa: S310

    t = threading.Thread(target=human)
    t.start()
    assert cli.main(["--home", str(home), "note", "N-001"]) == 0
    t.join()
    out = capsys.readouterr().out
    assert "/note/N-001" in out and "key=" not in out and "📝 만들었다" in out
    assert (v.path / NOTES / "Brainware" / "Checkpointer.md").read_bytes() == BODY.encode()
    assert notes.drafts(home)["N-001"].surface == "screen"


def test_cli_not_terminal_opens_nothing(
    world: tuple[Path, VaultConfig], opened: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    home, _ = world
    monkeypatch.setattr(cli, "is_terminal", lambda: False)
    assert cli.main(["--home", str(home), "note", "N-001"]) == 2
    assert opened == [] and notes.drafts(home)["N-001"].open


# ---- 채팅 안 화면이 막힐 때: 이 초안만 여는 표로 브라우저 화면을 연다 ----------------


def _get_no_redirect(s: BrainwareServer, path: str) -> tuple[int, dict[str, str]]:
    import http.client

    c = http.client.HTTPConnection("127.0.0.1", s.port)
    c.request("GET", path)
    r = c.getresponse()
    r.read()
    return r.status, dict(r.getheaders())


def test_pass_link_opens_only_that_open_draft(
    srv: BrainwareServer, world: tuple[Path, VaultConfig]
) -> None:
    home, v = world
    srv.note_passes["N-001"] = "p" * 43
    assert _get_no_redirect(srv, "/note/N-001?pass=wrong")[0] == 403
    assert _get_no_redirect(srv, "/note/N-002?pass=" + "p" * 43)[0] == 403
    code, head = _get_no_redirect(srv, "/note/N-001?pass=" + "p" * 43)
    assert code == 303 and head["Location"] == "/note/N-001"
    assert f"bw_key={KEY}" in head["Set-Cookie"]
    notes.decline(home, "N-001", "screen", (v.path,))
    assert _get_no_redirect(srv, "/note/N-001?pass=" + "p" * 43)[0] == 403  # 정해지면 못 쓴다


def test_carry_encoding_roundtrip() -> None:
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        pytest.skip("node가 없다")
    html = note_screen.template()
    fns = [ln for ln in html.splitlines() if ln.startswith(("function b64(", "function unb64("))]
    text = '# 제목 ✓\n본문 — </script> & "따옴표"\n'
    js = "\n".join(fns) + f"\nconst t={json.dumps(text)};const e=b64(t);"
    js += "process.stdout.write(JSON.stringify([/^[A-Za-z0-9_-]+$/.test(e), unb64(e)===t]));"
    out = subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [True, True]


TPL_B = "---\ntype:\ntags:\n---\n# {{title}}\n\n## 정의\n{{핵심}}\n\n## 질문\n"


@pytest.fixture
def with_templates(world: tuple[Path, VaultConfig]) -> tuple[Path, VaultConfig]:
    """보호할 폴더 안 템플릿 폴더를 허락한 설정 + 템플릿으로 만든 초안 N-002."""
    from dataclasses import replace

    from brainware.workflows.note_format import from_template

    home, v = world
    tpl = v.path / PRIVATE / "Template"
    tpl.mkdir()
    (tpl / "01 개념.md").write_text("---\ntags:\nprogress:\n---\n## 정의\n", encoding="utf-8")
    (tpl / "02 질문.md").write_text(TPL_B, encoding="utf-8")
    (tpl / "사용 가이드.md").write_text("g\n", encoding="utf-8")
    v2 = replace(v, templates=f"{PRIVATE}/Template")
    notes.propose(
        home, "MCP Apps", "---\nprogress: 50%\n---\n## 정의\n뜻\n\n## 실습\n해 봄\n", (v.path,),
        shape=from_template("01 개념", "---\ntags:\nprogress:\n---\n## 정의\n"),
        suggested="MCP", neighbors=(f"{NOTES}/Brainware/MCP/MCP 구현 방법.md",),
        template_why="개념이라서", choices={"progress": ("50%", "100%")},
    )  # fmt: skip
    return home, v2


def test_view_carries_suggestion_format_templates_and_choices(
    with_templates: tuple[Path, VaultConfig],
) -> None:
    home, v = with_templates
    got = note_screen.find(home, v, "N-002")
    assert got is not None
    assert got["suggested"] == "MCP"
    assert got["neighbors"] == [
        {"path": f"{NOTES}/Brainware/MCP/MCP 구현 방법.md", "title": "MCP 구현 방법"}
    ]
    assert (got["format"], got["template"], got["template_why"]) == (
        "template",
        "01 개념",
        "개념이라서",
    )
    assert got["templates"] == ["01 개념", "02 질문"]  # 가이드는 빼고 이름순
    assert got["choices"] == {"progress": ["50%", "100%"]}
    old = note_screen.find(home, v, "N-001")  # 옛 초안은 빈 값
    assert old is not None and (old["suggested"], old["format"], old["choices"]) == ("", "", {})


def test_switch_template_returns_rebuilt_body_without_recording(
    with_templates: tuple[Path, VaultConfig],
) -> None:
    home, v = with_templates
    log = (home / "notes.jsonl").read_bytes()
    body = notes.drafts(home)["N-002"].body
    out = note_screen.act(home, v, "N-002", "screen", (v.path,),
                          {"action": "template", "template": "02 질문", "body": body})  # fmt: skip
    assert out["outcome"] == "template" and out["template"] == "02 질문"
    assert out["body"].startswith("---\ntype:\ntags:\n---\n# {{title}}\n\n## 정의\n뜻\n")
    assert out["moved"] == 1 and "## 실습\n해 봄" in out["body"]  # 맞는 자리 없는 절은 맨 끝
    assert out["dropped"] == ["progress"]
    assert out["note"]["status"] == "proposed"
    assert (home / "notes.jsonl").read_bytes() == log  # 기록하지 않는다
    bad = note_screen.act(home, v, "N-002", "screen", (v.path,),
                          {"action": "template", "template": "없음", "body": body})  # fmt: skip
    assert bad["outcome"] == "refused" and "모르는 템플릿" in bad["message"]


def test_save_after_switch_records_template(with_templates: tuple[Path, VaultConfig]) -> None:
    home, v = with_templates
    sw = note_screen.act(home, v, "N-002", "screen", (v.path,),
                         {"action": "template", "template": "02 질문", "body": ""})  # fmt: skip
    out = note_screen.act(home, v, "N-002", "screen", (v.path,),
                          {"action": "save", "title": "MCP Apps", "body": sw["body"],
                           "folder": "MCP", "template": "02 질문"})  # fmt: skip
    assert out["outcome"] == "created"
    d = notes.drafts(home)["N-002"]
    assert d.template == "02 질문" and d.path == f"{NOTES}/Brainware/MCP/MCP Apps.md"
    assert (v.path / d.path).read_text(encoding="utf-8").count("# MCP Apps") == 1
    late = note_screen.act(home, v, "N-002", "screen", (v.path,),
                           {"action": "template", "template": "01 개념"})  # fmt: skip
    assert late["outcome"] == "error"


def test_local_api_switches_template(srv: BrainwareServer, world: tuple[Path, VaultConfig]) -> None:
    """로컬 화면 입구(열쇠)로도 같은 템플릿 바꾸기를 받는다. 설정이 없으면 모르는 템플릿."""
    code, raw = _req(srv, "/api/note/N-001", {"action": "template", "template": "x"})
    assert code == 200 and json.loads(raw)["outcome"] == "refused"
    assert notes.drafts(world[0])["N-001"].open
