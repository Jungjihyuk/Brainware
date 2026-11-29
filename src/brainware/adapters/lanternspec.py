"""LanternSpec 어댑터: 프로젝트 문서 → 핵심 `Project` (부채 · 할 일).

LanternSpec의 내부 형식(카드 폴더 · 한국어 소제목 · 작업 ID)은 `sources/lanternspec.py`와
여기에만 있다.
"""

from __future__ import annotations

import re
from pathlib import Path

from brainware.core.model import Debt, Draft, Event, Project, Topic
from brainware.core.text import concept_key, nfc
from brainware.sources import lanternspec as ls
from brainware.sources.obsidian import WIKILINK, WORD

SOURCE = "LanternSpec"

CARD_ID = re.compile(r"D-\d{3,}")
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


def _names(token: str, family: str) -> tuple[str, list[str], list[str], str]:
    """기술 이름 하나 → (이름, 별칭, 짧은 이름, 묶음). "LangGraph Store (SqliteStore)" 같은 것.

    칸의 첫 이름이 "틀 + 이름"(영문)이면 앞 낱말이 묶음이고, 같은 칸의 다음 이름도 그 묶음이다.
    짧은 이름("Store")은 흔한 말일 수 있어 별칭(지도의 이름)으로 쓰지 않는다.
    """
    aliases: list[str] = []
    short: list[str] = []
    m = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", token)
    if m and m.group(1):
        token = m.group(1)
        aliases += [a.strip() for a in re.split(r"[,·]", m.group(2)) if a.strip()]
    head, _, rest = token.partition(" ")
    if rest and re.fullmatch(r"[A-Za-z][\w.+-]*", head):
        short.append(rest)
        if not family and re.fullmatch(r"[\x00-\x7f]+", rest):
            family = head
    return token, aliases, short, family


def _keys(names: list[str]) -> set[str]:
    return {concept_key(n).casefold() for n in names}


def _card_keys(c: ls.DebtCard) -> set[str]:
    return _keys([c.name, *c.aliases])


def _mentions(card: ls.DebtCard, names: list[str]) -> bool:
    """카드 이름에 기술 이름이 낱말로 있다 (AI 카드의 이름을 빌릴 때만, 긴 영문 이름만)."""
    return any(
        len(n) >= 5
        and re.fullmatch(r"[\x00-\x7f]+", n)
        and re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", card.name)
        for n in names
    )


def topics(
    root: Path, name: str, cards: list[ls.DebtCard], debts: list[Debt]
) -> list[Topic]:  # fmt: skip
    """프로젝트가 쓰는 개념: 시스템 구조의 '기술' 칸.

    - 사람이 남긴 막힌 것과 이름 · 별칭이 같으면 새로 만들지 않고 그 막힌 것의 다른 이름으로 더한다
    - AI가 막힌 카드는 **이름만** 쓴다: 기술과 짝이 맞을 때 그 기술의 다른 이름 · 초안 · 노트로.
      짝이 없으면 어디에도 나오지 않는다. 카드의 날짜는 쓰지 않는다 (처음 쓴 날은 git 기록만)
    """
    commits = ls.first_commits(root)
    ai = [c for c in cards if c.by_ai]
    rows = [(r, _names_row(r)) for r in ls.tech_rows(root)]
    tokens = [[t, *a, *s] for _, ns in rows for t, a, s, _ in ns]
    lent = {c.id for c in ai if sum(_mentions(c, names) for names in tokens) == 1}  # 하나에만
    out: list[Topic] = []
    for row, names_row in rows:
        firsts = [commits[p] for p in (nfc(x) for x in row.code) if p in commits]
        day, work = min(firsts) if firsts else (None, "")
        for title, aliases, short, family in names_row:
            keys = _keys([title, *aliases, *short])
            mine = next((d for d in debts if keys & _keys([d.name, *d.aliases])), None)
            if mine is not None:
                mine.aliases += [
                    n for n in [title, *aliases] if n not in (mine.name, *mine.aliases)
                ]
                continue
            card = next((c for c in ai if keys & _card_keys(c)), None)
            lender = card or next((c for c in ai if c.id in lent and _mentions(c, [title, *short])),
                                  None)  # fmt: skip
            found = next(
                (t for t in out if keys & _keys([t.name, *t.aliases, *t.short])
                 or (card is not None and t.ref == f"{name}:{card.id}")), None
            )  # fmt: skip
            if found is None:
                ref = f"{name}:{lender.id}" if lender else f"{name}:concept:{concept_key(title)}"
                if any(t.ref == ref for t in out):
                    ref = f"{name}:concept:{concept_key(title)}"
                found = Topic(ref=ref, id="", name=card.name if card else title, project=name,
                              source=SOURCE, created=day)  # fmt: skip
                if lender is not None:
                    found.note = lender.note
                out.append(found)
            extra = [lender.name, *lender.aliases] if lender else []
            found.aliases += [
                n for n in dict.fromkeys([title, *aliases, *extra])
                if n not in (found.name, *found.aliases)
            ]  # fmt: skip
            found.short += [n for n in short if n not in found.short]
            found.works += [w for w in [work] if w and w not in found.works]
            found.part = found.part or row.part
            found.family = found.family or family
            if day is not None and (found.created is None or day < found.created):
                found.created = day
    known = _keys(ls.known_tech(root))
    drafts_ = _keys([t for t, _ in draft_texts(root)])
    for t in out:
        t.known = bool(known & _keys([t.name, *t.aliases, *t.short]))
        t.draft = bool(drafts_ & _keys([t.name, *t.aliases]))
    return out


