# AC-T4 — 부채가 볼트 · Notion 문서와 근거 있는 선으로 이어지나

## 2026-11-25 (태그 trial-1) — 판정 불가, 결함 F-002
부채 카드 2개(D-001 StateGraph 노드 함수 타입 · D-002 노드 다시 시도와 대체 경로)가 생긴 뒤:
```
$ uv run brainware show "StateGraph 노드 함수 타입"
「StateGraph 노드 함수 타입」 개념이 없다.
$ uv run brainware show "노드 다시 시도와 대체 경로"
「노드 다시 시도와 대체 경로」 개념이 없다.
$ uv run brainware show "RetryPolicy"
「RetryPolicy」 개념이 없다.
```
- Brainware의 지도는 볼트 · Notion 문서만 점으로 올린다. 부채 카드는 `today`의 🌱 · 🤖 신호로만 쓰이고, 이름이 볼트 개념과 똑같을 때만 이어진다
- LanternSpec은 D-001에 볼트 노트 `2. Study/AI Engineering/LangGraph/01-이론/01-LangGraph 개요 및 아키텍처.md`를 연결했지만 Brainware가 이 `note`를 읽지 않는다 (F-001)
- → `trial/결함.md` F-002. P8에서 고친 뒤 다시 판정

## 2026-11-25 시험 2회차 (태그 trial-2, F-001 · F-002 고친 뒤)
```
$ uv run brainware show "StateGraph 노드 함수 타입"
  ─ 근거 1가지  01-LangGraph 개요 및 아키텍처
      🔗 직접 링크: 부채 카드 D-001의 노트 「01-LangGraph 개요 및 아키텍처」
$ uv run brainware show "노드 다시 시도와 대체 경로"
  (볼트 · Notion 문서와 이어진 선 없음 — 볼트에 RetryPolicy · error_handler 노트가 없다. 그래서 🌱)
```
- 볼트 문서와 근거 있는 선으로 이어진 부채: **1 / 2** (D-001). 기준은 4개 이상 → 부채가 더 쌓여야 판정 가능 (AC-T3)

## 2026-11-25 W-003 · W-004 뒤 (trial-2)
```
$ uv run brainware project
자라는 중 3
  📝 앎 StateGraph 노드 함수 타입 (D-001)  — 노트「01-LangGraph 개요 및 아키텍처」
  📝 앎 채팅 모델의 구조화된 출력 (D-003) — 노트「Tool Calling 지원 모델과 미지원 모델의 차이점」
  📝 앎 체크포인트 되돌아가기 (D-004)    — 노트「01-LangGraph 개요 및 아키텍처」
모르는 것 1
  🌱 물음 노드 다시 시도와 대체 경로 (D-002)
$ uv run brainware show "채팅 모델의 구조화된 출력"
  ─ 근거 1가지  Tool Calling 지원 모델과 미지원 모델의 차이점
      🔗 직접 링크: 부채 카드 D-003의 노트 「Tool Calling 지원 모델과 미지원 모델의 차이점」
$ uv run brainware show "체크포인트 되돌아가기"
  ─ 근거 1가지  01-LangGraph 개요 및 아키텍처
      🔗 직접 링크: 부채 카드 D-004의 노트 「01-LangGraph 개요 및 아키텍처」
```
- 볼트 문서와 근거 있는 선: **3 / 4** (D-001 · D-003 · D-004). 기준 4개 이상까지 하나 더
- 노트는 LanternSpec `/l-learn` 순서대로 `lantern knowledge search`에서 찾은 것을 카드에 이었다 (볼트는 읽기만)

## 2026-11-25 W-005 뒤 (trial-2) — 3 / 5
- 볼트 노트와 🔗: D-001 · D-003 · D-004. D-002 · D-005는 볼트에 맞는 노트가 없다 (`lantern knowledge search`로 찾지 못함) → LanternSpec이 노트 **초안**을 시험 프로젝트 안에 만들었다 (`docs/📒 부채/노트 초안/노드 다시 시도와 대체 경로.md` · `노드에 장기 기억 넣기.md`, `propose_only`)
- 기준 4개까지 하나 모자람. 🧑 사람이 초안 하나 이상을 볼트에 옮기고(`2. Study/…`) 카드 `note`에 그 경로를 적으면 → `brainware index` 뒤 🔗로 이어진다. 루프는 볼트에 쓰지 않는다 (R1)
