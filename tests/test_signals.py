"""모름 신호: 기록(`signals.jsonl`)과 입구 게이트 · 목록 · 지시문."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from brainware.core.model import UNKNOWN, Event
from brainware.status import events, signal_log, signal_rules, signals
from brainware.status.signal_log import ASKED, DECLINED, GATE, JUDGED, Signal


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


# --- 게이트 ------------------------------------------------------------------

AGENT_MAIL = (
    "──── From: ORCA_SESSION_ID:5E90 (orca_session_id:5e90) (status) ────\n"
    "Subject: W-020 결과\nMCP Apps가 뭐야?\n[Agent mail. Status never wakes]"
)


@pytest.mark.parametrize(
    ("prompt", "reason"),
    [
        (AGENT_MAIL, signal_rules.REASON_MACHINE),
        ("[Agent mail. Status never wakes] KV 캐시가 뭐야", signal_rules.REASON_MACHINE),
        (
            "<task-notification><task-id>a1</task-id></task-notification>",
            signal_rules.REASON_MACHINE,
        ),
        ("<command-name>/compact</command-name>", signal_rules.REASON_MACHINE),
        ("가" * 501, signal_rules.REASON_LONG),
        ("\n".join(f"줄 {i}" for i in range(13)), signal_rules.REASON_LONG),
        ("MCP Apps는 무슨 기술이야?", ""),
        ("가" * 500, ""),
        ("\n".join(f"줄 {i}" for i in range(12)), ""),
    ],
)
def test_gate_stops_machine_marks_and_long_input(prompt: str, reason: str) -> None:
    """기계 표지 · 500자 · 12줄을 넘는 입력은 멈추고, 사람이 친 짧은 말은 지난다."""
    assert signals.gate(prompt) == reason


def _sig(session: str, kind: str, names: tuple[str, ...] = (), ask: bool = False) -> Signal:
    return Signal(datetime(2026, 12, 20, 10), session, kind, list(names), ask)


def test_last_asked_is_only_the_latest_question_in_this_session() -> None:
    """직전 일이 물음일 때만 거절 재료가 된다 (그 뒤 새 입력이 지나면 사라진다)."""
    sigs = [_sig("s1", GATE, ask=True), _sig("s1", ASKED, ("MoE",)), _sig("s2", GATE, ask=True)]
    assert signals.last_asked(sigs, "s1") == ["MoE"]
    assert signals.last_asked([*sigs, _sig("s1", GATE, ask=True)], "s1") == []
    assert signals.last_asked(sigs, "s2") == []


def test_declined_spans_sessions_and_asked_stays_in_session() -> None:
    """거절은 모든 세션에서 최근 것부터 겹침 없이, 이미 물음은 이 세션 것만."""
    sigs = [
        _sig("s1", DECLINED, ("MoE",)),
        _sig("s2", DECLINED, ("양자화", "moe")),
        _sig("s2", ASKED, ("KV 캐시",)),
    ]
    assert signals.declined(sigs) == ["양자화", "moe"]
    assert signals.session_asked(sigs, "s2") == ["KV 캐시"]
    assert signals.session_asked(sigs, "s1") == []
    many = [_sig("s", DECLINED, (f"개념 {i}",)) for i in range(40)]
    assert len(signals.declined(many)) == signal_rules.LIST_MAX


def test_directive_is_fixed_text_plus_lists() -> None:
    """지시문은 고정 문장 + 비지 않은 목록만. 개념 이름을 지어내지 않는다."""
    plain = signals.directive()
    assert plain == signal_rules.DIRECTIVE
    assert "확실할 때만" in plain and "확실하지 않으면 묻지 않습니다" in plain
    assert "dashboard(known=개념, yes=false" in plain
    full = signals.directive(["MoE"], ["양자화"], ["KV 캐시"])
    assert "묻지 않을 개념 — 거절함: 「MoE」" in full
    assert "묻지 않을 개념 — 이미 앎: 「양자화」" in full
    assert "묻지 않을 개념 — 이 대화에서 이미 물음: 「KV 캐시」" in full


def test_week_line_counts_only_the_last_seven_days() -> None:
    now = datetime(2026, 12, 20, 10)
    old = Signal(datetime(2026, 12, 1), "s0", GATE, ask=True)
    sigs = [
        old,
        _sig("s1", GATE, ask=True),
        _sig("s1", GATE, ask=True),
        Signal(datetime(2026, 12, 20, 10), "s1", ASKED, ["MoE"], project="/p"),
        _sig("s0", ASKED, ("양자화",)),  # 옛 끝내기 훅 줄 (프로젝트 없음)은 세지 않는다
    ]
    sigs.append(Signal(now, "s2", GATE, reason=signal_rules.REASON_MACHINE))
    line = signals.week_line(sigs, now)
    assert line == "최근 7일: 게이트 지남 2 · 물음 1 (50%) · 멈춤 1 (기계 표지 1) · 거절 0"
    assert signals.week_line([], now) == "최근 7일: 게이트 지남 0 · 물음 0 · 멈춤 0 · 거절 0"
