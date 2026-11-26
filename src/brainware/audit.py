"""원천 지문: 시험 전후로 볼트 · Notion이 바뀌지 않았는지 확인한다 (AC-S1).

- 볼트: 열린 범위 파일의 경로 · 크기 · sha256, 그리고 볼트 git 커밋
- Notion: 색인한 페이지의 last_edited_time (Notion 연결 뒤 채운다, P5)

지문은 기록 폴더(~/.brainware/audit/)에만 쓴다. 볼트에는 아무것도 쓰지 않는다.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from brainware import store
from brainware.config import VaultConfig
from brainware.core.text import nfc

SNAPSHOT_NAME = "snapshot.json"


def vault_commit(vault: Path) -> str | None:
    """볼트의 git HEAD (읽기만). git 저장소가 아니면 None."""
    try:
        out = subprocess.run(
            ["git", "-C", str(vault), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    return out.stdout.strip() or None


def fingerprint_vault(vault: VaultConfig) -> dict[str, list[int | str]]:
    """열린 범위 파일마다 [크기, sha256]. 심볼릭 링크는 따라가지 않으므로 넣지 않는다."""
    scope = vault.scope()
    files: dict[str, list[int | str]] = {}
    for rel in scope.iter_files():
        data = scope.read_bytes(rel)
        files[rel.as_posix()] = [len(data), hashlib.sha256(data).hexdigest()]
    return files


def scope_id(vault: VaultConfig) -> str:
    """범위 설정의 지문. 닫힌 범위의 이름을 기록에 남기지 않으려고 해시로만 둔다."""
    key = json.dumps([sorted(vault.allow), sorted(vault.deny)], ensure_ascii=False)
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def take_snapshot(vault: VaultConfig, notion_pages: dict[str, str] | None = None) -> dict[str, Any]:
    return {
        "taken_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "vault": {
            "path": str(vault.path),
            "allow": list(vault.allow),
            "scope_id": scope_id(vault),
            "commit": vault_commit(vault.path),
            "files": fingerprint_vault(vault),
        },
        "notion": notion_pages,
    }


def save_snapshot(home: Path, snap: dict[str, Any], knowledge_roots: tuple[Path, ...]) -> Path:
    text = json.dumps(snap, ensure_ascii=False, indent=1)
    return store.save_record(home, f"audit/{SNAPSHOT_NAME}", text, knowledge_roots)


def load_snapshot(home: Path) -> dict[str, Any]:
    return json.loads((home / "audit" / SNAPSHOT_NAME).read_text(encoding="utf-8"))


@dataclass
class AuditResult:
    commit_same: bool
    before_commit: str | None
    after_commit: str | None
    added: list[str] = field(default_factory=list[str])
    removed: list[str] = field(default_factory=list[str])
    changed: list[str] = field(default_factory=list[str])
    notion_changed: list[str] = field(default_factory=list[str])
    made: list[str] = field(default_factory=list[str])  # 사람 승인으로 Brainware가 만든 새 노트
    notion_checked: bool = False

    @property
    def change_count(self) -> int:
        return len(self.added) + len(self.removed) + len(self.changed) + len(self.notion_changed)

    @property
    def verdict(self) -> str:
        if not self.commit_same:
            return "사람 확인 필요: 볼트 커밋이 바뀌어 판정하지 않는다"
        return "변경 0" if self.change_count == 0 else f"변경 {self.change_count}: 실패"


def compare(
    before: dict[str, Any], after: dict[str, Any], made: dict[str, str] | None = None
) -> AuditResult:
    """사전 · 사후 지문을 비교한다.

    `made`(볼트 기준 경로 → sha256)는 사람이 승인해 Brainware가 만든 노트다 (W-003). 추가된
    파일 중 경로와 내용이 그대로인 것은 변경으로 세지 않고 `made`로 따로 보인다.
    """
    b_files: dict[str, Any] = before["vault"]["files"]
    a_files: dict[str, Any] = after["vault"]["files"]
    b_commit = before["vault"]["commit"]
    a_commit = after["vault"]["commit"]
    res = AuditResult(
        commit_same=b_commit == a_commit,
        before_commit=b_commit,
        after_commit=a_commit,
        added=[],
        removed=sorted(set(b_files) - set(a_files)),
        changed=sorted(k for k in set(a_files) & set(b_files) if a_files[k] != b_files[k]),
    )
    known = {nfc(k): v for k, v in (made or {}).items()}
    for p in sorted(set(a_files) - set(b_files)):
        ok = known.get(nfc(p)) == a_files[p][1]
        (res.made if ok else res.added).append(p)
    b_notion: dict[str, str] | None = before.get("notion")
    a_notion: dict[str, str] | None = after.get("notion")
    if b_notion is not None and a_notion is not None:
        res.notion_checked = True
        res.notion_changed = sorted(k for k in b_notion if a_notion.get(k) != b_notion[k])
    return res


def format_result(res: AuditResult, before: dict[str, Any], after: dict[str, Any]) -> str:
    lines = [
        f"사전 지문: {before['taken_at']}  커밋 {res.before_commit}",
        f"사후 지문: {after['taken_at']}  커밋 {res.after_commit}",
        f"볼트 파일: 사전 {len(before['vault']['files'])} · 사후 {len(after['vault']['files'])}",
        f"추가 {len(res.added)} · 삭제 {len(res.removed)} · 바뀜 {len(res.changed)}",
        "Notion: "
        + (f"바뀜 {len(res.notion_changed)}" if res.notion_checked else "확인 안 함 (연결 없음)"),
    ]
    if res.made:
        lines.append(f"Brainware가 사람 승인으로 만든 노트 {len(res.made)} (변경으로 세지 않음)")
        lines += [f"  📝 {p}" for p in res.made[:50]]
    for tag, items in (("+", res.added), ("-", res.removed), ("~", res.changed)):
        lines += [f"  {tag} {p}" for p in items[:50]]
    lines += [f"  ~ notion:{p}" for p in res.notion_changed[:50]]
    lines.append(f"판정: {res.verdict}")
    return "\n".join(lines)
