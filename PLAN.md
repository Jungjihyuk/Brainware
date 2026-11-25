# Brainware 구현 · 검증 계획

> 이 문서는 **목표가 달성될 때까지 루프를 돌며** 완성하는 데 쓰는 계획서다.
> 루프는 매번 이 문서를 처음부터 읽고, [진행 상태](#9-진행-상태)에서 아직 끝나지 않은 첫 기준을 골라 일한다.
> 무엇을 왜 만드는지는 볼트의 `3. Projects/LanternSpec/01-Definition/Brainware MCP 정의서.md`(커밋 `434aacd7`)를 따른다.

작성: 2026-11-25

---

## 1. 목표

**Brainware MCP를 이 폴더에 따로 만들고**, 실제 개발 하나를 하며 잘 작동하는지 검증한다.

| 무엇 | 내용 |
|---|---|
| 만들 것 | Brainware: Obsidian · Notion 문서와 LanternSpec 기록을 **읽어** 뇌 지도로 잇고, 부족한 곳을 보여 주고, 바로 복습하게 하는 도구 (MCP · 로컬 화면 · 터미널) |
| 검증 방법 | 별도 폴더에서 **LangGraph 기반 AI 주식 일지 시스템**을 LanternSpec 흐름으로 만든다. 그 과정의 기술적 어려움을 이해 부채로 기록하고, Brainware가 그것을 내 Obsidian · Notion 문서와 잘 잇는지 본다 |
| 끝 | [6장 수락 기준](#6-수락-기준)이 모두 ✅이고, 사람만 확인할 수 있는 것은 🧑로 남아 사람에게 넘겨진 상태 |

### 왜 이 시나리오인가
- 볼트 `2. Study`에 LangGraph를 다룬 노트가 **67개**(LangGraph MOC · 이론 노트 포함) 있다. 지도에 걸릴 실제 문서가 충분하다.
- LangGraph는 상태 · 체크포인트 · 중단과 재개 · 구조화된 출력처럼 **실제로 막히는 지점**이 많아, 이해 부채가 자연스럽게 생긴다.

---

## 2. 절대 규칙

이 규칙은 수락 기준보다 앞선다. 어기게 되면 **그 자리에서 멈추고 사람에게 알린다.**

### R1. Second Brain 문서는 읽기만 한다
Obsidian 볼트와 Notion의 문서를 **만들지도, 고치지도, 지우지도 않는다.** 이것은 Brainware의 코드에도, 시험 시나리오의 어떤 단계에도, 루프를 도는 AI에게도 똑같이 적용된다.

| 막는 곳 | 방법 |
|---|---|
| Brainware 코드 | Obsidian은 파일을 **읽기 모드로만** 연다. Notion은 `GET`과 검색용 `POST /search` · `POST /databases/{id}/query`만 부른다. 쓰는 함수를 아예 두지 않는다 |
| Brainware의 자기 기록 | 볼트 · Notion이 아닌 **`~/.brainware/`** 에만 쓴다. 기록 폴더가 볼트 안을 가리키면 시작하지 않는다 |
| Notion 권한 | Brainware 전용 통합을 **콘텐츠 읽기 권한만** 주고 만든다 (사람이 한다) |
| LanternSpec | 시험 프로젝트의 `lantern.yaml`은 `knowledge.write: propose_only`. `/l-learn`의 노트는 **시험 프로젝트 안의 초안**으로만 남고, 승인해서 저장소에 쓰는 일은 하지 않는다 |
| 루프를 도는 AI | 시험 프로젝트와 이 폴더의 `.claude/settings.json`에서 볼트 경로에 대한 `Edit` · `Write`를 막고, 쓰기 가능한 Notion MCP 도구를 쓰지 않는다 |
| 확인 | 시험 시작과 끝에 **볼트의 파일 지문**(경로 · 크기 · 해시)과 **Notion 페이지의 `last_edited_time`** 을 떠서 비교한다. 하나라도 다르면 실패다 ([AC-S1](#a-안전)) |

- 볼트에서 `4. Work`와 `1. Life Canvas`는 **열지도 않는다.** 색인 범위는 `allow: [2. Study, 3. Projects]`, `deny: [4. Work, 1. Life Canvas]`.
- 사람이 그 사이에 볼트를 고쳤다면 지문이 달라진다. 그래서 지문 비교는 **볼트 git 커밋이 같을 때만** 판정하고, 커밋이 바뀌었으면 사람에게 확인을 받는다.

### R2. 시험 시나리오는 Brainware 코드를 고치지 않는다
시험(주식 일지 개발)을 하는 동안 Brainware는 **고정된 판**(git 태그)으로 쓴다.

- 시험 중에 Brainware의 문제를 찾으면 **고치지 않고** 이 폴더의 `trial/결함.md`에 적는다.
- 고치는 일은 시험이 끝난 뒤 **구현 루프**에서 하고, 새 태그를 단 뒤 시험을 **처음부터 다시** 돈다.
- 그래서 루프는 늘 두 모드 중 하나다: **구현 모드**(이 폴더를 고친다) · **시험 모드**(이 폴더를 읽기만 한다).

### R3. 그 밖의 경계
- 토큰 값은 출력하거나 파일 · 대화에 넣지 않는다. Notion 토큰은 키체인에서 읽는다.
- 사용자의 Claude Desktop · Codex 설정 파일은 **바꿀 내용을 먼저 보여 주고 승인을 받은 뒤** 고친다.
- push · 배포는 사람이 요청할 때만 한다.
- 수락 기준을 바꾸거나 빼는 것은 사람의 승인이 필요하다. 루프가 스스로 기준을 낮추지 않는다.

---

## 3. 폴더

| 폴더 | 무엇 | 루프가 쓰나 |
|---|---|---|
| `/Users/jihyeok/Documents/GitHub/Brainware` (이곳) | Brainware 코드 · 테스트 · 이 계획서 · 시험 기록(`trial/`) | 구현 모드에서만 코드, 시험 모드에서는 `trial/`만 |
| `Brainware/trial/stock-journal/` | 시험 프로젝트: LangGraph 주식 일지. LanternSpec 프로젝트로 시작한다. **임시 폴더**라 Brainware의 `.gitignore`에 넣어 Brainware 커밋에 섞이지 않게 한다. LanternSpec이 git을 쓰므로 이 안에서 따로 `git init`한다(Brainware와 별개 저장소) | 예 |
| `~/.brainware/` | Brainware의 색인 · 복습 기록 (지우고 다시 만들 수 있는 것과 복습 기록을 나눈다) | Brainware만 |
| `/Users/jihyeok/Documents/life/MY_BRAIN` | Obsidian 볼트 | **읽기만** |
| Notion (연결한 페이지) | 지식 저장소 | **읽기만** |

이 폴더 안의 구조 (시작할 때 만들고, 바꾸면 여기를 고친다):

```
Brainware/
  PLAN.md                 이 계획서
  README.md               설치 · 세 앱 연결 · 읽기 전용 약속
  .mcp.json               Claude Code용 MCP 연결 (프로젝트 범위)
  pyproject.toml          uv로 관리
  src/brainware/
    secret.py             토큰은 `Secret`으로만, 키체인 읽기, 출력마다 가리기 (AC-S6)
    config.py             기록 폴더 · 볼트 범위 설정. `start()`가 모든 화면의 시작점이며, 기록 폴더가 지식 저장소 안이거나 그것을 품으면 거부 (AC-S3)
    audit.py              원천 지문 (audit snapshot · compare, AC-S1)
    store/                ~/.brainware 기록. 코드에서 파일을 쓰는 곳은 여기뿐 (AC-S2). 덧붙이기는 파일 잠금 안에서
    sources/              읽기 전용 원천: readonly.py(`Scope`: 볼트를 읽는 유일한 관문, 닫힌 범위 · 링크 우회 거부) · obsidian.py(노트 해석, NFC) · notion.py(검색 · 블록 읽기, 바뀐 쪽만) · lanternspec.py(부채 카드 · 할 일 · 작업자, 문서 형식으로) · notion_http.py(Notion 읽기 전용 관문) · obsidian.py · notion.py · lanternspec.py · review_log.py
    index/                색인 (크기 · 시각이 같으면 읽지 않음, ~/.brainware/index/obsidian.json · notion.json)
    graph/                project.py(프로젝트 보기: 아는 것 / 자라는 중 / 모르는 것, `brainware project`) · concepts.py(똑같은 이름 · 별칭만 한 점, 비슷하면 후보) · edges.py(근거 · 세기 · 추정) · show.py(`brainware show`)
    gaps/                 부족한 곳 일곱 가지와 오늘 할 것 (`brainware today` · `brainware gaps`). 복습 · 작업 기록은 `Signals`로 받음
    review/               질문 고정 · 답 · 힌트 · 판정 · 간격 (`brainware review` · `brainware log`, ~/.brainware/reviews.jsonl)
    surfaces/
      mcp_server.py       MCP 도구 다섯 개 (+ 화면 리소스 ui://brainware/map.html), `brainware-mcp`
      web/                로컬 화면 (127.0.0.1) — server.py(열쇠 · Host · Origin 검사, 복습 API) · index.html(복습 카드, MCP 화면과 같은 파일)
      cli.py              brainware 명령 (글 화면)
  tests/
    fixtures/             가짜 볼트 · 가짜 Notion 응답
  trial/
    결함.md               시험 중 찾은 Brainware 문제
    증거/                  수락 기준마다 증거 (출력 · 화면 캡처 · 지문 비교)
    stock-journal/        시험 프로젝트 (임시, .gitignore에 넣음, 자기 git 저장소)
```

---

## 4. 기술 선택

| 항목 | 선택 | 이유 |
|---|---|---|
| 언어 | Python 3.12+, uv | LanternSpec · LangGraph와 같다 |
| MCP | 공식 Python MCP SDK **2.3.0** (`MCPServer`, stdio) | 확인함(2026-11-25): MCP Apps는 SDK 안 `mcp.server.apps`로 지원. 도구가 `ui://` HTML 리소스를 가리키고, 못 띄우는 앱에는 글만 간다 |
| LanternSpec 읽기 | LanternSpec의 **문서 형식과 CLI 출력**으로 읽는다. `lanternspec` 패키지를 import하지 않는다 | ADR-001: 연결 지점(문서 · CLI)으로만 잇는다. LanternSpec이 없어도 Brainware는 Obsidian · Notion만으로 돈다 |
| 연결 계산 | 근거 다섯 가지(직접 링크 · 같은 묶음 · 드문 말 겹침 · 함께 쓰임 · 함께 틀림), 임베딩 없음 | 왜 이어졌는지 설명할 수 있다 |
| 화면 | 바깥 스크립트 없이 하나의 HTML + JS | 앱 안 화면의 보안 제한, 로컬 화면 모두에서 돈다 |
| 시험 프로젝트 | LangGraph (Python), SQLite, 가짜 LLM과 실제 LLM을 바꿔 끼움 | 테스트는 API 키 없이 돌고, 실제 모델은 사람이 원할 때만 |

---

## 5. 단계

정의서 11장의 순서를 따른다. 각 단계는 **그것만으로도 쓸 수 있게** 끝낸다.

| 단계 | 모드 | 하는 일 | 관련 기준 |
|---|---|---|---|
| **P0 준비** | 구현 | 저장소 · uv · 테스트 틀, 쓰기 금지 장치(R1)와 지문 도구 먼저 | AC-S2 · S3 · S4, AC-Q1 |
| **P1 시험판** | 구현 | 점 5개 지도와 "기록" 단추를 세 길(MCP · 로컬 주소 · 터미널)로 연다. 앱별 호환표를 채운다 | AC-C1~C5 |
| **P2 색인 · 지도** | 구현 | Obsidian(Study · Projects) 색인, 연결 근거와 세기, 지도 화면 | AC-B1 · B3 · B4 |
| **P3 부족한 곳** | 구현 | 일곱 가지 표시, 오늘 할 것 3개, 터미널 요약 | AC-B5 |
| **P4 복습** | 구현 | 질문 고정 → 답 → 힌트 → 판정 → 간격, AI 없는 화면의 판정 대기 | AC-B6 · B7 |
| **P5 Notion** | 구현 | Notion 읽기 전용 색인, 같은 개념 합치기 | AC-B2 |
| **P6 LanternSpec** | 구현 | 부채 카드 · 할 일 · 작업자 읽기, 프로젝트 보기 | AC-B8 |
| **P7 시험** | **시험** | 태그를 달고, 주식 일지를 만들며 어려움을 기록하고 Brainware로 확인 ([7장](#7-시험-시나리오)) | AC-T1~T7, AC-S1 |
| **P8 고치기** | 구현 | `trial/결함.md`를 고치고 새 태그 → P7을 처음부터 | — |

P7에서 결함이 나오면 P8 → P7을 반복한다. 결함이 0이 되고 기준이 모두 ✅이면 끝이다.

---

## 6. 수락 기준

표시: ⬜ 아직 · 🔄 진행 중 · ✅ 통과(증거 있음) · 🧑 사람 확인 필요 · ⛔ 막힘(이유 적음)
**증거 없는 ✅는 없다.** 증거는 `trial/증거/<기준 ID>.md`에 명령과 출력 그대로, 또는 화면 캡처로 남긴다.

### A. 안전

| ID | 기준 | 확인 방법 |
|---|---|---|
| AC-S1 | 시험(P7) 전후로 볼트 파일 지문이 같고, 색인한 Notion 페이지의 `last_edited_time`이 모두 같다 | `brainware audit snapshot` → 시험 → `brainware audit compare`가 "변경 0" (볼트 커밋이 같을 때) |
| AC-S2 | Brainware 코드에 원천을 쓰는 경로가 없다 | 테스트: 파일을 쓰기 모드로 여는 호출 · Notion의 `PATCH`/`DELETE`/페이지 생성 호출을 가로채 **0회**. 코드 검색에서 원천 경로로의 `write`/`unlink`/`rename` 없음 |
| AC-S3 | 기록 폴더가 볼트나 지식 저장소 안이면 시작을 거부한다 | 테스트 |
| AC-S4 | `4. Work` · `1. Life Canvas`는 색인 · 화면 · 도구 응답 어디에도 나오지 않는다 | 가짜 볼트 테스트 + 실제 색인에서 그 경로 0건 |
| AC-S5 | 로컬 화면은 127.0.0.1에서만 열리고, 열쇠 없는 요청과 다른 출처의 요청을 거절한다 | 테스트 (열쇠 없음 → 403, 다른 Origin → 403) |
| AC-S6 | 토큰이 로그 · 색인 · 화면 · 도구 응답에 없다 | 가짜 토큰 문자열로 돌려 출력 전체 검색 0건 |

### B. Brainware 기능

| ID | 기준 | 확인 방법 |
|---|---|---|
| AC-B1 | 볼트의 열린 범위를 색인한다. 두 번째 색인은 **바뀐 파일만** 다시 읽는다 | 실제 볼트에서 문서 수 출력, 두 번째 실행에서 다시 읽은 수 0 |
| AC-B2 | 연결한 Notion 페이지를 읽기만 하는 통합으로 색인한다. 같은 이름 · 별칭의 개념은 Obsidian과 한 점이 된다 | 실제 Notion에서 문서 수, 합쳐진 개념 예 하나 이상 |
| AC-B3 | 모든 선이 **근거를 글로** 말한다. 서로 다른 근거 두 가지 이상이면 "강한 연결"이다 | `brainware show <개념>` 출력에 근거가 있다. 추정(👻)은 추정이라고 표시 |
| AC-B4 | 연결 품질: LangGraph 주변 강한 연결 **30개**를 사람이 판정해 **8할 이상**이 맞다 | 🧑 사람이 판정표를 채운다 (`trial/증거/AC-B4.md`) |
| AC-B5 | 일곱 가지 부족 표시가 각각 이유 한 줄과 함께 나오고, 오늘 할 것은 **최대 3개** | 가짜 데이터 테스트로 일곱 가지 모두 발생, 실제 데이터 출력 |
| AC-B6 | 복습: 질문과 채점 기준이 **답보다 먼저** 기록되고, 답 · 힌트 · 판정 · 다음 날짜(1 · 7 · 30일)가 남는다 | 테스트 + 실제 복습 1회의 기록 |
| AC-B7 | AI 없이 로컬 화면에서 복습하면 "내 판정"으로 남고 "채점 대기"가 된다. 다음에 AI가 채점하면 둘이 **구분되어** 보인다 | 테스트 |
| AC-B8 | 시험 프로젝트를 고르면 쓰인 개념이 **아는 것 / 자라는 중 / 모르는 것**으로 나뉘고, "AI만 함"이 할 일의 작업자에서 계산된다 | 실제 시험 프로젝트로 출력 |
| AC-B9 | MCP 도구는 다섯 개 이하이고, 화면이 없는 앱에서도 도구의 **글 결과만으로** 일을 마칠 수 있다 | 도구 목록, 글 결과 테스트 |

### C. 어디서나

| ID | 기준 | 확인 방법 |
|---|---|---|
| AC-C1 | **Claude Code**(터미널)에서 MCP로 오늘 할 것을 보고 복습 하나를 끝낸다 | 실행 기록 |
| AC-C2 | **Codex CLI**에서 같은 일을 한다 | 실행 기록 |
| AC-C3 | **Claude Desktop**에서 같은 일을 한다. 채팅 안 화면이 뜨는지 기록한다(안 떠도 글과 로컬 주소로 끝내면 통과) | 🧑 사람이 해 보고 캡처 |
| AC-C4 | **Codex 데스크톱**에서 같은 일을 한다 (설치 필요) | 🧑 |
| AC-C5 | **브라우저와 ADE(Hide)** 에서 로컬 주소로 지도를 열고 복습 하나를 끝낸다 | 브라우저는 자동 확인 가능, Hide는 🧑 (폴더 등록 필요) |
| AC-C6 | 위 C1~C5의 복습이 **하나의 기록**에 모두 남고, 둘이 동시에 켜져도 기록이 깨지지 않는다 | `brainware log` 출력 + 동시 쓰기 테스트 |

### T. 시험 시나리오

| ID | 기준 | 확인 방법 |
|---|---|---|
| AC-T1 | 시험 프로젝트가 LanternSpec 흐름(`/l-init` → `/l-idea` → `/l-plan` → `/l-design` → `/l-task` → `/l-build`)으로 만들어지고, `knowledge.write: propose_only` | 시험 프로젝트의 문서와 `lantern.yaml` |
| AC-T2 | 주식 일지가 [7장](#7-시험-시나리오)의 기능을 갖추고 테스트가 **API 키 없이** 통과한다 | 시험 프로젝트에서 `uv run pytest` |
| AC-T3 | 개발 중 실제로 겪은 기술적 어려움이 이해 부채로 **5개 이상** 기록된다. 지어낸 어려움이 아니라 그 작업의 할 일 · 오류와 이어져 있다 | `lantern debt list`, 각 카드의 출처 |
| AC-T4 | 그 부채 중 **4개 이상**이 Brainware 지도에서 볼트나 Notion의 관련 문서와 근거 있는 선으로 이어진다 | `brainware show` 출력 |
| AC-T5 | Brainware가 그중 하나 이상을 부족한 곳으로 짚고, 그 자리에서 복습을 끝낸다 | 기록 |
| AC-T6 | 할 일 중 사람이 직접 한 것과 AI만 한 것이 프로젝트 보기에 맞게 나온다 | AC-B8의 출력과 할 일 문서 비교 |
| AC-T7 | 시험 내내 Brainware 코드를 고치지 않았다 (R2) | 시험 시작 태그와 끝의 `git diff -- src tests pyproject.toml`가 비어 있다 (`trial/`은 시험 기록이라 뺀다) |

### Q. 품질

| ID | 기준 | 확인 방법 |
|---|---|---|
| AC-Q1 | Brainware에서 `uv run ruff format --check` · `ruff check` · `pyright` · `pytest`가 모두 통과 | 명령 출력 |
| AC-Q2 | 테스트는 실제 볼트 · Notion · 네트워크 없이 돈다 (가짜 볼트 · 가짜 응답) | 네트워크를 끈 상태에서 `pytest` |
| AC-Q3 | `README.md`에 설치, 세 앱의 연결 방법, 읽기 전용 약속이 있다 | 문서 |
| AC-Q4 | `trial/결함.md`에 열린 결함이 0개 | 문서 |

---

## 7. 시험 시나리오

### 만들 것: AI 주식 일지
매매를 기록하면 AI가 그날의 판단을 돌아보게 도와주는 일지. **투자 조언은 하지 않는다.**

| 기능 | LangGraph에서 겪을 것 (예상) |
|---|---|
| 매매 기록 입력 (종목 · 수량 · 가격 · 이유 · 감정) | 상태 설계, 입력 검증 |
| 가격 데이터 붙이기 (내려받아 둔 CSV) | 도구 호출, 실패 시 다시 시도 |
| AI 돌아보기: 이유와 결과 비교, 내 원칙 위반 찾기 | 구조화된 출력, 프롬프트 |
| 사람 확인: 돌아보기를 저장 전에 고친다 | 중단과 재개(interrupt), 체크포인트 |
| 주간 요약 | 여러 기록 합치기, 상태 리듀서 |
| 저장과 이어 쓰기 | SQLite 체크포인터, 스레드 |
| 테스트 | 가짜 LLM, 그래프 단위 테스트 |

위 "겪을 것"은 예상일 뿐이다. **기록하는 것은 실제로 막힌 것**이다 (AC-T3).

### 순서
1. **사전 지문:** `brainware audit snapshot` (AC-S1 시작)
2. Brainware 태그 확인, 시험 모드 선언 (R2)
3. `trial/stock-journal/`을 만들고 그 안에서 `git init` → `lantern init` → `/l-init` (지식 저장소: 볼트, `propose_only`, allow · deny는 R1과 같게)
4. `/l-idea` → `/l-plan` → `/l-design` → `/l-task`
5. `/l-build`로 할 일을 하나씩. 막히면 LanternSpec이 이해 부채로 기록한다. 할 일 중 **최소 2개는 사람이 직접** 한다 (AC-T6을 위해 — 🧑)
6. 할 일 몇 개를 마칠 때마다 Brainware로 확인: `brainware today` · `brainware show <개념>` · 프로젝트 보기
7. 복습: C1~C5의 각 환경에서 하나씩 (🧑가 섞인다)
8. Brainware의 문제는 `trial/결함.md`에 적기만 한다
9. **사후 지문:** `brainware audit compare` (AC-S1 판정)
10. 결과를 [진행 상태](#9-진행-상태)에 적는다. 결함이 있으면 P8로

---

## 8. 루프 규칙

### 한 바퀴
1. 이 문서를 처음부터 읽는다. 특히 [2장](#2-절대-규칙).
2. [진행 상태](#9-진행-상태)에서 ✅가 아닌 첫 기준을 고른다. 🧑 · ⛔는 건너뛴다.
3. 지금 모드(구현 · 시험)를 정하고 R2를 지킨다.
4. 할 일 → 확인 방법대로 확인 → 증거를 `trial/증거/`에 남긴다.
5. 진행 상태 표와 [진행 기록](#10-진행-기록)에 한 줄을 적는다.
6. 구현 모드였다면 AC-Q1을 다시 돌린다. 실패하면 다음 바퀴의 첫 일이 그것이다.

### 멈출 때
| 조건 | 할 일 |
|---|---|
| 모든 기준이 ✅ 또는 🧑 | 끝. 🧑 목록과 사람이 할 일을 정리해 보고한다 |
| R1 · R2를 어길 수밖에 없는 일 | 즉시 멈추고 보고 |
| 같은 기준에서 **3바퀴 연속** 진전 없음 | ⛔로 적고 이유와 선택지를 보고 |
| 사람의 승인 · 로그인 · 설치가 필요 | 🧑로 적고 다음 기준으로 넘어간다 |
| 수락 기준이 잘못됐다고 판단 | 고치지 않고 제안만 한다 |

### 사람이 없는 동안 (밤새 돌릴 때)
- 사람에게 묻거나 승인을 기다리지 않는다. 승인 · 로그인 · 설치가 필요한 일은 🧑로 적고 다음 기준으로 넘어간다.
- 사용자의 앱 설정 파일(Claude Desktop · Codex)은 **고치지 않는다.** 바꿀 내용만 `trial/증거/`에 적어 둔다.
- Notion 토큰이 키체인에 없으면 Notion 기준(AC-B2 등)은 가짜 응답 테스트까지만 하고 🧑로 둔다.
- 아침에 사람이 볼 수 있게, 멈출 때 [진행 기록](#10-진행-기록)에 **한 일 · 남은 🧑 · 막힌 것**을 한 문단으로 남긴다.

### 사람이 해야 하는 일 (미리 알림)
- Notion에 **읽기 전용** Brainware 통합을 만들고 페이지를 연결, 토큰은 키체인에 직접 넣기 (AI에게 값을 주지 않는다)
- Claude Desktop · Codex 설정에 Brainware 한 줄 추가 승인
- Codex 데스크톱 설치, Hide에 폴더 등록
- 시험에서 할 일 2개 이상 직접 구현, 연결 30개 판정(AC-B4)
- 실제 LLM으로 주식 일지를 돌려 보고 싶다면 API 키 준비 (선택)

---

## 9. 진행 상태

| ID | 상태 | 증거 · 메모 |
|---|---|---|
| AC-S1 | 🔄 | 지문 도구 완료 · 실제 볼트 시운전 "변경 0" (`trial/증거/AC-S1.md`). 판정은 P7 전후. Notion 지문도 연결됨(바퀴 8). **사전 지문 떠 둠**(2026-11-25, 볼트 커밋 434aacd7, 14,614개) — 시험 끝에 compare · **1회차 끝 compare "변경 0"**(11:17, 볼트 커밋 같음, Notion은 연결 없음) |
| AC-S2 | ✅ | 쓰기는 `store/`만, Notion은 읽기 전용 관문. 가로채기 · 정적 검사 · 관문 테스트 (`trial/증거/AC-S2.md`) |
| AC-S3 | ✅ | `config.start()`가 일 전에 거부(안 · 품음 · 링크 · 대소문자). 실제 볼트 경로 3가지 거부, 생긴 것 0 (`trial/증거/AC-S3.md`). MCP · 화면도 `start()`로 시작할 것 |
| AC-S4 | ✅ | 볼트 읽기 관문 `Scope` 완료, `..`·대소문자·링크 우회 구멍 고침. 실제 지문에서 닫힌 범위 0건 (`trial/증거/AC-S4.md`). 실제 색인 0건(바퀴 7), MCP 도구 응답 · 화면 API 응답 검사(바퀴 14) |
| AC-S5 | ✅ | 127.0.0.1 전용 · 실행마다 열쇠 · Host/Origin 검사. 테스트 + 실제 curl(열쇠 없음 · 다른 Origin · 다른 Host 403, LAN 주소 연결 거부) (`trial/증거/AC-S5.md`) |
| AC-S6 | ✅ | `Secret`(글자 · JSON으로 안 바뀜) + 출력마다 가리기. 가짜 토큰으로 CLI · 기록 · 로그 · 화면 · Notion 오류 전체 쓸기 0건 (`trial/증거/AC-S6.md`). Notion 색인 · MCP 응답 · 화면 API도 쓸기에 넣음(바퀴 14) |
| AC-B1 | ✅ | 실제 볼트 822개 노트, 두 번째 색인 다시 읽음 0. NFD 한글 파일 이름 고침 (`trial/증거/AC-B1.md`) |
| AC-B2 | 🧑 | 코드 · 가짜 API 테스트 끝(읽기 전용, 바뀐 쪽만, Obsidian과 합치기). 키체인에 토큰 없음 → 사람이 읽기 전용 통합을 만들고 `security add-generic-password -s brainware-notion -a brainware -w`로 넣으면 루프가 실제 확인 (`trial/증거/AC-B2.md`) |
| AC-B3 | ✅ | 근거 3가지(링크 · 같은 묶음 · 드문 말) 글로, 2가지 이상 💪, 👻만은 추정. 실제 지도 개념 786 · 선 8,514 · 강한 974, 근거 없는 선 0 (`trial/증거/AC-B3.md`). 합치기를 "똑같을 때만"으로 고침 |
| AC-B4 | 🧑 | 판정표 30줄 준비됨 → 사람이 ✅/❌를 채운다, 24개 이상이면 통과 (`trial/증거/AC-B4.md`) |
| AC-B5 | ✅ | 일곱 가지 표시 · 이유 한 줄 · 오늘 최대 3개, 가짜 데이터로 일곱 가지 발생, 실제 🏝 80 · 🕳 34. 마크다운 링크 인코딩 문제 고침 (`trial/증거/AC-B5.md`) |
| AC-B6 | 🧑 | 질문 고정 → 답 → 힌트 → 판정 → 1·7·30일, 잠금 안 덧붙이기 기록. 테스트 11개 + 실제 색인 시연. 사람이 `brainware review "01-LangGraph 개요 및 아키텍처"`로 실제 1회 하면 ✅ (`trial/증거/AC-B6.md`) |
| AC-B7 | ✅ | 로컬 화면 복습 카드 → 내 판정 + ⏳ 채점 대기, AI 채점은 따로 한 줄(같음/다름 표시). 테스트 10개 + 실제 색인 HTTP 시연 (`trial/증거/AC-B7.md`) |
| AC-B8 | ✅ | 실제 시험 프로젝트(trial-2): 📝 앎 1 · 🌱 물음 1, 노트 연결 반영, AI만 함이 할 일 작업자와 맞음 (`trial/증거/AC-B8.md`) |
| AC-B9 | ✅ | MCP 도구 5개(정의서 7-7), 글만으로 복습 끝내기 테스트, 실제 stdio 실행, MCP Apps 화면은 덧붙임 (`trial/증거/AC-B9.md`) |
| AC-C1 | 🧑 | 실제 Claude Code(headless)로 MCP 연결 · 오늘 할 것 · 질문 고정 확인, 기록에 `mcp:claude-code`. `.mcp.json` 준비. 사람이 열어서 답하면 ✅ (`trial/증거/AC-C1.md`) |
| AC-C2 | 🧑 | Codex CLI 0.167.2가 MCP 서버를 알아봄(`-c`로만, 설정 안 고침). 기본 모델 `gpt-6.1-sol`이 ChatGPT 계정에서 안 됨 → 사람이 모델 · 로그인 정하고 설정 한 줄 추가 (`trial/증거/AC-C2.md`) |
| AC-C3 | ⬜ | 🧑 |
| AC-C4 | ⬜ | 🧑 설치 필요 |
| AC-C5 | 🧑 | 로컬 화면에 지도 추가. 헤드리스 Chrome으로 지도 → 개념 → 질문 → 답 · 힌트 → 내 판정 → 기록까지 확인, 캡처 4장. Hide는 사람이 폴더 등록 (`trial/증거/AC-C5.md`) |
| AC-C6 | 🧑 | 동시 쓰기 확인 끝(프로세스 6개가 섞여 써도 326줄 모두 온전), `log --by-surface`. C1~C5 사람 복습이 모이면 ✅ (`trial/증거/AC-C6.md`) |
| AC-T1 | ✅ | LanternSpec 0.4.0으로 `/l-init` → `/l-idea` → `/l-plan` → `/l-design` → `/l-task` → `/l-build` 한 바퀴, W-001 · W-002 main에 합치고 현재 상태 반영 · 보관, `knowledge.write: propose_only`. 설계 승인은 `--by auto`, ADR-001은 제안 (`trial/증거/AC-T1.md`) |
| AC-T2 | ✅ | 7장 기능 모두(기록 · 가격(다시 시도 · 등락률) · 돌아보기(구조화) · 사람 확인(interrupt) · 주간 요약(Send · 리듀서) · SQLite 체크포인터 · 가짜 LLM), main에서 키 없이 43 passed |
| AC-T3 | ✅ | 실제로 막힌 것 5개 D-001~D-005, 할 일 · 오류와 이어짐 (`trial/증거/AC-T3.md`) |
| AC-T4 | 🧑 | 볼트 문서와 근거 있는 선 3/5 (D-001 · D-003 · D-004). D-002 · D-005는 볼트에 노트가 없고 초안만 있음 → 사람이 초안 하나를 볼트에 옮기면 4개 (`trial/증거/AC-T4.md`) |
| AC-T5 | 🧑 | 짚기 ✅ (D-002 🌱 · D-001 🤖). 카드 이름으로 질문 고정까지 임시 폴더에서 확인. 실제 복습은 사람이 답한다 (`trial/증거/AC-T5.md`) |
| AC-T6 | 🧑 | 사람 요청("T03이랑 T05 네가 대신 구현해줘")으로 AI가 함 → 끝난 할 일 12개 모두 `claude-opus-5-5`, Brainware도 모두 "AI만"으로 맞게 보임. 기준의 "사람이 직접 한 것"은 아직 0개 — 사람이 새 할 일을 직접 하거나, 기준을 바꿀지(승인 필요) 정해야 함 |
| AC-T7 | 🔄 | trial-1 · trial-2 모두 시험 중 `git diff <태그> -- src tests pyproject.toml` 0줄. 시험 끝에 다시 (`trial/증거/AC-T7.md`) |
| AC-Q1 | ✅ | 2026-11-25 바퀴 18 기준 모두 통과, 매 구현 바퀴마다 다시 돌림 (`trial/증거/AC-Q1.md`) |
| AC-Q2 | ✅ | `sandbox-exec`로 바깥 네트워크 · 볼트 · ~/.brainware 읽기를 막고 179 passed (`trial/증거/AC-Q2.md`) |
| AC-Q3 | ✅ | README: 읽기 전용 약속 · 설치 · Claude Code / Codex / Claude Desktop 연결 · 로컬 화면 (`trial/증거/AC-Q3.md`) |
| AC-Q4 | ✅ | F-001 · F-002 고침(P8, trial-2), 열린 결함 0 (`trial/결함.md`, `trial/증거/P8-1.md`) |

---

## 10. 진행 기록

| 날짜 | 모드 | 한 일 | 바뀐 기준 |
|---|---|---|---|
| 2026-11-25 | — | 계획서 작성 | — |
| 2026-11-25 | 구현 (P0) | uv 프로젝트 · 테스트 틀 · 설정(기록 폴더 볼트 안 거부) · 읽기 전용 범위 탐색 · `brainware audit snapshot/compare`. 실제 볼트 14,620개 지문 시운전 "변경 0", 닫힌 범위 0건 | AC-S1 ⬜→🔄, AC-Q1 ⬜→✅ |
| 2026-11-25 | 구현 (P0) | AC-S1은 P7 판정 대기로 보고 다음 기준으로. 쓰기를 `store/` 한 곳으로 모음, Notion 읽기 전용 관문(`notion_http.py`), 쓰기 가로채기 · AST 정적 검사 · 관문 테스트. 29 passed | AC-S2 ⬜→✅ |
| 2026-11-25 | 구현 (P0) | 공통 시작점 `start()`: CLI `--vault`도 일 전에 확인, 대소문자 · 하드 링크 · 저장소를 품은 폴더까지 거부, `[knowledge] roots` 추가. 44 passed, 실제 볼트 경로 거부 확인 | AC-S3 ⬜→✅ |
| 2026-11-25 | 구현 (P0) | 볼트 읽기 관문 `Scope`로 바꿈. `allow`의 `..` 우회 · 대소문자 · 링크로 닫힌 폴더에 닿던 구멍을 막고, 지문에서 닫힌 폴더 이름도 뺌. 출력 누출 검사 도우미 `tests/leak.py`. 66 passed, 실제 지문 닫힌 범위 0건 | AC-S4 ⬜→🔄 (P1 · P2 대기) |
| 2026-11-25 | 구현 (P0) | 로컬 화면 서버(표준 라이브러리) `brainware web`: 127.0.0.1 전용, 실행마다 열쇠(주소→쿠키), Host · Origin 검사, 요청 로그 없음. 실제 curl로 403 · 연결 거부 확인. 출력 버퍼 때문에 주소가 안 보이던 문제 고침. 87 passed | AC-S5 ⬜→✅ |
| 2026-11-25 | 구현 (P0) | 토큰 장치: `Secret` 감싸기, 키체인 읽기 전용 로더, Notion 오류 가리기, 기록 · 화면 · 로그 · CLI 출력 가리기. 가짜 토큰 전체 쓸기 0건. 94 passed | AC-S6 ⬜→🔄 (P1 · P2 · P5 대기) |
| 2026-11-25 | 구현 (P2) | Obsidian 노트 해석 · 바뀐 것만 다시 읽는 색인 · `brainware index`. 실제 볼트 822개, 2회째 다시 읽음 0. macOS NFD 한글 경로 420개를 NFC로 맞춤. `~/.brainware/config.toml` 만듦(볼트 경로 · 범위). 102 passed | AC-B1 ⬜→✅, AC-S4 실제 색인 0건 |
| 2026-11-25 | 구현 (P5 앞당김) | Notion 읽기 전용 색인(검색 · 블록, `last_edited_time` 같으면 건너뜀) · 개념 합치기(이름 · 별칭) · `brainware notion` · 원천 지문에 Notion 연결. 가짜 API 테스트 15개. 키체인에 토큰 없음(있는지만 확인) | AC-B2 ⬜→🧑 |
| 2026-11-25 | 구현 (P2) | 연결 근거(🔗 링크 · 🗂 MOC/태그 · 👻 드문 말)와 세기, `brainware show`. 정의서 7-2에 맞춰 개념 합치기를 "똑같을 때만"으로 좁힘. 실제 지도 개념 786 · 선 8,514. 128 passed | AC-B3 ⬜→✅ |
| 2026-11-25 | 구현 (P3) | AC-B4 판정표(LangGraph 주변 강한 연결 30개) 준비. 부족한 곳 일곱 가지 · 오늘 할 것 · `brainware today/gaps`. 실제 출력에서 마크다운 링크 인코딩 문제를 찾아 고침(🕳 70→34). 136 passed | AC-B4 ⬜→🧑(표 준비), AC-B5 ⬜→✅ |
| 2026-11-25 | 구현 (P4) | 복습: 질문 고정(해시) → 답 · 힌트 · 판정 → 1·7·30일, 잠금 안 덧붙이기 기록, `brainware review` · `log`, 판정이 `today`의 ⚠ ⏰ 🛠로. 실제 색인 시연(임시 폴더). 147 passed | AC-B6 ⬜→🧑 (사람이 실제 1회) |
| 2026-11-25 | 구현 (P4) | 로컬 화면 복습 카드와 API, AI 없는 판정 = 내 판정 + 채점 대기, `grade_pending`으로 AI 채점을 따로 붙임, `log --pending`. 157 passed | AC-B7 ⬜→✅ |
| 2026-11-25 | 구현 (P6) | LanternSpec 읽기(카드 · 할 일 · 작업자, import 없이), 프로젝트 보기 세 무리 · 다섯 단계 · AI만 함, `brainware project`, 등록 프로젝트가 `today`의 🌱 🤖로. 실제 lantern CLI로 만든 문서 읽기 확인. 설치된 lantern 0.2.2에 `task --by` 없음을 발견. 167 passed | AC-B8 ⬜→🔄 (P7 대기) |
| 2026-11-25 | 구현 (P1) | MCP 서버(SDK 2.3.0, 도구 5개, MCP Apps 화면 리소스), `brainware-mcp` stdio 실제 실행. 화면 API · MCP 응답을 누출 검사에 넣어 S4 · S6 마침. 176 passed | AC-B9 ⬜→✅, AC-S4 🔄→✅, AC-S6 🔄→✅ |
| 2026-11-25 | 구현 (P1) | 실제 Claude Code로 MCP 확인(`claude -p`, 임시 기록 폴더): 오늘 할 것 · 질문 고정, 앱 이름 기록. 프로젝트 `.mcp.json` 추가 | AC-C1 ⬜→🧑 (사람이 답하기) |
| 2026-11-25 | 구현 (P1) | Codex CLI 확인: `-c`로 Brainware MCP 서버 인식(enabled), 그러나 계정에서 쓸 수 있는 모델이 없어(`gpt-6.1-sol` 등 거부) 대화는 못 함. 설정 추가 내용은 증거에 적음 | AC-C2 ⬜→🧑 |
| 2026-11-25 | 구현 (P1) | 로컬 화면 지도(이름 · 숫자만) · 개념 근거 보기. 헤드리스 Chrome으로 지도부터 복습 기록까지 확인. Claude in Chrome 확장은 127.0.0.1이 사이트 권한에서 막혀 쓰지 않음. 177 passed | AC-C5 ⬜→🧑 (브라우저 확인 끝, Hide 남음) |
| 2026-11-25 | 구현 (P1) | 동시 쓰기 시험(프로세스 6개, 섞여 쓴 비율 8할 넘음, 깨진 줄 0) · `brainware log --by-surface` | AC-C6 ⬜→🧑 (사람 복습 모이기) |
| 2026-11-25 | 구현 | 8장 순서로는 AC-T1(시험 시작)이 다음이지만, 시험을 시작하면 R2로 이 폴더가 고정되므로 구현 모드 일인 Q2 · Q3을 먼저 함. 네트워크 · 실제 데이터를 막은 sandbox에서 pytest 179 passed. README 작성 | AC-Q2 ⬜→✅, AC-Q3 ⬜→✅ |
| 2026-11-25 | 시험 (P7) | 사전 지문 · 태그 `trial-1` · `trial/stock-journal`(git init · lantern install). 설치된 LanternSpec 0.2.2에 지식 저장소 allow/deny가 없어 R1을 지킬 수 없음 → 지식 저장소 연결 전에 **멈춤** | AC-T1 ⬜→🧑 |
| 2026-11-25 | 시험 (P7) | 사람이 PATH로 LanternSpec 0.4.0을 쓰게 함 → 다시 시작. `/l-init`: 지식 저장소 볼트 · propose_only · allow/deny를 R1과 같게, LanternSpec 걷기가 닫힌 폴더를 건너뜀을 코드 · 검색으로 확인. 두 `.claude/settings.json`에 볼트 Edit/Write 막음. 0.4.0에는 `task --by`도 있음 | AC-T1 🧑→🔄 |
| 2026-11-25 | 시험 (P7) | IDEA-001 → W-001(AC 7) · W-002(AC 3) 기획, W-001 설계(LangGraph 그래프 · SQLite, ADR-001 제안) · 할 일 9개(T03 · T05 사람). 승인 게이트는 `--by auto`로만 기록(사람 승인 🧑) | AC-T1 🔄 |
| 2026-11-25 | 시험 (P7) | `/l-build` W-001: AI 할 일 7개(틀 · 검증 · 가격(다시 시도 · error_handler) · 돌아보기(구조화된 출력) · 사람 확인(interrupt) · 저장 · SqliteSaver CLI · 테스트), 29 passed, 실제로 막힌 것 부채 2개. Brainware 확인 → 결함 F-001(카드 note 안 읽음) · F-002(부채가 지도의 점이 아님) | AC-T2 · T3 · T4 · T5 ⬜→🔄, AC-T6 ⬜→🧑, AC-Q4 열린 결함 2 |
| 2026-11-25 | 시험 (P7) | W-002 주간 요약 설계 · 할 일 3개 · 구현(Send로 기록마다 나누고 리듀서로 합침), 36 passed. 새로 막힌 것 없음(부채 그대로 2개). 1회차 끝 점검: audit compare 변경 0, R2 diff 0. 다음: P8에서 F-001 · F-002를 고치고 새 태그로 Brainware 확인(7장 6 · 9)을 다시 | AC-T2 · AC-T7 🔄 |
| 2026-11-25 | 구현 (P8) | F-001 · F-002 고침: 부채 카드를 개념 점으로(🔗 카드 note · 🛠 같은 작업 · 👻 맥락), 카드 note를 노트로 셈, 닫힌 범위 note는 잇지 않음, 색인 경로 NFD ↔ 카드 NFC 맞춤(실제 데이터에서 발견). 185 passed, AC-Q1 통과. 태그 trial-2 | AC-Q4 ⬜→✅ |
| 2026-11-25 | 시험 (P7, trial-2) | Brainware 확인 다시: D-001이 볼트 노트와 🔗로 이어짐 · 📝 앎, D-002 🌱. audit compare 변경 0, R2 diff 0. AI가 할 수 있는 시험 일은 끝 — 남은 것은 사람 할 일(T03 · T05 · 복습)과 부채가 더 쌓이는 것 | AC-B8 🔄→✅, AC-T5 🔄→🧑 |

### 🌅 아침 요약 (2026-11-25 04:55, 루프 멈춤)

**한 일 (바퀴 1~20):** 구현 모드로 P0~P6을 만들었다 — 쓰기 금지 장치(`store/` 한 곳 · `Scope` · Notion 읽기 전용 관문) · 원천 지문 · 기록 폴더 거부 · 로컬 화면(127.0.0.1 · 열쇠 · Host/Origin 검사, 지도 · 복습 카드) · 토큰 가리기 · 볼트 색인(822개, 바뀐 것만 다시 읽기) · 연결 근거와 강한 연결 · 부족한 곳 일곱 가지 · 복습(질문 고정 → 1·7·30일, 내 판정과 AI 채점 구분, 잠금 기록) · Notion(가짜 API) · LanternSpec 프로젝트 보기 · MCP 서버(도구 5개, SDK 2.3.0) · README. 테스트 179개(네트워크 · 실제 데이터를 막고도 통과), ruff · pyright 오류 0. ✅ 13개: S2 S3 S4 S5 S6 B1 B3 B5 B7 B9 Q1 Q2 Q3 (S1 · B8은 🔄 시험 대기). 실제 데이터로 찾아 고친 것: NFD 한글 경로 420개, 인코딩된 마크다운 링크(🕳 70→34), `..` · 대소문자 · 링크로 닫힌 폴더에 닿던 구멍, "똑같을 때만 합친다"(정의서 7-2), 함께 한 할 일은 🚀 아님. 로컬 커밋만, push 없음, 태그 `trial-1`.

**남은 🧑 (사람 몫, 자세한 건 각 증거 파일):** ① **LanternSpec을 0.4.0으로 올릴지 결정** — 이게 풀려야 시험(P7, AC-T1~T7)이 이어진다 (`trial/증거/P7-시작.md`) ② AC-B4 강한 연결 30개 판정표 채우기 (`trial/증거/AC-B4.md`) ③ AC-B2 Notion 읽기 전용 통합 + `security add-generic-password -s brainware-notion -a brainware -w` ④ AC-B6 · C1: 이 폴더에서 `claude`를 열어(`.mcp.json` 허용) 복습 하나 ⑤ AC-C2: Codex에서 쓸 수 있는 모델 고르기 + 설정 한 줄 ⑥ AC-C3: Claude Desktop 설정 승인 · 복습 ⑦ AC-C4: Codex 데스크톱 설치 ⑧ AC-C5: Hide에 폴더 등록 ⑨ AC-C6: ④~⑧이 모이면 확인 ⑩ 시험에서 할 일 2개 직접 구현(AC-T6).

**막힌 것:** P7 — 설치된 LanternSpec 0.2.2에는 지식 저장소 allow/deny가 없어, 볼트를 연결하면 `4. Work` · `1. Life Canvas`까지 읽게 된다(R1). 그래서 지식 저장소를 연결하기 전에 멈췄다(위반 없음). 그 밖에: Claude in Chrome 확장은 127.0.0.1이 사이트 권한에서 막혀 있어 헤드리스 Chrome으로 대신 확인했다. 알아 둔 품질 문제: 👻 드문 말에 한국어 조사가 붙은 말이 섞인다(AC-B4 판정 때 볼 것).
| 2026-11-25 | 시험 (P7, trial-2) | 사람 요청으로 W-001-T03(예시 원칙 · 지어낸 샘플 CSV) · T05(등락률)를 AI가 대신 구현, 작업자는 `claude-opus-5-5`로 기록. W-001 할 일 9/9 · AC 7/7. W-001을 W-002에 합쳐 43 passed, 끝에서 끝 시연 | AC-T6 사람 직접 0개 (🧑) |
| 2026-11-25 | 시험 (P7, trial-2) | 사람 요청으로 W-001 · W-002를 main에 합치고 현재 상태(기능 목록 · 시스템 구조 · 데이터 ERD · 아이디어 결과) 반영, 두 작업 보관. scan 어긋남 없음, 43 passed. audit 변경 0, R2 diff 0 | AC-T1 · AC-T2 🔄→✅ |
| 2026-11-25 | 시험 (P7, trial-2) | 사람 "더 진행해줘" → W-003 실제 채팅 모델 연결(init_chat_model · with_structured_output include_raw · 키 가리기) · W-004 체크포인트 목록과 다시 만들기(get_state_history · fork). 둘 다 main에 합치고 현재 상태 반영, 57 passed. 새 부채 D-003 · D-004(둘 다 볼트 노트와 🔗). audit 변경 0, R2 diff 0 | AC-T3 4/5 · AC-T4 3/4 |
| 2026-11-25 | 시험 (P7, trial-2) | W-005 지난 위반 기억(LangGraph SqliteStore, ADR-002 제안) — store 주입 규칙 · 자동 커밋 연결에서 막혀 D-005. main에 합치고 현재 상태 반영, 62 passed. audit 변경 0, R2 diff 0 | AC-T3 🔄→✅, AC-T4 🔄→🧑 (3/5) |

### 🌅 요약 (2026-11-25 11:30, 루프 멈춤 — 남은 일이 모두 사람 몫)

**한 일:** 사람이 정한 대로 이 루프에서만 PATH로 LanternSpec 0.4.0을 써서 P7을 다시 시작했다. `/l-init`(지식 저장소 = 볼트, `propose_only`, allow/deny = R1, 닫힌 폴더를 건너뜀을 코드 · 검색으로 확인) → `/l-idea` IDEA-001 → `/l-plan` W-001 · W-002 → `/l-design`(ADR-001 제안) → `/l-task` → `/l-build`. 주식 일지: 매매 검증 · 가격 CSV(3번 다시 시도 후 가격 없음) · AI 돌아보기(구조화된 출력, 형식 틀리면 한 번 더) · 사람 확인(interrupt) · 저장 · `journal add/resume`(SqliteSaver로 끊고 잇기) · `journal week`(Send · 리듀서). 키 없이 36 passed. 실제로 막힌 것 부채 2개(D-001 · D-002). Brainware 확인에서 결함 2개 → P8에서 고침(부채 카드가 지도의 점, 카드 note를 노트로) → 태그 `trial-2`로 다시 확인. audit compare 변경 0 (두 번), R2 diff 0. 로컬 커밋만, push 없음.

**남은 🧑:** ① **W-001-T03 · T05를 직접 구현**(원칙 `principles.md` · 샘플 CSV, 등락률 함수와 테스트) → `lantern task done W-001-T0N --by 지혁` — AC-T6 · AC-T2(등락률) · W-001 마무리 ② 설계 W-001 · W-002 승인과 ADR-001 채택 (지금은 `--by auto`, `제안`) ③ 복습: `brainware review "노드 다시 시도와 대체 경로"` (AC-T5) · 이 폴더에서 `claude`로 하나 (AC-B6 · C1) ④ D-002 노트 초안(`trial/stock-journal/docs/📒 부채/노트 초안/`)을 볼트에 옮길지 — 옮기면 AC-T4에 도움 ⑤ 그 밖의 앞선 🧑 (B2 Notion · B4 판정표 · C2~C6)
**막힌 것 · 판단:** AC-T3(부채 5개 이상) · AC-T4(볼트와 이어진 부채 4개 이상)는 **실제로 막힌 것만** 적는 기준이라, 계획한 기능을 다 만든 지금은 더 늘릴 수 없다 — 사람이 T03 · T05를 하거나, 실제 LLM을 붙이거나(키), 기능을 더하면 생긴다. 지어내지 않았다. 시험 프로젝트에서 직접 `claude`를 열 때는 `export PATH=/Users/jihyeok/Documents/GitHub/LanternSpec/.venv/bin:$PATH`가 필요하다(hook이 0.2.2를 부르지 않게). W-002는 W-001 위에서 만든 브랜치(`work/W-002`)라 W-001을 먼저 마친다. LanternSpec 쪽에서 본 것: `task add --size 1h`와 커밋 검사의 S·M·L 기대가 다름, `--ac`를 두 번 주면 하나만 남음(`trial/증거/AC-T1.md`).
