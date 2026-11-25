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
