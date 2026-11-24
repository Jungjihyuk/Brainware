# AC-B7 증거 — AI 없는 화면의 복습은 "내 판정" + "채점 대기", 나중 AI 채점과 구분

상태: ✅ (2026-11-25, P4)

## 장치
- 로컬 화면(`index.html`)에 복습 카드: 개념 → 질문 받기(**답보다 먼저 고정**) → 답 → 힌트(채점 기준 하나씩) → 내 판정(맞음 · 부분 · 틀림). 글은 모두 `textContent`, 바깥 스크립트 없음
- 서버: `POST /api/review/start` · `POST /api/review/answer` · `GET /api/review/log`. JSON만(64KB까지), 열쇠 · Host · Origin 검사는 그대로(AC-S5)
- 화면에서 온 판정은 **항상** `judged_by="self"` + `pending_ai=true` (화면이 ai라고 보내도 무시)
- AI 채점: `review.grade_pending` → 내 판정 줄은 그대로 두고 `grade` 줄을 **따로** 붙인다 (`self_result` 함께). 채점 대기가 아니면 · 이미 채점했으면 거부
- 간격 · 부족한 곳은 AI 채점이 있으면 그것을 쓴다
- 보기: `내 판정: 맞음 · 힌트 1개 (web)` / `AI 채점: ⏳ 채점 대기` → 채점 뒤 `AI 채점: 부분 (내 판정과 다름) — 메모`. `brainware log --pending`은 대기만
- 터미널 `brainware review`에서 스스로 판정한 것도 같은 규칙(AI 없음 → 채점 대기)

## 테스트 (`tests/test_self_review.py` 10개)
화면 흐름(실제 HTTP) → 내 판정 + 채점 대기 · 질문 줄이 먼저 · 화면이 ai를 주장해도 self · AI 채점이 따로 붙고 내 판정은 그대로 · 같음/다름 · 간격과 부족한 곳은 AI 채점 기준 · 채점 규칙(판정 없음 · 대기 아님 · 두 번) · AI 판정은 대기 아님 · `log --pending` · 잘못된 요청 400 · 다른 Origin 403 · 화면에 복습 카드, innerHTML 없음

## 실제 색인으로 HTTP 시연 (임시 기록 폴더)
```
$ POST /api/review/start {"concept":"01-LangGraph 개요 및 아키텍처"}
{'id': 'q-21f4eb1d4efb', 'concept': '01-LangGraph 개요 및 아키텍처', 'rubric': ['1. 등장 배경: 왜 파이프라인을 넘어 루프와 제어가 필요한가?', '1.1 먼저 이해할 배경: 외부 지식이 필요한 이유와 RAG', '1.2 LCEL 파이프라인의 한계: 순환 제어를 직접 표현하기 어렵다', '1.3 직접적인 등장 배경: 다시 시도하는 루프와 그 제어'], 'fixed': '2fcf130b'}
$ POST /api/review/answer {"result":"correct","hints":[1개], "judged_by":"ai"(무시됨)}
{"result": "correct", "judged_by": "self", "pending_ai": true, "next_due": "2026-11-26", "interval_days": 1}
$ brainware log --pending
  답: (시연) 루프와 제어가 필요해서 나왔다
  내 판정: 맞음 · 힌트 1개 (web)
  AI 채점: ⏳ 채점 대기
  다음 복습 2026-11-26 (1일 뒤)
$ (AI 채점: review.grade_pending("q-21f4eb1d4efb", "partial", note="LCEL 한계를 빠뜨림"))
$ brainware log
  답: (시연) 루프와 제어가 필요해서 나왔다
  내 판정: 맞음 · 힌트 1개 (web)
  AI 채점: 부분 (내 판정과 다름) — LCEL 한계를 빠뜨림
  다음 복습 2026-11-26 (1일 뒤)
$ brainware log --pending
복습 기록이 없다.
```

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
52 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
157 passed, 1 skipped in 11.06s
```
