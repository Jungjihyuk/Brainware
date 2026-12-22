"""`brainware init`: 묻고 답하며 `~/.brainware/config.toml`을 만든다.

- 볼트에서는 최상위 **폴더 이름만** 본다 (파일을 열지 않고, 아무것도 쓰지 않는다).
  템플릿 폴더 후보는 `.obsidian/templates.json` 하나와 세 단계까지의 폴더 이름으로 찾는다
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
from brainware.config import CONFIG_NAME, VaultConfig, dashboard_open_in, default_home, render
from brainware.sources.readonly import ScopeError, top_folders
from brainware.sources.templates import template_folder_candidates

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


def _existing(f: Path) -> tuple[list[str], list[str], str]:
    """지금 설정의 프로젝트 · 지식 저장소 경로 · 화면 대시보드 열기 (다시 만들 때 옮긴다)."""
    try:
        with f.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return [], [], ""

    def strs(table: object, key: str) -> list[str]:
        if not isinstance(table, dict):
            return []
        td: dict[str, object] = table  # pyright: ignore[reportUnknownVariableType]
        items = td.get(key, [])
        if not isinstance(items, list):
            return []
        values: list[object] = items  # pyright: ignore[reportUnknownVariableType]
        return [str(x) for x in values]

    return (
        strs(data.get("projects"), "paths"),
        strs(data.get("knowledge"), "roots"),
        dashboard_open_in(data),
    )


def _typed_path(raw: str) -> str:
    """터미널에 폴더를 끌어다 놓으면 붙는 따옴표 · 역슬래시(공백 앞) 같은 셸 표기를 걷어 낸 경로."""
    raw = raw.strip().strip("\"'")
    return re.sub(r"\\(.)", r"\1", raw)


def _vault_path(ask: Ask, say: Say) -> Path:
    while True:
        raw = _typed_path(
            _ask(ask, "볼트 경로 (Obsidian 볼트 폴더, 폴더를 끌어다 놓아도 됩니다): ")
        )
        if not raw:
            continue
        p = Path(raw).expanduser()
        if p.is_dir():
            return p.resolve()
        say(f"폴더를 찾지 못했습니다: {p} — 다시 넣어 주세요")


def _scope(ask: Ask, say: Say, vault: Path, folders: list[str]) -> tuple[list[str], list[str]]:
    while True:
        picked = _numbers(_ask(ask, "읽을 폴더 번호 (쉼표로, 예: 1,3): "), len(folders))
        if not picked:
            say("읽을 폴더를 하나 이상, 목록의 번호로 골라 주세요")
            continue
        closed = _numbers(
            _ask(ask, "보호할 폴더 번호 (Brainware가 열지 않을 폴더, 없으면 그냥 Enter): "),
            len(folders),
        )
        if closed is None:
            say("목록에 있는 번호로 골라 주세요")
            continue
        allow = [folders[i] for i in picked]
        deny = [folders[i] for i in closed]
        try:
            VaultConfig(vault, tuple(allow), tuple(deny))
        except ScopeError as e:
            say(f"{e} — 다시 골라 주세요")
            continue
        return allow, deny


def _in_vault(raw: str, vault: Path) -> str | None:
    """쓰기 폴더 입력을 볼트 기준 경로로. 볼트 밖 절대 경로면 None, 비면 ""."""
    if not raw:
        return ""
    p = Path(raw).expanduser()
    if not p.is_absolute():
        return raw.strip("/")
    try:
        return p.resolve().relative_to(vault).as_posix()  # 볼트 자체면 "." → 아래 검사가 거절
    except ValueError:
        return None


def _write_dir(ask: Ask, say: Say, vault: Path, allow: list[str], deny: list[str]) -> VaultConfig:
    while True:
        raw = _typed_path(
            _ask(
                ask,
                "쓰기 폴더 (승인한 새 노트를 만들 곳. 예: Notes/Inbox, 폴더를 끌어다 놓아도 됩니다."
                " 비우면 노트 만들기를 끕니다): ",
            )
        )
        rel = _in_vault(raw, vault)
        if rel is None:
            say(f"볼트({vault}) 안의 폴더가 아닙니다: {raw} — 다시 넣어 주세요")
            continue
        try:
            vc = VaultConfig(vault, tuple(allow), tuple(deny), write_dir=rel)
        except ScopeError as e:
            say(f"{e} — 다시 넣어 주세요")
            continue
        if rel and not (vault / rel).is_dir():
            say(
                f"⚠ 볼트에 '{rel}' 폴더가 아직 없습니다. "
                "Brainware는 폴더를 만들지 않으니, Obsidian에서 미리 만들어 주세요"
            )
        if warn := vc.write_warning():
            say(f"⚠ {warn}")
        return vc


YES = ("y", "yes", "예", "ㅇ")


def _templates(ask: Ask, say: Say, vc: VaultConfig) -> VaultConfig:
    """템플릿 폴더 후보를 보여 주고, 사람이 허락한 폴더 하나를 `templates`에 적는다."""
    found = template_folder_candidates(vc.path)
    if not found:
        return vc
    note = " (보호할 폴더 안이어도 그 폴더 바로 안의 .md만 읽기만 합니다)"
    while True:
        if len(found) == 1:
            ans = _ask(ask, f"템플릿 폴더 '{found[0]}'의 템플릿을 읽어도 될까요?{note} [y/N] ")
            pick = found[0] if ans.lower() in YES else ""
        else:
            say("템플릿 폴더 후보:\n" + "\n".join(f"  {i}. {n}" for i, n in enumerate(found, 1)))
            nums = _numbers(_ask(ask, f"읽어도 될 템플릿 폴더 번호 하나{note}, 없으면 Enter: "),
                            len(found))  # fmt: skip
            if nums is None or len(nums) > 1:
                say("목록에 있는 번호 하나로 골라 주세요")
                continue
            pick = found[nums[0]] if nums else ""
        if not pick:
            say("템플릿 폴더 없이 둡니다. 노트 초안은 이웃 노트 형식을 따릅니다")
            return vc
        try:
            return VaultConfig(vc.path, vc.allow, vc.deny, vc.write_dir, templates=pick)
        except ScopeError as e:
            say(f"{e} — 템플릿 폴더 없이 둡니다")
            return vc


def run(home: Path | None = None, ask: Ask | None = None, say: Say = print) -> int:
    """설정을 묻고 만든다. 0 = 만들었거나 그대로 둠, 1 = 멈춤, 4 = 볼트에 폴더가 없음."""
    ask = ask or input  # 부를 때 찾는다 (바꿔 끼운 input도 쓰이게)
    home = (home or default_home()).expanduser()
    f = home / CONFIG_NAME
    projects: list[str] = []
    knowledge: list[str] = []
    opened = ""
    try:
        if f.is_file():
            say(f"지금 설정 ({f}):\n{f.read_text(encoding='utf-8').rstrip()}\n")
            if _ask(ask, "새로 만들어 덮어쓸까요? [y/N] ").lower() not in YES:
                say("지금 설정을 그대로 둡니다.")
                return 0
            projects, knowledge, opened = _existing(f)
        vault = _vault_path(ask, say)
        folders = top_folders(vault)
        if not folders:
            say(f"{vault} 맨 위에 폴더가 없습니다. 노트를 폴더에 넣은 뒤 다시 해 주세요")
            return 4
        say("볼트 맨 위 폴더:\n" + "\n".join(f"  {i}. {n}" for i, n in enumerate(folders, 1)))
        allow, deny = _scope(ask, say, vault, folders)
        vc = _write_dir(ask, say, vault, allow, deny)
        vc = _templates(ask, say, vc)
    except Stop:
        say("\n멈췄습니다. 설정은 바뀌지 않았습니다.")
        return 1
    text = render(vc, projects=projects, knowledge=knowledge, dashboard_open=opened)
    roots = (vc.path, *(Path(k).expanduser() for k in knowledge))
    path = store.save_record(home, CONFIG_NAME, text, roots)
    say(f"\n✔ 설정을 저장했습니다: {path}\n{text}")
    say(
        "다음으로 `brainware index`를 실행해 노트를 읽어 들이세요. AI 앱에서 쓰고 있었다면"
        " Brainware를 다시 연결해 주세요 (Claude Code는 /mcp)."
    )
    return 0
