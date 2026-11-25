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
import subprocess
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from brainware.core.model import Task, is_ai, local
from brainware.sources.obsidian import WIKILINK, nfc, parse_frontmatter

__all__ = ["DebtCard", "Project", "Task", "is_ai", "read_card", "read_project"]

CARD_DIRS = ("📒 부채/카드", "📒 Debt/Cards")
WORK_DIRS = ("2. 작업", "2. Work")
TASK_FILES = ("할 일.md", "Tasks.md")
WORKER_KEYS = ("한 사람", "by")
EXPLAIN_HEADINGS = ("지금 이해한 것", "What I understand now")
CONTEXT_HEADINGS = ("어디서 나왔나", "Where it came from")
DRAFT_DIRS = ("📒 부채/노트 초안", "📒 Debt/Note drafts")
ASK_LINE = re.compile(r"^\s*-\s+(\d{4}-\d{2}-\d{2})\b(.*)$")
TASK_ID = re.compile(r"W-\d{3,}-T\d{2,}")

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
class Ask:
    """부채 카드 '어디서 나왔나'의 한 줄: 언제 · 어느 할 일에서 · 무엇을 하다가 물었나."""

    on: date
    task: str  # W-NNN-TNN (없으면 작업 ID 또는 "")
    text: str


@dataclass
class Draft:
    """노트 초안 파일의 git 기록 한 건 (LanternSpec `/l-learn`이 프로젝트 안에 만든 초안)."""

    at: datetime  # 커밋 시각 (현지 시각, 시간대 없음)
    change: str  # "A" 생김 · "D" 프로젝트에서 빠짐 · "M" 고침
    title: str
    path: str  # 프로젝트 기준 상대 경로
    author: str
    subject: str
    commit: str = ""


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
    asks: list[Ask] = field(default_factory=list["Ask"])  # '어디서 나왔나'의 줄마다 하나


@dataclass
class Project:
    root: Path
    name: str
    cards: list[DebtCard]
    tasks: list[Task]
    works: dict[str, str] = field(default_factory=dict[str, str])  # W-NNN → 제목 (폴더 이름)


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
        asks=_asks(_section(body, CONTEXT_HEADINGS)),
    )


def _asks(section: str) -> list[Ask]:
    out: list[Ask] = []
    for line in _kept(section):
        m = ASK_LINE.match(line)
        on = _date(m.group(1)) if m else None
        if m is None or on is None:
            continue
        rest = WIKILINK.sub(lambda w: w.group(0).rsplit("|", 1)[-1].strip("[]"), m.group(2))
        task = TASK_ID.search(rest)
        work = WORK_ID.search(rest)
        # "[[작업]] · W-005-T02: 무엇을 하다가" → 앞의 작업 · 할 일 표시는 떼고 본문만
        head, sep, tail = rest.partition(" · ")
        if sep and WORK_ID.search(head):
            rest = tail
        t = re.match(r"\s*W-\d{3,}-T\d{2,}\s*:\s*(.*)$", rest)
        text = t.group(1) if t else rest
        out.append(
            Ask(on, task.group(0) if task else (work.group(0) if work else ""), text.strip())
        )
    return out


def _git_env() -> dict[str, str]:
    """git이 다른 저장소를 가리키게 하는 환경 값(GIT_DIR 등)은 넘기지 않는다."""
    import os

    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def draft_versions(root: Path) -> list[tuple[str, str, str]]:
    """노트 초안의 판마다 (제목, 프로젝트 기준 경로, 내용 sha256): 지금 파일 + git 기록의 판.

    읽기만 한다 (`git show <커밋>:<경로>`). 옮겨서 지금은 없는 초안도 기록에서 해시를 얻는다.
    """
    import hashlib

    root = root.expanduser().resolve()
    seen: set[tuple[str, str]] = set()
    out: list[tuple[str, str, str]] = []

    def add(title: str, path: str, data: bytes) -> None:
        sha = hashlib.sha256(data).hexdigest()
        if (path, sha) not in seen:
            seen.add((path, sha))
            out.append((title, path, sha))

    docs = docs_root(root)
    for d in DRAFT_DIRS:
        folder = docs / d
        if folder.is_dir():
            for f in sorted(folder.glob("*.md")):
                add(nfc(f.stem), nfc(f.relative_to(root).as_posix()), f.read_bytes())
    for h in draft_history(root):
        if h.change not in ("A", "M") or not h.commit:
            continue
        try:
            proc = subprocess.run(
                ["git", "-c", "core.fsmonitor=false", "-C", str(root), "show",
                 f"{h.commit}:{h.path}"],
                capture_output=True, timeout=20, check=False, env=_git_env(),
            )  # fmt: skip
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode == 0:
            add(h.title, h.path, proc.stdout)
    return out


def draft_history(root: Path) -> list[Draft]:
    """노트 초안 폴더의 git 기록 (읽기만: `git log`). git 저장소가 아니면 빈 목록."""
    root = root.expanduser().resolve()
    docs = docs_root(root)
    out: list[Draft] = []
    for d in DRAFT_DIRS:
        folder = docs / d
        rel = folder.relative_to(root).as_posix() if folder.is_relative_to(root) else ""
        if not rel:
            continue
        try:
            proc = subprocess.run(
                ["git", "-c", "core.quotePath=false", "-c", "core.fsmonitor=false",
                 "-C", str(root), "log", "--no-ext-diff",
                 "--format=%x1e%aI%x1f%an%x1f%s%x1f%H", "--name-status", "--", rel],
                capture_output=True, text=True, timeout=20, check=False, env=_git_env(),
            )  # fmt: skip
        except (OSError, subprocess.SubprocessError):
            return []
        if proc.returncode != 0:
            continue
        for block in reversed(proc.stdout.split("\x1e")):  # git log는 새것부터 → 옛것부터
            lines = [ln for ln in block.splitlines() if ln.strip()]
            if not lines:
                continue
            head = lines[0].split("\x1f")
            if len(head) != 4:
                continue
            try:
                at = local(datetime.fromisoformat(head[0]))
            except ValueError:
                continue
            for ln in lines[1:]:
                parts = ln.split("\t")
                if len(parts) < 2 or not parts[1].endswith(".md"):
                    continue
                change, path = parts[0][:1], nfc(parts[-1])
                title = Path(path).stem
                out.append(Draft(at, change, title, path, head[1], head[2], head[3]))
    return sorted(out, key=lambda x: x.at)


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
    works: dict[str, str] = {}
    for d in WORK_DIRS:
        folder = docs / d
        if not folder.is_dir():
            continue
        for name in TASK_FILES:
            for p in sorted(folder.glob(f"*/{name}")) + sorted(folder.glob(f"*/*/{name}")):
                tasks += parse_tasks(p.read_text(encoding="utf-8"))
                m = re.match(r"^(W-\d{3,})\s+(.+)$", nfc(p.parent.name))
                if m:
                    works.setdefault(m.group(1), m.group(2).strip())
    return Project(root=root, name=root.name, cards=cards, tasks=tasks, works=works)
