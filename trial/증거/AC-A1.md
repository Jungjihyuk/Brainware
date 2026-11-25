# AC-A1 — 핵심은 도구 이름을 모른다, 가짜 어댑터만으로 돈다

## 2026-11-25 P9 (구현 모드, 시작 커밋 109d02a)

### 무엇을 바꿨나
- `core/model.py`: 중립 모델 `Doc` · `Debt` · `Task` · `Project` · `Event`, `is_ai`. `core/text.py`: `nfc` · `concept_key` · `loose_key`
- `adapters/`: `obsidian`(노트 → Doc, 분야 = 맨 위 두 폴더) · `notion`(페이지 → Doc) · `lanternspec`(카드 → Debt, 할 일 → Task). `load_graph` · `load_projects` · `registered_projects`는 여기로
- `graph/` · `gaps/` · `review/`는 core 모델만 본다. `DOC_SOURCES` · `SOURCE_NAME` · `area_of` · `card_ref` 없앰 (개념의 `Member`가 `kind` · 표시용 `source` · `area`를 가짐)
- `review.start_for_concept`는 그래프를 받는다 (제목줄은 `graph.docs`에서, 색인을 직접 열지 않음)
- LanternSpec 할 일의 `[시작::]` · `[완료::]` · `[시작 예정::]` · `[마감 예정::]` · `[먼저::]` · `[크기::]`, 카드의 `created` · `last_asked`를 읽는다. 적혀 있지 않으면 None (AC-D3 준비)

### 확인
```
$ uv run pytest -q tests/test_adapters.py
test_core_does_not_know_tool_names      # core · graph · gaps · review: 원천 · 어댑터 · 색인 import 0, 코드의 글자 · 이름에 obsidian/notion/lantern 0 (설명글 · 주석 제외, AST 검사)
test_fake_adapter_runs_whole_core       # 마크다운 할 일 목록 가짜 어댑터 → 개념 합치기 · 🔗 · 프로젝트 보기(📝 · 🌱 · 🤖) · 🌱 부족 표시
test_task_schedule_is_read              # 시각 · 예정일 · 먼저, 없으면 None
test_debt_dates_from_card
$ uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest -q
86 files already formatted / All checks passed! / 0 errors / 189 passed, 1 skipped
```

### 실제 데이터 전후 비교 (git stash로 바꾸기 전 코드와)
- `brainware project` · `today` · `show "Checkpoint"`: **같음**
- `brainware show "노드에 장기 기억 넣기"`: 한 줄만 다름 — 문서 수 0인 원천을 더 적지 않는다
```
< 문서: Obsidian 0 · Notion 0 · LanternSpec 1
> 문서: LanternSpec 1
```

### 덤: 사람이 옮긴 D-005 노트
`brainware index` (읽기만) 뒤 D-005가 볼트의 같은 이름 노트와 **한 점**이 되어 📝 앎이 됐다. 카드의 `note`는 여전히 비어 있다 — 같은 이름이라 합쳐진 것이다. 이름이 다르면 사람이 경로를 적어야 하는 문제는 P14(옮김 알아채기)에서 푼다.
```
🧩 노드에 장기 기억 넣기  (별칭: BaseStore, SqliteStore)
  문서: Obsidian 1 · LanternSpec 1
    - [Obsidian] 2. Study/AI Engineering/LangGraph/01-이론/노드에 장기 기억 넣기.md
    - [LanternSpec] stock-journal:D-005
```

### 검토 (dev-review, 진행 판정) 뒤 고친 것
- 복습 질문의 제목줄: 전에는 Obsidian 노트에서만 가져왔다. 이제 **어느 원천의 문서든** 가져온다(Notion 페이지 포함). 원천을 가리지 않는 것이 이 단계의 뜻이라 그대로 두고 테스트를 더했다(`test_review_rubric_uses_any_document_headings`)
- `Concept.merged`의 뜻: "서로 다른 원천의 문서가 2개 이상". 전에는 "정확히 Obsidian과 Notion 둘"이었다. src에서 쓰는 곳은 없다
- 경계 검사가 `from brainware import adapters` 꼴도 잡게 했다. 쓰지 않는 `_Doc.card`와 `MODEL` 재노출을 지웠다
- **P11에서 알고 쓸 것:** `[시작::]` · `[완료::]`에 날짜만 있으면 시각은 00:00으로 읽힌다. 날짜를 지어내지는 않지만, 속도는 **날짜 단위**로 센다
- 남은 것: AC-A1의 "가짜 어댑터만으로 **상황판**이 돈다"는 상황판이 생기는 P12에서 다시 확인한다 → 지금 🔄
- `uv run pytest -q` → 190 passed, 1 skipped · ruff · pyright 0

## 2026-11-25 P12 — 상황판까지 → ✅
\`tests/test_board.py::test_fake_adapter_drives_board\`: 마크다운 할 일 목록 가짜 어댑터만으로 \`pace.board\` → \`to_dict\` · 글 상황판 · 화면 데이터(\`data_json\`)가 나온다. AST 경계 검사는 \`pace\` · \`events\`까지 본다. 그래서 AC-A1의 "가짜 어댑터만으로 상황판이 돈다"까지 충족 → ✅
