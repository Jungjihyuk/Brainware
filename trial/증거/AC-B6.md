# AC-B6 증거 — 질문 · 채점 기준이 답보다 먼저, 답 · 힌트 · 판정 · 다음 날짜(1 · 7 · 30일)

상태: 🧑 (2026-11-25, P4). 코드 · 테스트 · 실제 색인으로 시연까지 끝. **"실제 복습 1회"는 사람이 직접 답해야** 해서 남김.

## 사람이 할 일
```
brainware review "01-LangGraph 개요 및 아키텍처"
```
질문과 채점 기준이 나오면 답을 쓰고, 필요하면 `h`로 힌트, 마지막에 `y/p/n`으로 내 판정. 그다음 `brainware log`. 기록은 `~/.brainware/reviews.jsonl`에 남는다 (루프가 증거로 옮긴다).

## 장치
- `src/brainware/review/__init__.py` (정의서 7-7의 `start_question` · `record_answer`)
  - `start_question`: 질문 · 채점 기준(비면 거부)을 **먼저 한 줄로** 기록하고 고정값(sha256)을 남긴다
  - `record_answer`: 고정된 질문에만. 고정 뒤 질문 · 기준이 바뀌었으면 거부, 질문 하나에 판정 한 번. 답 · 힌트 · 판정(맞음 · 부분 · 틀림) · 누가 판정(ai · self) · 다음 날짜를 한 줄로
  - 간격: 힌트 없이 연속으로 맞힌 횟수에 따라 1 → 7 → 30일, 틀림 · 부분 · 힌트는 1일로 되돌림 (개념마다)
- `src/brainware/store`: `append_record` — **파일 잠금 안에서** 지금까지 줄을 읽고 순서를 확인한 뒤 한 줄 붙임(fsync). 확인에 걸리면 아무것도 안 씀. AC-C6(동시 쓰기)의 바탕
- 터미널: `brainware review <개념>` (AI 없으면 노트 제목줄로 질문 · 기준을 만든다, 제목과 같은 줄은 뺌), `brainware log`
- 부족한 곳과 연결: 판정 기록이 `today`의 ⚠ · ⏰ · 🛠 신호가 된다

## 테스트 (`tests/test_review.py` 11개)
질문 줄이 답보다 먼저 · 질문 없는 답 거부 · 기준 없는 질문 거부 · **고정 뒤 질문을 바꾸면 거부** · 판정 한 번 · 모든 값 기록 · 간격 1→7→30→30, 틀리면 1, 다시 1→7, 힌트 1, 부분 1 · 개념마다 따로 · 기록 → 부족한 곳(틀림 · 부분 이유) · 제목줄 질문 · CLI 흐름

## 실제 색인으로 시연 (임시 기록 폴더, 답은 AI가 쓴 시연이라 실제 기록에 넣지 않음)
```
$ brainware review "01-LangGraph 개요 및 아키텍처" --answer "(시연: AI가 쓴 답) …" --result partial
🧩 01-LangGraph 개요 및 아키텍처  (질문 고정 2fcf130b · q-9819d505598a)
질문: 「01-LangGraph 개요 및 아키텍처」를 노트를 보지 않고 설명해 보세요. 채점 기준에 있는 것을 말하면 됩니다.
채점 기준: 1. 등장 배경: 왜 파이프라인을 넘어 루프와 제어가 필요한가? / 1.1 먼저 이해할 배경: 외부 지식이 필요한 이유와 RAG / 1.2 LCEL 파이프라인의 한계: 순환 제어를 직접 표현하기 어렵다 / 1.3 직접적인 등장 배경: 다시 시도하는 루프와 그 제어
기록: 부분 (self) · 다음 복습 2026-11-26 (1일 뒤)

$ brainware review "01-LangGraph 개요 및 아키텍처" --answer "(시연) …" --result correct   # 두 번째
🧩 01-LangGraph 개요 및 아키텍처  (질문 고정 2fcf130b · q-3a7d922eb9cc)
질문: 「01-LangGraph 개요 및 아키텍처」를 노트를 보지 않고 설명해 보세요. 채점 기준에 있는 것을 말하면 됩니다.
채점 기준: 1. 등장 배경: 왜 파이프라인을 넘어 루프와 제어가 필요한가? / 1.1 먼저 이해할 배경: 외부 지식이 필요한 이유와 RAG / 1.2 LCEL 파이프라인의 한계: 순환 제어를 직접 표현하기 어렵다 / 1.3 직접적인 등장 배경: 다시 시도하는 루프와 그 제어
기록: 맞음 (self) · 다음 복습 2026-11-26 (1일 뒤)

$ brainware log
[2026-11-24T18:51:54+00:00] 01-LangGraph 개요 및 아키텍처 · 질문 고정(2fcf130b) · brainware · cli
```
(로그 생략) 기록 줄 순서: `['question', 'verdict', 'question', 'verdict']`
```
$ brainware today
오늘 할 것
  1. ⚠ 헷갈림 · 01-LangGraph 개요 및 아키텍처 — 2026-11-25에 부분만 맞혔다 → 복습
부족한 곳: ⚠ 헷갈림 1 · ⏰ 때가 됨 0 · 🌱 물었지만 노트 없음 0 · 🛠 만든 적 없음 1 · 🤖 AI만 함 0 · 🏝 외딴 문서 80 · 🕳 빈 개념 34
```
- 시연에서 찾아 고친 것: 채점 기준에 제목과 거의 같은 제목줄이 들어감 → 뺌. 부분 정답의 이유가 "틀렸다"로 나옴 → "부분만 맞혔다"

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
50 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
147 passed, 1 skipped in 8.49s
```
