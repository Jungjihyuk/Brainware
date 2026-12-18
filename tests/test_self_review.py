"""AI 없이 로컬 화면에서 복습하면 "내 판정" + "채점 대기"로 남고,
다음에 AI가 채점하면 둘이 구분되어 보인다.
"""

from __future__ import annotations

import http.client
import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from brainware import index
from brainware.config import VaultConfig
from brainware.interfaces.cli import main
from brainware.interfaces.web.server import BrainwareServer
from brainware.workflows import review
from brainware.workflows.review import ReviewError, grade_pending, record_answer, start_question
from vault_defaults import ALLOW, DENY, DIARY, NOTES, PRIVATE, TOML

KEY = "k" * 43
D0 = date(2026, 11, 25)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    p = root / NOTES / "Checkpoint.md"
    p.parent.mkdir(parents=True)
    p.write_text("# Checkpoint\n## SqliteSaver\n## thread_id\n", encoding="utf-8")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root, ALLOW, DENY), (root,))
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n{TOML}',
        encoding="utf-8",
    )
    return h


@pytest.fixture
def srv(home: Path) -> Iterator[BrainwareServer]:
    s = BrainwareServer(port=0, key=KEY, home=home)
    s.start_background()
    yield s
    s.shutdown()
    s.server_close()


def call(
    s: BrainwareServer, method: str, path: str, body: Any = None, **hdr: str
) -> tuple[int, Any]:
    conn = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
    headers = {"Host": f"127.0.0.1:{s.port}", "X-Brainware-Key": KEY, **hdr}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    conn.request(method, path, body=data, headers=headers)
    r = conn.getresponse()
    out = json.loads(r.read() or b"null")
    conn.close()
    return r.status, out


def test_screen_review_is_self_and_pending(srv: BrainwareServer, home: Path) -> None:
    st, q = call(srv, "POST", "/api/review/start", {"concept": "Checkpoint"})
    assert st == 200 and q["rubric"] == ["SqliteSaver", "thread_id"]
    # 질문이 답보다 먼저 기록돼 있다
    assert [e["type"] for e in review.read_log(home)] == ["question"]
    st, v = call(
        srv, "POST", "/api/review/answer",
        {"qid": q["id"], "answer": "상태 저장", "hints": ["SqliteSaver"], "result": "correct"},
    )  # fmt: skip
    assert st == 200
    assert v["judged_by"] == "self" and v["pending_ai"] is True
    (view,) = review.history(home)
    assert view.pending
    assert view.verdict is not None and view.verdict["surface"] == "web"
    text = review.format_view(view)
    assert "내 판정: 맞음 · 힌트 1개 (web)" in text
    assert "AI 채점: ⏳ 채점 대기" in text


def test_screen_shows_note_after_answer_and_dont_know(srv: BrainwareServer, home: Path) -> None:
    from brainware.interfaces.web import server as web

    st, m = call(srv, "POST", "/api/review/material", {"concept": "Checkpoint"})
    assert st == 200 and [x["heading"] for x in m["sections"]] == [
        "Checkpoint", "SqliteSaver", "thread_id",
    ]  # fmt: skip
    st, m = call(srv, "POST", "/api/review/material", {"concept": "없는 것"})
    assert st == 200 and m["sections"] == []
    _, q = call(srv, "POST", "/api/review/start", {"concept": "Checkpoint"})
    st, v = call(srv, "POST", "/api/review/answer",
                 {"qid": q["id"], "answer": "(모르겠어요)", "result": "correct"})  # fmt: skip
    assert st == 200 and v["result"] == "wrong" and v["pending_ai"] is False
    page = (Path(web.__file__).parent / "index.html").read_text("utf-8")
    assert "모르겠어요" in page and "data-result" not in page  # 판정 단추가 없다


