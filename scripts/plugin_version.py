"""Claude Code 플러그인이 부르는 Brainware 판을 한 번에 맞춘다 — `make release`가 부른다.

책임:
    - `plugin/.claude-plugin/plugin.json`의 `version`
    - `plugin/.mcp.json` · `plugin/hooks/hooks.json` 명령 안의 `brainware==<판>`
    - 판 하나만 읽어 보기(`read`): 네 곳(pyproject 포함)이 같은지 시험이 견준다

하지 않는 일:
    - pyproject 판 올리기 (`uv version`) · 커밋 · 태그 · push → Makefile (release)
    - 마켓 파일 고치기 — 마켓 항목에는 판을 적지 않는다 (plugin.json의 판이 이긴다)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugin"
MANIFEST = PLUGIN / ".claude-plugin" / "plugin.json"
COMMANDS = (PLUGIN / ".mcp.json", PLUGIN / "hooks" / "hooks.json")
PIN = re.compile(r"brainware==(\d+\.\d+\.\d+)")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def pins(root: Path = ROOT) -> dict[str, list[str]]:
    """파일(저장소에서 본 경로) → 그 안의 판들 (plugin.json은 version, 나머지는 brainware==)."""
    manifest = root / MANIFEST.relative_to(ROOT)
    out = {str(MANIFEST.relative_to(ROOT)): [json.loads(manifest.read_text("utf-8"))["version"]]}
    for path in COMMANDS:
        rel = path.relative_to(ROOT)
        out[str(rel)] = PIN.findall((root / rel).read_text("utf-8"))
    return out


def set_version(version: str, root: Path = ROOT) -> list[str]:
    """네 곳을 `version`으로 바꾸고 바꾼 파일 목록을 돌려준다."""
    if not SEMVER.match(version):
        raise SystemExit(f"✖ 버전은 숫자 세 개로 주세요 (예: 0.3.1): {version}")
    changed: list[str] = []
    manifest = root / MANIFEST.relative_to(ROOT)
    data = json.loads(manifest.read_text("utf-8"))
    if data.get("version") != version:
        data["version"] = version
        manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")
        changed.append(str(MANIFEST.relative_to(ROOT)))
    for path in COMMANDS:
        target = root / path.relative_to(ROOT)
        text = target.read_text("utf-8")
        new = PIN.sub(f"brainware=={version}", text)
        if new != text:
            target.write_text(new, "utf-8")
            changed.append(str(path.relative_to(ROOT)))
    return changed


def main(argv: list[str]) -> int:
    """`uv run python scripts/plugin_version.py 0.3.1` — 플러그인이 부르는 판을 맞춘다."""
    if len(argv) != 1:
        raise SystemExit("사용법: python scripts/plugin_version.py <새 버전>")
    changed = set_version(argv[0])
    print(f"✔ 플러그인 판 {argv[0]}: " + (", ".join(changed) if changed else "이미 같음"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
