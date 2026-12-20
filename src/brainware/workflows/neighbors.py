"""새 노트의 이웃 노트와 추천 폴더. 지금 색인만 읽는다 (새로 색인하지 않는다).

이웃은 글로 말할 수 있는 근거로만 찾는다 — 제목 · 별칭 · 태그가 초안 제목 · 개념과 같거나,
그 노트가 초안 제목 · 개념으로 링크할 때. 임베딩은 쓰지 않는다.
같은 색인 · 제목 · 개념이면 늘 같은 결과다 (정렬 · 동점 규칙이 모두 이름순).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

from brainware.core.text import concept_key
from brainware.sources.obsidian import Note

MAX_REASONS = 3  # 이유로 보일 이웃 노트 수
DEPTH = 2  # 쓰기 폴더 아래 몇 단계까지 폴더로 셀까


@dataclass(frozen=True)
class Neighbor:
    """이웃 노트 하나: 경로 · 제목 · 맞은 근거."""

    path: str
    title: str
    why: tuple[str, ...]


@dataclass(frozen=True)
class Suggestion:
    """추천 폴더(쓰기 폴더 아래, 비면 바로 아래)와 그 폴더의 이웃 노트(이유, 최대 3개)."""

    folder: str
    neighbors: tuple[Neighbor, ...] = ()
    total: int = 0  # 쓰기 폴더 아래에서 찾은 이웃 수 (모든 폴더)

    @property
    def reason(self) -> str:
        """화면 · 결과 글에 보일 이유 한 줄."""
        if not self.neighbors:
            return "이웃 없음 — 쓰기 폴더 바로 아래"
        return "옆에: " + " · ".join(f"「{n.title}」" for n in self.neighbors)


def _key(s: str) -> str:
    return concept_key(s).casefold()


def _evidence(note: Note, keys: set[str]) -> tuple[str, ...]:
    why: list[str] = []
    if _key(note.title) in keys:
        why.append("제목")
    if any(_key(a) in keys for a in note.aliases):
        why.append("별칭")
    if any(_key(t) in keys or _key(t.rsplit("/", 1)[-1]) in keys for t in note.tags):
        why.append("태그")
    if any(_key(link) in keys for link in note.links):
        why.append("링크")
    return tuple(why)


def _inside(path: str, folder: str) -> bool:
    return bool(folder) and (path == folder or path.startswith(folder.rstrip("/") + "/"))


def suggest(
    notes: Mapping[str, Note],
    write_dir: str,
    title: str,
    concept: str = "",
    templates: str = "",
) -> Suggestion:
    """쓰기 폴더 아래 노트에서 이웃을 찾고, 이웃이 가장 많이 모인 폴더를 고른다.

    Args:
        notes: 색인한 노트 (볼트 기준 경로 → 노트).
        write_dir: 쓰기 폴더 (볼트 기준). 비면 이웃을 찾지 않는다.
        title: 초안 제목.
        concept: 초안 개념 (없을 수 있음).
        templates: 템플릿 폴더 (볼트 기준). 그 안의 노트는 이웃이 아니다.

    Returns:
        추천 폴더는 쓰기 폴더 아래 두 단계까지 자른 곳 중 이웃이 가장 많은 곳 (같으면 이름순 첫째).
        이웃이 없으면 빈 폴더(쓰기 폴더 바로 아래)와 빈 이웃.
    """
    keys = {k for k in (_key(title), _key(concept)) if k}
    root = write_dir.strip("/")
    if not keys or not root:
        return Suggestion(folder="")
    found: list[tuple[str, Neighbor]] = []
    for path in sorted(notes):
        if not _inside(path, root) or _inside(path, templates.strip("/")):
            continue
        note = notes[path]
        why = _evidence(note, keys)
        if not why:
            continue
        parts = PurePosixPath(path).relative_to(root).parts[:-1]
        folder = "/".join(parts[:DEPTH])
        found.append((folder, Neighbor(path=path, title=note.title, why=why)))
    if not found:
        return Suggestion(folder="")
    counts = Counter(f for f, _ in found)
    best = min(counts, key=lambda f: (-counts[f], f))
    near = sorted((n for f, n in found if f == best), key=lambda n: (-len(n.why), n.path))
    return Suggestion(folder=best, neighbors=tuple(near[:MAX_REASONS]), total=len(found))