def test_screen_cannot_claim_ai(srv: BrainwareServer, home: Path) -> None:
    """화면에서 judged_by를 ai로 보내도 내 판정으로 남는다."""
    _, q = call(srv, "POST", "/api/review/start", {"concept": "Checkpoint"})
    _, v = call(
        srv, "POST", "/api/review/answer",
        {"qid": q["id"], "answer": "a", "result": "correct", "judged_by": "ai"},
    )  # fmt: skip
    assert v["judged_by"] == "self" and v["pending_ai"]


def test_ai_grade_shown_separately(home: Path) -> None:
    q = start_question(home, "Checkpoint", "질문", ["기준"], surface="web")
    record_answer(home, q["id"], "답", "correct", judged_by="self", surface="web", on=D0)
    g = grade_pending(home, q["id"], "partial", note="thread_id를 빠뜨림")
    assert g["judged_by"] == "ai" and g["self_result"] == "correct"
    log = review.read_log(home)
    assert [e["type"] for e in log] == ["question", "verdict", "grade"]
    assert log[1]["result"] == "correct"  # 내 판정은 그대로
    (view,) = review.history(home)
    assert not view.pending
    text = review.format_view(view)
    assert "내 판정: 맞음" in text
    assert "AI 채점: 일부 (내 판정과 다름) — thread_id를 빠뜨림" in text
    assert "채점 대기" not in text
    assert "다음 복습 2026-11-26 (1일 뒤)" in text  # AI 채점(부분)으로 간격이 정해짐


def test_ai_grade_drives_signals(home: Path) -> None:
    q = start_question(home, "Checkpoint", "질문", ["기준"])
    record_answer(home, q["id"], "답", "correct", judged_by="self", on=D0)
    assert review.signals_reviews(home)[0].correct
    grade_pending(home, q["id"], "wrong")
    r = review.signals_reviews(home)[0]
    assert not r.correct and r.next_due == date(2026, 11, 26)


def test_grade_rules(home: Path) -> None:
    q = start_question(home, "Checkpoint", "질문", ["기준"])
    with pytest.raises(ReviewError, match="판정 기록이 없다"):
        grade_pending(home, q["id"], "correct")
    record_answer(home, q["id"], "답", "correct", judged_by="ai", on=D0)
    with pytest.raises(ReviewError, match="채점 대기가 아니다"):
        grade_pending(home, q["id"], "correct")
    q2 = start_question(home, "Checkpoint", "질문", ["기준"])
    record_answer(home, q2["id"], "답", "wrong", judged_by="self", on=D0)
    grade_pending(home, q2["id"], "wrong")
    with pytest.raises(ReviewError, match="이미 AI가 채점"):
        grade_pending(home, q2["id"], "correct")


def test_ai_review_is_not_pending(home: Path) -> None:
    q = start_question(home, "Checkpoint", "질문", ["기준"], surface="mcp")
    v = record_answer(home, q["id"], "답", "correct", judged_by="ai", surface="mcp", on=D0)
    assert v["pending_ai"] is False
    assert "AI 판정: 맞음" in review.format_view(review.history(home)[0])


