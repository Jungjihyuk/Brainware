"""복습 재료: 개념에 닿는 노트의 그 절만 읽는다. 닫힌 범위는 읽지 않는다."""

from __future__ import annotations

from pathlib import Path

import pytest

from brainware import index
from brainware.config import load_config
from brainware.core.model import Section
from brainware.graph.show import find
from brainware.interfaces.load import load_graph
from brainware.workflows import material, review
from fake_lantern import make_project
from leak import find_leaks
from vault_defaults import NOTES, PRIVATE, PROJECTS

ALLOW = f'allow = ["{NOTES}"]'


@pytest.fixture
def home(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    study = vault / NOTES
    study.mkdir(parents=True)
    (study / "Checkpoint.md").write_text(
        "---\ntags: [x]\n---\n# Checkpoint\n## 1. 뜻\n상태를 저장한다.\n```\n# 제목 아님\n```\n"
        "## 빈 절\n## 긴 절\n" + "가" * 5000 + "\n",
        encoding="utf-8",
    )
    (study / "개요.md").write_text(
        "# 개요\n## 배경\n상관없는 글.\n## 출력\nStructured Output은 칸을 정한다.\n",
        encoding="utf-8",
    )
    work = vault / PRIVATE
    work.mkdir()
    (work / "Reducer.md").write_text("# Reducer\nSECRET-WORK-7f3a\n", encoding="utf-8")
    proj = make_project(tmp_path / "proj")
    h = tmp_path / "home"
    h.mkdir()
    (h / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\nallow = ["{NOTES}"]\ndeny = ["{PRIVATE}"]\n\n'
        f'[projects]\npaths = ["{proj}"]\n',
        encoding="utf-8",
    )
    cfg = load_config(h)
    assert cfg.vault is not None
    index.build(h, cfg.vault, cfg.knowledge_roots)
    return h


def _read(home: Path, name: str) -> list[Section]:
    g = load_graph(home)
    c, _ = find(g, name)
    return material.read(home, g, c) if c is not None else []


def test_own_note_sections(home: Path) -> None:
    got = _read(home, "Checkpoint")
    assert [s.heading for s in got] == ["뜻", "긴 절"]  # 번호 떼기 · 빈 절 빼기 · 코드 안 # 아님
    assert "# 제목 아님" in got[0].text and "tags" not in got[0].text
    assert len(got[1].text) == material.MAX_CHARS  # 자른다


def test_linked_note_only_matching_section(home: Path) -> None:
    g = load_graph(home)
    c, _ = find(g, "Structured Output")
    assert c is not None
    for m in c.members:  # 카드가 개요 노트를 가리키게 한다
        if m.ref in g.debts:
            g.debts[m.ref].links = [next(r for r in g.docs if r.endswith("개요.md"))]
    got = material.read(home, g, c)
    assert [s.heading for s in got] == ["출력"]  # 개요 노트의 다른 절(배경)은 주지 않는다


def test_closed_after_index_gives_nothing(home: Path, tmp_path: Path) -> None:
    """색인한 뒤 닫은 폴더: 본문도 제목줄도 주지 않는다."""
    assert _read(home, "Checkpoint")
    cfg = home / "config.toml"
    (tmp_path / "vault" / PROJECTS).mkdir()
    cfg.write_text(f'allow = ["{PROJECTS}"]'.join(cfg.read_text("utf-8").split(ALLOW)), "utf-8")
    assert _read(home, "Checkpoint") == []
    g = load_graph(home)
    q = review.start_for_concept(home, "Checkpoint", g, sections=[])
    assert q["rubric"] == review.GENERIC  # 색인에 남은 제목줄도 쓰지 않는다


def test_scope_refuses_closed_paths(home: Path) -> None:
    from brainware.adapters import obsidian

    assert obsidian.text(home, f"{PRIVATE}/Reducer.md") == ""
    assert obsidian.text(home, "../home/config.toml") == ""


def test_draft_link_out_of_project_is_not_read(home: Path, tmp_path: Path) -> None:
    """초안이 닫힌 범위로 가는 링크거나 읽을 수 없어도 새지 않고 죽지 않는다."""
    drafts = tmp_path / "proj" / "docs" / "📒 부채" / "노트 초안"
    drafts.mkdir(parents=True, exist_ok=True)
    link = drafts / "Reducer.md"
    link.symlink_to(tmp_path / "vault" / PRIVATE / "Reducer.md")
    (drafts / "끊긴.md").symlink_to(tmp_path / "없음.md")
    (drafts / "Interrupt.md").write_bytes(b"# Interrupt\n\xff\xfe \xea\xb0\x80\n")
    got = _read(home, "Reducer")
    assert got == [] and not find_leaks([s.text for s in got])
    assert _read(home, "Interrupt")[0].doc == "Interrupt (초안)"
    # 폴더째 링크여도 읽지 않는다
    link.unlink()
    for f in drafts.iterdir():
        f.unlink()
    drafts.rmdir()
    drafts.symlink_to(tmp_path / "vault" / PRIVATE)
    assert _read(home, "Reducer") == []


def test_token_is_masked_before_cut(home: Path, tmp_path: Path) -> None:
    from brainware.secret import Secret

    token = "ntn_FAKE_TOKEN_0123456789"
    Secret(token)
    (tmp_path / "vault" / NOTES / "Checkpoint.md").write_text(
        f"# Checkpoint\n## 절 {token}\n" + "가" * (material.MAX_CHARS - 10) + token + "\n",
        encoding="utf-8",
    )
    (s,) = _read(home, "Checkpoint")
    assert "ntn_FAKE" not in s.heading + s.text


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("## 1. 뜻\na\n## 2.3 이유\nb\n", ["뜻", "이유"]),
        ("## 3가지 방법\na\n## 2024년 회고\nb\n## 1:N 관계\nc\n",
         ["3가지 방법", "2024년 회고", "1:N 관계"]),
        ("---\n---\n## 앞\na\n---\n## 뒤\nb\n", ["앞", "뒤"]),
        ("---\r\ntags: [비밀]\r\n---\r\n## 앞\r\na\r\n", ["앞"]),
        ("## 앞\n~~~\n# 아님\n~~~\n## 뒤\nb\n", ["앞", "뒤"]),
        ("## 앞\n````\n```\n# 아님\n````\n## 뒤\nb\n", ["앞", "뒤"]),
        ("# 개요\n## 하나\n## 둘\n", ["개요", "하나", "둘"]),
    ],
)  # fmt: skip
def test_split(text: str, want: list[str]) -> None:
    got = material.split(text, "문서")
    assert [s.heading for s in got] == want and all("비밀" not in s.text for s in got)


