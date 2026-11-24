# AC-S3 증거 — 기록 폴더가 지식 저장소 안이면 시작 거부

상태: ✅ (2026-11-25, P0)

## 장치
- `config.start(home, vault_override)` — 모든 화면(CLI · 앞으로의 MCP · 로컬 화면)의 시작점. **아무 일도 하기 전에** 확인한다
- 지식 저장소 = 설정의 볼트 + `--vault`로 준 볼트 + `config.toml`의 `[knowledge] roots`
- 거부하는 경우: 기록 폴더가 저장소 자체 · 그 안 · 그것을 품은 폴더. 심볼릭 링크는 풀고, macOS처럼 대소문자를 가리지 않는 경우와 하드 링크는 글자(casefold) + inode 비교로 잡는다
- `store.save_record`도 쓰기 직전에 다시 확인한다 (이중)
- 앞으로 MCP · 로컬 화면을 만들 때도 `start()`로 시작해야 한다 (P1에서 테스트 추가)

## 테스트 (`tests/test_home_safety.py`, 16개 + `test_audit.py`의 2개)
안 · 깊은 안 · 닫힌 범위 안 · 심볼릭 링크 · 대소문자 변형 · `..` 우회 · 저장소를 품은 폴더 · 설정 파일의 볼트 · 추가 저장소 · `BRAINWARE_HOME` 환경 변수 · CLI `--vault` → 모두 거부. 이름만 비슷한 옆 폴더는 허용.
CLI는 거부할 때 지문을 뜨지 않고(호출 0회) 기록 폴더도 만들지 않는다.

```
$ uv run pytest -q
44 passed in 0.16s
```

## 실제 볼트 경로로 확인 (읽기만, 아무것도 만들지 않음)
```
$ brainware --home "/Users/jihyeok/Documents/life/MY_BRAIN/2. Study/.bw-test" audit snapshot --vault /Users/jihyeok/Documents/life/MY_BRAIN
거부: 기록 폴더 /Users/jihyeok/Documents/life/MY_BRAIN/2. Study/.bw-test 가 지식 저장소 /Users/jihyeok/Documents/life/MY_BRAIN 안에 있어 시작하지 않는다
exit=3
$ brainware --home "/Users/jihyeok/documents/LIFE/my_brain/3. Projects/.bw-test" audit snapshot --vault /Users/jihyeok/Documents/life/MY_BRAIN
거부: 기록 폴더 /Users/jihyeok/documents/LIFE/my_brain/3. Projects/.bw-test 가 지식 저장소 /Users/jihyeok/Documents/life/MY_BRAIN 안에 있어 시작하지 않는다
exit=3
$ brainware --home "/Users/jihyeok/Documents/life" audit snapshot --vault /Users/jihyeok/Documents/life/MY_BRAIN
거부: 기록 폴더 /Users/jihyeok/Documents/life 가 지식 저장소 /Users/jihyeok/Documents/life/MY_BRAIN 를 품고 있어 시작하지 않는다
exit=3

$ ls -d (위 세 기록 폴더)
ls: /Users/jihyeok/Documents/life/audit: No such file or directory
ls: /Users/jihyeok/Documents/life/MY_BRAIN/2. Study/.bw-test: No such file or directory
ls: /Users/jihyeok/Documents/life/MY_BRAIN/3. Projects/.bw-test: No such file or directory
$ git -C MY_BRAIN status --porcelain | wc -l
0
```
