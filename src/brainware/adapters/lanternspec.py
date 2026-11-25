"""LanternSpec 어댑터: 프로젝트 문서 → 핵심 `Project` (부채 · 할 일).

LanternSpec의 내부 형식(카드 폴더 · 한국어 소제목 · 작업 ID)은 `sources/lanternspec.py`와
여기에만 있다.
"""

from __future__ import annotations

import re
from pathlib import Path

from brainware.core.model import Debt, Draft, Event, Project
from brainware.sources import lanternspec as ls
from brainware.sources.obsidian import WIKILINK, WORD

SOURCE = "LanternSpec"

# 작업 · 카드 · 수락 기준 ID(W-001-T04 등)는 낱말이 아니다
_ID = re.compile(r"^(?:w|d|t|ac|idea|adr)-\d", re.IGNORECASE)


def terms(card: ls.DebtCard) -> list[str]:
    """카드 이름 · 별칭 · 맥락 · 설명의 낱말 (드문 말 근거용)."""
    text = WIKILINK.sub(" ", " ".join([card.name, *card.aliases, card.text]))
    return sorted({w.casefold() for w in WORD.findall(text) if not _ID.match(w)})


def debt(project: str, card: ls.DebtCard) -> Debt:
    return Debt(
        ref=f"{project}:{card.id}",
        id=card.id,
        name=card.name,
        project=project,
        source=SOURCE,
        status=card.status,
        kind=card.kind,
        aliases=list(card.aliases),
        works=list(card.works),
        ask_count=card.ask_count,
        explained=card.explained,
        note=card.note,
        terms=terms(card),
        created=card.created,
        last_asked=card.last_asked,
        path=card.path,
    )


def read_project(root: Path) -> Project:
    raw = ls.read_project(root)
    return Project(
        root=raw.root,
        name=raw.name,
        source=SOURCE,
        debts=[debt(raw.name, c) for c in raw.cards],
        tasks=list(raw.tasks),
        works=dict(raw.works),
    )


def events(root: Path, project: Project) -> list[Event]:
    """LanternSpec에서만 알 수 있는 사건: 카드의 '어디서 나왔나' 줄 · 노트 초안의 git 기록."""
    from brainware.events import ASKED, DRAFT_GONE, DRAFTED, on_day

    workers = {t.id: ", ".join(t.workers) for t in project.tasks if t.workers}
    raw = ls.read_project(root)
    out: list[Event] = []
    for card in raw.cards:
        ref = f"{project.name}:{card.id}"
        for a in card.asks:
            refs = [ref] + ([a.task] if a.task else [])
            out.append(Event(on_day(a.on), ASKED, workers.get(a.task, "기록 없음"), a.text,
                             why=a.task, refs=refs, exact=False))  # fmt: skip
    names = {d.name: d.ref for d in project.debts}
    for d in ls.draft_history(root):
        task = ls.TASK_ID.search(d.subject)
        who = workers.get(task.group(0), d.author) if task else d.author
        kind = {"A": DRAFTED, "D": DRAFT_GONE}.get(d.change)
        if kind is None:
            continue
        refs = [names[d.title]] if d.title in names else []
        out.append(Event(d.at, kind, who, d.title, src=d.path, why=d.subject, refs=refs))
    return out


def drafts(root: Path, project: Project) -> list[Draft]:
    """노트 초안의 판들 (지금 파일 + git 기록). 초안 제목이 막힌 것의 이름 · 별칭이면 그 막힌 것."""
    from brainware.core.text import concept_key

    names = {concept_key(n): d.ref for d in project.debts for n in [d.name, *d.aliases]}
    return [
        Draft(title, path, sha, names.get(concept_key(title), ""))
        for title, path, sha in ls.draft_versions(root)
    ]


def draft_texts(root: Path, closed: tuple[Path, ...] = ()) -> list[tuple[str, str]]:
    """지금 프로젝트에 있는 노트 초안의 (제목, 본문).

    링크를 따라가지 않는다: 실제 경로가 **프로젝트 폴더 안**이고 지식 저장소(`closed`) 밖인 것만.
    """
    base = root.expanduser().resolve()
    stores = [c.expanduser().resolve() for c in closed]
    out: list[tuple[str, str]] = []
    for d in ls.DRAFT_DIRS:
        folder = ls.docs_root(base) / d
        for f in sorted(folder.glob("*.md")) if folder.is_dir() else []:
            real = f.resolve()
            if f.is_symlink() or not real.is_relative_to(base):
                continue
            if any(real.is_relative_to(c) for c in stores):
                continue
            try:
                out.append((ls.nfc(f.stem), real.read_text("utf-8", errors="replace")))
            except OSError:
                continue
    return out
