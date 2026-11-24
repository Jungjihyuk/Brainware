# AC-B2 증거 — Notion 읽기 전용 색인, Obsidian과 같은 개념 합치기

상태: 🧑 (2026-11-25). 코드와 가짜 API 테스트는 끝. **실제 Notion 확인에는 사람이 할 일이 있다** (8장: 토큰이 키체인에 없으면 가짜 응답 테스트까지만).

## 사람이 할 일
1. Notion에서 Brainware 전용 통합을 만든다. 권한은 **콘텐츠 읽기만** (업데이트 · 삽입 · 댓글 끔)
2. 색인할 페이지에 그 통합을 연결한다
3. 터미널에서 직접 토큰을 키체인에 넣는다 (값을 AI에게 주지 않는다. `-w`를 끝에 두면 값을 물어본다):
   ```
   security add-generic-password -s brainware-notion -a brainware -w
   ```
4. 그다음 루프가 `brainware notion` → 문서 수, 합쳐진 개념 예를 기록한다

## 장치
- `src/brainware/sources/notion.py`: `POST /v1/search`(페이지만) · `GET /v1/blocks/{id}/children`(하위 블록 깊이 3)만 쓴다. 모두 읽기 전용 관문(`notion_http`)을 거친다. 초당 약 3번으로 늦춘다
- 제목 · 별칭(`aliases` · `alias` · `별칭` 속성) · 태그 · 제목줄 · 페이지 언급 · 하위 페이지 · 낱말을 뽑는다
- `src/brainware/index/notion.py`: `last_edited_time`이 같으면 내용을 다시 읽지 않는다. 보관 · 휴지통 페이지는 뺀다. 기록은 `~/.brainware/index/notion.json`
- `src/brainware/graph/concepts.py`: 제목 · 별칭이 **똑같으면**(NFC · 공백만 정리) 한 점. 비슷한 것(대소문자 · 앞 이모지 · 번호 · 구분자만 다름)은 합치지 않고 "같은 개념인가요?" 후보로만 (바퀴 9에서 정의서 7-2에 맞춰 고침)
- **AC-S1 연결**: Notion 색인이 있으면 `audit snapshot/compare`가 색인한 페이지의 지금 `last_edited_time`을 떠서 비교한다

## 테스트 (`tests/test_notion.py` 15개, 가짜 API `tests/fake_notion.py`)
가짜 API는 GET · POST 말고 다른 요청이 오면 실패하고, 넘기기(2개씩)를 흉내 낸다.
- 색인: 3쪽(보관 1쪽 뺌), 요청은 GET과 `POST /v1/search`뿐, 하위 블록 · 언급 · 하위 페이지 · 별칭 속성
- 두 번째 색인: 고친 1쪽만 블록을 다시 읽음, 사라진 쪽 셈
- 요청 늦추기, 색인 기록에 토큰 없음
- 비슷한 이름 4쌍은 합치지 않고 후보로만, 똑같은 이름(공백 · NFD 차이)은 합침
- **합치기**: Obsidian 별칭 `체크포인트` ↔ Notion 제목 `체크포인트`, Obsidian 제목 `HITL` ↔ Notion 별칭 `HITL` → 두 점이 합쳐짐
- CLI: 토큰 없음 → 🧑 안내 · 종료 코드 5, 가짜 API로 2회 색인(2회째 다시 읽음 0)
- 원천 지문: 누가 Notion 페이지를 고치면 `audit compare`가 "Notion: 바뀜 1 · 변경 1: 실패"

## 실제 실행
```
$ security find-generic-password -s brainware-notion   # 값은 읽지 않고 있는지만
exit=44 (없음)
$ brainware notion
🧑 키체인에 Notion 토큰이 없다 (서비스 이름 brainware-notion). 읽기 전용 통합을 만들고 사람이 직접 넣는다.
exit=5
```

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
39 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
117 passed, 1 skipped in 8.43s
```
