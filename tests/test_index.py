"""볼트 열린 범위 색인, 두 번째 색인은 바뀐 파일만 다시 읽는다."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from brainware import index
from brainware.config import VaultConfig
from brainware.interfaces.cli import main
from brainware.sources.obsidian import parse_frontmatter, parse_note
from brainware.sources.readonly import Scope
from leak import find_leaks
from vault_defaults import ALLOW, DENY, DIARY, NOTES, PRIVATE, PROJECTS, TOML

MOC = """---
type: moc
created: 2026-10-02
tags:
  - study/langgraph
  - ai/agent
aliases: [LG, "랭그래프"]
source:
  - "[[📌 00-Langchain-MOC]]"
---

# 📌 LangGraph MOC
상태(State)와 [[Checkpoint|체크포인트]]를 다룬다. [[01-이론/Interrupt#재개]] 참고. #langgraph
![[diagram.png]]
[설계](../Design.md) [물리](%EB%AC%BC%EB%A6%AC%20%EC%99%B8%EB%9E%98%ED%82%A4.md)

```python
# not-a-heading  #not-a-tag
graph = StateGraph()
```
## 체크포인터
"""


def write(root: Path, rel: str, text: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


@pytest.fixture
def vault(tmp_path: Path) -> VaultConfig:
    root = tmp_path / "vault"
    write(root, f"{NOTES}/LangGraph/📌 00-LangGraph-MOC.md", MOC)
    write(root, f"{NOTES}/LangGraph/Checkpoint.md", "# Checkpoint\nSqliteSaver\n")
    write(root, f"{PROJECTS}/LanternSpec/정의서.md", "---\naliases: 정의\n---\n본문\n")
    write(root, f"{NOTES}/img.png", "not md")
    write(root, f"{NOTES}/.venv/lib/README.md", "숨은 폴더")
    write(root, f"{PRIVATE}/secret.md", "SECRET-WORK-7f3a")
    write(root, f"{DIARY}/d.md", "SECRET-DIARY-91c2")
    return VaultConfig(root, ALLOW, DENY)


def test_parse_note() -> None:
    n = parse_note(f"{NOTES}/LangGraph/📌 00-LangGraph-MOC.md", MOC)
    assert n.title == "📌 00-LangGraph-MOC"
    assert n.aliases == ["LG", "랭그래프"]
    assert n.tags == ["study/langgraph", "ai/agent", "langgraph"]
    assert n.links == [
        "📌 00-Langchain-MOC",
        "Checkpoint",
        "Interrupt",
        "diagram.png",
        "Design",
        "물리 외래키",
    ]
    assert n.headings == ["📌 LangGraph MOC", "체크포인터"]
    assert "state" in n.terms and "상태" in n.terms
    assert "stategraph" not in n.terms  # 코드 블록은 낱말에서 뺀다
    assert n.meta == {"type": "moc", "created": "2026-10-02"}


def test_frontmatter_edge_cases() -> None:
    assert parse_frontmatter("no fm") == ({}, "no fm")
    assert parse_frontmatter("---\nunclosed: 1\n")[0] == {}
    fm, body = parse_frontmatter("---\na: 'x'\nb:\n  - 1\n  - \"2\"\n---\nbody")
    assert fm == {"a": "x", "b": ["1", "2"]} and body == "body"


def test_first_index_reads_notes_only(vault: VaultConfig, tmp_path: Path) -> None:
    idx, st = index.build(tmp_path / "home", vault, (vault.path,))
    assert sorted(idx.notes) == [
        f"{NOTES}/LangGraph/Checkpoint.md",
        f"{NOTES}/LangGraph/📌 00-LangGraph-MOC.md",
        f"{PROJECTS}/LanternSpec/정의서.md",
    ]
    assert (st.total, st.read, st.reused, st.removed) == (3, 3, 0, 0)


def test_second_index_reads_nothing(
    vault: VaultConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    index.build(home, vault, (vault.path,))
    reads: list[str] = []
    real = Scope.read_bytes

    def spy(self: Scope, rel: Path | str) -> bytes:
        reads.append(str(rel))
        return real(self, rel)

    monkeypatch.setattr(Scope, "read_bytes", spy)
    _, st = index.build(home, vault, (vault.path,))
    assert (st.total, st.read, st.reused) == (3, 0, 3)
    assert reads == []


def test_only_changed_reread(vault: VaultConfig, tmp_path: Path) -> None:
    home = tmp_path / "home"
    index.build(home, vault, (vault.path,))
    cp = vault.path / f"{NOTES}/LangGraph/Checkpoint.md"
    cp.write_text("# Checkpoint\nSqliteSaver MemorySaver\n", encoding="utf-8")
    write(vault.path, f"{NOTES}/LangGraph/New.md", "# New\n")
    (vault.path / f"{PROJECTS}/LanternSpec/정의서.md").unlink()
    # 고친 시각만 바뀌고 내용은 같은 파일: 읽지만 분석은 다시 하지 않는다
    moc = vault.path / f"{NOTES}/LangGraph/📌 00-LangGraph-MOC.md"
    os.utime(moc, ns=(1, 1))
    idx, st = index.build(home, vault, (vault.path,))
    assert sorted(st.read_paths) == [
        f"{NOTES}/LangGraph/Checkpoint.md",
        f"{NOTES}/LangGraph/New.md",
        f"{NOTES}/LangGraph/📌 00-LangGraph-MOC.md",
    ]
    assert (st.total, st.reused, st.removed) == (3, 0, 1)
    assert "memorysaver" in idx.notes[f"{NOTES}/LangGraph/Checkpoint.md"].terms
    _, st = index.build(home, vault, (vault.path,))
    assert st.read == 0


def test_index_record_has_no_denied(vault: VaultConfig, tmp_path: Path) -> None:
    home = tmp_path / "home"
    index.build(home, vault, (vault.path,))
    stored = (home / index.INDEX_REL).read_text(encoding="utf-8")
    assert find_leaks(stored) == []
    assert ".venv" not in stored
    assert json.loads(stored)["format"] == index.FORMAT


def test_cli_index(vault: VaultConfig, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    h = tmp_path / "home"
    h.mkdir()  # 읽을 · 닫을 폴더는 설정에서 (기본값 없음)
    (h / "config.toml").write_text(f'[vault]\npath = "{vault.path}"\n{TOML}', encoding="utf-8")
    home = str(h)
    assert main(["--home", home, "index", "--vault", str(vault.path)]) == 0
    assert main(["--home", home, "index", "--vault", str(vault.path)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "Obsidian 색인: 문서 3 · 다시 읽음 3 · 그대로 0 · 사라짐 0"
    assert out[1] == "Obsidian 색인: 문서 3 · 다시 읽음 0 · 그대로 3 · 사라짐 0"
    assert find_leaks("\n".join(out)) == []


def test_nfd_filenames_become_nfc(tmp_path: Path) -> None:
    """macOS는 한글 파일 이름을 NFD로 준다. 링크는 NFC로 쓰므로 맞춰야 한다."""
    import unicodedata

    root = tmp_path / "vault"
    nfd_name = unicodedata.normalize("NFD", "체크포인트.md")
    write(root, f"{NOTES}/{nfd_name}", unicodedata.normalize("NFD", "# 체크포인트\n[[상태]]\n"))
    idx, _ = index.build(tmp_path / "home", VaultConfig(root, ALLOW, DENY), (root,))
    (note,) = idx.notes.values()
    assert note.title == "체크포인트"
    assert note.path == f"{NOTES}/체크포인트.md"
    assert note.links == ["상태"]
    assert "체크포인트" in note.terms
