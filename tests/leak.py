"""닫힌 범위가 출력에 새지 않았는지 보는 도우미.

색인 · 화면 · 도구 응답 테스트가 함께 쓴다.
"""

from __future__ import annotations

import json
from typing import Any

from vault_defaults import DIARY, PRIVATE

DENIED_MARKERS = (PRIVATE, DIARY, "SECRET-WORK-7f3a", "SECRET-DIARY-91c2")


def find_leaks(output: Any) -> list[str]:
    text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
    folded = text.casefold()
    return [m for m in DENIED_MARKERS if m.casefold() in folded]
