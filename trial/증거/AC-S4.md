# AC-S4 증거 — 닫힌 범위(`4. Work` · `1. Life Canvas`)는 어디에도 나오지 않는다

상태: ✅ (2026-11-25 바퀴 14에서 마침. 바퀴 4 P0에서 시작). 볼트 읽기 관문과 지문은 끝. **색인(P2) · 화면 · MCP 도구(P1)** 가 생기면 같은 검사(`tests/leak.py`)를 그 출력에 붙이고 실제 색인 0건을 확인해야 ✅.

## 이번에 찾아 고친 구멍
- `allow`에 `2. Study/../4. Work`를 쓰면 첫 글자 비교만 해서 **닫힌 폴더로 들어갈 수 있었다** → `..` · 절대 경로 · `.` 금지
- 닫힌 범위 비교가 대소문자를 가렸다 (`4. work`) → casefold
- 열린 범위 안의 심볼릭 링크 파일이 닫힌 범위를 가리킬 수 있었다 → 링크는 따라가지도 내지도 않고, 읽을 때도 링크를 푼 실제 위치를 다시 확인
- 지문 파일에 `deny` 목록(닫힌 폴더 이름)이 글자로 남았다 → 범위 설정은 해시(`scope_id`)로만 남김

## 장치 (`src/brainware/sources/readonly.py`의 `Scope`)
- 볼트를 읽는 코드는 모두 `Scope.iter_files()` · `Scope.read_bytes()`를 거친다
- 열린 범위와 닫힌 범위가 겹치는 설정은 시작할 때 거부(`ScopeError`, CLI 종료 코드 3)
- 걸을 때 닫힌 폴더는 들어가지도 나열하지도 않는다

## 테스트 (`tests/test_scope.py` 22개, 도우미 `tests/leak.py`)
- 가짜 볼트(닫힌 폴더에 비밀 글자, 열린 범위에 닫힌 범위를 가리키는 링크 3개) → 걷기 결과는 열린 파일 2개뿐
- 안전하지 않은 범위 8가지 거부, 설정 파일 · `VaultConfig`도 거부
- 닫힌 · 범위 밖 · 링크 우회 경로 8가지 읽기 거부
- `os.scandir`를 가로채 닫힌 폴더를 나열하지 않음
- 지문 · 저장된 지문 · CLI 출력에 닫힌 범위 글자 0
```
$ uv run pytest -q
66 passed in 0.19s
```

## 실제 볼트 (읽기만, 지문은 임시 폴더)
```
$ brainware audit snapshot
볼트 커밋 434aacd78b8deafdedfe0123426eb5ee2e6645c1 · 파일 14614
$ brainware audit compare
판정: 변경 0
$ grep -ci "4\. Work\|1\. Life Canvas" snapshot.json compare-output
0
0
$ 지문 안 최상위 폴더
{'2. Study': 14410, '3. Projects': 204}
$ 열린 범위의 심볼릭 링크 수 (따라가지 않음)
6
```
(바퀴 1의 14,620개에서 심볼릭 링크 6개가 빠진 수)

## 바퀴 7: 실제 색인
`~/.brainware/index/obsidian.json`(822개 노트)에서 닫힌 범위 글자 0건. 색인 테스트에도 `find_leaks` 적용.

## 남은 것
- [x] P2 색인 출력 · 실제 색인에서 닫힌 범위 0건
- [x] P1 MCP 도구 응답 · 로컬 화면 응답에 `find_leaks` 적용 (바퀴 14: `tests/test_mcp.py::test_no_denied_and_no_token_in_responses` — 도구 응답 전체, `tests/test_self_review.py::test_screen_responses_have_no_denied_or_token` — 화면 복습 API. 닫힌 폴더의 노트가 열린 노트를 링크해도 · 열린 노트가 닫힌 노트를 링크해도 0건)
