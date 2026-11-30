"""주석과 docstring은 개발 문서를 몰라도 읽혀야 한다.

개발 문서는 저장소에 올리지 않으므로, 수락 기준 · 규칙 · 작업 · 결정 기록의 번호를 주석에 붙이면
남이 읽을 때 무엇을 가리키는지 알 수 없다 (시험에서 찾은 결함 번호도 같다).
주석(`tokenize`)과 docstring(`ast`)만 보고,
데이터로 쓰는 문자열(가짜 LanternSpec 프로젝트의 작업 번호 등)은 보지 않는다.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from pathlib import Path

ROOT = Path(__file__).parent.parent
DIRS = (ROOT / "src" / "brainware", ROOT / "tests")
# 한글은 \b에서 글자로 쳐서 번호 바로 뒤에 조사가 붙으면 놓치므로, 앞뒤는 영문 · 숫자만 아니면 된다
_A, _Z = r"(?<![A-Za-z0-9-])", r"(?![A-Za-z0-9])"
CODE = re.compile(
    rf"{_A}AC-[A-Z]?\d+{_Z}"
    rf"|{_A}R\d+{_Z}"
    rf"|{_A}P\d+{_Z}"
    rf"|{_A}W-\d{{3}}(?:-T\d+)?{_Z}"
    rf"|{_A}ADR-\d+{_Z}"
    rf"|{_A}IDEA-\d+{_Z}"
    rf"|{_A}F-\d{{3}}{_Z}"  # 시험에서 찾은 결함 번호
    r"|정의서"
    r"|\d차 방향"
)


def _comments(text: str) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.COMMENT:
            out.append((tok.start[0], tok.string))
    return out


def _docstrings(text: str) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        body = node.body
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            doc = body[0].value.value
            if isinstance(doc, str):
                for i, line in enumerate(doc.splitlines()):
                    out.append((body[0].lineno + i, line))
    return out


def find_codes(text: str) -> list[tuple[int, str]]:
    """주석 · docstring 줄 중 문서 번호가 든 것: (줄, 찾은 글)."""
    found: list[tuple[int, str]] = []
    for line, s in _comments(text) + _docstrings(text):
        found += [(line, m.group()) for m in CODE.finditer(s)]
    return sorted(found)


def test_finder_sees_comments_and_docstrings_not_data() -> None:
    """주석 · docstring의 번호는 찾고, 데이터 문자열의 번호는 건너뛴다."""
    sample = (
        '"""모듈 설명 (AC-S1)."""\n'
        "X = 'W-001 작업'  # 데이터\n"
        "def f() -> None:\n"
        '    """함수 설명, P14에서 채움."""\n'
        "    y = 'ADR-018'  # 규칙 R1\n"
    )
    assert [c for _, c in find_codes(sample)] == ["AC-S1", "P14", "R1"]


def test_no_doc_codes_in_comments() -> None:
    """src · tests의 주석과 docstring에 문서 번호가 없다."""
    bad: list[str] = []
    for d in DIRS:
        for p in sorted(d.rglob("*.py")):
            for line, code in find_codes(p.read_text(encoding="utf-8")):
                bad.append(f"{p.relative_to(ROOT)}:{line} → {code}")
    assert not bad, f"문서 번호 {len(bad)}곳:\n" + "\n".join(bad)
