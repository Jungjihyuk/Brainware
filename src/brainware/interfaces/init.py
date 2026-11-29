"""`brainware init`: 묻고 답하며 `~/.brainware/config.toml`을 만든다 (W-008).

- 볼트에서는 최상위 **폴더 이름만** 본다 (파일을 열지 않고, 아무것도 쓰지 않는다)
- 설정이 이미 있으면 보여 주고 덮어쓸지 묻는다 (기본 아니요)
- 고른 값은 `VaultConfig`로 검사하고, 쓰기는 `store`로만 한다 (기록 폴더가 볼트 안이면 거부)
- 다시 만들 때 `[projects]` · `[knowledge]`는 그대로 옮긴다
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable
from pathlib import Path

from brainware import store
from brainware.config import CONFIG_NAME, VaultConfig, default_home, render
from brainware.sources.readonly import ScopeError, top_folders

Ask = Callable[[str], str]
Say = Callable[[str], None]


class Stop(Exception):
    """사람이 입력을 멈췄다 (Ctrl-D · Ctrl-C)."""


def _ask(ask: Ask, prompt: str) -> str:
    try:
        return ask(prompt).strip()
    except (EOFError, KeyboardInterrupt) as e:
        raise Stop from e


def _numbers(text: str, n: int) -> list[int] | None:
    """'1, 3' → [0, 2]. 틀린 번호가 있으면 None."""
    out: list[int] = []
    for part in re.split(r"[,\s]+", text):
        if not part:
            continue
        if not part.isdigit() or not 1 <= int(part) <= n:
            return None
        if int(part) - 1 not in out:
            out.append(int(part) - 1)
    return out


def _existing(f: Path) -> tuple[list[str], list[str]]:
    """지금 설정의 프로젝트 · 지식 저장소 경로 (다시 만들 때 옮긴다)."""
    try:
        with f.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return [], []

    def strs(table: object, key: str) -> list[str]:
        if not isinstance(table, dict):
            return []
        td: dict[str, object] = table  # pyright: ignore[reportUnknownVariableType]
        items = td.get(key, [])
        if not isinstance(items, list):
            return []
        values: list[object] = items  # pyright: ignore[reportUnknownVariableType]
        return [str(x) for x in values]

    return strs(data.get("projects"), "paths"), strs(data.get("knowledge"), "roots")


def _vault_path(ask: Ask, say: Say) -> Path:
    while True:
        raw = _ask(ask, "볼트 경로 (Obsidian 볼트 폴더): ").strip("\"'")
        if not raw:
            continue
        p = Path(raw).expanduser()
        if p.is_dir():
            return p.resolve()
        say(f"폴더가 아니다: {p} — 다시 넣는다")


def _scope(ask: Ask, say: Say, vault: Path, folders: list[str]) -> tuple[list[str], list[str]]:
    while True:
        picked = _numbers(_ask(ask, "읽을 폴더 번호 (쉼표로, 예: 1,3): "), len(folders))
        if not picked:
            say("읽을 폴더를 하나 이상, 목록의 번호로 고른다")
            continue
        closed = _numbers(_ask(ask, "닫을 폴더 번호 (없으면 그냥 Enter): "), len(folders))
        if closed is None:
            say("목록의 번호로 고른다")
            continue
        allow = [folders[i] for i in picked]
        deny = [folders[i] for i in closed]
        try:
            VaultConfig(vault, tuple(allow), tuple(deny))
        except ScopeError as e:
            say(f"{e} — 다시 고른다")
            continue
        return allow, deny


def _write_dir(ask: Ask, say: Say, vault: Path, allow: list[str], deny: list[str]) -> VaultConfig:
    while True:
        rel = _ask(ask, "쓰기 폴더 (승인한 새 노트를 만들 곳, 볼트 기준 경로. 비우면 꺼짐): ")
        rel = rel.strip("/")
        try:
            vc = VaultConfig(vault, tuple(allow), tuple(deny), write_dir=rel)
        except ScopeError as e:
            say(f"{e} — 다시 넣는다")
            continue
        if rel and not (vault / rel).is_dir():
            say(f"⚠ {rel!r} 폴더가 아직 없다 — 볼트에 미리 만들어 둔다 (Brainware는 만들지 않는다)")
        if warn := vc.write_warning():
            say(f"⚠ {warn}")
        return vc


def run(home: Path | None = None, ask: Ask | None = None, say: Say = print) -> int:
    """설정을 묻고 만든다. 0 = 만들었거나 그대로 둠, 1 = 멈춤, 4 = 볼트에 폴더가 없음."""
    ask = ask or input  # 부를 때 찾는다 (바꿔 끼운 input도 쓰이게)
    home = (home or default_home()).expanduser()
    f = home / CONFIG_NAME
    projects: list[str] = []
    knowledge: list[str] = []
    try:
        if f.is_file():
            say(f"지금 설정 ({f}):\n{f.read_text(encoding='utf-8').rstrip()}\n")
            if _ask(ask, "새로 만들어 덮어쓸까요? [y/N] ").lower() not in ("y", "yes", "예", "ㅇ"):
                say("그대로 둔다.")
                return 0
            projects, knowledge = _existing(f)
        vault = _vault_path(ask, say)
        folders = top_folders(vault)
        if not folders:
            say(f"{vault} 맨 위에 폴더가 없다 — 노트를 폴더에 넣은 뒤 다시 한다")
            return 4
        say("볼트 맨 위 폴더:\n" + "\n".join(f"  {i}. {n}" for i, n in enumerate(folders, 1)))
        allow, deny = _scope(ask, say, vault, folders)
        vc = _write_dir(ask, say, vault, allow, deny)
    except Stop:
        say("\n멈췄다. 설정은 바뀌지 않았다.")
        return 1
    text = render(vc, projects=projects, knowledge=knowledge)
    roots = (vc.path, *(Path(k).expanduser() for k in knowledge))
    path = store.save_record(home, CONFIG_NAME, text, roots)
    say(f"\n✔ 설정을 만들었다: {path}\n{text}")
    say("다음: `brainware index`로 색인하고, MCP를 쓰면 앱에서 Brainware를 다시 연결한다 (/mcp).")
    return 0
