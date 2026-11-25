"""따라가나 판정 규칙 (한 곳에만 둔다, 정의서 보충 4장). 숫자 기준은 쓰면서 고친다.

| 판정 | 조건 |
|---|---|
| 🛑 멈추고 복습할 때 | 기한이 지난 막힌 것이 있고, 그것을 쓰는 할 일이 **곧** 시작된다 |
| 🐢 이해가 뒤처지는 중 | 기한 지남 · 기한이 곧 옴 · 잔고가 늘었고 **그리고** 새로 막힌 것 > 이해 |
| 🐢 (P18) | 최근 할 일의 절반 넘게 AI만 했고 **그리고** 개념(이미 앎은 뺌)의 절반도 못 맞힘 |
| 🤝 나란히 가는 중 | 그 밖 |

- **곧** = 사람이 적은 시작 예정이 `SOON_DAYS`일 안, 예정일이 없으면 먼저 할 일이 다 끝남
- "그것을 쓰는 할 일"은 **같은 작업**의 할 일만 센다. 제목 글자로 맞춘 **추정**은 🛑에 쓰지 않는다
- 잔고 = 🔁 기억함 · 🚀 씀이 아닌 막힌 것. 생긴 날을 모르는 것도 센다

판정은 점수가 아니다. 숫자는 사실(끝난 할 일 수 · 기억함에 닿은 수 · 날짜)만 쓴다.
미루는 것은 허락한다: 🛑도 막지 않고 알려만 준다.
"""

from __future__ import annotations

from enum import Enum

WINDOW_DAYS = 7  # 진행 · 이해 속도를 세는 기간
CHECK_DAYS = 7  # 막힌 것이 생긴 뒤 이만큼 안에 한 번 확인 (정의서 11장: 해결 기준 7일 통과)
SOON_DAYS = 2  # 이만큼 안에 오는 기한은 "곧"


class Walk(Enum):
    TOGETHER = ("🤝", "나란히 가는 중")
    BEHIND = ("🐢", "이해가 뒤처지는 중")
    STOP = ("🛑", "멈추고 복습할 때")

    @property
    def icon(self) -> str:
        return self.value[0]

    @property
    def label(self) -> str:
        return self.value[1]


def judge(
    *,
    overdue_used_soon: list[str],
    overdue: list[str],
    soon: list[str],
    opened: int,
    understood: int,
    balance_before: int,
    balance_now: int,
    done: int = 0,
    done_ai: int = 0,
    topics: int = 0,
    understood_topics: int = 0,
) -> tuple[Walk, str]:
    """판정과 이유 한 줄. 인자는 모두 이미 센 사실이다."""
    if overdue_used_soon:
        return (
            Walk.STOP,
            f"{_names(overdue_used_soon)} 확인 기한이 지났고, 곧 그것을 쓰는 할 일이 있다",
        )
    if overdue:
        return Walk.BEHIND, f"{_names(overdue)} 확인 기한이 지났다"
    if soon:
        return Walk.BEHIND, f"{_names(soon)} 확인 기한이 {SOON_DAYS}일 안에 온다"
    if balance_now > balance_before and opened > understood:
        return (
            Walk.BEHIND,
            f"{WINDOW_DAYS}일 동안 막힌 것 {opened}개 생김 · 이해 {understood}개 → "
            f"열린 것 {balance_before} → {balance_now}",
        )
    if topics and done_ai * 2 > done and understood_topics * 2 < topics:
        return (
            Walk.BEHIND,
            f"최근 {WINDOW_DAYS}일에 끝난 할 일 {done}개 중 {done_ai}개를 AI가 했고, "
            f"개념 {topics}개 중 {understood_topics}개를 복습에서 맞혔습니다",
        )
    if balance_now == 0:
        return Walk.TOGETHER, "열린 막힌 것이 없다"
    return Walk.TOGETHER, f"열린 막힌 것 {balance_now}개, 기한이 지나거나 곧 오는 것은 없다"


def _names(items: list[str]) -> str:
    shown = " · ".join(f"「{x}」" for x in items[:2])
    return shown + (f" 외 {len(items) - 2}개" if len(items) > 2 else "")
