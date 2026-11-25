# AC-B8 증거 — 프로젝트 보기: 아는 것 / 자라는 중 / 모르는 것, "AI만 함"은 작업자에서

상태: 🔄 (2026-11-25, P6). 코드 · 테스트 · **실제 lantern CLI로 만든 문서** 읽기까지 끝. 기준의 "실제 시험 프로젝트로 출력"은 P7에서 `trial/stock-journal`이 생기면 한다.

## 규칙 (정의서 6장 성장 단계 · 7-5)
| 무리 | 단계 | 조건 |
|---|---|---|
| 아는 것 | 🚀 씀 · 🔁 기억함 | 사람이 **직접**(AI 없이) 한 끝난 할 일 · 마지막 복습을 힌트 없이 맞힘 |
| 자라는 중 | 🛠 만듦 · 📝 앎 | 카드가 연습 중 · 노트(이름 · 별칭이 똑같은)가 있거나 카드의 "지금 이해한 것"에 내 말 |
| 모르는 것 | 🌱 물음 | 물은 기록만 |
- 쓰인 개념 = 부채 카드(이름 · 별칭). 카드의 `work` 링크 → 그 작업의 할 일
- 🤖 AI만 함: 걸린 작업의 끝난 할 일이 **모두** AI 모델 이름뿐(`claude-…` · `gpt-…` · `codex` · `gemini-…` 등). 사람과 AI가 함께 한 것은 🚀도 🤖도 아니다
- 프로젝트를 `config.toml`의 `[projects] paths`에 넣으면 `today`에 🌱 · 🤖가 들어간다 (카드 별칭으로 노트가 있으면 🌱에서 뺀다)
- `lanternspec` 패키지를 import하지 않고 문서 형식으로 읽는다 (ADR-001). 프로젝트 문서는 읽기만

## 테스트 (`tests/test_project.py` 10개, 가짜 프로젝트 `tests/fake_lantern.py`는 0.2.x 템플릿 형식)
카드 · 할 일 읽기(코드 블록 안은 뺌, 안내 글만 있으면 설명 없음) · 작업자 구분 · 다섯 단계와 세 무리 · 복습으로 🔁 · AI만 함 · **함께는 🚀 아님** · 부족한 곳 신호(별칭 노트 반영) · 글 출력 · `docs.root` · CLI와 등록 프로젝트

## 실제 lantern CLI로 만든 문서 읽기 (임시 프로젝트)
`lantern scaffold init/work/doc` · `lantern debt new "Checkpoint" --alias 체크포인터 --work W-001` · `lantern debt ask` · `lantern task start/done` 로 만든 문서를 그대로 읽었다.
```
카드 해석: {'id': 'D-001', 'name': 'Checkpoint', 'status': 'asked_again', 'kind': '이해', 'aliases': ['체크포인터'], 'works': ['W-001'], 'ask_count': 2, 'explained': False}
할 일 줄:
26:- [x] W-001-T01 상태 스키마 [크기:: 1h] [시작:: 2026-11-25 04:08] [한 사람:: claude-opus-5-5] [완료:: 2026-11-25 04:09]
27:- [x] W-001-T02 체크포인터 붙이기 [크기:: 4h] [시작:: 2026-11-25 04:08] [한 사람:: 지혁] [완료:: 2026-11-25 04:09]

$ brainware project <임시 프로젝트>
🏗 lantern-probe  (<scratch>/lantern-probe)
쓰인 개념 1개 · 할 일 2개

아는 것 1
  🚀 씀 Checkpoint (D-001)
      사람이 직접 한 할 일: W-001-T02(지혁)

자라는 중 0

모르는 것 0

할 일과 작업자
  [x] W-001-T01 상태 스키마 — AI만 (claude-opus-5-5)
  [x] W-001-T02 체크포인터 붙이기 — 사람 (지혁)
```

## 알아 둔 것 (AC-T6에 영향)
- 설치된 `lantern`은 **0.2.2**라 `lantern task done --by`가 없다 (`unrecognized arguments: --by`). LanternSpec 저장소 소스에는 있다. 시험에서 작업자 `[한 사람:: …]`는 `/l-build`가 적거나 사람이 적어야 한다 — 시험 전에 LanternSpec을 올릴지 사람이 정한다 🧑
- 이 시운전에서는 `[한 사람:: …]`를 소스 형식대로 직접 적었다

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
57 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
167 passed, 1 skipped in 11.04s
```

## 실제 시험 프로젝트 (2026-11-25, 태그 trial-1, LanternSpec 0.4.0 `task --by`)
```
$ uv run brainware project trial/stock-journal
🏗 stock-journal  (/Users/jihyeok/Documents/GitHub/Brainware/trial/stock-journal)
쓰인 개념 2개 · 할 일 9개

아는 것 0

자라는 중 0

모르는 것 2
  🌱 물음 StateGraph 노드 함수 타입 (D-001)  🤖 AI만 함
      부채 카드 D-001에서 2번 물었고 노트 · 설명이 없다
  🌱 물음 노드 다시 시도와 대체 경로 (D-002)  🤖 AI만 함
      부채 카드 D-002에서 1번 물었고 노트 · 설명이 없다

할 일과 작업자
  [x] W-001-T01 프로젝트 틀: uv · langgraph · 체크포인터 패키지 · pytest · ruff · pyright — AI만 (claude-opus-5-5)
  [x] W-001-T02 상태 JournalState와 입력 검증 노드 validate — AI만 (claude-opus-5-5)
  [ ] W-001-T03 [P] (사람이 직접) 내 원칙 principles.md와 샘플 가격 CSV 적기 — 기록 없음 (-)
  [x] W-001-T04 가격 붙이기 attach_prices: 5거래일 종가, 읽기 실패 다시 시도 — AI만 (claude-opus-5-5)
  [ ] W-001-T05 (사람이 직접) 등락률 계산 함수와 그 테스트 — 기록 없음 (-)
  [x] W-001-T06 돌아보기 reflect: Reflector 프로토콜 · 가짜 LLM · 구조화된 출력과 한 번 다시 묻기 — AI만 (claude-opus-5-5)
  [x] W-001-T07 사람 확인 interrupt와 저장 save, 일지 DB — AI만 (claude-opus-5-5)
  [x] W-001-T08 SQLite 체크포인터와 journal add · resume CLI — AI만 (claude-opus-5-5)
  [x] W-001-T09 AC-1~6 그래프 테스트를 API 키 없이 통과 — AI만 (claude-opus-5-5)
```
- 작업자 계산은 할 일 문서와 맞다: 끝난 7개 모두 `[한 사람:: claude-opus-5-5]` → AI만, T03 · T05는 아직 기록 없음
- **틀린 곳:** D-001은 카드에 `note`가 있는데 "노트 · 설명이 없다" → 결함 F-001. 그래서 아직 ✅ 아님

## 시험 2회차 (trial-2, F-001 고친 뒤)
```
$ uv run brainware project
🏗 stock-journal
쓰인 개념 2개 · 할 일 12개
자라는 중 1
  📝 앎 StateGraph 노드 함수 타입 (D-001)  🤖 AI만 함
      노트「01-LangGraph 개요 및 아키텍처」가 있다
모르는 것 1
  🌱 물음 노드 다시 시도와 대체 경로 (D-002)  🤖 AI만 함
      부채 카드 D-002에서 1번 물었고 노트 · 설명이 없다
```
- 세 무리로 나뉨 · 노트 연결 반영 · AI만 함은 할 일 문서의 `[한 사람:: claude-opus-5-5]`와 맞음 (끝난 할 일 10개 모두 AI, 사람 할 일 2개 미완) → ✅
