"""Obsidian 노트 읽기 (읽기만). 마크다운에서 제목 · 별칭 · 태그 · 링크 · 제목줄 · 낱말을 뽑는다."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import unquote

WIKILINK = re.compile(r"!?\[\[([^\]\|#\^]*)(?:[#\^][^\]\|]*)?(?:\|[^\]]*)?\]\]")
MDLINK = re.compile(r"\[[^\]]*\]\(([^)\s]+\.md)(?:#[^)]*)?\)")
TAG = re.compile(r"(?<![\w/#&])#([\w가-힣][\w가-힣/\-]*)")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$", re.MULTILINE)
CODE_BLOCK = re.compile(r"```.*?```|~~~.*?~~~", re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
WORD = re.compile(r"[A-Za-z][A-Za-z0-9_\-]{1,}|[가-힣]{2,}")
MAX_TERMS = 400


@dataclass
class Note:
    path: str
    title: str
    aliases: list[str] = field(default_factory=list[str])
    tags: list[str] = field(default_factory=list[str])
    links: list[str] = field(default_factory=list[str])
    headings: list[str] = field(default_factory=list[str])
    terms: list[str] = field(default_factory=list[str])
    meta: dict[str, str] = field(default_factory=dict[str, str])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Note:
        return Note(**d)


def is_note(rel: PurePosixPath) -> bool:
    """색인할 노트인가: .md 이고, 숨은 폴더 · 파일(`.venv` 등) 안이 아니다."""
    return rel.suffix.lower() == ".md" and not any(p.startswith(".") for p in rel.parts)


def _unquote(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def parse_frontmatter(text: str) -> tuple[dict[str, str | list[str]], str]:
    """맨 앞 `---` 블록의 간단한 YAML(글자 · 목록)만 읽는다. (값, 나머지 본문)"""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = next((i for i in range(1, len(lines)) if lines[i].strip() in ("---", "...")), None)
    if end is None:
        return {}, text
    data: dict[str, str | list[str]] = {}
    key: str | None = None
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s*-\s+(.*)$", raw)
        if item and key is not None:
            cur = data.get(key)
            lst: list[str] = cur if isinstance(cur, list) else []
            lst.append(_unquote(item.group(1)))
            data[key] = lst
            continue
        kv = re.match(r"^([A-Za-z0-9_\-가-힣]+)\s*:\s*(.*)$", raw)
        if kv:
            k, val = kv.group(1), kv.group(2).strip()
            key = k
            if val.startswith("[") and val.endswith("]"):
                data[k] = [_unquote(x) for x in val[1:-1].split(",") if x.strip()]
            elif val:
                data[k] = _unquote(val)
            else:
                data[k] = []
    return data, "\n".join(lines[end + 1 :])


def _as_list(v: str | list[str] | None) -> list[str]:
    if v is None:
        return []
    return [v] if isinstance(v, str) else v


def _link_target(raw: str) -> str:
    t = nfc(unquote(raw.strip()))  # 마크다운 링크는 %EB%AC%BC 처럼 인코딩되어 있을 수 있다
    t = t.rsplit("/", 1)[-1]  # 경로가 붙은 링크도 이름으로
    return t[:-3] if t.lower().endswith(".md") else t


def nfc(s: str) -> str:
    """macOS 파일 이름은 한글을 풀어 쓴(NFD) 꼴이라, 링크(NFC)와 맞추려고 모두 NFC로 바꾼다."""
    return unicodedata.normalize("NFC", s)


def parse_note(rel: str, text: str) -> Note:
    rel, text = nfc(rel), nfc(text)
    fm, body = parse_frontmatter(text)
    title = PurePosixPath(rel).stem
    aliases = _as_list(fm.get("aliases")) + _as_list(fm.get("alias"))
    tags = [t.lstrip("#") for t in _as_list(fm.get("tags")) + _as_list(fm.get("tag"))]
    plain = INLINE_CODE.sub(" ", CODE_BLOCK.sub(" ", body))
    tags += TAG.findall(plain)
    links: list[str] = []
    for v in fm.values():  # source: "[[...]]" 같은 속성 안 링크
        for s in _as_list(v):
            links += [_link_target(m) for m in WIKILINK.findall(s)]
    links += [_link_target(m) for m in WIKILINK.findall(body)]
    links += [_link_target(m) for m in MDLINK.findall(body)]
    headings = [h[1] for h in HEADING.findall(plain)]
    words: dict[str, None] = {}
    for w in WORD.findall(WIKILINK.sub(" ", plain)):
        words.setdefault(w.casefold(), None)
        if len(words) >= MAX_TERMS:
            break
    meta = {
        k: v for k, v in fm.items() if isinstance(v, str) and k in ("type", "created", "updated")
    }
    return Note(
        path=rel,
        title=title,
        aliases=_dedupe(a for a in aliases if a),
        tags=_dedupe(t for t in tags if t),
        links=_dedupe(link for link in links if link),
        headings=headings,
        terms=sorted(words),
        meta=meta,
    )


def _dedupe(items: Any) -> list[str]:
    seen: dict[str, None] = {}
    for x in items:
        seen.setdefault(str(x), None)
    return list(seen)
