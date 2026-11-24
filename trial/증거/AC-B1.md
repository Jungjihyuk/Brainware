# AC-B1 증거 — 볼트 열린 범위 색인, 두 번째는 바뀐 파일만

상태: ✅ (2026-11-25, P2 시작)

## 장치
- `src/brainware/sources/obsidian.py`: 노트에서 제목 · 별칭 · 태그(속성 + 본문) · 링크(위키 · 속성 안 위키 · 마크다운) · 제목줄 · 낱말(코드 블록 뺌)을 뽑는다. 속성(YAML)은 글자 · 목록만 읽는 작은 해석기 (의존성 없음)
- `src/brainware/index/__init__.py`: 파일마다 (크기, 고친 시각 ns)가 같으면 **읽지 않는다**. 다르면 읽고, 내용 해시가 같으면 지난 분석을 쓴다. 기록은 `~/.brainware/index/obsidian.json` (`store`를 거침)
- 색인 대상: 열린 범위의 `.md`, 숨은 폴더 제외 (볼트 `2. Study` 안의 `.venv` 13,722개 파일이 빠짐)
- `Scope.stat` 추가: 범위 검사 후 크기 · 시각만 본다
- 이번에 찾아 고친 것: macOS 파일 이름이 한글을 **풀어 쓴 꼴(NFD)** 이라 경로 420개가 링크(NFC)와 맞지 않을 뻔했다 → 노트 경로 · 제목 · 본문을 NFC로 바꿈 (읽을 때는 실제 경로를 쓴다)

## 테스트 (`tests/test_index.py`)
해석(속성 · 링크 4가지 · 태그 · 코드 블록 · 제목줄), 첫 색인은 노트만, **두 번째 색인 읽기 0회**(`Scope.read_bytes` 가로채기), 바뀐 · 새 · 지운 · 시각만 바뀐 파일, 기록에 닫힌 범위 · `.venv` 없음, CLI, NFD 파일 이름.

## 실제 볼트 (`~/.brainware/config.toml` → 볼트, 읽기만)
```
$ brainware index   # 1회째 (NFC 고친 뒤 새로)
Obsidian 색인: 문서 822 · 다시 읽음 822 · 그대로 0 · 사라짐 0
real 0.96
$ brainware index   # 2회째
Obsidian 색인: 문서 822 · 다시 읽음 0 · 그대로 822 · 사라짐 0
real 0.53
```
- 색인 기록 크기 3881811 바이트, 최상위: `2. Study` 654 · `3. Projects` 168
- 색인 기록 안 닫힌 범위 글자: 0
- 노트 안 NFD 제목 · 경로: 0
- 위키 링크 1,702개 중 색인 안 노트 제목과 바로 맞는 것 1,107개 (나머지는 첨부 · 없는 노트 · 닫힌 범위 등. 별칭 · 경로 맞추기는 P2 연결 계산에서)
- `LangGraph`가 경로에 있는 노트 2개, 본문에 있는 노트 65개 (계획서 1장의 "67개"는 본문 기준과 가깝다)
- 볼트 커밋 그대로, `git status` 변경 0

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
32 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
102 passed, 1 skipped in 8.41s
```
