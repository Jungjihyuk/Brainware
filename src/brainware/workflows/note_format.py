"""노트 초안을 틀(템플릿 · 이웃 형식)에 맞추기. 파일을 읽지 않는 순수 함수만 둔다.

- `from_template` · `from_neighbors`: 템플릿 글 · 이웃 노트 글에서 틀(`Shape`)을 뽑는다.
- `fit`: 초안 본문을 틀에 맞춘다 (속성 키 · 순서, 소제목, 첫 줄 제목).
- `fill_vars`: 저장할 때 Obsidian 변수(`{{date}}` · `{{time}}` · `{{title}}`)를 채운다.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from brainware.core.text import nfc
from brainware.sources.obsidian import parse_frontmatter

MIN_NEIGHBORS = 3  # 이웃 형식을 뽑으려면 노트가 이만큼 있어야 한다
MAX_VALUES = 5  # 키마다 보여 줄 자주 쓰는 값 수

_KEY = re.compile(r"^([A-Za-z0-9_\-가-힣]+)\s*:")
_HEAD = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_VAR = re.compile(r"\{\{\s*(date|time|title)\s*(?::([^}]*))?\}\}")
_ONLY_VARS = re.compile(r"^(?:\s*\{\{\s*(?:date|time|title)\s*(?::[^}]*)?\}\}\s*)+$")
_MOMENT = re.compile(r"\[[^\]]*\]|YYYY|YY|MM|M|DD|D|HH|H|mm|ss|dddd|ddd")
_PLACEHOLDER = re.compile(r"\{\{[^}]*\}\}")
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass(frozen=True)
class Shape:
    """노트 틀: 템플릿이나 이웃 노트에서 뽑은 속성 키 · 소제목 · 첫 줄 제목 유무.

    kind는 `template` · `neighbors`. 템플릿이면 entries에 속성 원문 줄(키 → 줄)을 둔다.
    """

    kind: str
    keys: tuple[str, ...] = ()
    values: dict[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])
    headings: tuple[str, ...] = ()
    title_line: bool = True
    n: int = 0
    name: str = ""
    entries: dict[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True)
class Fitted:
    """틀에 맞춘 본문과, 템플릿에 없어 뺀 속성 키, 맞는 자리가 없어 맨 끝으로 옮긴 덩어리 수."""

    body: str
    dropped: tuple[str, ...] = ()
    moved: int = 0


def _split(text: str) -> tuple[list[tuple[str, str]] | None, str]:
    """맨 앞 속성 블록을 (키, 원문 줄) 목록과 나머지 본문으로 나눈다. 블록이 없으면 None."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return None, text
    end = next((i for i in range(1, len(lines)) if lines[i].strip() in ("---", "...")), None)
    if end is None:
        return None, text
    entries: list[tuple[str, str]] = []
    for raw in lines[1:end]:
        m = _KEY.match(raw)
        if m:
            entries.append((m.group(1), raw))
        elif entries:
            k, prev = entries[-1]
            entries[-1] = (k, prev + "\n" + raw)
        elif raw.strip():
            entries.append(("", raw))  # 첫 키 앞의 주석 등은 그대로 둔다
    return entries, "\n".join(lines[end + 1 :])


def _join(entries: list[tuple[str, str]], rest: str) -> str:
    if not entries:
        return rest
    block = "\n".join(["---", *(raw for _, raw in entries), "---"])
    return block + "\n" + rest


def _headings(body: str) -> list[tuple[int, str]]:
    """코드 블록 밖 제목줄 (단계, 글)."""
    out: list[tuple[int, str]] = []
    fence = ""
    for line in body.split("\n"):
        m = _FENCE.match(line)
        if m and not fence:
            fence = m.group(1)
            continue
        if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
            fence = ""
            continue
        h = None if fence else _HEAD.match(line)
        if h:
            out.append((len(h.group(1)), nfc(h.group(2).strip())))
    return out


def _first_is_title(body: str) -> bool:
    first = next((ln for ln in body.split("\n") if ln.strip()), "")
    return bool(re.match(r"^#\s+\S", first))


def from_template(name: str, text: str) -> Shape:
    """템플릿 글에서 틀을 뽑는다 — 속성 키 · 순서 · 원문 줄, 소제목(`##` 아래), 첫 줄 제목 유무."""
    entries, rest = _split("\n".join(nfc(text).splitlines()))
    kept = [(k, raw) for k, raw in entries or [] if k]
    heads = [f"{'#' * lv} {t}" for lv, t in _headings(rest) if lv >= 2]
    return Shape(
        kind="template",
        keys=tuple(k for k, _ in kept),
        headings=tuple(heads),
        title_line=_first_is_title(rest),
        name=name,
        entries=dict(kept),
    )


