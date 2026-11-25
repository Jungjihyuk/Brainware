"""이름 맞추기 (도구와 무관한 글자 정리)."""

from __future__ import annotations

import re
import unicodedata

_LEAD = re.compile(r"^[^\w가-힣]*(?:\d+[\s.\-_)]+)?[^\w가-힣]*")
_SEP = re.compile(r"[\s\-_]+")


def nfc(s: str) -> str:
    """macOS 파일 이름은 한글을 풀어 쓴(NFD) 꼴이라, 링크(NFC)와 맞추려고 모두 NFC로 바꾼다."""
    return unicodedata.normalize("NFC", s)


def concept_key(name: str) -> str:
    """똑같은 이름인지 보는 열쇠: NFC로 맞추고 공백만 정리한다."""
    return " ".join(nfc(name).split())


def loose_key(name: str) -> str:
    """비슷한 이름 열쇠: 앞 이모지 · 번호를 떼고, 소문자, 구분자 통일."""
    s = _LEAD.sub("", concept_key(name), count=1)
    return _SEP.sub(" ", s.casefold()).strip()
