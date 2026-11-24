# AC-C6 증거 — C1~C5의 복습이 하나의 기록에, 동시에 켜져도 깨지지 않음

상태: 🧑 (2026-11-25). **동시 쓰기는 확인 끝.** "C1~C5의 복습이 모두 남는다"는 사람이 각 앱에서 복습한 뒤 `brainware log --by-surface`로 확인한다.

## 장치
- 모든 앱(Claude Code · Codex · Claude Desktop · 로컬 화면 · 터미널)이 같은 `~/.brainware/reviews.jsonl`에 쓴다
- `store.append_record`: 파일 잠금(`fcntl.flock`) 안에서 지금까지 줄을 읽고 → 순서 확인 → 한 줄 붙임 → fsync
- 줄마다 `surface`(`mcp:<앱 이름>` · `web` · `cli`)
- `brainware log --by-surface`: 앱별 복습 수와 한 기록의 위치

## 테스트 (`tests/test_concurrency.py`)
- 프로세스 6개(앱 6개처럼)가 동시에 질문 25개씩 → 판정 → 일부 AI 채점: **줄 326개 모두 JSON으로 읽힘, 잃은 줄 0**, 질문마다 판정 하나 · 판정이 질문보다 뒤, 여섯 앱이 모두 한 기록에
- `log --by-surface` 출력

정말 섞여서 썼는지 (같은 테스트를 따로 세 번):
```
걸린 시간 0.18초 · 줄 326개 · 이웃한 두 줄의 앱이 다른 곳 272/325 (0이면 차례로 썼다, 크면 섞여 썼다)
걸린 시간 0.18초 · 줄 326개 · 이웃한 두 줄의 앱이 다른 곳 301/325 (0이면 차례로 썼다, 크면 섞여 썼다)
걸린 시간 0.18초 · 줄 326개 · 이웃한 두 줄의 앱이 다른 곳 269/325 (0이면 차례로 썼다, 크면 섞여 썼다)
```
→ 이웃한 줄의 8할 넘게 앱이 바뀐다 = 실제로 동시에 끼어들며 썼는데도 깨지지 않았다.

## 실제 기록 (지금)
```
$ brainware log --by-surface
복습 0번 · 한 기록: ~/.brainware/reviews.jsonl
```
(아직 사람이 한 복습이 없다 — C1 · C2 · C3 · C4 · C5가 🧑)

## 사람이 할 일
C1~C5에서 복습을 하나씩 한 뒤 `brainware log --by-surface` → 앱 이름 다섯 가지가 나오면 ✅

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
65 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
179 passed, 1 skipped in 12.64s
```
