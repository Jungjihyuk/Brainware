"""이웃 노트와 추천 폴더: 근거로 이웃을 찾고, 이웃이 가장 많은 폴더를 고른다 (동점은 이름순)."""

from __future__ import annotations

from brainware.sources.obsidian import Note
from brainware.workflows.neighbors import suggest
from vault_defaults import NOTES, PROJECTS

W = NOTES


def _n(
    path: str,
    *,
    tags: list[str] | None = None,
    links: list[str] | None = None,
    aliases: list[str] | None = None,
) -> Note:
    title = path.rsplit("/", 1)[-1].removesuffix(".md")
    return Note(path=path, title=title, tags=tags or [], links=links or [], aliases=aliases or [])


def _index(*notes: Note) -> dict[str, Note]:
    return {n.path: n for n in notes}


def test_picks_folder_with_most_neighbors_and_names_up_to_three() -> None:
    idx = _index(
        _n(f"{W}/AI/MCP/MCP 구현 방법.md", tags=["mcp"], links=["MCP Apps"]),
        _n(f"{W}/AI/MCP/깊은/MCP 서버.md", tags=["ai/mcp"]),
        _n(f"{W}/AI/MCP/MCP 도구.md", links=["MCP"]),
        _n(f"{W}/AI/MCP/MCP 보안.md", aliases=["mcp"]),
        _n(f"{W}/Web/MCP 웹.md", tags=["MCP"]),
        _n(f"{W}/AI/MCP/관계없음.md", tags=["swift"]),
        _n(f"{PROJECTS}/MCP 밖.md", tags=["mcp"]),  # 쓰기 폴더 밖
    )
    s = suggest(idx, W, "MCP Apps", "MCP")
    assert s.folder == "AI/MCP"  # 깊은/ 아래도 두 단계로 잘려 AI/MCP
    assert s.total == 5
    # 근거 많은 순(구현 방법: 태그 · 링크) → 경로순, 최대 3
    assert [n.title for n in s.neighbors] == ["MCP 구현 방법", "MCP 도구", "MCP 보안"]
    assert s.neighbors[0].why == ("태그", "링크")
    assert s.reason == "옆에: 「MCP 구현 방법」 · 「MCP 도구」 · 「MCP 보안」"


def test_tie_goes_to_first_folder_name_and_is_stable() -> None:
    idx = _index(_n(f"{W}/나/a.md", tags=["x"]), _n(f"{W}/가/b.md", tags=["x"]))
    first = suggest(idx, W, "x")
    assert first.folder == "가"
    assert suggest(dict(reversed(list(idx.items()))), W, "x") == first


def test_note_directly_under_write_dir_counts_as_root() -> None:
    idx = _index(_n(f"{W}/MoE.md", tags=["moe"]), _n(f"{W}/AI/x.md", tags=["moe"]))
    assert suggest(idx, W, "MoE").folder == ""  # 1:1 → 빈 이름(바로 아래)이 먼저


def test_title_match_and_templates_excluded() -> None:
    idx = _index(
        _n(f"{W}/AI/양자화.md"),
        _n(f"{W}/Template/양자화.md"),
    )
    s = suggest(idx, W, "새 노트", "양자화", templates=f"{W}/Template")
    assert s.folder == "AI" and s.neighbors[0].why == ("제목",)


def test_no_neighbors_means_write_dir_root() -> None:
    idx = _index(_n(f"{W}/AI/x.md", tags=["swift"]))
    s = suggest(idx, W, "MCP Apps", "MCP")
    assert s.folder == "" and s.neighbors == () and s.reason.startswith("이웃 없음")
    assert suggest(idx, "", "MCP Apps").folder == ""  # 쓰기 폴더가 없으면 찾지 않음
