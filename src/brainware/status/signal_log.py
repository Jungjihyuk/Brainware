"""모름 신호 기록: `~/.brainware/signals.jsonl`에 덧붙이기만 한다.

훅이 판정할 때마다 한 줄, 그 뒤의 일(답의 용어 · 물음 · 다시 쓰게 함 · 거절 · 놓침 신고)도 한 줄씩.
세션 안의 "이미 물음 · 거절", 직전 답의 용어, 같은 개념을 또 물었는지, 놓친 문장은
모두 이 기록만으로 계산하므로 같은 기록 · 같은 입력이면 늘 같은 판정이 나온다.
입력 문장은 적지 않고 정리한 문장의 지문(`fingerprint`)만 적는다.
"""

from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from brainware import store
from brainware.core.model import local

__all__ = [
    "ANSWERED",
    "ASKED",
    "DECLINED",
    "JUDGED",
    "MISSED",
    "REPROMPTED",
    "Signal",
    "fingerprint",
    "log_path",
    "read",
    "record",
]

LOG_REL = "signals.jsonl"
JUDGED = "judged"  # 입력 하나를 판정함
ANSWERED = "answered"  # AI 답에 나온 용어 (되물음 재료)
ASKED = "asked"  # AI가 답 끝에 남길지 물음
REPROMPTED = "reprompted"  # 질문이 빠져 한 번 다시 쓰게 함
DECLINED = "declined"  # 사용자가 남기지 않겠다고 함
MISSED = "missed"  # 사용자가 "왜 안 물어봐?"로 놓침을 알림
KINDS = (JUDGED, ANSWERED, ASKED, REPROMPTED, DECLINED, MISSED)


@dataclass
class Signal:
    """신호 기록 한 줄. 판정이 아닌 줄은 `ask` · `rules` · `strength`를 비워 둔다."""

    at: datetime
    session: str
    kind: str  # KINDS 중 하나
    concepts: list[str] = field(default_factory=list[str])
    ask: bool = False
    rules: list[str] = field(default_factory=list[str])
    strength: str = ""
    reason: str = ""
    prompt_hash: str = ""
    project: str = ""


def fingerprint(text: str) -> str:
    """입력 문장의 지문: NFC · 소문자 · 공백을 하나로 정리한 뒤 sha256."""
    clean = " ".join(unicodedata.normalize("NFC", text).lower().split())
    return hashlib.sha256(clean.encode("utf-8")).hexdigest()


def log_path(home: Path) -> Path:
    return home / LOG_REL


def record(home: Path, sig: Signal, knowledge_roots: tuple[Path, ...] = ()) -> None:
    """한 줄을 덧붙인다 (`~/.brainware`에만, 잠금 안에서). 빈 칸은 적지 않는다."""
    if sig.kind not in KINDS:
        raise ValueError(f"알 수 없는 신호 기록: {sig.kind}")
    row: dict[str, Any] = {k: v for k, v in asdict(sig).items() if v not in ("", [], False)}
    row["at"] = sig.at.isoformat(timespec="seconds")
    store.append_record(home, LOG_REL, row, knowledge_roots)


def read(home: Path, session: str | None = None) -> list[Signal]:
    """기록을 읽는다. `session`을 주면 그 세션 줄만. 깨진 줄은 건너뛴다."""
    out: list[Signal] = []
    for r in store.read_lines(log_path(home)):
        if session is not None and r.get("session") != session:
            continue
        try:
            out.append(
                Signal(
                    at=local(datetime.fromisoformat(str(r["at"]))),
                    session=str(r["session"]),
                    kind=str(r["kind"]),
                    concepts=[str(x) for x in r.get("concepts", [])],
                    ask=bool(r.get("ask", False)),
                    rules=[str(x) for x in r.get("rules", [])],
                    strength=str(r.get("strength", "")),
                    reason=str(r.get("reason", "")),
                    prompt_hash=str(r.get("prompt_hash", "")),
                    project=str(r.get("project", "")),
                )
            )
        except (KeyError, ValueError):
            continue
    return out
