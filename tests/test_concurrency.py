"""AC-C6: 여러 앱의 복습이 하나의 기록에 남고, 동시에 켜져도 기록이 깨지지 않는다.

여러 프로세스(다른 앱처럼)가 같은 기록 폴더에 동시에 질문 · 판정 · AI 채점을 쓴다.
"""

from __future__ import annotations

import json
import multiprocessing as mp
from multiprocessing.queues import Queue
from pathlib import Path

import pytest

from brainware.interfaces.cli import main
from brainware.workflows import review

N_PROC = 6
PER_PROC = 25


def _worker(home: str, surface: str, judged_by: str, out: Queue[list[str]]) -> None:
    h = Path(home)
    ids: list[str] = []
    for i in range(PER_PROC):
        q = review.start_question(h, "Checkpoint", f"{surface} 질문 {i}", ["기준"], surface=surface)
        review.record_answer(h, q["id"], f"답 {i}", "correct", judged_by=judged_by, surface=surface)
        if judged_by == "self" and i % 2 == 0:
            review.grade_pending(h, q["id"], "partial", surface="mcp:claude-code")
        ids.append(str(q["id"]))
    out.put(ids)


def test_concurrent_writers_keep_one_valid_log(tmp_path: Path) -> None:
    home = tmp_path / "home"
    surfaces = [
        ("mcp:claude-code", "ai"),
        ("mcp:codex", "ai"),
        ("mcp:claude-desktop", "ai"),
        ("web", "self"),
        ("cli", "self"),
        ("mcp:codex-desktop", "ai"),
    ][:N_PROC]
    ctx = mp.get_context("spawn")
    q: Queue[list[str]] = ctx.Queue()
    procs = [ctx.Process(target=_worker, args=(str(home), s, j, q)) for s, j in surfaces]
    for p in procs:
        p.start()
    for p in procs:
        p.join(60)
        assert p.exitcode == 0
    ids: list[str] = []
    for _ in procs:
        ids += q.get(timeout=5)
    assert len(ids) == len(set(ids)) == N_PROC * PER_PROC

    raw = (home / review.LOG_REL).read_text(encoding="utf-8").splitlines()
    events = [json.loads(line) for line in raw]  # 한 줄이라도 깨졌으면 여기서 실패
    n_grades = sum(1 for _, j in surfaces if j == "self") * ((PER_PROC + 1) // 2)
    assert len(events) == N_PROC * PER_PROC * 2 + n_grades
    by_type: dict[str, int] = {}
    for e in events:
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
    assert by_type == {"question": 150, "verdict": 150, "grade": n_grades}
    # 질문마다 판정 하나, 그 판정은 질문보다 뒤
    pos = {(e["type"], e.get("id") or e["qid"]): i for i, e in enumerate(events)}
    for i in ids:
        assert pos[("question", i)] < pos[("verdict", i)]
    # 모든 앱이 한 기록에
    assert {e["surface"] for e in events if e["type"] == "verdict"} == {s for s, _ in surfaces}
    views = review.history(home)
    assert len(views) == 150 and all(v.verdict is not None for v in views)


def test_log_by_surface(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    home = tmp_path / "home"
    for s, j in (("mcp:claude-code", "ai"), ("web", "self"), ("cli", "self")):
        qq = review.start_question(home, "Checkpoint", f"{s} 질문", ["기준"], surface=s)
        review.record_answer(home, qq["id"], "답", "correct", judged_by=j, surface=s)
    assert main(["--home", str(home), "log", "--by-surface"]) == 0
    out = capsys.readouterr().out
    assert "mcp:claude-code 1" in out and "web 1" in out and "cli 1" in out
