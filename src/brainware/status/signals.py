"""모름 신호 판정: 입력 한 줄과 재료(`Context`)를 받아 물을지 정하는 순수 함수.

같은 입력 · 같은 재료면 늘 같은 결과가 나온다 (시각 · 무작위 · 파일을 보지 않는다).
규칙과 말투는 `signal_rules`에만 있다. 재료를 모으고 기록하는 일은 훅 입구가 한다.

판정 순서:
1. 말 판정 — `SPEECH_ORDER` 순서로 처음 맞은 상황 하나
2. 개념 이름 — 말투 자리 → 그 안의 볼트 용어 · 영문 덩어리 → 입력 전체의 볼트 용어 → 영문 덩어리
   (되물음 · 고백에서 이름이 없으면 직전 답의 용어)
3. 코드 이름으로 보이는 것은 개념에서 뺀다
4. 기록 판정 — 같은 개념을 전에도 묻기로 판정했으면 A6, 복습이 헷갈림 · 때 지남이면 C1,
   놓쳤다고 알린 문장과 지문이 같으면 M
5. 뺄 것 — 이미 앎 · 이 세션에서 이미 물음 · 거절함
6. 강 · 중이면 묻는다

놓침 신고("왜 안 물어봐?")와 거절("아니, 괜찮아")은 판정 대신 그 일을 돌려준다 (`Judgment.event`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from brainware.core.text import concept_key
from brainware.status import signal_rules as R
from brainware.status.signal_log import (
    ANSWERED,
    ASKED,
    DECLINED,
    JUDGED,
    MISSED,
    REPROMPTED,
    Signal,
    fingerprint,
)

__all__ = [
    "Context",
    "Judgment",
    "answer_terms",
    "asked_in",
    "directive",
    "judge",
    "pending",
    "rule_for",
    "session_facts",
    "terms_in",
]

_LATIN = re.compile(r"[A-Za-z][A-Za-z0-9.+#-]*(?:\s+[A-Za-z0-9][A-Za-z0-9.+#-]*)*")
_EXC = re.compile(r"\b\w*(?:Error|Exception)\b")
_PUNCT = " \t\n'\"`“”‘’()[]{}<>,.!?;:~「」"
_ASCII = re.compile(r"[A-Za-z0-9]")


@dataclass(frozen=True)
class Context:
    """판정 재료. 훅 입구가 기록 · 색인에서 모아 준다 (판정은 파일을 보지 않는다).

    `vault`는 볼트 용어의 접은 열쇠 → 보여 줄 이름, `answer_terms`는 직전 AI 답의 용어,
    `code_names`는 세션 폴더 저장소 안의 파일 이름(접은 글자).
    """

    vault: dict[str, str] = field(default_factory=dict[str, str])
    answer_terms: tuple[str, ...] = ()
    code_names: frozenset[str] = frozenset()
    known: frozenset[str] = frozenset()  # 이미 앎 (접은 이름)
    confused: frozenset[str] = frozenset()  # 복습이 헷갈림 · 때 지남 (접은 이름)
    asked_before: frozenset[str] = frozenset()  # 다른 때에 묻기로 판정한 개념 (접은 이름)
    session_asked: frozenset[str] = frozenset()  # 이 세션에서 이미 물은 개념
    session_declined: frozenset[str] = frozenset()  # 이 세션에서 거절한 개념
    last_asked: tuple[str, ...] = ()  # 직전 답에서 물은 개념 (거절 판정)
    quiet_hash: str = ""  # 이 세션의 직전 "안 묻기" 입력 지문 (놓침 신고)
    missed: frozenset[str] = frozenset()  # 놓쳤다고 알린 입력 지문


@dataclass(frozen=True)
class Judgment:
    """판정 하나: 물을지 · 걸린 규칙 · 세기 · 개념 이름 · 묻지 않는 이유."""

    ask: bool
    rules: tuple[str, ...] = ()
    strength: str = R.NONE
    concepts: tuple[str, ...] = ()
    reason: str = ""
    event: str = JUDGED  # JUDGED · DECLINED · MISSED
    about: str = ""  # MISSED: 놓친 입력의 지문


def _fold(s: str) -> str:
    return concept_key(s).casefold()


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


def _latin(text: str) -> str:
    """가장 긴 영문 덩어리 (같으면 앞의 것)."""
    best = ""
    for m in _LATIN.finditer(text):
        chunk = m.group().strip(".-")
        if len(chunk) > len(best):
            best = chunk
    return best


def _words(text: str) -> list[str]:
    words = [w.strip(_PUNCT) for w in text.split()]
    words = [w for w in words if w]
    while words and words[0] in R.FILLERS:
        words = words[1:]
    return words


def _clean(phrase: str) -> str:
    words = _words(phrase)
    cut = next((i for i, w in enumerate(words) if R.CUT_AFTER.search(w)), len(words) - 1)
    words = words[: cut + 1]
    while words and words[-1] in R.TRAILING:
        words = words[:-1]
    if not words or all(w in R.VAGUE for w in words):
        return ""
    words[-1] = R.PARTICLE.sub("", words[-1]) or words[-1]
    if len(words) > 3:
        return ""  # 네 낱말 넘는 자리는 개념 이름이 아니라 문장이다
    return " ".join(words)


def _slot(prompt: str) -> str:
    """질문 말투 앞의 개념 자리 ("MCP Apps는 무슨 기술" → "MCP Apps")."""
    m = R.SLOT_BEFORE.search(prompt)
    if m is None:
        return ""
    clause = re.split(r"[.?!\n]\s*", prompt[: m.start()])[-1]  # 말투가 든 문장 안에서만
    return _clean(clause)


def _head(prompt: str) -> str:
    """문장 첫머리의 주제 ("X는 Y라는 거 맞지?" → "X")."""
    words = _words(prompt)
    for i, w in enumerate(words[:3]):
        if re.search(r"(?:은|는|이란|란)$", w):
            return _clean(" ".join(words[: i + 1]))
    return ""


def _code(name: str, ctx: Context) -> bool:
    if R.CODE_LIKE.search(name) or name.casefold() in ctx.code_names:
        return True
    return any(w.casefold() in ctx.code_names for w in name.split())


LATIN_WORDS = 8  # 개념 자리가 없을 때 영문 덩어리를 이름으로 삼는 입력 길이 (낱말 수)


def _pick(phrase: str, prompt: str, ctx: Context) -> list[str]:
    """개념 자리 → 그 안의 볼트 용어 · 영문 덩어리 → 입력 전체의 볼트 용어 → 영문 덩어리."""
    if phrase:
        whole = ctx.vault.get(_fold(phrase))
        if whole or len(phrase.split()) <= 3:
            return [whole or phrase]  # 자리 전체가 개념 이름 ("MCP Apps"가 "MCP"로 줄지 않게)
        inside = terms_in(phrase, ctx.vault)
        lat = _latin(phrase)
        return inside[:1] or ([lat] if lat else [phrase])
    found = terms_in(prompt, ctx.vault)
    if found:
        return found[:1]
    if len(prompt.split()) > LATIN_WORDS:
        return []  # 긴 글에서 아무 영문 덩어리나 이름으로 삼지 않는다
    lat = _latin(prompt)
    return [lat] if lat else []


def _speech(prompt: str) -> str:
    """말 판정: 처음 맞은 상황 번호, 없으면 빈 글자."""
    hits = {
        "A2": R.CONFESS.search(prompt),
        "A3": R.REASK.search(prompt),
        "A5": R.CONFIRM.search(prompt),
        "A4": R.COMPARE.search(prompt),
        "B1": R.ERROR_TEXT.search(prompt) and R.ERROR_ASK.search(prompt),
        "A1": R.QUESTION.search(prompt),
    }
    return next((rule for rule in R.SPEECH_ORDER if hits[rule]), "")


def _concepts(rule: str, prompt: str, ctx: Context) -> list[str]:
    if rule == "A4":
        m = R.COMPARE.search(prompt)
        assert m is not None
        return [x for x in (_clean(m.group("x")), _clean(m.group("y"))) if x]
    if rule == "B1":
        exc = _EXC.search(prompt)
        return [exc.group()] if exc else _pick("", prompt, ctx)
    if rule == "A5":
        return _pick(_head(prompt) or _slot(prompt), prompt, ctx)
    own = _pick(_slot(prompt), prompt, ctx)
    if rule in ("A2", "A3") and not own:
        return list(ctx.answer_terms[:1])  # 이름 없이 되묻거나 고백하면 직전 답의 용어
    return own


def _exclude(names: list[str], ctx: Context) -> tuple[list[str], str]:
    """뺄 것을 뺀다. 남은 이름과, 모두 빠졌을 때 마지막 이유."""
    kept: list[str] = []
    reason = ""
    for n in names:
        key = _fold(n)
        if not n or n in kept:
            continue
        if _code(n, ctx):
            reason = "저장소 안 이름"
        elif key in ctx.known:
            reason = "이미 앎"
        elif key in ctx.session_declined:
            reason = "거절함"
        elif key in ctx.session_asked:
            reason = "이미 물음"
        else:
            kept.append(n)
    return kept, reason


def judge(prompt: str, ctx: Context | None = None) -> Judgment:
    """입력 한 줄을 판정한다. 같은 입력 · 같은 재료면 늘 같은 결과."""
    ctx = ctx or Context()
    if R.MISSED.search(prompt) and ctx.quiet_hash:
        return Judgment(True, ("M",), R.STRONG, (), event=MISSED, about=ctx.quiet_hash)
    if R.DECLINE.search(prompt) and ctx.last_asked:
        return Judgment(False, concepts=ctx.last_asked, reason="거절함", event=DECLINED)
    rule = _speech(prompt)
    reported = fingerprint(prompt) in ctx.missed
    if not rule and not reported:
        reason = "작업 지시" if R.COMMAND.search(prompt) else ""
        return Judgment(False, reason=reason)
    names = _concepts(rule, prompt, ctx) if rule else _pick(_slot(prompt), prompt, ctx)
    kept, reason = _exclude(names, ctx)
    rules = [rule] if rule else []
    if reported:
        rules.append("M")
    folded = {_fold(n) for n in kept}
    if folded & ctx.asked_before:
        rules.append("A6")
    if folded & ctx.confused:
        rules.append("C1")
    strength = R.STRONG if any(R.STRENGTH[r] == R.STRONG for r in rules) else R.MEDIUM
    if not names:
        return Judgment(False, tuple(rules), strength, (), "이름 없음")
    if not kept:
        return Judgment(False, tuple(rules), strength, (), reason)
    return Judgment(strength in R.ASK_STRENGTHS, tuple(rules), strength, tuple(kept))


def session_facts(sigs: list[Signal], session: str, base: Context | None = None) -> Context:
    """신호 기록에서 판정 재료의 기록 쪽 칸을 채운 `Context` (나머지는 `base`). 읽기만 한다.

    다른 세션 · 이 세션 모두에서 묻기로 판정한 개념은 `asked_before`(지금 입력 전까지),
    이 세션에서 실제로 물은 · 거절한 개념, 직전 답의 용어 · 물은 개념, 직전 "안 묻기" 지문,
    놓쳤다고 알린 지문을 모은다.
    """
    before: set[str] = set()
    asked: set[str] = set()
    declined: set[str] = set()
    missed: set[str] = set()
    answer: tuple[str, ...] = ()
    last_asked: tuple[str, ...] = ()
    quiet = ""
    for s in sigs:
        if s.kind == MISSED and s.prompt_hash:
            missed.add(s.prompt_hash)
        if s.kind == JUDGED and s.ask:
            before.update(_fold(c) for c in s.concepts)
        if s.session != session:
            continue
        if s.kind == JUDGED:
            quiet = "" if s.ask else s.prompt_hash
            last_asked = ()
        elif s.kind == ANSWERED:
            answer = tuple(s.concepts)
        elif s.kind == ASKED:
            asked.update(_fold(c) for c in s.concepts)
            last_asked = tuple(s.concepts)
        elif s.kind == DECLINED:
            declined.update(_fold(c) for c in s.concepts)
    return replace(
        base or Context(),
        asked_before=frozenset(before),
        session_asked=frozenset(asked),
        session_declined=frozenset(declined),
        answer_terms=answer,
        last_asked=last_asked,
        quiet_hash=quiet,
        missed=frozenset(missed),
    )


def directive(j: Judgment, in_project: bool) -> str:
    """AI에게 넣을 지시 한 단락. 묻지 않는 판정이면 빈 글자."""
    if not j.ask:
        return ""
    where = R.DIRECTIVE_PROJECT if in_project else R.DIRECTIVE_LEARNING
    names = " · ".join(f"「{c}」" for c in j.concepts) or "「(방금 이야기한 개념)」"
    last = (j.concepts[-1] if j.concepts else "개념")[-1]
    batchim = "가" <= last <= "힣" and (ord(last) - ord("가")) % 28 != 0
    obj = "을" if batchim else "를"
    return (
        f"[Brainware] 이 입력은 모를 수 있는 개념 신호입니다 (규칙 {', '.join(j.rules)}). "
        f'답을 다 한 뒤 맨 끝에 한 줄로 꼭 물으세요: "{names}{obj} {where} 남길까요?" '
        "사용자가 남기라고 할 때만 checkpoint(known=개념, yes=false, where=지금 작업 폴더)로 "
        "남기고, 묻지 않고 남기지 않습니다."
    )


_MARKED = re.compile(r"`([^`\n]{2,40})`|「([^」\n]{1,40})」|\*\*([^*\n]{2,40})\*\*")
_ASK_LINE = re.compile(r"[^\n]*남길까요[^\n]*")
ANSWER_TERMS_MAX = 10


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
        and not R.CODE_LIKE.search(name)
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
        if s.kind == JUDGED:
            last = s if s.ask else None
        elif s.kind in (ASKED, REPROMPTED):
            last = None
    return last


RULE_WINDOW = timedelta(hours=24)  # 모름을 남길 때 이만큼 안의 판정에서 규칙 번호를 찾는다


def rule_for(sigs: list[Signal], concept: str, now: datetime) -> str:
    """그 개념을 묻기로 판정한 가장 최근 줄의 첫 규칙 번호 (24시간 안, 없으면 빈 글자)."""
    key = _fold(concept)
    for s in reversed(sigs):
        if now - s.at > RULE_WINDOW:
            break
        if s.kind == JUDGED and s.ask and s.rules and key in {_fold(c) for c in s.concepts}:
            return s.rules[0]
    return ""
