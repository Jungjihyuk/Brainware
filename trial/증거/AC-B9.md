# AC-B9 증거 — MCP 도구 다섯 개 이하, 글 결과만으로 일을 마친다

상태: ✅ (2026-11-25)

## 장치 (`src/brainware/surfaces/mcp_server.py`, 실행: `brainware-mcp` stdio)
- 공식 Python MCP SDK **2.3.0** (`MCPServer`, FastMCP의 새 이름). MCP Apps는 SDK 안의 `mcp.server.apps`로 지원 → `show_map`이 `ui://brainware/map.html`(로컬 화면과 같은 HTML)을 가리킨다. 화면을 못 띄우는 앱에는 글만 간다 (SEP-2133 "graceful degrade")
- 도구 다섯 개 (정의서 7-7): `show_map` · `what_to_grow` · `show_concept` · `start_question` · `record_answer`
  - `start_question`: AI가 질문 · 기준을 주면 그대로, 비우면 노트 제목줄로. 결과 글에 id와 채점 기준(사용자가 답하기 전에는 보여 주지 말라는 안내)
  - `record_answer`: AI 판정 기록. 같은 도구로 로컬 화면의 "채점 대기"를 AI가 채점 (answer를 비우고 같은 id) — 도구 수를 늘리지 않음
- 시작할 때 `config.start()`(AC-S3), 결과 글은 토큰 가리기(AC-S6), 부른 앱 이름을 `surface`(`mcp:<클라이언트 이름>`)에 남김(AC-C6 대비)
- 서버 안내문(instructions): 노트를 고치지 않음 · 질문만 먼저 보여 줌 · 채점하면 AI 회사로 간다는 것을 처음 한 번 알림 (정의서 7-8)

## 테스트 (`tests/test_mcp.py` 8개, 메모리 안 MCP 클라이언트)
도구 5개 · `show_map`의 화면 메타와 리소스, 그리고 글만으로 충분 · **글만으로 복습 끝내기**(오늘 할 것 → 개념 → 질문 고정 → 답 기록 → 오늘 할 것에 ⚠) · AI가 준 질문 · 채점 대기 채점 · 오류도 글 · 응답 전체에 닫힌 범위 · 토큰 0 · 기록 폴더가 볼트 안이면 시작 거부

## 실제 stdio 실행 (진짜 `~/.brainware` 색인, 읽기 도구만)
```
$ tools/list → ['show_map', 'what_to_grow', 'show_concept', 'start_question', 'record_answer'] (5개)
$ tools/call what_to_grow {}
오늘 할 것
  1. 🕳 빈 개념 · ADR-001 — 문서 2개가 말하지만(ADR-002 비동기 처리 방식 채택, ADR-005 배치 처리 우선 접근) 자기 문서가 없다 → 노트 만들기 제안
  2. 🕳 빈 개념 · ADR-002 — 문서 4개가 말하지만(ADR-001 Pipeline 패턴 아키텍처 선택, ADR-003 PostgreSQL 데이터베이스 선택, ADR-004 Python FastAPI 기술 스택 선정 등) 자기 문서가 없다 → 노트 만들기 제안
  3. 🕳 빈 개념 · ADR-003 — 문서 2개가 말하지만(ADR-001 Pipeline 패턴 아키텍처 선택, ADR-004 Python FastAPI 기술 스택 선정) 자기 문서가 없다 → 노트 만들기 제안
부족한 곳: ⚠ 헷갈림 0 · ⏰ 때가 됨 0 · 🌱 물었지만 노트 없음 0 · 🛠 만든 적 없음 0 · 🤖 AI만 함 0 · 🏝 외딴 문서 80 · 🕳 빈 개념 34
$ tools/call show_concept {'name': '📌 00-LangGraph-MOC', 'limit': 3}
🧩 📌 00-LangGraph-MOC
  문서: Obsidian 1 · Notion 0
    - [Obsidian] 2. Study/AI Engineering/LangGraph/📌 00-LangGraph-MOC.md
이어진 것 13개 (강한 연결 2 · 추정 1)
  💪 강한 연결 · 근거 3가지  01-LangGraph 개요 및 아키텍처
      🔗 직접 링크 2개: 「📌 00-LangGraph-MOC」에서 [[01-LangGraph 개요 및 아키텍처]] · 「01-LangGraph 개요 및 아키텍처」에서 [[📌 00-LangGraph-MOC]]
      🗂 같은 묶음 3개: 태그 #study/ai · 태그 #study/langgraph · 태그 #ai/agent
      👻 드문 말이 겹침: dag, 루프와, human-in-the-loop, persistence
  💪 강한 연결 · 근거 2가지  01-Langchain 개요
      🗂 같은 묶음: MOC「📌 00-Langchain-MOC」
      👻 드문 말이 겹침: production, stateful, human-in-the-loop, persistence
  ─ 근거 1가지  🎼 AI Agent Orchestration MOC
      🔗 직접 링크 2개: 「📌 00-LangGraph-MOC」에서 [[🎼 AI Agent Orchestration MOC]] · 「🎼 AI Agent Orchestration MOC」에서 [[📌 00-LangGraph-MOC]]
  … 그 밖에 10개
복습 0번
```

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
60 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
176 passed, 1 skipped in 11.89s
```
