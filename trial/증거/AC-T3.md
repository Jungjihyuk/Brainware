# AC-T3 — 실제로 겪은 기술적 어려움이 이해 부채로 5개 이상

```
$ lantern debt list        (trial/stock-journal, 2026-11-25)
🤔 되물음 D-001 StateGraph 노드 함수 타입  [ai] × 2
🌱 처음 D-002 노드 다시 시도와 대체 경로  [ai] × 1
🌱 처음 D-003 채팅 모델의 구조화된 출력  [ai] × 1
🌱 처음 D-004 체크포인트 되돌아가기  [ai] × 1
🌱 처음 D-005 노드에 장기 기억 넣기  [ai] × 1
```

| 카드 | 할 일 | 실제로 막힌 것 (오류 · 현상) |
|---|---|---|
| D-001 | W-001-T01 · T04 | pyright: `add_node`가 노드 함수를 거부 (`not assignable to StateNode[NodeInputT, None]`) — 첫 인자 이름이 `state`가 아니어서. `error_handler(state, error)`도 타입에 없음 |
| D-002 | W-001-T04 | RetryPolicy는 마지막 실패에서 그래프를 멈춘다 → "실패해도 가격 없음으로 계속"(AC-3)을 위해 `error_handler`를 찾아 시험 |
| D-003 | W-003-T03 | 가짜 채팅 모델에 `with_structured_output` → `NotImplementedError`; 기본 구현은 `bind_tools`가 필요하고 `method=`를 주면 거절 |
| D-004 | W-004-T01 | `get_state_history`의 `checkpoint_id` 앞 8자가 모두 `1f1e88e9` (시간 순 UUID) → 짧은 id가 쓸모없음 |
| D-005 | W-005-T02 | `store: BaseStore \| None` 주석이면 store가 안 들어옴(주석 글자로 판단), `SqliteStore`에 보통 연결 → `cannot start a transaction within a transaction` |

- 모두 그 할 일의 `기록.md` "결정 · 실패한 시도"와 카드의 "어디서 나왔나"에 이어져 있다. 지어낸 것 없음
- 작업 W-002(주간 요약)에서는 막힌 것이 없어 카드를 만들지 않았다
→ **5개 ✅**