def _names_row(row: ls.TechRow) -> list[tuple[str, list[str], list[str], str]]:
    family, out = "", list[tuple[str, list[str], list[str], str]]()
    for token in row.techs:
        one = _names(token, family)
        family = one[3]
        out.append(one)
    return out


def read_project(root: Path) -> Project:
    raw = ls.read_project(root)
    debts = [debt(raw.name, c) for c in raw.cards if not c.by_ai]
    return Project(
        root=raw.root,
        name=raw.name,
        source=SOURCE,
        debts=debts,
        tasks=list(raw.tasks),
        works=dict(raw.works),
        topics=topics(raw.root, raw.name, raw.cards, debts),
        debt_kinds=ls.KINDS,
    )


def events(root: Path, project: Project) -> list[Event]:
    """LanternSpec에서만 알 수 있는 사건: 카드의 '어디서 나왔나' 줄 · 노트 초안의 git 기록."""
    from brainware.status.events import ASKED, DRAFT_GONE, DRAFTED, on_day

    workers = {t.id: ", ".join(t.workers) for t in project.tasks if t.workers}
    raw = ls.read_project(root)
    out: list[Event] = []
    for card in raw.cards:
        if card.by_ai:  # AI가 막힌 것은 보이지 않는다 (P18)
            continue
        ref = f"{project.name}:{card.id}"
        for a in card.asks:
            refs = [ref] + ([a.task] if a.task else [])
            out.append(Event(on_day(a.on), ASKED, workers.get(a.task, "기록 없음"), a.text,
                             why=a.task, refs=refs, exact=False))  # fmt: skip
    names = {n: d.ref for d in [*project.topics, *project.debts] for n in [d.name, *d.aliases]}
    hidden = {c.id for c in raw.cards if c.by_ai}
    for d in ls.draft_history(root):
        task = ls.TASK_ID.search(d.subject)
        who = workers.get(task.group(0), d.author) if task else d.author
        kind = {"A": DRAFTED, "D": DRAFT_GONE}.get(d.change)
        if kind is None:
            continue
        refs = [names[d.title]] if d.title in names else []
        why = CARD_ID.sub(lambda m: "" if m.group(0) in hidden else m.group(0), d.subject)
        out.append(Event(d.at, kind, who, d.title, src=d.path, why=" ".join(why.split()),
                         refs=refs))  # fmt: skip
    return out


def drafts(root: Path, project: Project) -> list[Draft]:
    """노트 초안의 판들 (지금 파일 + git 기록). 초안 제목이 막힌 것의 이름 · 별칭이면 그 막힌 것."""
    mine = [*project.topics, *project.debts]
    names = {concept_key(n): d.ref for d in mine for n in [d.name, *d.aliases]}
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
