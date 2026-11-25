"""중립 모델: 문서 · 부채 · 할 일 · 프로젝트 · 사건.

- `source`는 어댑터가 붙이는 **표시용 이름**이다. 핵심은 그 값으로 갈래를 나누지 않는다.
- 날짜는 원천에 적힌 것만 담는다. 없으면 None이다 (지어내지 않는다, AC-D3).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

# 작업자 이름이 AI 모델인가 (할 일의 "한 사람"에 적힌 이름으로 판단)
MODEL = re.compile(
    r"^(claude|gpt|o\d|chatgpt|codex|gemini|llama|mistral|qwen|deepseek|grok|copilot|cursor)\b",
    re.IGNORECASE,
)


def is_ai(worker: str) -> bool:
    return bool(MODEL.match(worker.strip()))


def local(dt: datetime) -> datetime:
    """시간대가 있으면 이 컴퓨터의 현지 시각으로, 없으면 그대로. 돌려주는 값은 시간대 없음."""
    if dt.tzinfo is None:
        return dt
    x = dt.astimezone()
    return datetime.combine(x.date(), x.time())


@dataclass
class Doc:
    """지식 문서 (노트 · 페이지)."""

    ref: str  # 원천 안에서 고유한 값 (경로 · 페이지 id)
    title: str
    source: str  # 표시용 원천 이름
    area: str  # 분야 이름 (어댑터가 정함)
    aliases: list[str] = field(default_factory=list[str])
    links: list[str] = field(default_factory=list[str])  # 이어 둔 대상의 이름
    tags: list[str] = field(default_factory=list[str])
    terms: list[str] = field(default_factory=list[str])  # 드문 말 근거용 낱말 (소문자)
    headings: list[str] = field(default_factory=list[str])
    is_moc: bool = False  # 다른 문서를 모아 두는 목차 문서인가
    sha256: str = ""  # 내용 해시 (옮김 알아채기, 어댑터가 아는 경우만)


@dataclass
class Section:
    """문서의 절 하나 (복습 재료). 저장하지 않고 복습할 때만 들고 있다."""

    doc: str  # 문서 제목
    heading: str
    text: str


@dataclass
class Debt:
    """부채: 모르는 것 · 물은 것 (이해 · 역량)."""

    ref: str  # "프로젝트:ID"
    id: str
    name: str
    project: str
    source: str
    status: str = "new"  # new · asked_again · practicing · resolved (모르면 적힌 그대로)
    kind: str = ""
    aliases: list[str] = field(default_factory=list[str])
    works: list[str] = field(default_factory=list[str])  # 이어진 작업 ID
    ask_count: int = 1
    explained: bool = False  # 내 말로 쓴 설명이 있나
    note: str = ""  # 이어 둔 지식 문서의 ref (NFC)
    terms: list[str] = field(default_factory=list[str])
    created: date | None = None
    last_asked: date | None = None
    path: str = ""
    links: list[str] = field(default_factory=list[str])  # 사람이 승인한 연결 (문서 ref, P14)


@dataclass
class Topic(Debt):
    """프로젝트가 쓰는 개념 (기술). 부채처럼 지도의 점이 되지만 **막힌 것으로 세지 않는다**.

    `created` = 처음 쓰인 날 (모르면 None), `works` = 처음 쓰인 작업.
    """

    part: str = ""  # 쓰인 부품
    short: list[str] = field(default_factory=list[str])  # 틀 이름을 뗀 짧은 이름 (맞추기에만)
    family: str = ""  # 속한 라이브러리 · 틀
    draft: bool = False  # 프로젝트 안에 노트 초안이 있나 (노트는 아니다)
    known: bool = False  # 원천에 "아는 기술"로 적혀 있나


@dataclass
class Task:
    id: str
    work: str
    title: str
    done: bool
    workers: list[str] = field(default_factory=list[str])
    after: list[str] = field(default_factory=list[str])  # 먼저 끝나야 하는 할 일 ID
    size: str = ""
    started: datetime | None = None
    finished: datetime | None = None
    planned_start: date | None = None  # 사람이 적은 시작 예정
    due: date | None = None  # 사람이 적은 마감 예정

    @property
    def by_human(self) -> bool:
        return any(not is_ai(w) for w in self.workers)

    @property
    def by_ai(self) -> bool:
        return any(is_ai(w) for w in self.workers)

    @property
    def who(self) -> str:
        if not self.workers:
            return "기록 없음"
        if self.by_human and self.by_ai:
            return "함께"
        return "사람" if self.by_human else "AI만"


@dataclass
class Draft:
    """프로젝트 안의 노트 초안 한 판 (지금 파일이거나 기록에 남은 것)."""

    title: str
    path: str
    sha256: str
    debt_ref: str = ""  # 이 초안을 낳은 막힌 것 (모르면 "")


@dataclass
class Project:
    root: Path
    name: str
    source: str
    debts: list[Debt] = field(default_factory=list[Debt])
    tasks: list[Task] = field(default_factory=list[Task])
    works: dict[str, str] = field(default_factory=dict[str, str])  # 작업 ID → 제목
    topics: list[Topic] = field(default_factory=list[Topic])  # 프로젝트가 쓰는 개념
    debt_kinds: tuple[str, ...] = ()  # 원천이 쓰는 부채 종류 이름 (0개여도 보이게)


@dataclass
class Event:
    """사건 하나: 시각 · 무엇이 · 누가 · 어디서 → 어디로 · 왜.

    `at`은 이 컴퓨터의 현지 시각(시간대 없음)으로 맞춘다. `exact`가 False면 날짜만 안다.
    `refs`는 이 사건이 닿는 것들(부채 ref · 문서 ref · 할 일 ID · 개념 이름)이다.
    """

    at: datetime
    kind: str  # events.KINDS 중 하나
    who: str
    what: str
    src: str = ""
    dst: str = ""
    why: str = ""
    refs: list[str] = field(default_factory=list[str])
    exact: bool = True