def test_cli_log_pending(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = start_question(home, "Checkpoint", "질문 A", ["기준"])
    record_answer(home, a["id"], "답", "correct", judged_by="self", on=D0)
    b = start_question(home, "Checkpoint", "질문 B", ["기준"])
    record_answer(home, b["id"], "답", "correct", judged_by="self", on=D0)
    grade_pending(home, b["id"], "correct")
    assert main(["--home", str(home), "log", "--pending"]) == 0
    out = capsys.readouterr().out
    assert "질문 A" in out and "질문 B" not in out


def test_screen_bad_requests(srv: BrainwareServer) -> None:
    st, err = call(srv, "POST", "/api/review/start", {"concept": "없는 개념"})
    assert st == 400 and "개념이 없다" in err["error"]
    st, err = call(
        srv, "POST", "/api/review/answer", {"qid": "q-x", "answer": "a", "result": "correct"}
    )
    assert st == 400 and "질문이 먼저" in err["error"]
    st, _ = call(
        srv,
        "POST",
        "/api/review/start",
        {"concept": "Checkpoint"},
        **{"Content-Type": "text/plain"},
    )
    assert st == 400
    st, _ = call(
        srv, "POST", "/api/review/start", {"concept": "Checkpoint"}, Origin="http://evil.example"
    )
    assert st == 403


def test_screen_log_endpoint(srv: BrainwareServer, home: Path) -> None:
    q = start_question(home, "Checkpoint", "질문", ["기준"], surface="web")
    record_answer(home, q["id"], "답", "partial", judged_by="self", surface="web", on=D0)
    st, j = call(srv, "GET", "/api/review/log")
    assert st == 200 and j["items"][0]["pending"] is True
    assert "AI 채점: ⏳ 채점 대기" in j["items"][0]["text"]


def _page(srv: BrainwareServer, path: str) -> str:
    conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
    conn.request("GET", path, headers={"Host": f"127.0.0.1:{srv.port}", "X-Brainware-Key": KEY})
    html = conn.getresponse().read().decode("utf-8")
    conn.close()
    return html


def test_page_has_review_card(srv: BrainwareServer) -> None:
    html = _page(srv, "/deep")  # 깊이 보기: 지도 · 복습 카드 (첫 화면은 학습 대시보드)
    assert "내 판정" in html and "/api/review/answer" in html
    assert "innerHTML" not in html  # 글은 모두 textContent로 넣는다
    assert "<script src=" not in html  # 바깥 스크립트 없음


def test_first_page_is_dashboard(srv: BrainwareServer) -> None:
    html = _page(srv, "/")
    assert (
        "Brainware 학습 대시보드" in html and "/api/dashboard" in html and 'href: "/deep"' in html
    )
    assert "innerHTML" not in html and "<script src=" not in html and "@import" not in html


def test_screen_responses_have_no_denied_or_token(tmp_path: Path) -> None:
    """화면의 복습 API 응답에도 닫힌 범위 · 토큰이 없다."""
    from brainware.secret import Secret
    from leak import find_leaks

    token = "ntn_FAKE_TOKEN_web_5a6b7c8d"
    Secret(token)
    root = tmp_path / "vault"
    for rel, text in {
        f"{NOTES}/Checkpoint.md": f"# Checkpoint\n## SqliteSaver\n[[Work Note]] {token}\n",
        f"{PRIVATE}/Work Note.md": "SECRET-WORK-7f3a [[Checkpoint]]\n",
        f"{DIARY}/d.md": "SECRET-DIARY-91c2 [[Checkpoint]]\n",
    }.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root, ALLOW, DENY), (root,))
    s = BrainwareServer(port=0, key=KEY, home=h)
    s.start_background()
    try:
        outs: list[Any] = []
        _, q = call(s, "POST", "/api/review/start", {"concept": "Checkpoint"})
        outs.append(q)
        outs.append(
            call(
                s,
                "POST",
                "/api/review/answer",
                {"qid": q["id"], "answer": token, "result": "wrong"},
            )[1]
        )
        outs.append(call(s, "GET", "/api/review/log")[1])
        outs.append(call(s, "POST", "/api/review/start", {"concept": "Work Note"})[1])
    finally:
        s.shutdown()
        s.server_close()
    dump = json.dumps(outs, ensure_ascii=False)
    assert find_leaks(dump) == []
    assert token not in dump
    assert token not in (h / review.LOG_REL).read_text(encoding="utf-8")


def test_map_api_names_and_numbers_only(srv: BrainwareServer) -> None:
    """지도에는 이름과 숫자만 (본문 없음)."""
    st, m = call(srv, "GET", "/api/map")
    assert st == 200 and m["concepts"] == 1
    assert {"concepts", "edges", "strong", "areas", "hubs"} <= set(m)
    st, c = call(srv, "GET", "/api/concept?name=Checkpoint")
    assert st == 200 and c["text"].startswith("🧩 Checkpoint")
    st, _ = call(srv, "GET", "/api/map", **{"X-Brainware-Key": "wrong"})
    assert st == 403
