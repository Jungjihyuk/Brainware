"""모름 신호 입구 규칙 (한 곳에만 둔다).

물을지 · 어떤 개념인지는 메인 모델이 문맥을 보고 정한다. 여기에는 코드가 늘 같게 가를 수 있는
것만 둔다:

- 사람이 보는 세션인가: `CLAUDE_CODE_ENTRYPOINT`가 `ENTRYPOINTS` 안이고 Orca 작업자
  (`WORKER_HANDLE`)가 아님
- 사람이 한 말은 어디인가: Orca가 붙인 묶음(`ORCA_LINE`으로 시작하는 줄 · 그 뒤 `<<< >>>`)을
  걷어 낸 나머지. `THEIR_MESSAGE` 묶음이 있으면 그 안만
- 사람이 직접 한 짧은 말인가: 자동 실행 표시(`AUTOMATION`) · 기계 표지(`MACHINE`)가 없고
  `MAX_CHARS`자 · `MAX_LINES`줄 이하
- 물은 뒤 거절했나: 직전 물음 뒤 입력이 `DECLINE`으로 시작
- 놓쳤다고 알렸나: 입력에 `MISSED`

게이트를 지난 입력에는 `DIRECTIVE`와 묻지 말 목록(각 `LIST_MAX`개, 이미 앎은 `KNOWN_MAX`개까지),
등록 프로젝트 이름 · 작업 폴더 프로젝트를 붙인다.
"""

from __future__ import annotations

import re

# 사람이 보는 세션: 터미널 · Desktop Code 탭 · VS Code · Orca. `claude -p`(sdk-cli) · SDK는 뺀다
ENTRYPOINTS = frozenset({"cli", "claude-desktop", "claude-vscode", "orca"})
# Orca가 일을 맡긴 작업자 세션 (사람과 대화하지 않는다): 이 환경 변수가 이 글자로 시작
WORKER_ENV = "ORCA_TERMINAL_HANDLE"
WORKER_HANDLE = "structworker_"

# Orca가 사람 말 앞뒤에 붙이는 묶음
ORCA_LINE = "[Orca"  # 이 글자로 시작하는 줄 ~ "]"로 끝나는 줄이 Orca의 말
THEIR_MESSAGE = "[Orca: their message]"  # 바로 뒤 <<< >>> 묶음은 사람(소유자)의 말
PAYLOAD_LINE = "[Payload"
OPEN_MARK, CLOSE_MARK = "<<<", ">>>"
AUTOMATION = "No person sent a new message"  # Orca 자동 실행: 사람이 보낸 말이 없다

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
KNOWN_MAX = 100  # 이미 앎 목록 상한 (프로젝트의 아는 기술이 먼저 들어간다)

# 물음 세 가지. 끝내기 훅은 "남길까요" 줄에서 「개념」을 뽑으므로 셋 다 "남길까요?"로 끝난다
ASK_HERE = "「개념」을 이 프로젝트의 모름으로 남길까요?"
ASK_NAMED = "「개념」을 〈이름〉 프로젝트의 모름으로 남길까요?"
ASK_LEARNING = "「개념」을 학습 목록에 남길까요?"

DIRECTIVE = (
    "[Brainware] 사용자가 개념 · 기술 · 용어가 무엇인지, 어떻게 동작하는지, 왜 그런지 물었거나 "
    "구현 중 이해가 막힌 말이고 그 개념이 무엇인지 확실할 때만, 답을 다 한 뒤 맨 끝에 한 줄로 "
    "묻습니다. 작업 지시 · 잡담이거나 확실하지 않으면 묻지 않습니다.\n"
    f'- 작업 폴더 프로젝트의 이야기면: "{ASK_HERE}"\n'
    "- 사용자가 다른 등록 프로젝트 이름을 직접 말했고 그 프로젝트의 개념이 확실하면, 또는 "
    "작업 폴더 프로젝트가 없고 이 말이나 바로 앞 대화에 등록 프로젝트 이름이 하나만 나왔으면: "
    f'"{ASK_NAMED}"\n'
    f'- 작업 폴더 프로젝트가 없고 어느 프로젝트인지 확실하지 않으면: "{ASK_LEARNING}"\n'
    "애매하면 작업 폴더 프로젝트로 묻습니다 (없으면 학습 목록). 사용자가 남기라고 할 때만 "
    'dashboard(known=개념, yes=false, where=…)로 남깁니다 — where는 "이 프로젝트"면 작업 폴더의 '
    "절대 경로, 프로젝트 이름으로 물었으면 그 이름, 학습 목록이면 비웁니다. "
    "묻지 않고 남기지 않습니다."
)
