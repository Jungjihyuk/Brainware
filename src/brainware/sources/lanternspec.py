"""LanternSpec 프로젝트 읽기 (읽기만, AC-B8).

`lanternspec` 패키지를 import하지 않고 문서 형식으로 읽는다 (ADR-001).

읽는 것 (LanternSpec 0.2.x 문서 형식):
- `lantern.yaml`의 `docs.root` (없으면 `docs/`)
- 부채 카드: `<docs>/📒 부채/카드/D-NNN 이름.md`
  frontmatter `id · status · kind · aliases · work · ask_count · note`,
  본문 `## 지금 이해한 것` (내 말로 쓴 설명이 있나) · `## 어디서 나왔나` (물은 맥락)
  `note`는 LanternSpec `/l-learn`이 이어 둔 지식 저장소 노트 경로다. Brainware는 그 경로를
  **열지 않고**, 색인에 있는(열린 범위의) 문서와 같은지만 본다 (F-001)
- 할 일: `<docs>/2. 작업/W-NNN …/할 일.md` (보관 폴더 포함)
  `- [x] W-012-T02 무엇 [크기:: 4h] [먼저:: T01] [시작:: 2026-11-25 14:13]
  [한 사람:: 이름, claude-…]
  [완료:: …] [시작 예정:: 2026-12-01] [마감 예정:: 2026-12-03]`
  예정일은 사람이 적은 것만 있다. 없으면 None (지어내지 않는다)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from brainware.core.model import Task, is_ai
from brainware.sources.obsidian import WIKILINK, nfc, parse_frontmatter

__all__ = ["DebtCard", "Project", "Task", "is_ai", "read_card", "read_project"]

CARD_DIRS = ("📒 부채/카드", "📒 Debt/Cards")
WORK_DIRS = ("2. 작업", "2. Work")
TASK_FILES = ("할 일.md", "Tasks.md")
WORKER_KEYS = ("한 사람", "by")
EXPLAIN_HEADINGS = ("지금 이해한 것", "What I understand now")
CONTEXT_HEADINGS = ("어디서 나왔나", "Where it came from")

TASK_LINE = re.compile(r"^\s*- \[( |x|X)\] (W-\d{3,}-T\d{2,})\b\s*(.*)$")
ATTR = re.compile(r"\[([^\[\]:]+?)::\s*([^\[\]]*?)\s*\]")
WORK_ID = re.compile(r"W-\d{3,}")
START_KEYS = ("시작", "started")
DONE_KEYS = ("완료", "done")
PLANNED_KEYS = ("시작 예정", "planned start")
DUE_KEYS = ("마감 예정", "due")
AFTER_KEYS = ("먼저", "after")
SIZE_KEYS = ("크기", "size")
STATUS_ROLE = {
    "처음": "new",
    "new": "new",
    "되물음": "asked_again",
    "asked again": "asked_again",
    "연습 중": "practicing",
    "practicing": "practicing",
    "해결": "resolved",
    "resolved": "resolved",
}


@dataclass
class DebtCard:
    id: str
    name: str
    status: str  # new · asked_again · practicing · resolved (모르면 적힌 그대로)
    kind: str
    aliases: list[str]
    works: list[str]  # W-NNN
    ask_count: int
    explained: bool  # '지금 이해한 것'에 내 말이 있나
    path: str
    note: str = ""  # 지식 저장소 노트 경로 (저장소 기준 상대 경로, NFC)
    text: str = ""  # 맥락 · 내 설명 (안내 · 빈칸 뺌) — 드문 말 근거에 쓴다
    created: date | None = None
    last_asked: date | None = None


@dataclass
class Project:
    root: Path
    name: str
    cards: list[DebtCard]
    tasks: list[Task]


def docs_root(root: Path) -> Path:
    """lantern.yaml 의 docs.root (간단한 YAML 줄 읽기)."""
    cfg = root / "lantern.yaml"
    rel = "docs/"
    if cfg.is_file():
        in_docs = False
        for line in cfg.read_text(encoding="utf-8").splitlines():
            if re.match(r"^docs:\s*(#.*)?$", line):
                in_docs = True
                continue
            if in_docs:
                if line and not line.startswith((" ", "\t")):
                    break
                m = re.match(r"^\s+root:\s*['\"]?([^'\"#]+?)['\"]?\s*(#.*)?$", line)
                if m:
                    rel = m.group(1).strip()
                    break
    return root / rel


def _section(body: str, titles: tuple[str, ...]) -> str:
    lines = body.splitlines()
    out: list[str] = []
    inside = False
    for line in lines:
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            if inside:
                break
            inside = h.group(1).strip() in titles
            continue
        if inside:
            out.append(line)
    return "\n".join(out)


def _kept(text: str) -> list[str]:
    return [
        ln
        for ln in text.splitlines()
        if ln.strip() and not ln.lstrip().startswith(">") and "{{" not in ln
    ]


def _explained(body: str) -> bool:
    return bool(_kept(_section(body, EXPLAIN_HEADINGS)))


def _date(v: object) -> date | None:
    m = re.match(r"\s*(\d{4}-\d{2}-\d{2})", str(v or ""))
    if not m:
        return None
    try:
        return date.fromisoformat(m.group(1))
    except ValueError:
        return None


def _datetime(v: object) -> datetime | None:
    m = re.match(r"\s*(\d{4}-\d{2}-\d{2})(?:[ T](\d{1,2}:\d{2}))?", str(v or ""))
    if not m:
        return None
    try:
        return datetime.fromisoformat(f"{m.group(1)} {m.group(2) or '00:00'}")
    except ValueError:
        return None


def _attr(attrs: dict[str, str], keys: tuple[str, ...]) -> str:
    return next((attrs[k] for k in keys if attrs.get(k)), "")


def _list(v: str | list[str] | None) -> list[str]:
    if v is None:
        return []
    return [v] if isinstance(v, str) else v


def read_card(path: Path) -> DebtCard:
    text = nfc(path.read_text(encoding="utf-8"))
    fm, body = parse_frontmatter(text)
    stem = nfc(path.stem)
    cid = str(fm.get("id") or stem.split(" ", 1)[0])
    name = stem.split(" ", 1)[1] if " " in stem else stem
    h1 = re.search(r"^#\s+(?:📒\s*)?(D-\d+)\s+(.+?)\s*$", body, re.MULTILINE)
    if h1:
        name = h1.group(2)
    works: list[str] = []
    for w in _list(fm.get("work")) + _list(fm.get("links")):
        for target in WIKILINK.findall(w) or [w]:
            works += WORK_ID.findall(target)
    status_raw = str(fm.get("status") or "")
    try:
        asks = int(str(fm.get("ask_count") or "1"))
    except ValueError:
        asks = 1
    return DebtCard(
        id=cid,
        name=name,
        status=STATUS_ROLE.get(status_raw.casefold(), STATUS_ROLE.get(status_raw, status_raw)),
        kind=str(fm.get("kind") or ""),
        aliases=[a for a in _list(fm.get("aliases")) if a],
        works=list(dict.fromkeys(works)),
        ask_count=asks,
        explained=_explained(body),
        path=str(path),
        note=nfc(str(fm.get("note") or "")).strip().lstrip("/"),
        text="\n".join(
            _kept(_section(body, CONTEXT_HEADINGS)) + _kept(_section(body, EXPLAIN_HEADINGS))
        ),
        created=_date(fm.get("created")),
        last_asked=_date(fm.get("last_asked")),
    )


def parse_tasks(text: str) -> list[Task]:
    out: list[Task] = []
    in_code = False
    for line in nfc(text).splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = TASK_LINE.match(line)
        if not m:
            continue
        done, tid, rest = m.group(1).lower() == "x", m.group(2), m.group(3)
        attrs = {k.strip(): v.strip() for k, v in ATTR.findall(rest)}
        workers: list[str] = []
        for key in WORKER_KEYS:
            workers += [x.strip() for x in attrs.get(key, "").split(",") if x.strip()]
        title = ATTR.sub("", rest).strip()
        work = tid.rsplit("-T", 1)[0]
        after = [
            a if a.startswith("W-") else f"{work}-{a}"
            for a in (x.strip() for x in _attr(attrs, AFTER_KEYS).split(","))
            if a
        ]
        out.append(
            Task(
                id=tid,
                work=work,
                title=title,
                done=done,
                workers=workers,
                after=after,
                size=_attr(attrs, SIZE_KEYS),
                started=_datetime(_attr(attrs, START_KEYS)),
                finished=_datetime(_attr(attrs, DONE_KEYS)),
                planned_start=_date(_attr(attrs, PLANNED_KEYS)),
                due=_date(_attr(attrs, DUE_KEYS)),
            )
        )
    return out


def read_project(root: Path) -> Project:
    root = root.expanduser().resolve()
    docs = docs_root(root)
    cards: list[DebtCard] = []
    for d in CARD_DIRS:
        folder = docs / d
        if folder.is_dir():
            cards += [read_card(p) for p in sorted(folder.glob("D-*.md"))]
    tasks: list[Task] = []
    for d in WORK_DIRS:
        folder = docs / d
        if not folder.is_dir():
            continue
        for name in TASK_FILES:
            for p in sorted(folder.glob(f"*/{name}")) + sorted(folder.glob(f"*/*/{name}")):
                tasks += parse_tasks(p.read_text(encoding="utf-8"))
    return Project(root=root, name=root.name, cards=cards, tasks=tasks)
