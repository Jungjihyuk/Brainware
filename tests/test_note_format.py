"""형식 맞추기: 템플릿 · 이웃 형식으로 초안을 맞추고, 저장할 때 Obsidian 변수를 채운다."""

from __future__ import annotations

from datetime import datetime

from brainware.workflows.note_format import fill_vars, fit, from_neighbors, from_template

TPL = """---
tags: [study]
started: {{date}}
progress:
stack:
  - {{핵심 특징}}
---
# {{title}}

## 개념

## 실습

## 회고
"""

NOW = datetime(2026, 12, 20, 9, 5, 7)  # 일요일


def test_template_shape_keeps_keys_order_and_subheadings() -> None:
    s = from_template("02 실습", TPL)
    assert s.kind == "template" and s.name == "02 실습"
    assert s.keys == ("tags", "started", "progress", "stack")
    assert s.headings == ("## 개념", "## 실습", "## 회고")
    assert s.title_line is True


def test_fit_template_orders_keys_fills_missing_and_drops_unknown() -> None:
    body = (
        "---\nprogress: 50% - 진행중\nsource: web\ntags: [mcp]\n---\n"
        "# {{title}}\n\n## 실습\n해 봄\n"
    )
    out = fit(body, from_template("t", TPL))
    assert out.dropped == ("source",)
    head = out.body.split("---")[1].strip().splitlines()
    # 템플릿 키 · 순서. started는 변수뿐이라 그대로(저장할 때 채움), stack은 빈 값
    assert head == ["tags: [mcp]", "started: {{date}}", "progress: 50% - 진행중", "stack:"]
    rest = out.body.split("---", 2)[2]
    assert rest.index("## 실습") < rest.index("## 개념") < rest.index("## 회고")
    assert "해 봄" in rest


def test_fit_template_without_frontmatter_creates_block() -> None:
    out = fit("## 개념\n뜻\n", from_template("t", TPL))
    assert out.body.startswith("---\ntags:\nstarted: {{date}}\nprogress:\nstack:\n---\n")
    assert out.body.count("## 개념") == 1


def _nb(i: int, *, title: bool = False, extra: str = "") -> str:
    progress = "50% - 진행중" if i % 2 else "100% - 완료"
    head = f"---\nprogress: {progress}\ntags: [ai, n{i}]\n{extra}---\n"
    return head + ("# 이름\n\n" if title else "") + "## 정의\n글\n"


def test_from_neighbors_needs_three_notes() -> None:
    assert from_neighbors([_nb(1), _nb(2)]) is None


def test_from_neighbors_half_keys_values_headings_and_title_line() -> None:
    texts = [_nb(1, extra="rare: x\n"), _nb(2), _nb(3), _nb(4, title=True)]
    s = from_neighbors(texts)
    assert s is not None and s.kind == "neighbors" and s.n == 4
    assert s.keys == ("progress", "tags")  # rare는 1/4
    assert s.values["progress"] == ("100% - 완료", "50% - 진행중")  # 2:2 → 이름순
    assert s.values["tags"][0] == "ai"
    assert s.headings == ("## 정의",)
    assert s.title_line is False  # 1/4만 첫 줄 제목


def test_fit_neighbors_adds_half_keys_and_drops_title_line() -> None:
    s = from_neighbors([_nb(1), _nb(2), _nb(3)])
    out = fit("---\ntags: [mcp]\n---\n# MCP Apps\n\n본문\n", s)
    assert out.body == "---\ntags: [mcp]\nprogress:\n---\n본문\n"
    out2 = fit("# MCP Apps\n\n본문\n", s)
    assert out2.body == "---\nprogress:\ntags:\n---\n본문\n"


def test_fit_neighbors_keeps_title_when_neighbors_use_it() -> None:
    s = from_neighbors([_nb(i, title=True) for i in range(3)])
    assert s is not None and s.title_line
    assert fit("# 이름\n본문\n", s).body.endswith("# 이름\n본문\n")


def test_fit_without_shape_is_unchanged() -> None:
    body = "# MCP Apps\n\n본문\n"
    assert fit(body, None).body == body


def test_fill_vars_date_time_title_and_moment_format() -> None:
    text = (
        "started: {{date}}\nat: {{time}}\nd: {{date:YYYY.MM.DD dddd}}\n"
        "t: {{ time:H시 m분 ss }}\ny: {{date:YY M/D ddd [YYYY]}}\n# {{title}}\n"
    )
    out = fill_vars(text, "MCP Apps", NOW)
    assert out == (
        "started: 2026-12-20\nat: 09:05\nd: 2026.12.20 Sunday\n"
        "t: 9시 m분 07\ny: 26 12/20 Sun YYYY\n# MCP Apps\n"
    )


def test_fill_vars_leaves_placeholders_and_templater() -> None:
    text = "{{핵심 특징}} <% tp.date.now() %> {{datex}} {{date}}"
    assert fill_vars(text, "t", NOW) == "{{핵심 특징}} <% tp.date.now() %> {{datex}} 2026-12-20"