def test_dont_know_is_never_correct(home: Path) -> None:
    for a in (" (모르겠어요) ", "모르겠어요", "모르겠습니다."):
        q = review.start_question(home, "Checkpoint", "무엇?", ["상태"])
        v = review.record_answer(home, q["id"], a, "correct")
        assert v["result"] == "wrong" and v["answer"] == review.DONT_KNOW


def test_hint_keeps_only_heading() -> None:
    used: list[str] = []
    secs = [Section("d", "뜻", "> [!abstract] 요약\n> 상태를 저장한다"), Section("d", "빈", "")]
    assert "상태를 저장한다" in review.next_hint(secs, used) and used == ["뜻"]
    assert review.next_hint(secs, used) == ""


def test_generic_question_says_what_to_answer() -> None:
    q, rubric = review.default_question("Reducer", [])
    assert all(r in q for r in rubric)  # 기준을 숨긴 채 "기준에 있는 것"이라 하지 않는다


@pytest.mark.parametrize(("n", "want"), [(0, "wrong"), (1, "partial"), (2, "correct")])
def test_verdict_from_checks(n: int, want: str) -> None:
    assert review.verdict_from_checks(n, 2) == want


def test_empty_answer_is_refused(home: Path) -> None:
    q = review.start_question(home, "Checkpoint", "무엇?", ["상태"])
    with pytest.raises(review.ReviewError, match="비어"):
        review.record_answer(home, q["id"], "  ", "correct")
