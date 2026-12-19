"""Claude Code 훅 입구: 표준 입력의 JSON을 받아 판정하고 표준 출력에 JSON을 낸다.

- `brainware hook prompt` (입력 훅): 입력 한 줄을 판정해 물어야 하면 `additionalContext`에
  "답 끝에 한 줄로 물어라" 지시를 넣는다. 판정 · 거절 · 놓침은 `signals.jsonl`에 남긴다.
- `brainware hook stop` (끝내기 훅): 답의 용어를 남기고, 묻기로 판정했는데 답에 "남길까요?"가
  없으면 한 번만 `decision: block`으로 다시 쓰게 한다. 사용자 화면에는 따로 표시하지 않는다.
- `brainware hooks install · uninstall · status`: 사용자 설정에 두 훅을 켜고 끈다. 바꿀 내용을 먼저
  보여 주고 승인받은 뒤에만 쓴다.
- 무엇이 실패하든 아무것도 내지 않고 0으로 끝난다 — 대화를 막지 않는다.
- 재료는 기록 폴더의 파일(색인 · 기록)과 세션 폴더의 `git ls-files`만 읽는다.
  볼트 원본 · Notion · 그래프 계산은 하지 않는다.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import IO, Any

from brainware.adapters import registered_projects
from brainware.config import start
from brainware.core.text import concept_key
from brainware.graph.edges import Graph
from brainware.index import load as load_obsidian
from brainware.index.notion import load as load_notion
from brainware.sources.lanternspec import known_tech
from brainware.status import events, learning, signal_log, signals
from brainware.status.gaps import Mark, Signals, find_gaps
from brainware.status.signal_log import (
    ANSWERED,
    ASKED,
    DECLINED,
    JUDGED,
    MISSED,
    REPROMPTED,
    Signal,
)
from brainware.store import claude_settings as cs
from brainware.workflows.review import signals_reviews

__all__ = ["gather", "install", "launcher", "on_prompt", "on_stop", "run", "status", "uninstall"]

GIT_TIMEOUT = 0.3  # 저장소 안 이름 확인은 이만큼만 기다리고 건너뛴다


def _fold(s: str) -> str:
    return concept_key(s).casefold()


def _vault(home: Path) -> dict[str, str]:
    """색인의 제목 · 별칭 · 링크 이름 → 접은 열쇠."""
    out: dict[str, str] = {}

    def put(name: object) -> None:
        if isinstance(name, str) and name.strip():
            out.setdefault(_fold(name), concept_key(name))

    entries: dict[str, dict[str, Any]] = load_obsidian(home).get("entries", {})
    for e in entries.values():
        note: dict[str, Any] = e.get("note", {})
        put(note.get("title"))
        for key in ("aliases", "links"):
            names: list[Any] = note.get(key) or []
            for x in names:
                put(x)
    for page in load_notion(home).values():
        put(page.title)
        for a in page.aliases:
            put(a)
    return out


def _code_names(cwd: Path) -> frozenset[str]:
    """세션 폴더 저장소의 파일 이름 · 확장자 뺀 이름 (접은 글자). 못 읽으면 비어 있음."""
    try:
        done = subprocess.run(
            ["git", "-C", str(cwd), "ls-files"],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return frozenset()
    names: set[str] = set()
    for line in done.stdout.splitlines():
        p = Path(line)
        names.update({p.name.casefold(), p.stem.casefold()})
    return frozenset(names)


def _confused(home: Path) -> frozenset[str]:
    """복습이 헷갈림 · 때 지남인 개념."""
    empty = Graph(concepts={}, edges={}, doc_concept={})
    gaps = find_gaps(empty, Signals(reviews=signals_reviews(home)))
    return frozenset(_fold(g.concept) for g in gaps if g.mark in (Mark.CONFUSED, Mark.DUE))


def gather(home: Path, cwd: Path, session: str) -> tuple[signals.Context, str]:
    """판정 재료와 세션 폴더가 든 등록 프로젝트 뿌리(없으면 빈 글자)."""
    root = learning.owner(registered_projects(home), cwd)
    known = {_fold(k) for k in learning.known(events.from_own(home))}
    if root:
        try:
            known |= {_fold(k) for k in known_tech(Path(root))}
        except Exception:  # noqa: BLE001 — 프로젝트 문서를 못 읽어도 판정은 한다
            pass
    base = signals.Context(
        vault=_vault(home),
        code_names=_code_names(cwd),
        known=frozenset(known),
        confused=_confused(home),
    )
    return signals.session_facts(signal_log.read(home), session, base), root


def on_prompt(home: Path, payload: dict[str, Any], roots: tuple[Path, ...] = ()) -> dict[str, Any]:
    """입력 훅 한 번: 판정 → 기록 → 출력(JSON). 묻지 않으면 빈 사전."""
    prompt = str(payload.get("prompt", ""))
    session = str(payload.get("session_id", ""))
    cwd = Path(str(payload.get("cwd") or "."))
    if not prompt.strip() or not session:
        return {}
    ctx, root = gather(home, cwd, session)
    j = signals.judge(prompt, ctx)
    now = datetime.now()
    if j.event == DECLINED:
        signal_log.record(home, Signal(now, session, DECLINED, list(j.concepts)), roots)
        return {}
    if j.event == MISSED:
        signal_log.record(home, Signal(now, session, MISSED, prompt_hash=j.about), roots)
    signal_log.record(
        home,
        Signal(now, session, JUDGED, list(j.concepts), j.ask, list(j.rules), j.strength,
               j.reason, signal_log.fingerprint(prompt), root),
        roots,
    )  # fmt: skip
    text = signals.directive(j, in_project=bool(root))
    if not text:
        return {}
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}


def on_stop(home: Path, payload: dict[str, Any], roots: tuple[Path, ...] = ()) -> dict[str, Any]:
    """끝내기 훅 한 번: 답의 용어 · 물음 기록, 질문이 빠졌으면 한 번 다시 쓰게."""
    session = str(payload.get("session_id", ""))
    message = str(payload.get("last_assistant_message", ""))
    if not session:
        return {}
    now = datetime.now()
    terms = signals.answer_terms(message, _vault(home))
    if terms:
        signal_log.record(home, Signal(now, session, ANSWERED, terms), roots)
    wait = signals.pending(signal_log.read(home, session))
    if wait is None:
        return {}
    asked = signals.asked_in(message)
    if asked is not None:
        signal_log.record(home, Signal(now, session, ASKED, wait.concepts or asked), roots)
        return {}
    if payload.get("stop_hook_active"):
        return {}  # 이미 훅 때문에 이어 쓰는 중 — 다시 막지 않는다
    signal_log.record(home, Signal(now, session, REPROMPTED, wait.concepts), roots)
    j = signals.Judgment(True, tuple(wait.rules), wait.strength, tuple(wait.concepts))
    return {"decision": "block", "reason": signals.directive(j, in_project=bool(wait.project))}


def run(kind: str, stdin: IO[str], stdout: IO[str], home: Path | None = None) -> int:
    """훅 한 번. 어떤 실패도 삼키고 0으로 끝난다 (출력 없음)."""
    try:
        payload: Any = json.loads(stdin.read() or "{}")
        if not isinstance(payload, dict):
            return 0
        cfg = start(home)
        data: dict[str, Any] = payload  # pyright: ignore[reportUnknownVariableType]
        handler = {"prompt": on_prompt, "stop": on_stop}.get(kind)
        out = handler(cfg.home, data, cfg.knowledge_roots) if handler else {}
        if out:
            stdout.write(json.dumps(out, ensure_ascii=False))
    except Exception:  # noqa: BLE001 — 훅은 대화를 막지 않는다
        return 0
    return 0


# --- 설치 ---------------------------------------------------------------------

UVX = "uvx --from brainware brainware"


def launcher() -> str:
    """지금 실행 중인 `brainware`를 부르는 방식: uvx로 실행 중이면 uvx, 아니면 실행 파일 경로."""
    if "/uv/archive-" in sys.prefix or "/.cache/uv/" in sys.prefix:
        return UVX
    exe = Path(sys.argv[0]).resolve() if sys.argv and sys.argv[0] else None
    if exe is not None and exe.name == "brainware" and exe.is_file():
        return str(exe)
    return shutil.which("brainware") or UVX


Confirm = Callable[[str], bool]


def _show(plan: cs.Plan, path: Path) -> str:
    lines = [f"설정 파일: {path}"]
    lines += [f"  + {event}: {cmd}" for event, cmd in plan.added]
    lines += [f"  - {event}: {cmd}" for event, cmd in plan.removed]
    return "\n".join(lines)


def _apply(plan: cs.Plan, path: Path, home: Path, roots: tuple[Path, ...], yes: bool,
           confirm: Confirm, what: str) -> str:  # fmt: skip
    if not plan.changed:
        return f"바꿀 것이 없습니다 — {what}"
    shown = _show(plan, path)
    if not yes and not confirm(f"{shown}\n이대로 쓸까요? 다른 훅과 설정은 그대로 둡니다 [y/N] "):
        return f"{shown}\n쓰지 않았습니다"
    backup = cs.write(path, plan, home, roots)
    kept = f"\n원본 보관: {backup}" if backup else ""
    return f"{shown}\n✔ 썼습니다. 새로 여는 Claude Code 세션부터 적용됩니다{kept}"


def install(home: Path, path: Path, *, command: str = "", yes: bool = False,
            confirm: Confirm = lambda _: False, roots: tuple[Path, ...] = ()) -> str:  # fmt: skip
    """두 훅을 더할 내용을 보여 주고, 승인받으면 쓴다. 결과 글을 돌려준다."""
    plan = cs.plan_install(cs.read(path), command or launcher())
    return _apply(plan, path, home, roots, yes, confirm, "이미 설치돼 있습니다")


def uninstall(home: Path, path: Path, *, yes: bool = False,
              confirm: Confirm = lambda _: False, roots: tuple[Path, ...] = ()) -> str:  # fmt: skip
    """Brainware 훅 줄만 뺄 내용을 보여 주고, 승인받으면 쓴다."""
    return _apply(
        cs.plan_uninstall(cs.read(path)), path, home, roots, yes, confirm, "설치돼 있지 않습니다"
    )


def status(home: Path, path: Path, limit: int = 5) -> str:
    """설치 여부와 최근 판정 몇 줄."""
    have = cs.installed(cs.read(path))
    lines = [f"설정 파일: {path}"]
    lines += [f"  {event}: {have.get(event, '(없음)')}" for event in cs.EVENTS]
    judged = [s for s in signal_log.read(home) if s.kind == JUDGED][-limit:]
    if judged:
        lines.append("최근 판정:")
    for s in judged:
        what = "묻기" if s.ask else f"안 묻기{f' ({s.reason})' if s.reason else ''}"
        names = " · ".join(s.concepts) or "-"
        lines.append(f"  {s.at:%m-%d %H:%M} {what} {','.join(s.rules) or '-'} {names}")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin, sys.stdout))
