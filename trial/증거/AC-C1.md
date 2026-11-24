# AC-C1 증거 — Claude Code(터미널)에서 MCP로 오늘 할 것을 보고 복습 하나를 끝낸다

상태: 🧑 (2026-11-25). 연결 · 오늘 할 것 · 질문 고정까지 **실제 Claude Code로** 확인. 복습을 "끝내는" 답은 사람이 해야 한다.

## 사람이 할 일
1. 이 폴더(`Brainware`)에서 `claude`를 연다. 처음 열면 `.mcp.json`의 `brainware` 서버를 쓸지 묻는다 → 허용
2. 말한다: "brainware로 오늘 키울 것 보여 줘" → "01-LangGraph 개요 및 아키텍처 복습하자"
3. 질문에 노트를 보지 않고 답한다 → AI가 `record_answer`로 판정
4. `brainware log`로 기록 확인 (`surface`가 `mcp:claude-code`)

## 준비한 것
- 저장소에 `.mcp.json` (프로젝트 범위: `uv run --directory <이 폴더> brainware-mcp`). 사용자 전역 설정은 건드리지 않았다

## 실제 Claude Code 확인 (headless, 임시 기록 폴더)
`claude -p … --mcp-config <임시 설정> --strict-mcp-config --allowedTools mcp__brainware__what_to_grow,mcp__brainware__start_question`
(`BRAINWARE_HOME`을 실제 색인을 복사한 임시 폴더로. Bash · Edit · Write · Read는 막음. Claude Code 2.1.323)
```
**1) what_to_grow 결과 (그대로)**

```
오늘 할 것
  1. 🕳 빈 개념 · ADR-001 — 문서 2개가 말하지만(ADR-002 비동기 처리 방식 채택, ADR-005 배치 처리 우선 접근) 자기 문서가 없다 → 노트 만들기 제안
  2. 🕳 빈 개념 · ADR-002 — 문서 4개가 말하지만(ADR-001 Pipeline 패턴 아키텍처 선택, ADR-003 PostgreSQL 데이터베이스 선택, ADR-004 Python FastAPI 기술 스택 선정 등) 자기 문서가 없다 → 노트 만들기 제안
  3. 🕳 빈 개념 · ADR-003 — 문서 2개가 말하지만(ADR-001 Pipeline 패턴 아키텍처 선택, ADR-004 Python FastAPI 기술 스택 선정) 자기 문서가 없다 → 노트 만들기 제안
부족한 곳: ⚠ 헷갈림 0 · ⏰ 때가 됨 0 · 🌱 물었지만 노트 없음 0 · 🛠 만든 적 없음 0 · 🤖 AI만 함 0 · 🏝 외딴 문서 80 · 🕳 빈 개념 34
```

**2) start_question**

- 질문 id: `q-8f1e81197e90`
- 질문: 「01-LangGraph 개요 및 아키텍처」를 노트를 보지 않고 설명해 보세요. 채점 기준에 있는 것을 말하면 됩니다.

mcp__brainware__what_to_grow, mcp__brainware__start_question
```
임시 기록 폴더의 복습 기록:
```
  {'type': 'question', 'concept': '01-LangGraph 개요 및 아키텍처', 'asked_by': 'brainware', 'surface': 'mcp:claude-code'}
```
→ Claude Code가 MCP로 붙고, 질문이 답보다 먼저 고정되고, 어느 앱인지(`mcp:claude-code`)가 남는다.
