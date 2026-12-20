"""모름 신호 입구: 입력 한 줄과 신호 기록으로 게이트 · 목록 · 지시문을 만드는 순수 함수.

물을지 · 어떤 개념인지는 메인 모델이 정한다. 여기서는 코드가 늘 같게 가를 수 있는 것만 한다:
- `gate` — 사람이 직접 한 짧은 말인가 (기계 표지 · 길이)
- `last_asked` · `declined` · `session_asked` — 신호 기록에서 거절 · 물음 상태
- `directive` — 고정 지시문에 묻지 말 목록을 붙인다 (코드가 뽑은 개념 이름은 넣지 않는다)

같은 입력 · 같은 기록이면 늘 같은 결과가 나온다 (시각 · 무작위 · 파일을 보지 않는다).
규칙과 문구는 `signal_rules`에만 있다. 재료를 모으고 기록하는 일은 훅 입구가 한다.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime, timedelta

from brainware.core.text import concept_key
from brainware.status import signal_rules as R
from brainware.status.signal_log import ASKED, DECLINED, GATE, JUDGED, REPROMPTED, Signal

__all__ = [
    "answer_terms",
    "asked_in",
    "declined",
    "directive",
    "gate",
    "last_asked",
    "pending",
    "rule_for",
    "session_asked",
    "terms_in",
]


def _fold(s: str) -> str:
    return concept_key(s).casefold()


def gate(prompt: str) -> str:
    """사람이 직접 한 짧은 말이 아니면 멈춘 이유, 맞으면 빈 글자."""
    if R.MACHINE.search(prompt):
        return R.REASON_MACHINE
    if len(prompt) > R.MAX_CHARS or len(prompt.strip().splitlines()) > R.MAX_LINES:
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
    declined: Iterable[str] = (), known: Iterable[str] = (), asked: Iterable[str] = ()
) -> str:
    """메인 모델에게 넣을 지시: 고정 문장 + 묻지 말 목록 (빈 목록은 줄째 뺀다)."""
    lines = [R.DIRECTIVE]
    for label, names in (
        ("거절함", declined),
        ("이미 앎", known),
        ("이 대화에서 이미 물음", asked),
    ):
        picked = _unique(names, R.LIST_MAX)
        if picked:
            lines.append(f"묻지 않을 개념 — {label}: " + " · ".join(f"「{n}」" for n in picked))
    return "\n".join(lines)


# --- 끝내기 훅 (답 쪽) ---------------------------------------------------------------

_ASCII = re.compile(r"[A-Za-z0-9]")
_MARKED = re.compile(r"`([^`\n]{2,40})`|「([^」\n]{1,40})」|\*\*([^*\n]{2,40})\*\*")
_ASK_LINE = re.compile(r"[^\n]*남길까요[^\n]*")
_CODE_LIKE = re.compile(
    r"[/\\]|\(\)|_|\.(?:py|ts|tsx|js|jsx|md|json|toml|yaml|yml|sh|rs|go|java|kt|swift)$"
)
ANSWER_TERMS_MAX = 10


def _bounded(text: str, start: int, end: int, term: str) -> bool:
    """영문 · 숫자로 시작하거나 끝나는 용어는 앞뒤가 영문 · 숫자가 아니어야 한다."""
    if _ASCII.match(term[0]) and start > 0 and _ASCII.match(text[start - 1]):
        return False
    return not (_ASCII.match(term[-1]) and end < len(text) and _ASCII.match(text[end]))


def terms_in(text: str, vault: dict[str, str]) -> list[str]:
    """글에 나온 볼트 용어 (긴 것부터 겹치지 않게, 나온 순서대로)."""
    low = _fold(text)
    taken: list[tuple[int, int, str]] = []
    for key in sorted(vault, key=lambda k: (-len(k), k)):
        if len(key) < 2:
            continue
        start = low.find(key)
        while start >= 0:
            end = start + len(key)
            free = all(end <= a or start >= b for a, b, _ in taken)
            if free and _bounded(low, start, end, key):
                taken.append((start, end, vault[key]))
            start = low.find(key, start + 1)
    return [name for _, _, name in sorted(taken)]


def answer_terms(message: str, vault: dict[str, str]) -> list[str]:
    """AI 답의 용어: 볼트 용어와 `코드` · 「괄호」 · **굵게** 표시한 말 (나온 순서, 최대 10개)."""
    found: list[tuple[int, str]] = []
    for m in _MARKED.finditer(message):
        found.append((m.start(), next(g for g in m.groups() if g).strip()))
    low = _fold(message)
    for name in terms_in(message, vault):
        found.append((low.find(_fold(name)), name))
    out: list[str] = []
    for _, raw in sorted(found):
        name = raw.strip().rstrip(":：").strip()
        if _term_ok(name) and name not in out:
            out.append(name)
    return out[:ANSWER_TERMS_MAX]


_NOT_TERM = re.compile(r"[\"“”'‘’(){}\[\]=<>;,…]|\.\.|[.?!]$")


def _term_ok(name: str) -> bool:
    """용어로 쓸 만한가: 세 낱말 이하, 글자가 있고, 문장 · 코드 조각 · 따옴표가 아님."""
    return (
        bool(name)
        and len(name.split()) <= 3
        and re.search(r"[A-Za-z가-힣]", name) is not None
        and _NOT_TERM.search(name) is None
        and not _CODE_LIKE.search(name)
    )


def asked_in(message: str) -> list[str] | None:
    """답에 "남길까요?" 질문이 있으면 그 줄의 「개념」들, 없으면 None."""
    line = _ASK_LINE.search(message)
    if line is None:
        return None
    return [m.group(1).strip() for m in re.finditer(r"「([^」]+)」", line.group())]


def pending(sigs: list[Signal]) -> Signal | None:
    """이 세션의 마지막 판정이 "묻기"이고 그 뒤에 물음 · 다시 쓰게 함이 없으면 그 판정."""
    last: Signal | None = None
    for s in sigs:
        if s.kind in (JUDGED, GATE):
            last = s if s.ask else None
        elif s.kind in (ASKED, REPROMPTED):
            last = None
    return last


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
