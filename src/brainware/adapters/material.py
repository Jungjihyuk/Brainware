"""복습 재료 (P17, AC-B6): 개념 하나에 닿는 노트의 **그 절만** 읽는다 (정의서 7-8, 읽기만).

- 같은 이름의 노트: 앞쪽 절부터
- 막힌 것에 이어 둔 노트 · 승인한 연결: 개념 이름 · 별칭이 나오는 절만
  (개요 노트를 통째로 쓰지 않는다)
- 프로젝트 안 노트 초안: 노트가 없을 때만
- 닫힌 범위는 `Scope`가 거절한다. 색인에는 본문을 저장하지 않으므로 복습할 때마다 읽고 버린다
"""

from __future__ import annotations

import re
from pathlib import Path

from brainware.core.model import Section
from brainware.core.text import concept_key, nfc
from brainware.graph.concepts import DEBT, DOC, Concept
from brainware.graph.edges import Graph
from brainware.secret import redact

MAX_SECTIONS = 4
MAX_CHARS = 1500  # 절 하나
_HEAD = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_NUM = re.compile(
    r"^(?:\d+(?:\.\d+)+\.?\s+|\d{1,2}[.)]\s+)"
)  # "1. " · "2.3 " (3가지 · 2024년은 그대로)
_FRONT = re.compile(r"\A---[ \t]*\n(?:.*?\n)??---[ \t]*(?:\n|\Z)", re.S)
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")


def split(text: str, doc: str) -> list[Section]:
    """마크다운을 제목줄마다 나눈다 (frontmatter · 코드 안의 # 은 제목이 아니다).

    빈 절은 빼고, 본문이 하나도 없는 문서면 제목줄만 (본문 없이) 돌려준다.
    """
    body = _FRONT.sub("", "\n".join(nfc(text).splitlines()), count=1)
    out: list[Section] = []
    heads: list[Section] = []
    heading, lines, fence = "", [""], ""

    def flush() -> None:
        kept = [ln for ln in lines if not ln.lstrip().startswith("> [!guide]")]
        t = "\n".join(kept).strip()
        if t and re.search(r"[\w가-힣]", t):
            out.append(Section(doc, heading or doc, t))

    for line in body.splitlines():
        m = _FENCE.match(line)
        if m and not fence:
            fence = m.group(1)
        elif m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
            fence = ""
        h = None if fence or m else _HEAD.match(line)
        if h:
            flush()
            heading, lines = _NUM.sub("", h.group(2)).strip() or h.group(2), []
            heads.append(Section(doc, heading, ""))
        else:
            lines.append(line)
    flush()
    return out or heads


def _cut(s: Section) -> Section:
    """토큰을 가린 **뒤에** 자른다 (자른 토막이 남지 않게, AC-S6)."""
    t = redact(s.text)
    t = t if len(t) <= MAX_CHARS else t[: MAX_CHARS - 1] + "…"
    return Section(redact(s.doc), redact(s.heading), t)


def _mentions(s: Section, names: list[str]) -> bool:
    hay = f"{s.heading}\n{s.text}".casefold()
    return any(n.casefold() in hay for n in names if len(n) >= 3)


def read(home: Path, graph: Graph, concept: Concept) -> list[Section]:
    """개념의 복습 재료. 없으면 빈 목록 (지어내지 않는다)."""
    from brainware.adapters import obsidian

    own = [m.ref for m in concept.members if m.kind == DOC]
    out: list[Section] = []
    for ref in own:
        doc = graph.docs.get(ref)
        if doc is None:
            continue
        if doc.source != obsidian.SOURCE:  # 본문을 안 읽는 원천은 색인의 제목줄만
            out += [Section(doc.title, h, "") for h in doc.headings]
        elif text := obsidian.text(home, ref):
            out += split(text, doc.title)
    if out:
        return [_cut(s) for s in out[:MAX_SECTIONS]]
    names = list(concept.names)
    linked: list[str] = []
    for m in concept.members:
        d = graph.debts.get(m.ref) if m.kind == DEBT else None
        if d is not None:
            names += [d.name, *d.aliases]
            for x in [d.note, *d.links]:
                key = graph.doc_concept.get(nfc(x)) if x else None
                if key:
                    linked += [y.ref for y in graph.concepts[key].members if y.kind == DOC]
    for ref in dict.fromkeys(linked):
        doc = graph.docs.get(ref)
        text = obsidian.text(home, ref) if doc and doc.source == obsidian.SOURCE else ""
        if doc and text:
            out += [s for s in split(text, doc.title) if _mentions(s, names)]
    if out:
        return [_cut(s) for s in out[:MAX_SECTIONS]]
    return [_cut(s) for s in _draft(home, concept)][:MAX_SECTIONS]


def _draft(home: Path, concept: Concept) -> list[Section]:
    """노트가 없을 때: 등록한 프로젝트의 노트 초안 (프로젝트 문서, 읽기만)."""
    from brainware.adapters import lanternspec, registered_projects
    from brainware.config import load_config

    closed = load_config(home).knowledge_roots
    keys = {concept_key(n) for n in concept.names}
    for root in registered_projects(home):
        for title, text in lanternspec.draft_texts(root, closed):
            if concept_key(title) in keys:
                return split(text, f"{title} (초안)")
    return []
