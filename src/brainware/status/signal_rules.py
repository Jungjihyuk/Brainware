"""모름 신호 입구 규칙 (한 곳에만 둔다).

물을지 · 어떤 개념인지는 메인 모델이 문맥을 보고 정한다. 여기에는 코드가 늘 같게 가를 수 있는
것만 둔다:

| 무엇 | 어떻게 가르나 |
|---|---|
| 사람이 보는 세션인가 | `CLAUDE_CODE_ENTRYPOINT`가 `ENTRYPOINTS` 안 (터미널 · Desktop Code 탭) |
| 사람이 직접 한 짧은 말인가 | 기계 표지(`MACHINE`)가 없고, `MAX_CHARS`자 · `MAX_LINES`줄 이하 |
| 물은 뒤 거절했나 | 직전 물음 뒤 입력이 `DECLINE`으로 시작 |
| 놓쳤다고 알렸나 | 입력에 `MISSED` |

게이트를 지난 입력에는 `DIRECTIVE`와 묻지 말 목록(각 `LIST_MAX`개까지)을 붙인다.
"""

from __future__ import annotations

import re

# 사람이 보는 세션: 터미널에서 띄운 claude · Desktop Code 탭. Orca · SDK 등은 뺀다
ENTRYPOINTS = frozenset({"cli", "claude-desktop"})

MAX_CHARS = 500  # 이보다 길면 붙여넣기로 본다
MAX_LINES = 12

# 사람이 친 말이 아닌 입력: 에이전트 메일 머리 · 작업 알림 · 슬래시 명령 출력
MACHINE = re.compile(
    r"^─{3,}\s*From:|\[Agent mail|<task-notification>|<command-name>|<local-command-",
    re.MULTILINE,
)

REASON_MACHINE = "기계 표지"
REASON_LONG = "너무 김"

# 물은 뒤 남기지 않겠다는 말 (문장 앞)
DECLINE = re.compile(
    r"^\s*(?:아니|아뇨|괜찮아|괜찮습니다|됐어|안\s*남겨|남기지\s*마|필요\s*없|no\b|nope\b)",
    re.IGNORECASE,
)
# 놓쳤다고 알리는 말
MISSED = re.compile(
    r"왜\s*안\s*물어|안\s*물어\s*봐|물어봤어야|기록할지\s*안\s*물|남길지\s*안\s*물", re.IGNORECASE
)

LIST_MAX = 30  # 지시문에 붙이는 목록 하나의 개수 상한 (입력마다 붙으므로 길이를 묶는다)

DIRECTIVE = (
    "[Brainware] 사용자가 개념 · 기술 · 용어가 무엇인지, 어떻게 동작하는지, 왜 그런지 물었거나 "
    "구현 중 이해가 막힌 말이고 그 개념이 무엇인지 확실할 때만, 답을 다 한 뒤 맨 끝에 한 줄로 "
    '묻습니다: "「개념」을 이 프로젝트의 모름으로 남길까요?" 작업 지시 · 잡담이거나 확실하지 '
    "않으면 묻지 않습니다. 사용자가 남기라고 할 때만 dashboard(known=개념, yes=false, "
    "where=지금 작업 폴더)로 남기고, 묻지 않고 남기지 않습니다."
)
