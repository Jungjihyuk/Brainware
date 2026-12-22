"""학습 목록: 사람이 Brainware에 직접 남긴 "모름"과, 그것으로 만든 가상 프로젝트.

- 모름 = 그 개념의 **마지막** 사건이 `다시 배움`(`UNKNOWN`)인 것. 뒤에 `이미 앎`이 오면 빠진다
- 남긴 날 = 모름이 된 지금 흐름의 첫 `다시 배움` 날. 마감은 학습 대시보드가 남긴 날 + 7일로 센다
- 모름마다 남긴 등록 프로젝트(`project`, 뿌리의 절대 경로)가 있을 수 있다. 없으면 학습 목록 몫.
  이미 앎은 프로젝트와 상관없이 그 개념의 모름을 모두 지운다 (아는 것은 어디서나 안다)
- 기록은 `~/.brainware/events.jsonl`에만 있다. 프로젝트(LanternSpec 등)가 없을 때 학습 대시보드가
  이 가상 프로젝트를 그대로 그린다
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from brainware.core.model import KNOWN, UNKNOWN, Debt, Event, Project
from brainware.core.text import concept_key

LEARNING = "학습 목록"  # 가상 프로젝트 이름
SOURCE = "Brainware"


@dataclass
class Unknown:
    """모름 하나: 이름 · 남긴 날 · 남긴 곳 · 남긴 프로젝트 뿌리(없으면 빈 글자)."""

    name: str
    since: date
    who: str
    project: str = ""


def unknowns(events: list[Event]) -> dict[str, Unknown]:
    """개념 열쇠 → 모름 (마지막 말이 이긴다). 남긴 순서대로."""
    out: dict[str, Unknown] = {}
    for e in sorted(events, key=lambda e: e.at):
        if e.kind not in (KNOWN, UNKNOWN) or not e.what.strip():
            continue
        k = concept_key(e.what)
        if e.kind == KNOWN:
            out.pop(k, None)
        elif k not in out:
            out[k] = Unknown(e.what.strip(), e.at.date(), e.who, e.project)
    return out


def known(events: list[Event]) -> set[str]:
    """이미 앎인 개념 열쇠 (그 개념의 마지막 말이 이미 앎)."""
    last: dict[str, str] = {}
    for e in sorted(events, key=lambda e: e.at):
        if e.kind in (KNOWN, UNKNOWN) and e.what.strip():
            last[concept_key(e.what)] = e.kind
    return {k for k, kind in last.items() if kind == KNOWN}


def by_project(events: list[Event]) -> dict[str, dict[str, Unknown]]:
    """프로젝트 뿌리 → (개념 열쇠 → 모름). 프로젝트 없이 남긴 것은 빈 글자 열쇠에.

    같은 개념을 두 프로젝트에서 남기면 양쪽에 있다. 이미 앎은 모든 프로젝트에서 지운다.
    """
    out: dict[str, dict[str, Unknown]] = {}
    for e in sorted(events, key=lambda e: e.at):
        if e.kind not in (KNOWN, UNKNOWN) or not e.what.strip():
            continue
        k = concept_key(e.what)
        if e.kind == KNOWN:
            for found in out.values():
                found.pop(k, None)
        else:
            out.setdefault(e.project, {}).setdefault(
                k, Unknown(e.what.strip(), e.at.date(), e.who, e.project)
            )
    return {p: found for p, found in out.items() if found}


def _main_checkout(here: Path) -> Path | None:
    """`here`가 git 작업 폴더(worktree) 안이면 원래 저장소 폴더, 아니면 None.

    작업 폴더의 `.git`은 `gitdir: <저장소>/.git/worktrees/<이름>`을 담은 파일이다
    (git을 부르지 않는다).
    """
    for d in (here, *here.parents):
        dot = d / ".git"
        if dot.is_dir():
            return None
        if dot.is_file():
            try:
                line = dot.read_text(encoding="utf-8").strip()
            except OSError:
                return None
            head, sep, _ = line.removeprefix("gitdir:").strip().partition("/.git/worktrees/")
            return Path(head) if sep else None
    return None


def owner(roots: list[Path], where: Path | None) -> str:
    """`where`(작업 폴더)가 들어 있는 가장 깊은 등록 프로젝트 뿌리. 없거나 밖이면 빈 글자.

    등록 프로젝트의 git 작업 폴더(worktree)가 다른 곳에 있어도 그 프로젝트로 본다.
    `where`가 경로가 아니라 등록 프로젝트의 폴더 이름(예: `Brainware`)이면 그 뿌리.
    """
    if where is None:
        return ""
    inside = [r.expanduser().resolve() for r in roots]
    if not where.is_absolute() and len(where.parts) == 1 and not str(where).startswith("."):
        named = [r for r in inside if r.name.casefold() == where.name.casefold()]
        return str(named[0]) if len(named) == 1 else ""
    here = where.expanduser().resolve()

    def deepest(p: Path) -> str:
        hit = [r for r in inside if p == r or r in p.parents]
        return str(max(hit, key=lambda r: len(r.parts))) if hit else ""

    found = deepest(here)
    if found:
        return found
    main = _main_checkout(here)
    return deepest(main.resolve()) if main is not None else ""


def debts(found: dict[str, Unknown], project: str = LEARNING) -> list[Debt]:
    """모름을 막힌 것(source Brainware)으로. `project`는 그 막힌 것이 보일 페이지 이름."""
    return [
        Debt(ref=f"{SOURCE}:{k}", id="", name=u.name, project=project, source=SOURCE,
             created=u.since)
        for k, u in found.items()
    ]  # fmt: skip


def project(events: list[Event], root: Path = Path(".")) -> Project | None:
    """모름으로 만든 가상 프로젝트 "학습 목록". 모름이 없으면 None."""
    found = unknowns(events)
    if not found:
        return None
    return Project(root, LEARNING, SOURCE, debts(found))


def is_learning(p: Project) -> bool:
    return p.name == LEARNING and p.source == SOURCE
