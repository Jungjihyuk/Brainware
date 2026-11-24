"""볼트 색인. 바뀐 파일만 다시 읽는다 (AC-B1).

파일마다 (크기, 고친 시각 ns)를 기억해 두고, 둘 다 같으면 읽지 않고 지난 결과를 쓴다.
다르면 읽고, 내용 해시가 같으면 지난 분석을 그대로 쓴다. 기록은 `~/.brainware/index/obsidian.json`.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from brainware import store
from brainware.config import VaultConfig
from brainware.sources.obsidian import Note, is_note, parse_note

INDEX_REL = "index/obsidian.json"
FORMAT = 2  # 2: 마크다운 링크 인코딩 풀기 (해석이 바뀌면 올려 모두 다시 해석)


@dataclass
class IndexStats:
    total: int = 0
    read: int = 0
    reused: int = 0
    removed: int = 0
    read_paths: list[str] = field(default_factory=list[str])

    def line(self) -> str:
        return (
            f"문서 {self.total} · 다시 읽음 {self.read} · "
            f"그대로 {self.reused} · 사라짐 {self.removed}"
        )


@dataclass
class ObsidianIndex:
    notes: dict[str, Note]
    entries: dict[str, dict[str, Any]]


def load(home: Path) -> dict[str, Any]:
    f = home / INDEX_REL
    if not f.is_file():
        return {}
    data: dict[str, Any] = json.loads(f.read_text(encoding="utf-8"))
    return data if data.get("format") == FORMAT else {}


def build(
    home: Path, vault: VaultConfig, knowledge_roots: tuple[Path, ...]
) -> tuple[ObsidianIndex, IndexStats]:
    scope = vault.scope()
    old = load(home)
    old_entries: dict[str, dict[str, Any]] = (
        old.get("entries", {}) if old.get("scope") == list(vault.allow) else {}
    )
    stats = IndexStats()
    entries: dict[str, dict[str, Any]] = {}
    notes: dict[str, Note] = {}
    for rel in scope.iter_files():
        key = rel.as_posix()
        if not is_note(PurePosixPath(key)):
            continue
        st = scope.stat(rel)
        prev = old_entries.get(key)
        entry: dict[str, Any]
        if prev and prev["size"] == st.st_size and prev["mtime_ns"] == st.st_mtime_ns:
            entry = prev
            stats.reused += 1
        else:
            data = scope.read_bytes(rel)
            digest = hashlib.sha256(data).hexdigest()
            stats.read += 1
            stats.read_paths.append(key)
            note_d: dict[str, Any]
            if prev and prev["sha256"] == digest:
                note_d = prev["note"]
            else:
                note_d = parse_note(key, data.decode("utf-8", errors="replace")).to_dict()
            entry = {
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "sha256": digest,
                "note": note_d,
            }
        entries[key] = entry
        notes[key] = Note.from_dict(entry["note"])
    stats.total = len(entries)
    stats.removed = len(set(old_entries) - set(entries))
    payload = {"format": FORMAT, "scope": list(vault.allow), "entries": entries}
    store.save_record(home, INDEX_REL, json.dumps(payload, ensure_ascii=False), knowledge_roots)
    return ObsidianIndex(notes=notes, entries=entries), stats
