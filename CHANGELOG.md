# 변경 이력

Brainware의 버전별 변경 사항을 기록합니다.
형식은 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/)를 따르고, 버전은 [유의적 버전](https://semver.org/lang/ko/)을 따릅니다.

## [Unreleased]

## [0.3.2] - 2026-12-24

### 고침

- **최신 Claude Code에서 입력 창이 다시 뜬다** — MCP 2026-07-28로 붙는 Claude Code(2.1.292부터 기본)에서 복습 답 · 연결 승인 · 미루는 이유를 받는 입력 창이 뜨지 않고 대화나 터미널 안내로 넘어가던 것을 고쳤다. 옛 프로토콜로 붙는 앱에서도 전과 같이 뜬다
- **긴 복습 질문이 입력 창에서 잘리지 않는다** — Claude Code가 화면 폭을 넘는 줄을 `…`로 자르던 것을, 긴 질문과 긴 연결 내용은 첫 칸 아래에 줄바꿈해 끝까지 보인다. Yes · No 칸에는 스페이스바로 바꾼다는 안내를 붙였다
- **답할 사람이 없는 세션에서는 연결을 승인하지 않는다** — `claude -p` · SDK · Orca 작업자에서는 입력 창을 띄우지 않고, 연결은 `brainware link --yes`를 안내한다

### 바뀜

- **판정하지 않은 같은 복습 질문은 이어 쓴다** — 입력 창을 닫은 뒤 AI가 똑같은 질문 · 채점 기준으로 다시 부르면 새 질문을 남기지 않고 전의 질문 번호가 이어진다

## [0.3.1] - 2026-12-22

### 추가

- **Claude Code 플러그인 `brainware`** — `claude plugin marketplace add Jungjihyuk/Brainware` 뒤 `claude plugin install brainware@co-lantern` 두 줄로 MCP 서버와 모름 훅 두 개(UserPromptSubmit · Stop)가 붙는다. 플러그인은 PyPI의 `brainware`를 판까지 고정해 `uvx`로 띄워서 MCP와 훅의 판이 늘 같다. 서버는 `plugin:brainware:brainware`, 도구 이름은 `mcp__plugin_brainware_brainware__*`가 된다 (도구마다 "항상 허용"을 눌러 두었으면 새 이름에 다시 허용한다). 직접 등록(`claude mcp add brainware`)도 그대로 된다 — 둘 중 하나만 둔다. Desktop Chat 탭은 플러그인을 읽지 않아 Brainware Chat 확장을 그대로 쓴다

### 바뀜

- **플러그인이 켜져 있으면 전역 훅 줄은 쉰다** — 전역 `~/.claude/settings.json`에 남은 Brainware 훅 줄이 불려도, 플러그인 `brainware`가 켜져 있으면 아무것도 하지 않는다. 모름 지시가 두 번 들어가거나 물음이 두 번 기록되지 않는다. `brainware hooks install`은 플러그인이 켜져 있으면 쓰지 않는다
- **`brainware hooks status`가 플러그인을 본다** — 플러그인이 켜져 있으면 그 판과, 겹치는 직접 등록(`brainware` · `bw`) · 전역 훅 줄마다 지울 명령(`claude mcp remove … -s user` · `brainware hooks uninstall`)을 보여 준다
- **화면 대시보드의 "지금 복습하기" 복사** — 옛 슬래시 명령 `/mcp__bw__review` 대신 어느 앱에서나 통하는 말("Brainware로 「개념」 복습하자")을 복사한다
- **터미널에서 화면 대시보드를 Brainware가 직접 연다** — 채팅 안 화면이 뜨지 않는 로컬 세션(터미널 `claude` · 다른 앱의 터미널 칸 · 화면이 안 뜨는 Orca 봇)에서 학습 대시보드를 부르면 대화마다 처음 한 번 "기본 브라우저로 열까요? [이번만 / 늘 열기 / 열지 않기]"를 묻고 서버가 직접 연다. 결과 글에는 열었는지 한 줄과 "(AI에게) 다른 명령 · 도구로 열지 말 것"이 함께 가서, 다른 도구의 훅 · 지시 때문에 AI가 엉뚱한 명령으로 열려다 실패하던 일이 없어진다. 늘 열기 · 열지 않기는 `~/.brainware/config.toml` `[dashboard] open`(`brainware dashboard --set-open`)에 남는다. "화면 대시보드 열어 줘"라고 하면 `dashboard(open=true)`로 다시 열고, 터미널에서는 `brainware dashboard --open`. SSH · 원격 · Orca 작업자 · `claude -p` · 채팅 안 화면이 뜨는 앱에서는 열지 않는다. `dashboard` 프롬프트 · 서버 안내문에서 "다른 앱의 브라우저 명령으로 열라"는 말을 뺐다

## [0.3.0] - 2026-12-22

### 추가

- **새 노트 초안이 이웃 노트 폴더 · 템플릿 형식을 따른다** — `document`를 본문 없이 부르면 추천 위치(이웃 노트가 가장 많이 모인 하위 폴더와 이웃 이름)와 템플릿 후보 · 사용 가이드, 또는 같은 폴더 이웃 노트의 형식(절반 이상에 있는 속성 키 · 자주 쓰는 값 · 소제목 · 첫 줄 제목 여부)을 돌려준다. AI가 고른 템플릿(`template` · `why`)과 함께 본문을 보내면 초안이 그 틀(속성 키 · 순서 · 소제목)에 맞춰지고, 템플릿이 없으면 이웃 형식을 따른다. 본문을 한 번에 보내던 옛 방식도 그대로 된다. 모르는 템플릿 이름이면 초안을 남기지 않고 후보를 알려 준다
- **초안 확인 화면의 속성 표 · 추천 위치 · 템플릿 바꾸기** — 미리보기 위에 속성 표(이웃 노트에서 본 값을 고르기 목록으로), 추천 하위 폴더가 미리 골라지고 "옆에: 「…」" 이유가 보인다. 고른 템플릿과 AI의 이유, 템플릿 바꾸기(같은 소제목 자리로 옮기고 맞는 자리가 없는 내용은 맨 아래로, 되돌리기)
- **`brainware --version`** — 설치된 버전을 한 줄로 보여 준다 (예: `brainware 0.2.0`). 전에는 "명령이 필요하다" 오류가 났다
- **`brainware init`이 템플릿 폴더를 묻는다** — `.obsidian/templates.json`의 폴더(없으면 이름에 Template · 템플릿이 든 폴더)를 후보로 보여 주고, 허락하면 설정 `[vault] templates`에 적는다

### 바뀜

- **학습 대시보드 도구 이름 `checkpoint` → `dashboard`** — MCP 도구와 슬래시 명령(`/mcp__brainware__dashboard`)은 옛 이름 없이 바뀌었다. 도구마다 "항상 허용"을 눌러 두었으면 새 이름에 다시 허용한다. Claude Desktop 묶음(`.mcpb`)은 다시 만들어 설치한다. 서버 안내문 첫머리와 두 도구 설명이 "학습 대시보드 · 대시보드 · 오늘 뭐 공부" 요청은 `dashboard`, "뇌 지도 · 지도" 요청은 `brain_map`으로 가른다 (전에는 학습 대시보드를 달라고 하면 뇌 지도가 열리곤 했다)
- **모름 훅은 사람의 말에만, 판정은 AI가** — 입력 훅이 말투 규칙표로 개념을 뽑던 것을 없앴다. 이제 훅은 터미널 `claude` · Desktop Code 탭 · VS Code · Orca 봇 대화 세션(`claude -p` · SDK · Orca 작업자는 뺌)에서, Orca가 붙인 안내 묶음을 걷어 낸 사람의 말이 기계 표지 없이 500자 · 12줄 이하일 때만 "개념 질문이고 확실할 때만 답 끝에 한 줄로 묻는다" 지시와 묻지 않을 개념(거절 · 이미 앎 · 이 대화에서 이미 물음) 목록, 등록 프로젝트 이름 · 작업 폴더 프로젝트를 건넨다. 등록 프로젝트 밖에서도 동작한다. 묻는 말은 "이 프로젝트의 모름" · "〈이름〉 프로젝트의 모름" · "학습 목록" 셋이고, 남길 때 `dashboard`의 `where`에 등록 프로젝트 이름도 줄 수 있다. 질문이 빠져도 다시 쓰게 하지 않는다(`decision: block` 없앰). 거절은 다른 대화에서도 지켜진다. `hooks status`는 최근 7일의 게이트 지남 · 물음(게이트를 지난 입력 바로 뒤의 물음만) · 비율 · 멈춤 · 거절을 한 줄로 보여 준다
- **훅 설치 위치** — `brainware hooks install`은 전역 `~/.claude/settings.json`에 쓴다 (Orca 봇처럼 작업 폴더가 프로젝트가 아닌 세션에도 닿게). 등록 프로젝트 `.claude/settings.local.json`에 남은 옛 Brainware 줄은 빼자고 함께 보여 준다. `--settings`는 없어졌다. 전에 훅을 켰다면 `hooks install`을 다시 실행한다
- **서버 안내문의 모름 문단** — "맨 끝에 한 줄로 꼭"을 "확실할 때만 한 줄로 제안하고, Brainware 훅 지시가 있으면 그것을 따른다"로 바꿨다. 사람이 직접 한 말에만 묻고(에이전트 메일 · 자동 알림에는 묻지 않음), 묻는 말 셋과 등록 프로젝트 이름 한 줄이 들어간다. Claude Desktop 묶음(`.mcpb`)은 다시 만들어 설치한다
- **모름 기록의 `rule`** — 규칙 번호(`A1` 등) 대신 훅 지시 뒤에 물었으면 `hook`, 아니면 비운다 (옛 줄은 그대로 읽힌다). `signals.jsonl`에는 `gate` 줄이 더해지고 `judged` · `answered` · `reprompted`는 더 쓰지 않는다
- **터미널 `brainware dashboard`** — `brainware checkpoint`(`--line` · `--on`)는 표준 오류에 바뀌었다는 경고 한 줄을 내고 같은 결과를 낸다. 0.3.0에서 없어진다
- **템플릿 폴더 하나는 보호할 폴더 안이어도 읽는다** — 사람이 허락한 `[vault] templates` 폴더 바로 안의 `.md`만 읽기만 한다 (하위 폴더 · 링크는 따라가지 않음, 파일마다 64KB · 30개까지). `.obsidian`은 `templates.json` 하나만 읽는다. 템플릿 원문은 초안을 만들 때 AI에게 간다
- **저장할 때 Obsidian 변수를 채운다** — `{{date}}` · `{{date:형식}}` · `{{time}}` · `{{title}}`은 저장한 날짜 · 시각 · 제목으로 바뀐다. 사람이 채울 자리(`{{핵심 특징}}` 등)와 Templater(`<% %>`)는 글자 그대로 둔다. `notes.jsonl`의 만듦 해시는 채운 뒤의 글이고, 초안 줄에 추천 · 형식 · 템플릿 · 고르기 값 칸이 더해졌다 (옛 줄은 그대로 읽힌다)
- **Claude Code 등록 이름 `bw` → `brainware`, 설치는 `uv tool install`** — README는 `uv tool install brainware` 뒤 `claude mcp add brainware -s user -- ~/.local/bin/brainware-mcp`로 등록한다. MCP 서버와 훅이 고정된 설치본 하나를 같이 써서 판이 같고, 저장소 작업 폴더의 브랜치를 따라 바뀌지 않는다. 도구 이름은 `mcp__brainware__*`, 슬래시 명령은 `/mcp__brainware__…`가 된다. 예전 `bw` 등록은 `claude mcp remove bw -s user`로 뺀다 (도구마다 "항상 허용"을 눌러 두었으면 새 이름에 다시 허용한다)
- **Claude Desktop 확장 이름 "Brainware" → "Brainware Chat"** — Desktop Chat 탭용이다. Desktop은 확장을 Code 탭 세션에도 넘기는데, Code 탭은 확장과 이름이 같은 Claude Code 서버(`brainware`)의 화면을 그리지 않아서 이름을 비켰다. `make mcpb`는 Desktop 이름이 `brainware`와 겹치면 멈춘다. 같은 확장이라 다시 설치하면 새 판으로 바뀐다
- **`brainware hooks install` · `status`** — `install`은 적을 명령이 git 작업 폴더 안의 판이면 브랜치를 따라 바뀐다고 먼저 알리고, 다른 실행 파일을 부르던 옛 Brainware 줄은 새 줄로 바꾼다 (전에는 이미 있다며 그대로 뒀다). `status`는 훅 명령과 그 판, Claude Code `brainware` 등록과 그 판을 보여 주고, 남은 `bw` 등록(사용자 · 등록 프로젝트 `.mcp.json`) · 없는 `brainware` 등록 · 훅과 MCP의 판 차이를 고칠 명령과 함께 알린다. `~/.claude.json`은 `brainware` · `bw` 두 항목만 읽고 다른 값은 출력하지 않는다

### 제거

- **터미널 대시보드 `brainware tui`와 `textual` 의존성** — 쓰지 않는 TUI를 걷어 내 설치가 가벼워졌다 (`textual` · `rich` 등 7개 패키지가 빠짐). 복습은 MCP `review` · `brainware review` · `brainware web`으로 계속 된다. 기록에 남은 `surface: tui`는 그대로 읽힌다

## [0.1.2] - 2026-12-20

### 추가

- **`brainware find <용어> --json`** — 용어에 닿는 노트(경로 · 제목 · 원천 · 있음/일부)와 왜 이었는지 근거를 JSON으로 낸다. 다른 도구(예: LanternSpec)가 노트를 찾을 때 읽는 공개 형식이고 `schema` 값으로 형식을 지킨다. 노트가 없으면 빈 목록과 종료 코드 0
- **`brainware evidence <개념> --json`** — 개념 하나의 이해 증거(노트 위치 · 복습 기록 · 🔁 기억함 여부와 날짜 · 10분 만들기 기록)를 JSON으로 낸다. 다른 도구가 카드를 닫기 전에 근거로 읽는다. 기록이 없는 개념이면 빈 값과 종료 코드 0

- **`evidence --json`에 `unknown` 칸** — Brainware에 남긴 모름이면 `{"since": 남긴 날}`, 아니면 `null`. 모름만 있어도 `found`는 true. 칸을 더한 것이라 `brainware.evidence/1` 그대로
- **`brainware unknown <개념>`** — 모르는 개념을 Brainware 기록(`~/.brainware`)에 남긴다. MCP는 지금의 `checkpoint(known=개념, yes=false)`를 쓴다
- **`brainware hooks install · uninstall · status`** — Claude Code 훅으로 모름 질문을 규칙표가 판정한다. 개념을 묻거나 · 모른다고 하거나 · 방금 들은 말을 되묻거나 · 차이를 묻거나 · 맞는지 확인하거나 · 오류를 붙여 물으면 AI가 답 끝에 "남길까요?"를 한 줄로 묻고, 빠지면 한 번 다시 쓰게 한다. 같은 입력이면 늘 같은 판정이고, 판정은 `~/.brainware/signals.jsonl`에 지문만 남긴다. 설치는 바꿀 내용을 보여 주고 승인 뒤 `~/.claude/settings.json`에 Brainware 줄만 더한다. 남긴 모름에는 걸린 규칙 번호(`rule`)가 함께 적힌다
- **노트 초안 확인 화면** — `document`가 초안을 내밀면 저장 전에 화면에서 직접 본다. 미리보기(볼트에서 보일 모양) · 제목과 본문 고치기 · 쓰기 폴더 아래 하위 폴더 고르기(새 폴더는 두 단계까지) · 저장 · 버리기. Claude Desktop처럼 MCP Apps를 그리는 앱이면 채팅 안에, 아니면 브라우저 로컬 화면(127.0.0.1)에 열린다. `brainware note <번호>`로 다시 연다. 저장은 화면의 버튼으로만 된다 — 채팅 안은 모델에게 보이지 않는 앱 전용 도구 `note_decide`와 초안마다 한 번 쓰는 표, 로컬 화면은 실행마다 새 열쇠
- **Claude Desktop 묶음(.mcpb)** — `make mcpb`가 `dist/brainware-<버전>.mcpb`를 만든다. Desktop 설정 → 확장 프로그램에 설치하면 플러그인 화면에 이름 "Brainware" · 설명 · 아이콘이 보인다 (전에는 설정 파일 이름 `bw`와 기본 아이콘만). 설명은 영어, 제작자는 서명 전이라 "알 수 없는 개발자"로 보인다. 설정 파일로 더한 `bw`가 있으면 지운다

### 바뀜

- **노트 승인 창 · 터미널 제목 입력 승인을 없앴다** — 노트는 이제 초안 확인 화면에서만 저장한다. 다른 앱의 창 자동 답 hook(`Elicitation`)과 상관없다. 고친 제목 · 본문 · 고른 하위 폴더는 `~/.brainware/notes.jsonl`의 승인 줄(`title` · `body` · `folder` · `edited`)에 남고, 만든 파일의 해시는 고친 본문의 것이다. 같은 이름 등으로 만들지 못한 초안은 이름 · 위치를 고쳐 다시 저장할 수 있다
- **프로젝트 페이지는 그 프로젝트에서 나온 것만** — LanternSpec을 쓰지 않는 프로젝트를 등록해도 볼트의 빈 개념 · 외딴 문서가 오늘 목록을 채우지 않는다. 처음에는 "아직 비어 있어요" 안내 한 줄이 보이고, 그 프로젝트에서 남긴 모름이 쌓인다. 오늘 항목 이름 옆에 "노트 있음 · 노트 없음"
- **모름은 남긴 프로젝트와 함께 적는다** — MCP `checkpoint`에 `where`(작업 폴더)를 더했다. 등록한 프로젝트 안이면 그 프로젝트의 모름이 되고, 없거나 밖이면 마지막 "학습 목록" 페이지로 간다 (프로젝트를 등록해도 이 페이지가 보인다). `brainware unknown`은 지금 폴더를 쓴다. 전에 남긴 모름은 학습 목록 몫이다. AI는 모르는 개념이 보이면 남길지 한 줄로 묻고, 고를 때만 남긴다
- **빈 개념 · 외딴 문서는 뇌 지도의 "노트 정리 거리"로** — `brain_map` 글 결과 끝과 지도 화면에 많이 이어진 순 10개. 개념 · 분야로 좁히면 그 범위 안의 것만
- **상황판은 이제 "학습 대시보드", 내 공부는 "학습 목록"** — 화면 · 글 응답 · MCP 도구 설명 · 도움말이 새 이름으로 부른다. 매번 다시 쓰는 파일은 `~/.brainware/dashboard.html`이 되고, 옛 `board.html`은 새 파일을 쓸 때 지운다. 로컬 화면의 데이터 주소는 `/api/dashboard`다
- **학습 대시보드를 프로젝트마다 한 페이지로 넘겨 본다** — 등록한 프로젝트가 2개 이상이면 화면 대시보드(`dashboard.html` · 채팅 안 화면 · 로컬 화면) 오른쪽 위 `‹ n / N ›`로 프로젝트를 넘긴다. 1페이지는 할 일이 가장 최근에 움직인 프로젝트이고, 페이지마다 오늘 먼저 · 7일 안에 숙지가 그 프로젝트에서 물은 것만으로 나온다 (전에는 다른 프로젝트에서 물은 개념이 섞일 수 있었다). 글 학습 대시보드은 1페이지 아래에 "다른 프로젝트: …" 한 줄. 프로젝트가 하나 이하면 그대로
- **이미 앎 · 모름이 프로젝트에 없는 개념도 받는다** — 전에는 "이 프로젝트의 개념이 아니다"로 거절했다. 이미 앎이 프로젝트 밖의 개념이면 "학습 대시보드에는 나오지 않는다"고 한 줄 알린다. 되돌릴 때 나오던 "다시 배울 것으로"는 "모름으로 남김"이 됐다
- **학습 대시보드가 카드 상태와 복습 증거를 한 줄에 함께 보여 준다** — 프로젝트 쪽에서 해결한 카드인데 복습 통과가 없으면 "언제까지"에 "카드는 해결 · 복습 증거 없음" 한 줄로만 보이고 기한 · 오늘 목록에서는 빠진다. 카드가 열렸는데 생긴 뒤 힌트 없이 통과했으면 "오늘 먼저"에 💡 닫기 제안이 통과 날짜 · 노트 위치와 함께 나온다. 닫는 것은 프로젝트 쪽에서 하고, Brainware는 카드 파일을 고치지 않는다

## [0.1.1] - 2026-12-01

### 바뀜

- **`brainware init`이 존댓말로 묻고 "보호할 폴더"라고 부른다** — "닫을 폴더 번호"는 "보호할 폴더 번호 (Brainware가 열지 않을 폴더)"가 되고, 안내 · 경고 · 저장 알림이 모두 존댓말이다. 새로 만드는 설정 파일 맨 위에 `allow` · `deny` · `write_dir`이 무엇인지 설명이 붙는다. 설정 키 이름은 그대로라 지금 설정은 그대로 쓴다
- **쓰기 폴더 경고를 쉬운 말로** — 쓰기 폴더가 읽을 폴더 밖이면 "여기 만든 노트는 Brainware가 읽지 않으므로, 노트로 정리해도 이해한 개념에 포함되지 않습니다"라고 알린다

### 고침

- **`brainware init`에 폴더를 끌어다 놓아도 경로를 맞게 읽는다** — 터미널이 붙이는 `\`(띄어쓰기 앞) · 따옴표를 떼고, 쓰기 폴더의 절대 경로는 볼트 안 경로(예: `Notes/Inbox`)로 바꿔 저장한다. 전에는 "폴더가 아직 없다"와 "읽는 범위 밖" 경고가 잘못 뜨고 엉뚱한 경로가 저장됐다. 볼트 밖 폴더를 넣으면 다시 묻는다

## [0.1.0] - 2026-12-01

### 추가

- **PyPI 첫 배포 — `uvx --from brainware …`로 저장소 없이 설치한다.** `uvx --from brainware brainware init`으로 처음 설정하고, `claude mcp add bw -s user -- uvx --from brainware brainware-mcp`로 Claude Code에 붙인다.
- **MCP 도구 다섯 개** — `brain_map`(뇌 지도) · `checkpoint`(상황판) · `review`(복습 시작, 질문 고정) · `grade`(답 채점 · 기록) · `document`(이해한 것을 노트 초안으로 내밀기).
  - 새 노트는 사람이 승인할 때만, 설정에 적은 쓰기 폴더에 새 파일로만 생긴다.
- **Obsidian 볼트 · Notion 읽기** — 읽을 폴더(`allow`)만 읽고 닫은 폴더(`deny`)는 열지도 나열하지도 않는다. Notion은 읽기 전용 요청만 보낸다.
- **세 길로 같은 기록** — MCP(AI 앱 안) · 로컬 화면(`brainware web`) · 터미널(`brainware checkpoint` · `tui` · `review` …).
- **LanternSpec 프로젝트 읽기** — 부채 카드 · 할 일 문서로 프로젝트에서 쓰는 개념을 모은다 (없어도 된다).
- **원천이 바뀌지 않았는지 확인** — `brainware audit snapshot` · `compare`.

[Unreleased]: https://github.com/Jungjihyuk/Brainware/compare/v0.3.2...HEAD
[0.3.2]: https://github.com/Jungjihyuk/Brainware/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/Jungjihyuk/Brainware/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/Jungjihyuk/Brainware/compare/v0.1.2...v0.3.0
[0.1.2]: https://github.com/Jungjihyuk/Brainware/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/Jungjihyuk/Brainware/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Jungjihyuk/Brainware/releases/tag/v0.1.0
