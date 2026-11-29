"""알아채기 → 제안 → 승인 → 연결 (2차 방향 P14, AC-E2).

- 프로젝트의 노트 초안과 **내용이 같은** 지식 문서가 있으면(이름을 바꿔 옮겨도), 아직 그 막힌
  것과 이어지지 않았을 때 💡 연결 제안을 낸다. 제목이 같으면 이미 한 점이라 제안할 것이 없다.
- 승인은 되돌릴 수 있다 (`undo`) — AI가 잘못 승인해도 사람이 되돌린다.
- 사람이 승인하면 `~/.brainware/links.jsonl`에만 적는다. 카드 · 볼트 · 프로젝트는 그대로 (R1).
  그래프는 승인한 연결을 🔗 근거로 읽는다. 거절하면 같은 제안을 다시 내지 않는다.
- 제안 · 승인 · 거절은 사건(💡 · 👍)으로도 남아 지나온 길에 보인다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from brainware import store
from brainware.core.model import Doc, Draft, Event
from brainware.core.text import concept_key, nfc
from brainware.graph.edges import Graph

LOG_REL = "links.jsonl"
YES, NO, UNDO = "approve", "reject", "undo"


@dataclass
class Suggestion:
    id: str
    debt_ref: str
    debt_name: str
    debt_tag: str
    doc_ref: str
    doc_title: str
    why: str


def suggestion_id(debt_ref: str, doc_ref: str) -> str:
    return "L-" + hashlib.sha256(f"{debt_ref}\n{nfc(doc_ref)}".encode()).hexdigest()[:6]


def log_path(home: Path) -> Path:
    return home / LOG_REL


def decisions(home: Path) -> dict[tuple[str, str], str]:
    """(막힌 것, 문서) → 마지막 결정 (approve · reject)."""
    out: dict[tuple[str, str], str] = {}
    for r in store.read_lines(log_path(home)):
        debt, doc, kind = str(r.get("debt", "")), nfc(str(r.get("doc", ""))), str(r.get("kind"))
        if debt and doc and kind in (YES, NO):
            out[(debt, doc)] = kind
        elif debt and doc and kind == UNDO:  # 되돌리기: 결정이 없던 것으로 (다시 제안된다)
            out.pop((debt, doc), None)
    return out


def approved(home: Path) -> dict[str, list[str]]:
    """막힌 것 ref → 승인한 문서 ref들."""
    out: dict[str, list[str]] = {}
    for (debt, doc), kind in decisions(home).items():
        if kind == YES:
            out.setdefault(debt, []).append(doc)
    return out


def _connected(graph: Graph, debt_ref: str, doc_ref: str) -> bool:
    """이미 이어져 있나: 같은 점이거나, 이어 둔 노트 · 승인한 연결이 그 문서다."""
    a = graph.doc_concept.get(debt_ref)
    b = graph.doc_concept.get(doc_ref) or graph.doc_concept.get(nfc(doc_ref))
    if a is not None and a == b:
        return True
    d = graph.debts.get(debt_ref)
    if d is None:
        return False
    linked = {nfc(x) for x in [d.note, *d.links] if x}
    if nfc(doc_ref) in linked:
        return True
    return b is not None and any(graph.doc_concept.get(x) == b for x in linked)


def suggest(
    graph: Graph, drafts: list[Draft], decided: dict[tuple[str, str], str]
) -> list[Suggestion]:
    """초안과 내용이 같은 지식 문서 중 아직 이어지지 않은 것."""
    # 같은 제목의 문서는 이미 같은 점(P10 · 이름 합치기)이라, 여기서는 내용 해시로만 찾는다
    by_sha: dict[str, list[Doc]] = {}
    for d in graph.docs.values():
        if d.sha256:
            by_sha.setdefault(d.sha256, []).append(d)
    out: dict[tuple[str, str], Suggestion] = {}
    for dr in drafts:
        debt = graph.debts.get(dr.debt_ref)
        if debt is None:
            continue
        cands: list[tuple[Doc, str]] = []
        for doc in by_sha.get(dr.sha256, []):
            same_name = concept_key(doc.title) == concept_key(dr.title)
            why = "초안과 내용이 같다" + (
                "" if same_name else f" (이름이 바뀜: 「{dr.title}」 → 「{doc.title}」)"
            )
            cands.append((doc, why))
        for doc, why in cands:
            key = (debt.ref, nfc(doc.ref))
            if key in out or key in decided or _connected(graph, debt.ref, doc.ref):
                continue
            out[key] = Suggestion(
                suggestion_id(debt.ref, doc.ref),
                debt.ref,
                debt.name,
                debt.id,
                doc.ref,
                doc.title,
                why,
            )
    return sorted(out.values(), key=lambda s: (s.debt_tag, s.doc_title))


def decide(
    home: Path,
    s: Suggestion,
    yes: bool,
    *,
    who: str = "사람",
    knowledge_roots: tuple[Path, ...] = (),
) -> None:
    """승인 · 거절을 남긴다 (Brainware 기록에만). 지나온 길에 👍 승인 · 거절이 보인다."""
    from brainware.status import events

    now = datetime.now()
    row = {"kind": YES if yes else NO, "debt": s.debt_ref, "doc": nfc(s.doc_ref),
           "at": now.isoformat(timespec="seconds"), "who": who, "why": s.why}  # fmt: skip
    store.append_record(home, LOG_REL, row, knowledge_roots)
    what = f"노트 「{s.doc_title}」 " + ("연결 승인" if yes else "연결 거절")
    ev = Event(now, events.APPROVED, who, what, dst=s.doc_ref, why=s.why,
               refs=[s.debt_ref, s.doc_ref])  # fmt: skip
    events.record(home, ev, knowledge_roots)


def decided_links(home: Path, graph: Graph) -> list[tuple[Suggestion, str]]:
    """이미 정한 연결 (승인 · 거절)과 그 번호 — 되돌리기 목록용."""
    out: list[tuple[Suggestion, str]] = []
    for (debt_ref, doc_ref), kind in sorted(decisions(home).items()):
        d = graph.debts.get(debt_ref)
        doc = graph.docs.get(doc_ref)
        title = doc.title if doc else doc_ref.rsplit("/", 1)[-1].removesuffix(".md")
        s = Suggestion(suggestion_id(debt_ref, doc_ref), debt_ref, d.name if d else debt_ref,
                       d.id if d else "", doc_ref, title, "")  # fmt: skip
        out.append((s, kind))
    return out


def undo(
    home: Path, s: Suggestion, *, who: str = "사람", knowledge_roots: tuple[Path, ...] = ()
) -> None:
    """정한 것을 되돌린다 (승인한 연결이 풀리고, 다시 제안될 수 있다)."""
    from brainware.status import events

    now = datetime.now()
    row = {"kind": UNDO, "debt": s.debt_ref, "doc": nfc(s.doc_ref),
           "at": now.isoformat(timespec="seconds"), "who": who}  # fmt: skip
    store.append_record(home, LOG_REL, row, knowledge_roots)
    ev = Event(now, events.APPROVED, who, f"노트 「{s.doc_title}」 연결 되돌림", dst=s.doc_ref,
               refs=[s.debt_ref, s.doc_ref])  # fmt: skip
    events.record(home, ev, knowledge_roots)
