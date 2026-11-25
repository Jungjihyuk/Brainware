# AC-T7 — 시험 중 Brainware 코드를 고치지 않았다

## 시험 1회차 (태그 trial-1 = 3a71907), 2026-11-25 11:17
```
$ git diff trial-1 -- src tests pyproject.toml | wc -l
0
```
시험 중 바뀐 것은 `trial/` · `PLAN.md` · `.claude/settings.json`(볼트 Edit/Write 막기)뿐. 결함 F-001 · F-002는 적기만 했다.
P8에서 고친 뒤 새 태그로 다시 판정한다.
