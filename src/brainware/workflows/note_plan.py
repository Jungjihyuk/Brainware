"""노트 초안의 자리와 틀 정하기 — 이웃 · 추천 폴더, 템플릿 후보, 이웃 형식을 한데 모은다.

`document` 두 단계가 함께 쓴다: 본문 없이 부르면 이것을 AI에게 보여 주고, 본문과 함께 부르면
고른 틀(템플릿 또는 이웃 형식)과 추천을 초안 기록에 넘긴다. 볼트는 읽기만 한다 — 이웃 노트는
`Scope`로, 템플릿은 사람이 허락한 템플릿 폴더에서만.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from brainware.config import VaultConfig
from brainware.index import load as load_index
from brainware.sources.obsidian import Note
from brainware.sources.templates import TemplateSet, read_templates
from brainware.workflows.neighbors import Suggestion, suggest
from brainware.workflows.note_format import Shape, from_neighbors, from_template

MAX_SHAPE_NOTES = 20  # 이웃 형식을 뽑을 때 읽을 노트 수 (이름순)


class UnknownTemplate(ValueError):
    """AI가 고른 템플릿이 템플릿 폴더에 없다."""

    def __init__(self, name: str, names: tuple[str, ...]) -> None:
        self.name, self.names = name, names
        listed = " · ".join(names) if names else "없음 (템플릿 폴더가 설정되지 않음)"
        super().__init__(f"모르는 템플릿: {name} — 후보: {listed}")


@dataclass(frozen=True)
class Plan:
    """초안 하나의 추천 자리와 틀."""

    suggestion: Suggestion
    templates: TemplateSet | None  # 설정에 템플릿 폴더가 없으면 None
    neighbor_shape: Shape | None  # 추천 폴더 이웃 노트(3개 이상)에서 뽑은 형식
    shape: Shape | None = None  # 이번 초안에 쓸 틀 (고른 템플릿, 없으면 이웃 형식)
    choices: dict[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])

    @property
    def template_names(self) -> tuple[str, ...]:
        """템플릿 후보 이름 (이름순)."""
        return tuple(t.name for t in self.templates.templates) if self.templates else ()


def index_notes(home: Path) -> dict[str, Note]:
    """지금 색인의 노트 (새로 색인하지 않는다)."""
    raw = load_index(home)
    return {k: Note.from_dict(v["note"]) for k, v in raw.get("entries", {}).items()}


def _folder_texts(vault: VaultConfig, notes: Mapping[str, Note], folder: str) -> list[str]:
    """추천 폴더 바로 안 노트 (이름순 20개까지, 템플릿 폴더 제외)를 `Scope`로 읽는다."""
    base = "/".join(p for p in (vault.write_dir.strip("/"), folder) if p)
    tpl = vault.templates.strip("/")
    scope = vault.scope()
    out: list[str] = []
    for path in sorted(notes):
        p = PurePosixPath(path)
        if p.parent.as_posix() != base or (tpl and path.startswith(tpl + "/")):
            continue
        try:
            out.append(scope.read_bytes(path).decode("utf-8", errors="replace"))
        except OSError:
            continue
        if len(out) >= MAX_SHAPE_NOTES:
            break
    return out


def make_plan(
    vault: VaultConfig,
    notes: Mapping[str, Note],
    title: str,
    concept: str = "",
    template: str = "",
) -> Plan:
    """이웃 · 추천 폴더 · 템플릿 후보 · 이웃 형식을 모으고, 이번 초안의 틀을 정한다.

    template을 주면 그 템플릿이 틀이다 (없는 이름이면 UnknownTemplate). 주지 않으면 이웃 형식이
    틀이고, 이웃 노트가 3개보다 적으면 틀이 없다. 고르기 값은 이웃 형식에서 본 값이다.
    """
    sug = suggest(notes, vault.write_dir, title, concept, vault.templates)
    tset = read_templates(vault.path, vault.templates) if vault.templates else None
    nshape = from_neighbors(_folder_texts(vault, notes, sug.folder)) if vault.write_dir else None
    shape: Shape | None = nshape
    if template.strip():
        found = tset.find(template) if tset else None
        if found is None:
            names = tuple(t.name for t in tset.templates) if tset else ()
            raise UnknownTemplate(template.strip(), names)
        shape = from_template(found.name, found.text)
    choices = dict(nshape.values) if nshape else {}
    return Plan(sug, tset, nshape, shape, choices)