def from_neighbors(texts: Sequence[str]) -> Shape | None:
    """이웃 노트 글들에서 틀을 뽑는다. 노트가 3개보다 적으면 None.

    절반 이상에 있는 속성 키(처음 본 순서), 키마다 자주 쓰는 값(많은 순 → 이름순 5개),
    절반 이상에 있는 소제목(`##` 아래), 본문 첫 줄이 `# 제목`인 노트가 절반 이상인지.
    """
    if len(texts) < MIN_NEIGHBORS:
        return None
    n = len(texts)
    key_count: Counter[str] = Counter()
    key_order: dict[str, None] = {}
    value_count: dict[str, Counter[str]] = {}
    head_count: Counter[str] = Counter()
    head_order: dict[str, None] = {}
    titled = 0
    for raw in texts:
        text = "\n".join(nfc(raw).splitlines())
        fm, _ = parse_frontmatter(text)
        _, rest = _split(text)
        for k, v in fm.items():
            key_order.setdefault(k, None)
            key_count[k] += 1
            vals = [v] if isinstance(v, str) else v
            c = value_count.setdefault(k, Counter())
            for x in {x.strip() for x in vals if x.strip()}:
                c[x] += 1
        seen: set[str] = set()
        for lv, t in _headings(rest):
            h = f"{'#' * lv} {t}"
            if lv >= 2 and h not in seen:
                seen.add(h)
                head_order.setdefault(h, None)
                head_count[h] += 1
        titled += _first_is_title(rest)

    def half(c: int) -> bool:
        return c * 2 >= n

    keys = tuple(k for k in key_order if half(key_count[k]))
    values = {
        k: tuple(v for v, _ in sorted(value_count[k].items(), key=lambda kv: (-kv[1], kv[0])))[
            :MAX_VALUES
        ]
        for k in keys
        if value_count[k]
    }
    return Shape(
        kind="neighbors",
        keys=keys,
        values=values,
        headings=tuple(h for h in head_order if half(head_count[h])),
        title_line=half(titled),
        n=n,
    )


def _empty_entry(key: str, template_raw: str = "") -> str:
    """빠진 키의 줄: 템플릿 값이 Obsidian 변수뿐이면 그대로(저장할 때 채움), 아니면 빈 값."""
    value = template_raw.split(":", 1)[1] if ":" in template_raw else ""
    if "\n" not in template_raw and _ONLY_VARS.match(value):
        return template_raw
    return f"{key}:"


def _drop_title(rest: str) -> str:
    lines = rest.split("\n")
    i = next((i for i, ln in enumerate(lines) if ln.strip()), None)
    if i is None or not re.match(r"^#\s+\S", lines[i]):
        return rest
    del lines[i]
    while i < len(lines) and not lines[i].strip():
        del lines[i]
    return "\n".join(lines)


def fit(body: str, shape: Shape | None) -> Fitted:
    """초안 본문을 틀에 맞춘다. 틀이 없으면 그대로 둔다.

    템플릿: 속성을 템플릿 키 · 순서로 (빠진 키는 빈 값, 템플릿에 없는 키는 빼고 dropped로 알림),
    템플릿 소제목 중 빠진 것을 순서대로 맨 끝에 빈 절로 더한다.
    이웃 형식: 절반 이상 키 중 빠진 것을 빈 값으로 더하고,
    이웃이 첫 줄 제목을 안 쓰면 맨 앞 `# 제목`을 지운다.
    """
    if shape is None:
        return Fitted(body)
    entries, rest = _split(body)
    have = dict(e for e in entries or [] if e[0])
    extra = [e for e in entries or [] if not e[0]]
    dropped: tuple[str, ...] = ()
    if shape.kind == "template":
        out = extra + [
            (k, have.get(k) or _empty_entry(k, shape.entries.get(k, ""))) for k in shape.keys
        ]
        dropped = tuple(k for k in have if k not in shape.entries)
        present = {f"{'#' * lv} {t}" for lv, t in _headings(rest)}
        missing = [h for h in shape.headings if h not in present]
        if missing:
            rest = rest.rstrip("\n") + "\n\n" + "\n\n".join(missing) + "\n"
    else:
        out = list(entries or []) + [(k, f"{k}:") for k in shape.keys if k not in have]
    if not shape.title_line:
        rest = _drop_title(rest)
    return Fitted(_join(out, rest), dropped)


_Section = tuple[str, list[str]]  # (제목줄, 그 아래 줄들)


def _sections(rest: str, level: int) -> tuple[list[str], list[_Section]]:
    """본문을 `level` 단계 이하 제목줄마다 나눈다 (더 깊은 제목은 위 절 안에 남는다).

    코드 블록 안의 `#`은 제목이 아니다. (첫 제목 앞 줄들, 절 목록)
    """
    pre: list[str] = []
    out: list[_Section] = []
    fence = ""
    for line in rest.split("\n"):
        m = _FENCE.match(line)
        if m and not fence:
            fence = m.group(1)
        elif m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
            fence = ""
        h = None if fence or m else _HEAD.match(line)
        if h and len(h.group(1)) <= level:
            out.append((line, []))
        elif out:
            out[-1][1].append(line)
        else:
            pre.append(line)
    return pre, out


