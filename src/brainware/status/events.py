"""사건 기록과 타임라인.

사건은 원천에서 **다시 계산**한다 (저장하지 않는다). Brainware가 따로 남기는 것은 자기의
제안 · 승인뿐이고, 그것만 `~/.brainware/events.jsonl`에 덧붙인다 (`record`).

| 종류 | 뜻 | 어디서 |
|---|---|---|
| 🧠 생김 | 막힌 것(부채)이 생겼다 | 부채의 생긴 날 |
| ❓ 물음 | 무엇을 하다가 물었다 | 어댑터 (예: 부채 카드의 '어디서 나왔나') |
| ▶ 시작 · ✔ 끝 | 할 일을 시작했다 · 끝냈다 | 할 일의 시각 |
| ✏️ 초안 · 📤 초안 빠짐 | 노트 초안이 프로젝트 안에 생겼다 · 빠졌다 | 어댑터 (예: git 기록) |
| 📄 노트 생김 | 지식 저장소에 노트가 생겼다 | 어댑터 (파일의 생긴 시각, 내용은 읽지 않음) |
| 📦 옮김 | 초안이 같은 제목의 노트로 지식 저장소에 들어갔다 | 위 둘을 맞춤 |
| 🔗 연결 | 막힌 것이 노트와 이어졌다 | 같은 이름 · 이어 둔 노트 |
| 🎯 복습 · 🧑 내 판정 · 🤖 AI 채점 | 질문 고정 · 답 · 채점 | 복습 기록 |
| 💡 제안 · 👍 승인 · ⏸ 미룸 | Brainware의 제안, 사람의 승인 · 미룸(이유) | `events.jsonl` |
| 🛠 만듦 | 10분 만들기를 끝냈다 (결과 링크) | `makes.jsonl` |

시각을 모르는 것은 사건으로 만들지 않는다 (지어내지 않는다).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from brainware import store
from brainware.adapters import lanternspec, obsidian, read_project, registered_projects
from brainware.core.model import (
    APPROVED,
    ASKED,
    BORN,
    DOC_BORN,
    DRAFT_GONE,
    DRAFTED,
    FINISHED,
    GRADE,
    KINDS,
    LINKED,
    MADE,
    MOVED,
    PLACED,
    QUESTION,
    STARTED,
    VERDICT,
    Event,
    Project,
    kind_label,
    local,
    on_day,
)
from brainware.core.text import concept_key, nfc
from brainware.graph.concepts import DOC
from brainware.graph.edges import Graph
from brainware.workflows import links, make
from brainware.workflows.review import read_log as review_log

LOG_REL = "events.jsonl"
_SLACK = timedelta(minutes=5)  # 초안과 노트의 시각 차이 허용 (커밋은 파일보다 늦게 찍힌다)

# --- 원천에서 다시 계산하는 사건 ------------------------------------------------


def from_project(p: Project) -> list[Event]:
    """할 일의 시작 · 끝과 막힌 것이 생긴 날."""
    out: list[Event] = []
    for t in p.tasks:
        who = ", ".join(t.workers) or "기록 없음"
        if t.started:
            out.append(Event(t.started, STARTED, who, t.title, why=t.id, refs=[t.id, t.work]))
        if t.finished:
            out.append(Event(t.finished, FINISHED, who, t.title, why=t.id, refs=[t.id, t.work]))
    for d in p.debts:
        if d.created:
            what = f"막힌 것 「{d.name}」"
            out.append(Event(on_day(d.created), BORN, d.source, what, refs=[d.ref], exact=False))
    return out


def from_reviews(rows: Iterable[dict[str, Any]]) -> list[Event]:
    """복습 기록(질문 고정 · 내 판정 · AI 채점)을 사건으로."""
    from brainware.workflows.review import RESULT_KO

    out: list[Event] = []
    rows = list(rows)
    concept_of: dict[str, str] = {}
    answered = {str(r.get("qid")) for r in rows if r.get("type") == "verdict"}
    for r in rows:
        try:
            at = local(datetime.fromisoformat(str(r.get("at", ""))))
        except ValueError:
            continue
        kind = r.get("type")
        if kind == "question":
            concept_of[str(r.get("id"))] = str(r.get("concept", ""))
            if str(r.get("id")) not in answered:
                continue  # 열었다 닫기만 한 질문은 복습이 아니다
            who = f"{r.get('asked_by', '')} · {r.get('surface', '')}".strip(" ·")
            out.append(Event(at, QUESTION, who, str(r.get("question", ""))[:80],
                             refs=[str(r.get("concept", ""))]))  # fmt: skip
        elif kind == "verdict":
            result = RESULT_KO.get(str(r.get("result")), str(r.get("result", "")))
            hints = f" · 힌트 {len(r.get('hints') or [])}" if r.get("hints") else ""
            label = VERDICT if r.get("judged_by") == "self" else GRADE
            due = f" → 다음 {r.get('next_due')}" if r.get("next_due") else ""
            out.append(Event(at, label, str(r.get("surface", "")), f"{result}{hints}{due}",
                             refs=[str(r.get("concept", ""))]))  # fmt: skip
        elif kind == "grade":
            concept = str(r.get("concept") or concept_of.get(str(r.get("qid")), ""))
            out.append(Event(at, GRADE, str(r.get("surface", "")),
                             RESULT_KO.get(str(r.get("result")), str(r.get("result", ""))),
                             refs=[concept]))  # fmt: skip
    return out


def from_makes(rows: Iterable[dict[str, Any]]) -> list[Event]:
    """끝낸 10분 만들기를 🛠 사건으로. 고정만 한 과제는 사건이 아니다."""
    out: list[Event] = []
    for r in rows:
        if r.get("kind") != "done":
            continue
        try:
            at = local(datetime.fromisoformat(str(r.get("at", ""))))
        except ValueError:
            continue
        feel = f" · 「{r.get('feeling')}」" if r.get("feeling") else ""
        out.append(Event(at, MADE, str(r.get("surface", "")), f"결과 {r.get('link', '')}{feel}",
                         refs=[str(r.get("concept", ""))]))  # fmt: skip
    return out


# --- Brainware 자신의 기록 (제안 · 승인) ----------------------------------------


def log_path(home: Path) -> Path:
    return home / LOG_REL


def record(home: Path, ev: Event, knowledge_roots: tuple[Path, ...] = ()) -> None:
    """Brainware의 제안 · 승인 한 건을 덧붙인다 (`~/.brainware`에만, 잠금 안에서)."""
    row = asdict(ev)
    row["at"] = ev.at.isoformat(timespec="seconds")
    for empty in ("project", "rule"):  # 비면 칸을 적지 않아 옛 줄과 같은 모양
        if not row[empty]:
            row.pop(empty)
    store.append_record(home, LOG_REL, row, knowledge_roots)


def from_own(home: Path) -> list[Event]:
    """Brainware가 `events.jsonl`에 남긴 사건. 👍 승인 줄은 건너뛴다 (예전 버전이 남긴 것,
    같은 결정이 `links.jsonl`에 있어 `from_links`가 만든다)."""
    out: list[Event] = []
    for r in store.read_lines(log_path(home)):
        if r.get("kind") == APPROVED:
            continue
        try:
            at = local(datetime.fromisoformat(str(r["at"])))
            refs = [str(x) for x in r.get("refs", [])]
            out.append(
                Event(
                    at,
                    str(r["kind"]),
                    str(r.get("who", "")),
                    str(r.get("what", "")),
                    str(r.get("src", "")),
                    str(r.get("dst", "")),
                    str(r.get("why", "")),
                    refs,
                    bool(r.get("exact", True)),
                    str(r.get("project", "")),
                    str(r.get("rule", "")),
                )
            )
        except (KeyError, ValueError):
            continue
    return out


_LINK_WHAT = {links.YES: "연결 승인", links.NO: "연결 거절", links.UNDO: "연결 되돌림"}


def from_links(rows: Iterable[dict[str, Any]], graph: Graph) -> list[Event]:
    """연결 승인 · 거절 · 되돌림 기록(`links.jsonl`)의 줄마다 👍 사건 하나."""
    out: list[Event] = []
    for r in rows:
        what = _LINK_WHAT.get(str(r.get("kind")))
        debt, doc = str(r.get("debt", "")), nfc(str(r.get("doc", "")))
        if what is None or not debt or not doc:
            continue
        try:
            at = local(datetime.fromisoformat(str(r["at"])))
        except (KeyError, ValueError):
            continue
        out.append(Event(at, APPROVED, str(r.get("who", "")),
                         f"노트 「{links.doc_title(graph, doc)}」 {what}", dst=doc,
                         why=str(r.get("why", "")), refs=[debt, doc]))  # fmt: skip
    return out


# --- 맞추기: 옮김 · 연결 --------------------------------------------------------


def _moved_at(
    draft: Event, born: Event, placed: Event | None, gone: Event | None
) -> tuple[datetime, bool]:
    """옮긴 때와 그 시각을 정말 아는지.

    - 파일을 **복사**했으면 새 파일이 생긴 때(초안보다 늦음)가 곧 옮긴 때다.
    - **옮겼으면** 생긴 때는 초안 그대로라, 지금 자리에 놓인 때(ctime)를 본다. 그런데 ctime은
      노트를 고쳐도 바뀌므로, 초안이 프로젝트에서 빠진 때(+여유)보다 늦으면 믿지 않는다.
    - 못 맞추면 "늦어도 이때까지"(초안이 빠진 때)를 날짜로만 쓴다.
    """
    if born.at > draft.at + _SLACK:
        return born.at, born.exact
    if placed is not None and gone is not None and born.at <= placed.at <= gone.at + _SLACK:
        return placed.at, True
    if gone is not None:
        return gone.at, False
    if placed is not None and placed.at >= born.at:
        return placed.at, False
    return born.at, False


def _linked_at(doc: Event, first: Event | None, first_exact: Event | None) -> tuple[datetime, bool]:
    """막힌 것과 노트가 둘 다 있게 된 때(늦은 쪽). 막힌 것이 언제 생겼는지 시각까지 모르고
    같은 날이면, 노트 쪽 시각을 정확하다고 하지 않는다."""
    if first is None or first.at <= doc.at and (first.exact or first.at.date() < doc.at.date()):
        return doc.at, doc.exact
    if first_exact is not None and first_exact.at <= doc.at:
        return doc.at, doc.exact  # 시각까지 아는 더 이른 사건(예: 초안)이 있다
    if first.at <= doc.at:  # 날짜만 아는 막힌 것과 같은 날
        return doc.at, False
    return first.at, first.exact


def derive(events: list[Event], graph: Graph) -> list[Event]:
    """초안과 같은 제목의 노트가 나중에 생겼으면 📦 옮김, 막힌 것과 노트가 이어진 때 🔗 연결."""
    out: list[Event] = []
    drafts = [e for e in events if e.kind == DRAFTED]
    born = {concept_key(e.what): e for e in events if e.kind == DOC_BORN}
    placed = {r: e for e in events if e.kind == PLACED for r in e.refs}
    doc_time = {r: e for e in events if e.kind == DOC_BORN for r in e.refs}
    gone = [e for e in events if e.kind == DRAFT_GONE]
    for d in drafts:
        b = born.get(concept_key(d.what))
        if b is None or b.at < d.at - _SLACK:
            continue
        g = min((x for x in gone if x.what == d.what and x.at >= d.at), key=lambda x: x.at,
                default=None)  # fmt: skip
        at, exact = _moved_at(d, b, placed.get(b.dst), g)
        why = "같은 제목의 초안이 지식 저장소로 들어감"
        moved = Event(at, MOVED, "사람 · 원천 도구", d.what, d.src, b.dst, why, d.refs + b.refs,
                      exact)  # fmt: skip
        out.append(moved)
        doc_time[b.dst] = moved
    # 연결: 막힌 것과 노트가 한 점(같은 이름)이거나, 막힌 것에 이어 둔 노트가 있을 때.
    #       때는 둘 다 있게 된 때(늦은 쪽). 노트가 생긴 때를 모르면 사건으로 만들지 않는다
    first: dict[str, Event] = {}  # 막힌 것을 가리키는 가장 이른 사건
    first_exact: dict[str, Event] = {}  # 그중 시각까지 아는 것
    for e in events:
        if e.kind in (BORN, ASKED, DRAFTED):
            for r in e.refs:
                if r not in first or e.at < first[r].at:
                    first[r] = e
                if e.exact and (r not in first_exact or e.at < first_exact[r].at):
                    first_exact[r] = e
    for c in graph.concepts.values():
        debts = [m for m in c.members if m.kind != DOC]
        docs = [m for m in c.members if m.kind == DOC]
        pairs = [(b.ref, d.ref, "이름이 같아 한 점") for b in debts for d in docs]
        for b in debts:
            pairs += [(b.ref, r, "막힌 것에 이어 둔 노트") for r in noted_docs(graph, b.ref)]
        for bref, dref, why in pairs:
            de = doc_time.get(dref) or doc_time.get(nfc(dref))
            if de is None:
                continue
            at, exact = _linked_at(de, first.get(bref), first_exact.get(bref))
            title = graph.docs[dref].title if dref in graph.docs else dref
            out.append(Event(at, LINKED, "Brainware", f"노트 「{title}」", dst=dref, why=why,
                             refs=[bref, dref], exact=exact))  # fmt: skip
    return out


# --- 개념 하나의 타임라인 -------------------------------------------------------


def noted_docs(graph: Graph, debt_ref: str) -> list[str]:
    """막힌 것에 이어 둔 노트(어댑터가 준 `Debt.note`)가 가리키는 문서들."""
    b = graph.debts.get(debt_ref)
    key = graph.doc_concept.get(nfc(b.note)) if b and b.note else None
    if key is None:
        return []
    return [m.ref for m in graph.concepts[key].members if m.kind == DOC]


def for_concept(graph: Graph, key: str, events: list[Event]) -> list[Event]:
    """개념 하나에 닿는 사건을 시각 순서로. 물음에 적힌 할 일의 시작 · 끝도 함께."""
    c = graph.concepts[key]
    refs = {m.ref for m in c.members} | {nfc(m.ref) for m in c.members}
    refs |= {concept_key(n) for n in c.names}
    for m in c.members:
        if m.kind != DOC:
            refs |= set(noted_docs(graph, m.ref))
            d = graph.debts.get(m.ref)
            refs |= {nfc(x) for x in (d.links if d else [])}  # 승인한 연결의 노트

    def hits(e: Event) -> bool:
        return any(r in refs or concept_key(r) in refs for r in e.refs)

    tasks = {r for e in events if e.kind == ASKED and hits(e) for r in e.refs}
    moved = {e.dst for e in events if e.kind == MOVED}
    picked = [
        e
        for e in events
        if e.kind != PLACED
        and not (e.kind == DOC_BORN and e.dst in moved)  # 옮긴 노트는 📦 옮김 하나로
        and (hits(e) or (e.kind in (STARTED, FINISHED) and e.why in tasks))
    ]
    uniq: dict[tuple[datetime, str, str, str], Event] = {}
    for e in picked:
        uniq.setdefault((e.at, e.kind, e.what, e.dst), e)
    return sorted(
        uniq.values(), key=lambda e: (e.at, KINDS.index(e.kind) if e.kind in KINDS else 99)
    )


def render(events: list[Event], limit: int = 30) -> str:
    """타임라인을 글로. 같은 날은 날짜를 한 번만 쓴다."""
    lines: list[str] = []
    last_day: date | None = None
    shown = events[-limit:]
    if len(events) > limit:
        lines.append(f"  … 앞의 {len(events) - limit}개는 줄임")
    for e in shown:
        day = e.at.date()
        stamp = (day.isoformat() + " " if day != last_day else " " * 11) + (
            e.at.strftime("%H:%M") if e.exact else "  —  "
        )
        last_day = day
        what = e.what if len(e.what) <= 60 else e.what[:59] + "…"
        tail = " · ".join(x for x in (e.why, e.who) if x)
        lines.append(f"  {stamp}  {kind_label(e.kind)}  {what}" + (f"  ({tail})" if tail else ""))
    return "\n".join(lines)


# --- 모으기: 원천 · 기록에서 사건을 다시 모은다 (어댑터보다 위 층이라 여기서 모은다) ---


def load(home: Path, graph: Graph) -> list[Event]:
    """사건을 원천에서 다시 모은다: 할 일 · 막힌 것 · 물음 · 초안 · 노트가 생긴 때 · 복습 · 제안."""
    out: list[Event] = []
    for root in registered_projects(home):
        if not root.is_dir():
            continue
        p = read_project(root)
        out += from_project(p) + lanternspec.events(root, p)
    # 노트가 생긴 때는 막힌 것과 닿은 노트 · 초안과 같은 제목의 노트만 본다 (전부 훑지 않는다)
    titles = {e.what for e in out if e.kind == DRAFTED}
    near: set[str] = set()
    for c in graph.concepts.values():
        if any(m.kind != "doc" for m in c.members):
            near |= {m.ref for m in c.members}
            for m in c.members:
                near |= set(noted_docs(graph, m.ref))
    docs = [d for r, d in graph.docs.items() if r in near or d.title in titles]
    out += obsidian.born_events(home, [d for d in docs if d.source == obsidian.SOURCE])
    out += from_reviews(review_log(home)) + from_makes(make.read_log(home)) + from_own(home)
    out += from_links(store.read_lines(links.log_path(home)), graph)
    return out + derive(out, graph)
