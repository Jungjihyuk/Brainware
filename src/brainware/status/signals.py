"""모름 신호 판정: 입력 한 줄과 재료(`Context`)를 받아 물을지 정하는 순수 함수.

같은 입력 · 같은 재료면 늘 같은 결과가 나온다 (시각 · 무작위 · 파일을 보지 않는다).
규칙과 말투는 `signal_rules`에만 있다. 재료를 모으고 기록하는 일은 훅 입구가 한다.

판정 순서:
1. 말 판정 — `SPEECH_ORDER` 순서로 처음 맞은 상황 하나
2. 개념 이름 — 말투 자리 → 그 안의 볼트 용어 · 영문 덩어리 → 입력 전체의 볼트 용어 → 영문 덩어리
   (되물음 · 고백에서 이름이 없으면 직전 답의 용어)
3. 코드 이름으로 보이는 것은 개념에서 뺀다
4. 강 · 중이면 묻는다
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from brainware.core.text import concept_key
from brainware.status import signal_rules as R

__all__ = ["Context", "Judgment", "directive", "judge", "terms_in"]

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


@dataclass(frozen=True)
class Judgment:
    """판정 하나: 물을지 · 걸린 규칙 · 세기 · 개념 이름 · 묻지 않는 이유."""

    ask: bool
    rules: tuple[str, ...] = ()
    strength: str = R.NONE
    concepts: tuple[str, ...] = ()
    reason: str = ""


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
    if not words or all(w in R.VAGUE for w in words):
        return ""
    words[-1] = R.PARTICLE.sub("", words[-1]) or words[-1]
    if len(words) > 3:
        words = words[-2:]
    return " ".join(words)


def _slot(prompt: str) -> str:
    """질문 말투 앞의 개념 자리 ("MCP Apps는 무슨 기술" → "MCP Apps")."""
    m = R.SLOT_BEFORE.search(prompt)
    if m is None:
        return ""
    return _clean(prompt[: m.start()])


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


def _pick(phrase: str, prompt: str, ctx: Context) -> list[str]:
    """개념 자리 → 그 안의 볼트 용어 · 영문 덩어리 → 입력 전체의 볼트 용어 → 영문 덩어리."""
    if phrase:
        inside = terms_in(phrase, ctx.vault)
        if inside:
            return inside[:1]
        lat = _latin(phrase)
        if lat and len(phrase.split()) > 3:
            return [lat]
        return [phrase]
    found = terms_in(prompt, ctx.vault)
    if found:
        return found[:1]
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


def judge(prompt: str, ctx: Context | None = None) -> Judgment:
    """입력 한 줄을 판정한다. 같은 입력 · 같은 재료면 늘 같은 결과."""
    ctx = ctx or Context()
    rule = _speech(prompt)
    if not rule:
        reason = "작업 지시" if R.COMMAND.search(prompt) else ""
        return Judgment(False, reason=reason)
    names = _concepts(rule, prompt, ctx)
    kept: list[str] = []
    for n in names:
        if n and not _code(n, ctx) and n not in kept:
            kept.append(n)
    if names and not kept:
        return Judgment(False, (rule,), R.STRENGTH[rule], (), "저장소 안 이름")
    strength = R.STRENGTH[rule]
    return Judgment(strength in R.ASK_STRENGTHS, (rule,), strength, tuple(kept))


def directive(j: Judgment, in_project: bool) -> str:
    """AI에게 넣을 지시 한 단락. 묻지 않는 판정이면 빈 글자."""
    if not j.ask:
        return ""
    where = R.DIRECTIVE_PROJECT if in_project else R.DIRECTIVE_LEARNING
    names = " · ".join(f"「{c}」" for c in j.concepts) or "「(방금 이야기한 개념)」"
    return (
        f"[Brainware] 이 입력은 모를 수 있는 개념 신호입니다 (규칙 {', '.join(j.rules)}). "
        f'답을 다 한 뒤 맨 끝에 한 줄로 꼭 물으세요: "{names}을 {where} 남길까요?" '
        "사용자가 남기라고 할 때만 checkpoint(known=개념, yes=false, where=지금 작업 폴더)로 "
        "남기고, 묻지 않고 남기지 않습니다."
    )
