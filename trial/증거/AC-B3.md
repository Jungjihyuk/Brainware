# AC-B3 증거 — 모든 선이 근거를 글로 말한다, 근거 두 가지 이상이면 강한 연결, 👻는 추정

상태: ✅ (2026-11-25, P2)

## 규칙 (정의서 7-2 · 7-3을 따름, 볼트 정의서는 읽기만)
- 근거 다섯 가지: 🔗 직접 링크 · 🗂 같은 묶음(같은 MOC에 걸림, 같은 태그. 40개보다 큰 묶음은 뺌) · 👻 드문 말이 겹침(문서 1% 이하에만 나오는 말이 3개 이상 겹침) · 🛠 함께 쓰임(P6) · 🌀 함께 틀림(P4)
- 세기 = **서로 다른 근거의 가짓수**. 2가지 이상 = 💪 강한 연결. 한 근거가 많아도 강하지 않다
- 👻만 있는 선은 `┊ 👻 추정`으로 표시
- 근거는 종류마다 한 줄 글로: 어느 문서에서 어떤 링크인지, 어떤 MOC · 태그인지, 어떤 말이 겹치는지
- **고친 것**: 정의서 7-2는 "이름이나 별칭이 **똑같을 때만** 합친다, 비슷하면 묻는다"인데 바퀴 8의 합치기 열쇠가 대소문자 · 앞 이모지 · 번호를 지워 너무 넓게 합쳤다 → 똑같은 이름(NFC · 공백만 정리)만 합치고, 비슷한 것은 `similar_pairs` 후보로만 냄. `show`도 똑같지 않으면 "비슷한 개념" 목록만 보여 준다

## 테스트 (`tests/test_graph.py` 11개)
모든 선에 글 근거, 링크 · MOC · 태그 근거, 2가지 = 강한 연결, **한 근거 여러 개는 강하지 않음**, 👻만 = 추정, 흔한 말은 잇지 않음, 큰 묶음 무시, 글 출력, 없는 · 비슷한 이름, 볼트에서 CLI까지(닫힌 범위 누출 0).

## 실제 볼트 (`brainware show`)
```
$ brainware show "📌 00-LangGraph-MOC" --limit 6
🧩 📌 00-LangGraph-MOC
  문서: Obsidian 1 · Notion 0
    - [Obsidian] 2. Study/AI Engineering/LangGraph/📌 00-LangGraph-MOC.md
이어진 것 12개 (강한 연결 2 · 추정 1)
  💪 강한 연결 · 근거 3가지  01-LangGraph 개요 및 아키텍처
      🔗 직접 링크 2개: 「📌 00-LangGraph-MOC」에서 [[01-LangGraph 개요 및 아키텍처]] · 「01-LangGraph 개요 및 아키텍처」에서 [[📌 00-LangGraph-MOC]]
      🗂 같은 묶음 3개: 태그 #study/ai · 태그 #study/langgraph · 태그 #ai/agent
      👻 드문 말이 겹침: dag, 루프와, human-in-the-loop, persistence
  💪 강한 연결 · 근거 2가지  01-Langchain 개요
      🗂 같은 묶음: MOC「📌 00-Langchain-MOC」
      👻 드문 말이 겹침: production, stateful, human-in-the-loop, persistence
  ─ 근거 1가지  🎼 AI Agent Orchestration MOC
      🔗 직접 링크 2개: 「📌 00-LangGraph-MOC」에서 [[🎼 AI Agent Orchestration MOC]] · 「🎼 AI Agent Orchestration MOC」에서 [[📌 00-LangGraph-MOC]]
  ─ 근거 1가지  📌 00-Langchain-MOC
      🔗 직접 링크 2개: 「📌 00-LangGraph-MOC」에서 [[📌 00-Langchain-MOC]] · 「📌 00-Langchain-MOC」에서 [[📌 00-LangGraph-MOC]]
  ─ 근거 1가지  01-Langhchain 개요(시각화)
      🗂 같은 묶음: MOC「📌 00-Langchain-MOC」
  ─ 근거 1가지  01-langchain 기본 사용법
      🗂 같은 묶음: MOC「📌 00-Langchain-MOC」
  … 그 밖에 6개

$ brainware show "Loop Engineering" --limit 5
🧩 Loop Engineering
  문서: Obsidian 1 · Notion 0
    - [Obsidian] 2. Study/AI Agent Orchestration/Agent/Loop Engineering.md
이어진 것 67개 (강한 연결 10 · 추정 32)
  💪 강한 연결 · 근거 3가지  01-LangGraph 개요 및 아키텍처
      🔗 직접 링크: 「01-LangGraph 개요 및 아키텍처」에서 [[Loop Engineering]]
      🗂 같은 묶음: MOC「📌 00-LangGraph-MOC」
      👻 드문 말이 겹침: dag, 승인을, 루프가, 루프를
  💪 강한 연결 · 근거 3가지  이재규(Ouroboros) 빌더밋 - 하네스, 에이전트에게 건네는 계약서
      🔗 직접 링크: 「Loop Engineering」에서 [[이재규(Ouroboros) 빌더밋 - 하네스, 에이전트에게 건네는 계약서]]
      🗂 같은 묶음: MOC「🤖 AI Engineering MOC」
      👻 드문 말이 겹침: 개선한다, contract, effect, side, 하네스는 외 2개
  💪 강한 연결 · 근거 3가지  🎼 AI Agent Orchestration MOC
      🔗 직접 링크: 「🎼 AI Agent Orchestration MOC」에서 [[Loop Engineering]]
      🗂 같은 묶음: MOC「📌 00-LangGraph-MOC」
      👻 드문 말이 겹침: effect, 실행과, 하네스를, side
  💪 강한 연결 · 근거 2가지  ADR-002 이해 표시와 자율 루프, AI 회고 기록
      🔗 직접 링크: 「ADR-002 이해 표시와 자율 루프, AI 회고 기록」에서 [[Loop Engineering]]
      👻 드문 말이 겹침: 루프는, 승인을, 루프를, 실패한
  💪 강한 연결 · 근거 2가지  ADR-003 구현과 검증의 분리
      🔗 직접 링크: 「ADR-003 구현과 검증의 분리」에서 [[Loop Engineering]]
      👻 드문 말이 겹침: 루브릭, oracle, diff
  … 그 밖에 62개

$ brainware show langgraph
「langgraph」와 똑같은 이름은 없다. 비슷한 개념:
  - 📌 00-LangGraph-MOC
  - 01-LangGraph 개요 및 아키텍처
```

전체 지도:
```
개념 786 · 선 8514 · 강한 연결 974 · 추정(👻만) 4759
근거 없는 선 0
  드문 말이 겹침: 4759
  같은 묶음: 2413
  같은 묶음 + 드문 말이 겹침: 429
  직접 링크: 368
  같은 묶음 + 드문 말이 겹침 + 직접 링크: 235
  드문 말이 겹침 + 직접 링크: 203
  같은 묶음 + 직접 링크: 107
모든 개념 show 출력 안 닫힌 범위 글자 0
```

## 알아 둔 것 (AC-B4 판정 때 볼 것)
- 👻 겹치는 말에 한국어 조사가 붙은 말(예: "루프와")이 섞인다. 형태소 분석 없이 낱말을 자르기 때문. 판정 결과가 나쁘면 고칠 후보
- MOC가 링크하지만 열린 범위에 없는 노트(예: "02-State 관리와 Reducer")는 선이 생기지 않는다 → P3의 🕳 빈 개념 후보

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
43 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
128 passed, 1 skipped in 8.39s
```
