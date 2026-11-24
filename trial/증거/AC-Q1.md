# AC-Q1 증거 — 품질 명령

구현 모드의 매 바퀴 끝에 다시 돌린다 (8장 규칙 6). 가장 최근 결과:

## 2026-11-25 (P0, 커밋 전)
```
$ uv run ruff format --check .
11 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
12 passed in 0.42s
```
pyright는 `strict` 모드.
