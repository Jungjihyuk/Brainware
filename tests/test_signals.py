"""모름 신호: 기록(`signals.jsonl`)과 판정."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from brainware.core.model import UNKNOWN, Event
from brainware.status import events, signal_log, signal_rules, signals
from brainware.status.signal_log import ASKED, DECLINED, JUDGED, MISSED, Signal
from signal_cases import ANSWER_TERMS, CASES, CODE_NAMES, VAULT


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


# --- 판정 -------------------------------------------------------------------


def _ctx() -> signals.Context:
    return signals.Context(vault=VAULT, answer_terms=ANSWER_TERMS, code_names=CODE_NAMES)


@pytest.mark.parametrize(("prompt", "rule", "ask", "names"), CASES)
def test_fixed_cases(prompt: str, rule: str, ask: bool, names: tuple[str, ...]) -> None:
    """고정 질문 묶음의 문장마다 기대한 규칙 · 물을지 · 개념 이름으로 판정한다."""
    j = signals.judge(prompt, _ctx())
    assert (j.rules[:1], j.ask, j.concepts) == (((rule,) if rule else ()), ask, names)
    if ask:
        assert j.strength == signal_rules.STRENGTH[rule]


def test_judgment_is_the_same_every_run() -> None:
    """같은 입력 · 같은 재료면 세 번 돌려도 글자까지 같다."""
    runs = [[repr(signals.judge(c[0], _ctx())) for c in CASES] for _ in range(3)]
    assert runs[0] == runs[1] == runs[2]


def test_excluded_cases_say_why() -> None:
    assert signals.judge("테스트 돌려 줘", _ctx()).reason == "작업 지시"
    assert signals.judge("pace_rules 뭐야", _ctx()).reason == "저장소 안 이름"


def test_directive_names_concept_and_place() -> None:
    j = signals.judge("MCP Apps는 무슨 기술이야?", _ctx())
    inside = signals.directive(j, in_project=True)
    assert (
        "「MCP Apps」를 이 프로젝트의 모름으로 남길까요?" in inside and "맨 끝에 한 줄로" in inside
    )
    assert "학습 목록에 남길까요?" in signals.directive(j, in_project=False)
    assert signals.directive(signals.judge("오늘 날씨 좋다"), in_project=True) == ""


# --- 기록 판정 · 뺄 것 · 거절 · 놓침 ---------------------------------------------


def _sig(session: str, kind: str, names: tuple[str, ...] = (), ask: bool = False,
         h: str = "") -> Signal:  # fmt: skip
    return Signal(datetime(2026, 12, 20, 10), session, kind, list(names), ask, prompt_hash=h)


def test_same_concept_asked_again_is_a6_and_review_confusion_is_c1() -> None:
    """다른 때에 묻기로 판정한 개념을 또 물으면 A6(강), 복습이 헷갈림이면 C1이 더해진다."""
    old = [_sig("s0", JUDGED, ("KV 캐시",), ask=True)]
    ctx = signals.session_facts(old, "s1", _ctx())
    j = signals.judge("근데 KV 캐시가 뭐야", ctx)
    assert j.rules == ("A1", "A6") and j.strength == signal_rules.STRONG and j.ask
    c1 = signals.judge("MoE는 어떻게 동작해?", replace(_ctx(), confused=frozenset({"moe"})))
    assert c1.rules == ("A1", "C1") and c1.ask


def test_known_asked_and_declined_are_not_asked_again() -> None:
    """이미 앎 · 이 세션에서 이미 물음 · 거절한 개념은 묻지 않고, 이유를 남긴다."""
    known = replace(_ctx(), known=frozenset({"kv 캐시"}))
    assert signals.judge("KV 캐시가 뭐야", known).reason == "이미 앎"
    sigs = [_sig("s1", ASKED, ("양자화",)), _sig("s1", DECLINED, ("MoE",))]
    ctx = signals.session_facts(sigs, "s1", _ctx())
    assert (
        signals.judge("양자화가 뭐야", ctx).ask,
        signals.judge("양자화가 뭐야", ctx).reason,
    ) == (
        False,
        "이미 물음",
    )
    assert signals.judge("MoE가 뭐야", ctx).reason == "거절함"
    other = signals.session_facts(sigs, "s2", _ctx())  # 다른 세션에서는 다시 묻는다
    assert signals.judge("양자화가 뭐야", other).ask


def test_decline_after_asking_is_recorded_as_declined() -> None:
    sigs = [_sig("s1", JUDGED, ("MCP Apps",), ask=True), _sig("s1", ASKED, ("MCP Apps",))]
    j = signals.judge("아니 괜찮아", signals.session_facts(sigs, "s1", _ctx()))
    assert (j.event, j.ask, j.concepts) == (DECLINED, False, ("MCP Apps",))
    assert signals.judge("아니 괜찮아", _ctx()).event == JUDGED  # 묻지 않았으면 거절이 아님


def test_missed_report_then_same_sentence_is_caught() -> None:
    """신호 없던 문장 뒤 "왜 안 물어봐?" → 놓침으로 돌려주고, 기록되면 같은 문장을 잡는다."""
    quiet = "Rust의 소유권 개념 정리 좀"
    assert not signals.judge(quiet, _ctx()).ask
    h = signal_log.fingerprint(quiet)
    sigs = [_sig("s1", JUDGED, h=h)]
    rep = signals.judge("왜 안 물어봐?", signals.session_facts(sigs, "s1", _ctx()))
    assert (rep.event, rep.about, rep.rules) == (MISSED, h, ("M",))
    sigs.append(Signal(datetime(2026, 12, 20, 11), "s1", MISSED, prompt_hash=h))
    again = signals.judge(quiet, signals.session_facts(sigs, "s9", _ctx()))
    assert again.ask and "M" in again.rules and again.strength == signal_rules.STRONG


def test_answer_terms_skip_sentences_and_code_fragments() -> None:
    """답 용어에는 문장 · 따옴표 · 코드 조각 · 기호가 들어가지 않는다."""
    msg = (
        '고칠 곳은 **"Query를 계속 보정한다"** 는 부분입니다.\n- **Query:** 질문\n'
        "즉 **메모리를 더 써서 계산 시간을 줄이는 기술**입니다. `...` "
        "`model.newCache(...)` `postMessage` **KV 캐시** 「iframe」"
    )
    assert signals.answer_terms(msg, VAULT) == ["Query", "postMessage", "KV 캐시", "iframe"]
