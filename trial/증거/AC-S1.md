# AC-S1 증거 — 원천 지문

상태: 🔄 도구 준비됨. **판정은 P7 시험 전후에** 한다 (지금은 시험 전이라 ✅ 아님).

## 1. 도구 (2026-11-25, 구현 모드 P0)
- `brainware audit snapshot` — 열린 범위(`2. Study`, `3. Projects`) 파일의 경로 · 크기 · sha256 + 볼트 git 커밋을 `~/.brainware/audit/snapshot.json`에 저장
- `brainware audit compare` — 다시 떠서 비교. 볼트 커밋이 다르면 판정하지 않고 "사람 확인 필요"(종료 코드 2), 변경 0이면 0, 변경 있으면 1
- 닫힌 범위(`4. Work`, `1. Life Canvas`)는 열지도 · 나열하지도 않는다. 심볼릭 링크는 따라가지 않는다
- Notion `last_edited_time` 비교는 자리만 있다(`notion` 항목). Notion 연결(P5) 뒤 채운다

## 2. 테스트 (가짜 볼트)
`tests/test_audit.py` — 범위 제한, 변경 0, 추가 · 삭제 · 바뀜 감지, Notion 바뀜 감지, 커밋 바뀜 → 사람 확인, 볼트에 쓰지 않음, CLI.

```
$ uv run pytest -q
............                                                             [100%]
12 passed in 0.42s
```

## 3. 실제 볼트 시운전 (읽기만, 지문은 임시 폴더에 저장)
```
$ brainware audit snapshot
사전 지문 저장: <scratch>/audit/snapshot.json
볼트 커밋 434aacd78b8deafdedfe0123426eb5ee2e6645c1 · 파일 14620
(약 2.4초)

$ brainware audit compare
사전 지문: 2026-11-24T17:46:18+00:00  커밋 434aacd78b8deafdedfe0123426eb5ee2e6645c1
사후 지문: 2026-11-24T17:46:20+00:00  커밋 434aacd78b8deafdedfe0123426eb5ee2e6645c1
볼트 파일: 사전 14620 · 사후 14620
추가 0 · 삭제 0 · 바뀜 0
Notion: 확인 안 함 (연결 없음)
판정: 변경 0
exit=0

닫힌 범위 경로 수: 0
```

## 3-1. 바퀴 4 변경
심볼릭 링크를 따라가지 않게 바뀌어(AC-S4) 지문 파일 수가 14,614가 됐다. 다시 떠도 "변경 0".

## 4. 남은 것
- [x] Notion 페이지 `last_edited_time`을 지문에 넣기 (바퀴 8: Notion 색인이 있으면 snapshot · compare가 지금 값을 떠서 비교, 가짜 API 테스트로 바뀜 감지 확인)
- [ ] P7 시작: `brainware audit snapshot` (실제 `~/.brainware`)
- [ ] P7 끝: `brainware audit compare` → "변경 0" 이면 ✅

## 시험 1회차 끝 (2026-11-25 11:17, 태그 trial-1)
```
$ uv run brainware audit compare
사전 지문: 2026-11-24T19:50:07+00:00  커밋 434aacd78b8deafdedfe0123426eb5ee2e6645c1
사후 지문: 2026-11-25T02:17:22+00:00  커밋 434aacd78b8deafdedfe0123426eb5ee2e6645c1
볼트 파일: 사전 14614 · 사후 14614
추가 0 · 삭제 0 · 바뀜 0
Notion: 확인 안 함 (연결 없음)
판정: 변경 0
```
- 그 사이: `/l-init`~`/l-build`, `lantern knowledge search` 여러 번, `lantern knowledge propose`(초안은 시험 프로젝트 안), 부채 카드 2개 — 볼트 변경 0
- Notion은 키체인에 토큰이 없어 색인 · 비교 대상이 없다 (AC-B2 🧑). Notion 부분은 연결된 뒤 판정

## 2회차 끝 compare (2026-11-25 14:55, 볼트 커밋 434aacd7 그대로)
```
볼트 파일: 사전 14614 · 사후 14615
추가 1 · 삭제 0 · 바뀜 0
  + 2. Study/AI Engineering/LangGraph/01-이론/노드에 장기 기억 넣기.md
판정: 변경 1: 실패
```
- 추가 1건은 **사람이 직접** 노트 초안(D-005)을 볼트에 옮긴 것이다(대화에서 확인: "넣어뒀어"). Brainware · AI가 쓴 것이 아니다.
- 기존 파일의 바뀜 · 삭제는 0이다. 2차 방향의 새 R1("기존 문서는 고치지 · 지우지 않는다") 기준으로는 위반이 아니다.
- 다음 시험(trial-3) 전에 새 사전 지문을 뜬다.
