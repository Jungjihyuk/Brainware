"""CHANGELOG.md의 [Unreleased]를 새 버전 칸으로 옮긴다 — `make release`가 부른다.

책임:
    - [Unreleased] 내용을 "## [버전] - 날짜" 칸으로 옮기고 [Unreleased]는 비우기
    - 맨 아래 비교 링크 맞추기 ([Unreleased] → 새 버전, 새 버전 → 이전 버전과 비교)
    - 이전 버전 링크가 없으면 첫 배포로 보고 새 버전에 태그 링크를 달기

하지 않는 일:
    - [Unreleased]에 무엇을 쓸지 정하기 (사람이 쓴다)
    - 버전 올리기 · 커밋 · 태그 · push → Makefile (release)
"""

from __future__ import annotations

import datetime
import re
import sys
from pathlib import Path

FILE = "CHANGELOG.md"
REPO = "https://github.com/Jungjihyuk/Brainware"
UNRELEASED = "## [Unreleased]\n"
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
LINK = re.compile(r"^\[Unreleased\]: .*/compare/v(?P<prev>\d+\.\d+\.\d+)\.\.\.HEAD$", re.M)


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def stamp(text: str, version: str, date: str) -> str:
    """CHANGELOG 글의 [Unreleased]를 새 버전 칸으로 옮긴다.

    Args:
        text: CHANGELOG 전체 글.
        version: 새 버전. 예: "0.2.0".
        date: 배포 날짜. 예: "2026-12-01".

    Returns:
        버전을 찍은 CHANGELOG 글.

    Raises:
        SystemExit: 버전 꼴이 틀렸을 때, [Unreleased] 칸이 없거나 비었을 때,
            새 버전이 이전 버전보다 크지 않을 때.
    """
    if not SEMVER.match(version):
        raise SystemExit(f"✖ 버전은 숫자 세 개로 주세요 (예: 0.2.0): {version}")
    if UNRELEASED not in text:
        raise SystemExit("✖ '## [Unreleased]' 칸이 없습니다")
    start = text.index(UNRELEASED) + len(UNRELEASED)
    nxt = text.find("\n## [", start)
    link = LINK.search(text)
    ends = [i for i in (nxt, link.start() if link else -1) if i != -1]
    end = min(ends) if ends else len(text)
    body = text[start:end].strip()
    if not body:
        raise SystemExit("✖ [Unreleased]가 비어 있습니다 — 먼저 바뀐 점을 적어 주세요")
    head = text[:start] + f"\n## [{version}] - {date}\n\n{body}\n"
    rest = text[end:].lstrip("\n")
    if link is None:
        links = (
            f"[Unreleased]: {REPO}/compare/v{version}...HEAD\n"
            f"[{version}]: {REPO}/releases/tag/v{version}"
        )
        return f"{head}\n{rest.rstrip()}\n\n{links}\n" if rest.strip() else f"{head}\n{links}\n"
    prev = link.group("prev")
    if _key(version) <= _key(prev):
        raise SystemExit(f"✖ 새 버전 {version}이 이전 버전 {prev}보다 커야 합니다")
    new = (
        f"[Unreleased]: {REPO}/compare/v{version}...HEAD\n"
        f"[{version}]: {REPO}/compare/v{prev}...v{version}"
    )
    return head + "\n" + LINK.sub(new, rest)


def main(argv: list[str]) -> int:
    """`uv run python scripts/changelog.py 0.2.0` — CHANGELOG.md에 버전을 찍는다."""
    if len(argv) != 1:
        raise SystemExit("사용법: python scripts/changelog.py <새 버전>")
    version, today = argv[0], datetime.date.today().isoformat()
    path = Path(FILE)
    path.write_text(stamp(path.read_text(encoding="utf-8"), version, today), encoding="utf-8")
    print(f"✔ {FILE}: [Unreleased] → [{version}] - {today}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