def _head_key(line: str) -> str:
    h = _HEAD.match(line)
    return nfc(h.group(2).strip()).casefold() if h else ""


def _chunk(lines: list[str]) -> str:
    return "\n".join(lines).strip("\n")


def rebuild(body: str, template: str) -> Fitted:
    """템플릿을 바꿀 때: 새 템플릿의 틀을 깔고 지금 초안의 내용을 옮긴다. 글은 버리지 않는다.

    같은 이름 속성의 값을 옮기고(템플릿에 없는 키는 dropped로 알림), 지금 본문의 절은
    같은 소제목 자리에 넣는다. 맞는 자리가 없는 절과 첫 소제목 앞 글(맨 앞 `# 제목` 줄은 빼고)은
    맨 끝에 원래 순서대로 붙이고, 그 수를 moved로 알린다. 빈 절과 이중 중괄호 자리만 있는 절은
    사람이 쓴 글이 아니므로 옮기지 않는다. 빠진 속성은 `fit`과 같이 빈 값(변수뿐이면 그 줄).
    """
    t_entries, t_rest = _split("\n".join(nfc(template).splitlines()))
    entries, rest = _split(body)
    have = dict(e for e in entries or [] if e[0])
    t_kept = [(k, raw) for k, raw in t_entries or [] if k]
    t_keys = {k for k, _ in t_kept}
    props = [e for e in entries or [] if not e[0]]
    props += [(k, have.get(k) or _empty_entry(k, raw)) for k, raw in t_kept]
    dropped = tuple(k for k in have if k not in t_keys)

    levels = [lv for lv, _ in _headings(t_rest) if lv >= 2]
    level = min(levels) if levels else 2
    t_pre, t_secs = _sections(t_rest, level)
    pre, secs = _sections(_drop_title(rest), level)
    mine: dict[str, list[str]] = {}
    for line, lines in secs:
        mine.setdefault(_head_key(line), lines)
    used: set[str] = set()
    parts = [_chunk(t_pre)] if _chunk(t_pre) else []
    for line, lines in t_secs:
        key = _head_key(line)
        filled = key in mine and key not in used
        if filled:
            used.add(key)
        text = _chunk(mine[key] if filled else lines)
        parts.append(line + ("\n" + text if text else ""))
    leftover: list[str] = [_chunk(pre)] if _chunk(pre) else []
    seen: set[str] = set()
    for line, lines in secs:
        key = _head_key(line)
        if key in used and key not in seen:
            seen.add(key)
            continue
        text = _chunk(lines)
        if _PLACEHOLDER.sub("", text).strip():  # 빈 절 · 템플릿 자리만 있는 절은 옮기지 않는다
            leftover.append(line + "\n" + text)
    parts += leftover
    return Fitted(_join(props, "\n\n".join(parts) + "\n"), dropped, len(leftover))


def _moment(fmt: str, now: datetime) -> str:
    """Moment 형식 글자(`YYYY` `YY` `MM` `M` `DD` `D` `HH` `H` `mm` `ss` `dddd` `ddd`)만 바꾼다."""

    def one(m: re.Match[str]) -> str:
        t = m.group(0)
        if t.startswith("["):
            return t[1:-1]
        day = _DAYS[now.weekday()]
        return {
            "YYYY": f"{now.year:04d}",
            "YY": f"{now.year % 100:02d}",
            "MM": f"{now.month:02d}",
            "M": str(now.month),
            "DD": f"{now.day:02d}",
            "D": str(now.day),
            "HH": f"{now.hour:02d}",
            "H": str(now.hour),
            "mm": f"{now.minute:02d}",
            "ss": f"{now.second:02d}",
            "dddd": day,
            "ddd": day[:3],
        }[t]

    return _MOMENT.sub(one, fmt)


def fill_vars(text: str, title: str, now: datetime) -> str:
    """Obsidian 변수 date · date:형식 · time · time:형식 · title(이중 중괄호)만 채운다.

    형식이 없으면 Obsidian 기본값(`YYYY-MM-DD` · `HH:mm`). 다른 이중 중괄호와 `<% %>`는 그대로 둔다.
    """

    def one(m: re.Match[str]) -> str:
        name, fmt = m.group(1), (m.group(2) or "").strip()
        if name == "title":
            return title
        return _moment(fmt or ("YYYY-MM-DD" if name == "date" else "HH:mm"), now)

    return _VAR.sub(one, text)
