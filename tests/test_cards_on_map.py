"""결함 F-001 · F-002 (시험 1회차): 부채 카드가 지도의 점이 되고, 카드의 노트를 근거로 쓴다.

- F-001: 카드 frontmatter `note`(LanternSpec이 이어 둔 노트 경로)가 색인에 있는 문서면
  "노트가 있다"로 본다 (🌱 아님, 프로젝트 보기 📝 앎)
- F-002: 카드도 개념 점이다 — 🔗 카드의 노트 · 🛠 같은 작업 · 👻 맥락의 드문 말.
  `brainware show <카드 이름>` · `brainware review <카드 이름>`이 된다
- 닫힌 범위(deny)를 가리키는 `note`는 이어지지도, 어디에도 보이지도 않는다 (R1 · AC-S4)
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

import pytest

from brainware import index
from brainware.adapters import read_project
from brainware.config import VaultConfig
from brainware.graph.edges import Kind
from brainware.graph.project import classify, project_signals
from brainware.graph.show import render
from brainware.interfaces.cli import main
from brainware.interfaces.load import load_graph
from brainware.status.gaps import Mark, Signals, find_gaps
from fake_lantern import make_project

ALLOWED = "2. Study/LangGraph/01-LangGraph 개요 및 아키텍처.md"  # 카드에는 NFC로 적힌다
DENIED = "4. Work/회사 일.md"


def set_note(card: Path, note: str, context: str = "") -> None:
    s = card.read_text(encoding="utf-8").replace('note: ""', f'note: "{note}"')
    if context:
        s = s.replace("· 체크포인터 설정하다가", f"· {context}")
    card.write_text(s, encoding="utf-8")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    (vault / "2. Study" / "LangGraph").mkdir(parents=True)
    # macOS 볼트처럼 디스크의 이름은 NFD (실제 시험에서 이 차이로 이어지지 않았다)
    (vault / unicodedata.normalize("NFD", ALLOWED)).write_text(
        "# 01-LangGraph 개요 및 아키텍처\n## 상태 기계\n## 노드와 엣지\n"
        "StateGraph add_node pyright NodeInputT 노드 함수 타입.\n",
        encoding="utf-8",
    )
    (vault / "2. Study" / "LangGraph" / "다른 노트.md").write_text(
        "# 다른 노트\n아무 말\n", encoding="utf-8"
    )
    (vault / "4. Work").mkdir()
    (vault / DENIED).write_text("# 회사 일\n비밀\n", encoding="utf-8")
    proj = make_project(tmp_path / "sample-app")
    cards = proj / "docs" / "📒 부채" / "카드"
    set_note(
        cards / "D-002 Structured Output.md",
        ALLOWED,
        "W-002-T01: pyright가 StateGraph add_node를 거부 — NodeInputT 노드 함수 타입",
    )
    set_note(cards / "D-005 Prompt Template.md", DENIED)
    h = tmp_path / "home"
    index.build(h, VaultConfig(vault, ("2. Study",), ("4. Work",)), (vault,))
    (h / "config.toml").write_text(f'[projects]\npaths = ["{proj}"]\n', encoding="utf-8")
    return h


def test_card_note_is_read(tmp_path: Path) -> None:
    proj = make_project(tmp_path / "p")
    card = proj / "docs" / "📒 부채" / "카드" / "D-001 Checkpoint.md"
    set_note(card, ALLOWED)
    from brainware.sources import lanternspec as ls

    c = ls.read_project(proj).cards[0]
    assert c.note == ALLOWED
    assert "체크포인터 설정하다가" in c.text  # 맥락
    assert "{{" not in c.text and "문서 작성법" not in c.text  # 안내 · 빈칸은 뺀다
    d = read_project(proj).debts[0]  # 어댑터를 거친 부채도 같은 노트와 낱말을 가진다
    assert d.note == ALLOWED and "설정하다가" in d.terms


def test_cards_are_points_on_the_map(home: Path) -> None:  # F-002
    g = load_graph(home)
    out = render(g, "Structured Output")
    assert "🧩 Structured Output" in out
    assert "[LanternSpec] sample-app:D-002" in out
    assert "🔗 직접 링크: 부채 카드 D-002의 노트 「01-LangGraph 개요 및 아키텍처」" in out
    assert "🛠 함께 쓰임: sample-app W-002에서 함께 물음" in out  # D-005와 같은 작업
    assert "Prompt Template" in out


def test_note_link_plus_rare_words_is_strong(home: Path) -> None:  # F-002, AC-T4
    g = load_graph(home)
    card = next(k for k, c in g.concepts.items() if c.names[0] == "Structured Output")
    note = g.doc_concept[ALLOWED]
    e = g.edges[tuple(sorted((card, note)))]  # pyright: ignore[reportArgumentType]
    assert Kind.LINK in e.kinds
    assert e.lines()


def test_denied_note_is_not_linked_or_shown(home: Path) -> None:  # R1 · AC-S4
    g = load_graph(home)
    out = render(g, "Prompt Template")
    assert "4. Work" not in out and "회사 일" not in out
    assert all("4. Work" not in m.ref for c in g.concepts.values() for m in c.members)
    views = {v.card.id: v for v in classify(read_project(home.parent / "sample-app"), g, [])}
    assert views["D-005"].note is None


def test_note_counts_as_note(home: Path) -> None:  # F-001
    g = load_graph(home)
    proj = read_project(home.parent / "sample-app")
    views = {v.card.id: v for v in classify(proj, g, [])}
    d2 = views["D-002"]
    assert (d2.group, d2.stage) == ("자라는 중", "📝 앎")
    assert "01-LangGraph 개요 및 아키텍처" in d2.why
    asked, uses = project_signals(proj)
    gaps = find_gaps(g, Signals(asked=asked, uses=uses))
    sprout = {x.concept for x in gaps if x.mark == Mark.ASKED_NO_NOTE}
    assert "Structured Output" not in sprout  # 노트가 이어져 있다
    assert "Reducer" in sprout  # 노트 없는 카드는 그대로 🌱
    islands = {x.concept for x in gaps if x.mark == Mark.ISLAND}
    assert not islands & {"Reducer", "Interrupt"}  # 카드만 있는 점은 🏝이 아니다


def test_cli_show_and_review_card(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--home", str(home), "show", "Structured Output"]) == 0
    assert "부채 카드 D-002의 노트" in capsys.readouterr().out
    code = main(
        ["--home", str(home), "review", "Structured Output", "--answer", "정해진 칸으로 답하게",
         "--result", "partial"]
    )  # fmt: skip
    assert code == 0
    out = capsys.readouterr().out
    assert "상태 기계" not in out  # 이어 둔 다른 노트의 제목줄을 기준으로 쓰지 않는다 (P17)
    assert "채점 기준: 무엇인가 / 왜 쓰나 / 어떻게 동작하나" in out
    assert main(["--home", str(home), "checkpoint"]) == 0
    assert "4. Work" not in capsys.readouterr().out
