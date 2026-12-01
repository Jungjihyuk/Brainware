"""공개 저장소 · 패키지에 들어가면 안 되는 개인 이름 찾기.

이름을 글자로 적으면 이 파일이 곧 개인 정보가 되므로, 소문자로 바꾼 이름의 sha256만 둔다.
글에서 후보(낱말 하나 · 둘, `숫자. 낱말` 꼴, `낱말_낱말` 꼴, 한글 두 글자)를 뽑아 해시를 견준다.
"""

from __future__ import annotations

import hashlib
import re

HASHES = frozenset(
    {
        "6ea57a898fdfeb5974ea7ec09ebbfdc3cae17ef0417e9942d93063df7e74b848",
        "53743d00b91d35c157d2308d010d44efa2c0def9be909bd3d4424d17e2d3d10a",
        "be54975d740b63695b89d895312d06a120760adf0bdfbb5fb78ab9a73a085c71",
        "9f3e621033f61773f329c2db9b6554426858e402eeeaf9fd91a972b40bac27f5",
        "90cebe9dfa050f8d4686dc8a8ba5442be22bd31359bf482999df624379917038",
        "a175ef76929f132951f6614a4bcbd23927f7a03476be0720a2cd17ccabb5bc84",
        "b20311fb680c6cadd87cc2efe6665962776c3d69f74fb2ceaada4cadb0f3e371",
        "810466db23d2805e8543c1385b797163e435c7fcc76f38e4f7eb95a8ed007689",
        "c1373cc8146c9c583392e17e74bbb9fb0b148f73d0637cc656246fab2947cfd3",
    }
)
_WORD = re.compile(r"[A-Za-z]+(?:_[A-Za-z]+)*")
_NUMBERED = re.compile(r"\d+\. [A-Za-z]+(?: [A-Za-z]+){0,2}")
_HANGUL = re.compile(r"[가-힣]{2,}")


def name_hash(s: str) -> str:
    return hashlib.sha256(s.casefold().encode()).hexdigest()


def _candidates(text: str) -> set[str]:
    out: set[str] = set()
    words = _WORD.findall(text)
    out.update(words)
    out.update(f"{a} {b}" for a, b in zip(words, words[1:], strict=False))
    for m in _NUMBERED.finditer(text):
        head, *rest = m.group().split(" ")
        for i in range(1, len(rest) + 1):
            out.add(" ".join([head, *rest[:i]]))
    for m in _HANGUL.finditer(text):
        run = m.group()
        out.update(run[i : i + 2] for i in range(len(run) - 1))
    return out


def found(text: str) -> int:
    """글에 든 개인 이름의 가짓수 (어떤 이름인지는 말하지 않는다)."""
    return sum(1 for c in _candidates(text) if name_hash(c) in HASHES)
