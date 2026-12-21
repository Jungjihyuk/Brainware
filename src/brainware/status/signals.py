"""모름 신호 입구: 입력 한 줄과 신호 기록으로 게이트 · 목록 · 지시문을 만드는 순수 함수.

물을지 · 어떤 개념인지는 메인 모델이 정한다. 여기서는 코드가 늘 같게 가를 수 있는 것만 한다:
- `said` — Orca가 붙인 묶음을 걷어 낸 사람의 말
- `gate` — 사람이 직접 한 짧은 말인가 (자동 실행 · 기계 표지 · 길이)
- `last_asked` · `declined` · `session_asked` — 신호 기록에서 거절 · 물음 상태
- `directive` — 고정 지시문에 묻지 말 목록을 붙인다 (코드가 뽑은 개념 이름은 넣지 않는다)

같은 입력 · 같은 기록이면 늘 같은 결과가 나온다 (시각 · 무작위 · 파일을 보지 않는다).
규칙과 문구는 `signal_rules`에만 있다. 재료를 모으고 기록하는 일은 훅 입구가 한다.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timedelta

from brainware.core.text import concept_key
from brainware.status import signal_rules as R
from brainware.status.signal_log import ASKED, DECLINED, GATE, JUDGED, Signal

__all__ = [
    "asked_in",
    "declined",
    "directive",
    "gate",
    "last_asked",
    "rule_for",
    "said",
    "session_asked",
    "week_line",
]


def _fold(s: str) -> str:
    return concept_key(s).casefold()


def _block(lines: list[str], i: int) -> tuple[list[str], int]:
    """`lines[i]`가 `<<<`이면 `>>>`까지의 안쪽 줄과 그다음 위치, 아니면 ([], i)."""
    if i >= len(lines) or lines[i].strip() != R.OPEN_MARK:
        return [], i
    j = i + 1
    while j < len(lines) and lines[j].strip() != R.CLOSE_MARK:
        j += 1
    return lines[i + 1 : j], j + 1


def _next(lines: list[str], i: int) -> int:
    while i < len(lines) and not lines[i].strip():
        i += 1
    return i


def said(prompt: str) -> str:
    """Orca가 붙인 묶음을 걷어 낸 사람의 말. 자동 실행이면 빈 글자.

    `[Orca …]`로 시작해 `]`로 끝나는 줄까지와 바로 뒤의 `<<< >>>` 묶음, `[Payload …]` 줄을 뺀다.
    `[Orca: their message]` 묶음이 있으면 그 안만 사람의 말이다. Orca 묶음이 없으면 그대로.
    """
    if R.AUTOMATION in prompt:
        return ""
    lines = prompt.splitlines()
    theirs: list[str] = []
    kept: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        head = line.lstrip()
        if head.startswith(R.PAYLOAD_LINE):
            i += 1
            continue
        if not head.startswith(R.ORCA_LINE):
            kept.append(line)
            i += 1
            continue
        mine = head.startswith(R.THEIR_MESSAGE)
        while i < len(lines):  # "]"로 끝나는 줄까지 (중간의 <<< >>>는 Orca의 자료)
            inner, after = _block(lines, i)
            if after != i:
                i = after
                continue
            done = lines[i].rstrip().endswith("]")
            i += 1
            if done:
                break
        inner, after = _block(lines, _next(lines, i))
        if after != _next(lines, i):
            i = after
            if mine:
                theirs += inner
    text = theirs if theirs else kept
    return "\n".join(text).strip()


def gate(text: str) -> str:
    """사람이 직접 한 짧은 말이 아니면 멈춘 이유, 맞으면 빈 글자. `text`는 `said`를 거친 말."""
    if not text.strip() or R.MACHINE.search(text):
        return R.REASON_MACHINE
    if len(text) > R.MAX_CHARS or len(text.strip().splitlines()) > R.MAX_LINES:
        return R.REASON_LONG
    return ""


def last_asked(sigs: list[Signal], session: str) -> list[str]:
    """이 세션의 마지막 일이 물음이면 그 개념들 (거절 판정 재료), 아니면 빈 목록."""
    last: list[str] = []
    for s in sigs:
        if s.session != session:
            continue
        if s.kind == ASKED:
            last = list(s.concepts)
        elif s.kind in (GATE, JUDGED, DECLINED):
            last = []
    return last


def _unique(names: Iterable[str], limit: int) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for n in names:
        key = _fold(n)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(n)
        if len(out) == limit:
            break
    return out


def declined(sigs: list[Signal], limit: int = R.LIST_MAX) -> list[str]:
    """모든 세션에서 거절한 개념 (최근 것부터, 겹침 없이)."""
    names = [c for s in reversed(sigs) if s.kind == DECLINED for c in s.concepts]
    return _unique(names, limit)


def session_asked(sigs: list[Signal], session: str, limit: int = R.LIST_MAX) -> list[str]:
    """이 세션에서 이미 물은 개념 (최근 것부터)."""
    names = [
        c for s in reversed(sigs) if s.kind == ASKED and s.session == session for c in s.concepts
    ]
    return _unique(names, limit)


def directive(
    declined: Iterable[str] = (),
    known: Iterable[str] = (),
    asked: Iterable[str] = (),
    projects: Iterable[str] = (),
    here: str = "",
) -> str:
    """메인 모델에게 넣을 지시: 고정 문장 + 묻지 말 목록 (빈 목록은 줄째 뺀다) + 프로젝트 두 줄.

    `projects`는 등록 프로젝트 이름, `here`는 작업 폴더가 든 등록 프로젝트 이름 (없으면 빈 글자).
    """
    lines = [R.DIRECTIVE]
    for label, names, limit in (
        ("거절함", declined, R.LIST_MAX),
        ("이미 앎", known, R.KNOWN_MAX),
        ("이 대화에서 이미 물음", asked, R.LIST_MAX),
    ):
        picked = _unique(names, limit)
        if picked:
            lines.append(f"묻지 않을 개념 — {label}: " + " · ".join(f"「{n}」" for n in picked))
    names = list(projects)
    if names:
        lines.append("등록 프로젝트: " + " · ".join(names))
    lines.append(f"작업 폴더 프로젝트: {here or '없음'}")
    return "\n".join(lines)


# --- 끝내기 훅 (답 쪽) · 통계 -------------------------------------------------------

_ASK_LINE = re.compile(r"[^\n]*남길까요[^\n]*")


def asked_in(message: str) -> list[str] | None:
    """답에 "남길까요?" 질문이 있으면 그 줄의 「개념」들, 없으면 None."""
    line = _ASK_LINE.search(message)
    if line is None:
        return None
    return [m.group(1).strip() for m in re.finditer(r"「([^」]+)」", line.group())]


WEEK = timedelta(days=7)


def week_line(sigs: list[Signal], now: datetime, span: timedelta = WEEK) -> str:
    """최근 7일 한 줄: 게이트 지남 · 물음 · 비율 · 멈춤(이유별) · 거절.

    물음은 같은 세션의 바로 앞 일이 게이트 지남인 것만 센다 — 게이트에서 멈춘 입력에 안내문만
    보고 물은 것과 옛 끝내기 훅 줄은 "지시 뒤 물음" 비율에 넣지 않는다.
    """
    passed = asked = no = 0
    stops: Counter[str] = Counter()
    before: dict[str, Signal] = {}
    for s in sigs:
        prev = before.get(s.session)
        before[s.session] = s
        if now - s.at > span:
            continue
        if s.kind == GATE and s.ask:
            passed += 1
        elif s.kind == GATE:
            stops[s.reason] += 1
        elif s.kind == ASKED and prev is not None and prev.kind == GATE and prev.ask:
            asked += 1
        elif s.kind == DECLINED:
            no += 1
    rate = f" ({asked * 100 // passed}%)" if passed else ""
    why = " · ".join(f"{r} {n}" for r, n in sorted(stops.items()))
    stopped = f"멈춤 {sum(stops.values())}" + (f" ({why})" if why else "")
    return f"최근 7일: 게이트 지남 {passed} · 물음 {asked}{rate} · {stopped} · 거절 {no}"


RULE_WINDOW = timedelta(hours=24)  # 모름을 남길 때 이만큼 안의 물음을 찾는다
HOOK_RULE = "hook"  # 모름 기록의 `rule`: Brainware 훅 지시 뒤에 물은 개념


def rule_for(sigs: list[Signal], concept: str, now: datetime) -> str:
    """24시간 안에 그 개념을 물은 줄이 있으면 `hook`, 없으면 빈 글자 (안내문만 보고 물음)."""
    key = _fold(concept)
    for s in reversed(sigs):
        if now - s.at > RULE_WINDOW:
            break
        if s.kind == ASKED and key in {_fold(c) for c in s.concepts}:
            return HOOK_RULE
    return ""
