"""W-006 · ADR-018: 코드는 기술적 역할 아홉 층에 두고, 위 층만 아래 층을 가져다 쓴다.

함수 안 · `TYPE_CHECKING` 안의 import까지 AST로 모아 층 순서를 거꾸로 가는 것을 찾는다.
같은 층끼리는 써도 된다.
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).parent.parent / "src" / "brainware"

# 아래 → 위. 최상위 파일은 쓰는 것에 맞춰 센다: config는 sources/readonly를, audit는 store를 쓴다
LAYERS = {
    "core": 0, "secret": 0, "__version__": 0,
    "sources": 1, "config": 1,
    "store": 2,
    "index": 3, "audit": 3,
    "adapters": 4,
    "graph": 5,
    "workflows": 6,
    "status": 7,
    "interfaces": 8,
}  # fmt: skip
FOLDERS = {"core", "sources", "store", "index", "adapters", "graph", "workflows", "status",
           "interfaces"}  # fmt: skip
# 알고 남긴 예외: 연결 승인 사건을 events.jsonl에도 적는다 → IDEA-019에서 links.jsonl 한 곳으로
KNOWN = {("workflows/links.py", "status")}


def _layer_of_file(p: Path) -> str:
    rel = p.relative_to(SRC)
    return rel.parts[0] if len(rel.parts) > 1 else rel.stem


def _imported(tree: ast.AST) -> list[tuple[int, str]]:
    """(줄, 가져다 쓴 층 이름) — brainware 안의 것만."""
    out: list[tuple[int, str]] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            parts = n.module.split(".")
            if parts[0] != "brainware":
                continue
            if len(parts) > 1:
                out.append((n.lineno, parts[1]))
            else:  # from brainware import a, b
                out += [(n.lineno, a.name) for a in n.names]
        elif isinstance(n, ast.Import):
            for a in n.names:
                parts = a.name.split(".")
                if parts[0] == "brainware" and len(parts) > 1:
                    out.append((n.lineno, parts[1]))
    return out


def test_only_nine_folders() -> None:
    """AC-1 · AC-2: 폴더는 아홉 개, 파일 하나짜리 모듈은 파일로 둔다."""
    folders = {p.name for p in SRC.iterdir() if p.is_dir() and p.name != "__pycache__"}
    assert folders == FOLDERS
    assert {p.stem for p in (SRC / "workflows").glob("*.py")} >= {
        "review",
        "make",
        "notes",
        "links",
    }
    assert {p.stem for p in (SRC / "status").glob("*.py")} >= {"gaps", "pace", "events"}
    assert not [p for p in (SRC / "workflows").iterdir() if p.is_dir() and p.name != "__pycache__"]
    assert not [p for p in (SRC / "status").iterdir() if p.is_dir() and p.name != "__pycache__"]


def test_imports_only_go_down() -> None:
    """AC-6 · 7 · 8: 거꾸로 가는 import는 알고 남긴 예외 한 곳뿐이다."""
    back: set[tuple[str, str]] = set()
    lines: list[str] = []
    for p in sorted(SRC.rglob("*.py")):
        me = _layer_of_file(p)
        if me == "__init__":
            continue
        for line, dep in _imported(ast.parse(p.read_text(encoding="utf-8"))):
            assert dep in LAYERS, f"층을 모르는 모듈: brainware.{dep} ({p}:{line})"
            if LAYERS[dep] > LAYERS[me]:
                rel = p.relative_to(SRC).as_posix()
                back.add((rel, dep))
                lines.append(f"{rel}:{line} → {dep}")
    assert back == KNOWN, "\n".join(lines)


def test_adapters_do_not_gather_records() -> None:
    """AC-7: adapters는 복습 · 만들기 · 연결 기록을 읽어 사건을 모으지 않는다."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in (SRC / "adapters").glob("*.py"))
    for name in ("load_events", "read_log", "approved(", "load_graph"):
        assert name not in text
