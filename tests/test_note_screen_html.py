"""노트 초안 확인 화면 파일: 바깥 자원 · innerHTML 없음, 두 입구의 약속, 작은 마크다운 변환기."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from importlib import resources

import pytest

HTML = resources.files("brainware.interfaces.web").joinpath("note.html").read_text(encoding="utf-8")


def test_no_outside_resources_and_no_html_injection() -> None:
    assert not re.search(r"(src|href)=[\"']https?://", HTML) and "@import" not in HTML
    assert "innerHTML" not in HTML and "outerHTML" not in HTML and "insertAdjacentHTML" not in HTML
    assert "document.write" not in HTML and "eval(" not in HTML


def test_both_entrances_are_wired() -> None:
    assert "/*__NOTE_DATA__*/" in HTML and HTML.count("</script>") == 2
    assert "ui/initialize" in HTML and "ui/notifications/tool-result" in HTML
    assert '"note_decide"' in HTML and "/api/note/" in HTML and '"brainware/note"' in HTML
    assert "AI는 대신 저장할 수 없어요" in HTML


def _md(text: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node가 없다")
    src = HTML.split("/*md:start*/", 1)[1].split("/*md:end*/", 1)[0]
    script = src + f"\nprocess.stdout.write(JSON.stringify(md({json.dumps(text)})));"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def _texts(tree: object) -> list[str]:
    if isinstance(tree, str):
        return [tree]
    if isinstance(tree, list):
        items: list[object] = list(tree)  # pyright: ignore[reportUnknownArgumentType]
        return [t for x in items for t in _texts(x)]
    assert isinstance(tree, dict)
    return _texts(tree["c"])  # pyright: ignore[reportUnknownArgumentType]


def _tags(tree: object) -> list[str]:
    if isinstance(tree, list):
        items: list[object] = list(tree)  # pyright: ignore[reportUnknownArgumentType]
        return [t for x in items for t in _tags(x)]
    if isinstance(tree, dict):
        return [str(tree["t"]), *_tags(tree["c"])]  # pyright: ignore[reportUnknownArgumentType]
    return []


def test_markdown_blocks_and_inline() -> None:
    tree = _md(
        "---\ntags: [mcp]\n---\n# MCP Apps\n\n**화면**을 보낸다 `ui://` [[MCP|엠씨피]]\n\n"
        "## 동작\n- 하나\n  - 안쪽\n- [x] 끝\n1. 첫째\n\n> 인용\n\n```py\nx = 1\n```\n\n"
        "| a | b |\n|---|---|\n| 1 | 2 |\n\n[링크](https://example.com) [나쁨](javascript:alert(1))"
    )
    tags = _tags(tree)
    for t in ("div", "h2", "b", "code", "span", "h3", "ul", "li", "ol", "blockquote", "pre",
              "table", "th", "td", "a"):  # fmt: skip
        assert t in tags, t
    texts = _texts(tree)
    assert "엠씨피" in texts and "☑ 끝" in texts and "x = 1" in texts
    assert tags.count("a") == 1  # javascript: 주소는 링크로 만들지 않는다


def test_html_in_markdown_stays_text() -> None:
    tree = _md('<script>alert(1)</script>\n<img src=x onerror="a()">')
    assert set(_tags(tree)) <= {"p", "br"}
    assert "<script>alert(1)</script>" in _texts(tree)


def test_template_switch_props_and_suggestion_are_wired() -> None:
    """속성 표(이웃 값 고르기) · 추천 위치와 이유 · 템플릿 바꾸기 · 되돌리기 · 이웃 형식 문구."""
    assert 'action: "template"' in HTML and "undoTemplate" in HTML and "되돌리기" in HTML
    assert '"datalist"' in HTML and "이웃 노트에서 본 값" in HTML
    assert "추천: " in HTML and "이웃 없음" in HTML and "옆에: " in HTML
    assert "이웃 노트 ${n.format_n}개에서" in HTML and "(사람이 바꿈)" in HTML
    assert "template: S.template" in HTML  # 저장할 때 바꾼 템플릿을 함께 보낸다
