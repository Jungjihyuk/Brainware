# AC-S6 증거 — 토큰이 로그 · 색인 · 화면 · 도구 응답에 없다

상태: ✅ (2026-11-25 바퀴 14에서 마침). 바퀴 6 뒤에 생긴 출력 경로도 모두 가짜 토큰 검사에 넣음:
- Notion 색인 기록: `tests/test_notion.py::test_no_token_in_notion_index` · CLI 출력
- MCP 도구 응답 전체: `tests/test_mcp.py::test_no_denied_and_no_token_in_responses`
- 로컬 화면 복습 API 응답 · 복습 기록(답에 토큰을 넣어도 가려짐): `tests/test_self_review.py::test_screen_responses_have_no_denied_or_token`
- 실제 Notion 토큰으로 도는 것은 AC-B2(🧑)와 함께 확인

## 장치 (`src/brainware/secret.py`)
- 토큰은 `Secret`으로만 다룬다: `str` · `repr` · f-string · `%` · `format` → `<가림>`, `json.dumps` · `pickle` → 오류
- 값을 꺼내는 곳은 Notion 관문 헤더 한 곳(`reveal`)
- 키체인은 `security find-generic-password -s brainware-notion -w`로 **읽기만**. 실패 시 오류 내용은 버린다
- Notion 요청 실패는 `NotionError`로 바꾸며 메시지를 가리고 원래 예외(헤더를 품을 수 있음)를 잇지 않는다(`from None`)
- 출력하는 곳마다 `redact`: 기록 폴더 쓰기(`store.save_record`) · 로컬 화면 응답 · 로그 필터 · CLI 오류 메시지

## 테스트 (`tests/test_token_leak.py`)
가짜 토큰 `ntn_FAKE_TOKEN_…_DO_NOT_LEAK`를 키체인에서 읽은 것처럼 넣고:
- 글자 변환 6가지 · JSON · pickle
- 키체인 없음 · `security` 없음 · 오류 출력에 토큰이 섞인 경우
- 헤더를 그대로 오류에 싣는 Notion 전송 실패 → 추적 출력 전체에 토큰 없음
- **전체 쓸기**: CLI snapshot · compare · 거부, 기록 쓰기(토큰을 일부러 넣음), 로그(이름 있는 로거), 로컬 화면 응답 4가지(주소에 토큰을 넣은 요청 포함), Notion 오류 출력 → 표준 출력 · 오류 · 로그 · 기록 폴더 전체 · 응답 헤더와 본문을 모아 검색 **0건**, 가린 흔적은 있음
- 볼트 문서 안에 토큰과 같은 글자가 있어도 기록에 남지 않음

```
$ uv run pytest tests/test_token_leak.py -q
7 passed in 0.59s
```

실제 키체인은 이번 바퀴에서 읽지 않았다 (Notion 연결은 P5, 🧑 통합 만들기 필요).

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
28 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
94 passed, 1 skipped in 8.38s
```
