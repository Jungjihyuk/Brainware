"""모름 신호: 기록(`signals.jsonl`)과 판정."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from brainware.core.model import UNKNOWN, Event
from brainware.status import events, signal_log
from brainware.status.signal_log import ASKED, JUDGED, Signal


def test_signal_log_appends_and_reads_by_session(tmp_path: Path) -> None:
    """판정 · 물음 줄이 덧붙고, 세션으로 골라 읽히며, 빈 칸은 적지 않는다."""
    at = datetime(2026, 12, 20, 10)
    h = signal_log.fingerprint("MCP Apps는  무슨 기술이야?")
    signal_log.record(tmp_path, Signal(at, "s1", JUDGED, ["MCP Apps"], True, ["A1"], "중",
                                       prompt_hash=h, project="/p"))  # fmt: skip
    signal_log.record(tmp_path, Signal(at, "s2", ASKED, ["MoE"]))
    raw = [json.loads(x) for x in signal_log.log_path(tmp_path).read_text().splitlines()]
    assert "ask" not in raw[1] and "reason" not in raw[1] and "prompt_hash" not in raw[1]
    assert all("무슨" not in json.dumps(r, ensure_ascii=False) for r in raw)  # 문장은 적지 않음
    got = signal_log.read(tmp_path, "s1")
    assert [(s.kind, s.concepts, s.ask, s.rules, s.strength) for s in got] == [
        (JUDGED, ["MCP Apps"], True, ["A1"], "중")
    ]
    assert len(signal_log.read(tmp_path)) == 2


def test_fingerprint_ignores_case_and_spacing() -> None:
    assert signal_log.fingerprint("MCP  Apps 뭐야") == signal_log.fingerprint(" mcp apps 뭐야 ")
    assert signal_log.fingerprint("MCP Apps 뭐야") != signal_log.fingerprint("MCP Apps 뭐야?")


def test_unknown_keeps_rule_and_old_rows_still_read(tmp_path: Path) -> None:
    """모름에 규칙 번호가 남고, 규칙이 없는 줄은 칸 없이 옛 모양 그대로 읽힌다."""
    at = datetime(2026, 12, 20, 10)
    events.record(tmp_path, Event(at, UNKNOWN, "mcp", "MCP Apps", refs=["MCP Apps"], rule="A1"))
    events.record(tmp_path, Event(at, UNKNOWN, "cli", "MoE", refs=["MoE"]))
    raw = [json.loads(x) for x in events.log_path(tmp_path).read_text().splitlines()]
    assert raw[0]["rule"] == "A1" and "rule" not in raw[1]
    assert [e.rule for e in events.from_own(tmp_path)] == ["A1", ""]
