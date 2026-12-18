# 변경 이력

Brainware의 버전별 변경 사항을 기록합니다.
형식은 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/)를 따르고, 버전은 [유의적 버전](https://semver.org/lang/ko/)을 따릅니다.

## [Unreleased]

### 추가

- **`brainware find <용어> --json`** — 용어에 닿는 노트(경로 · 제목 · 원천 · 있음/일부)와 왜 이었는지 근거를 JSON으로 낸다. 다른 도구(예: LanternSpec)가 노트를 찾을 때 읽는 공개 형식이고 `schema` 값으로 형식을 지킨다. 노트가 없으면 빈 목록과 종료 코드 0
- **`brainware evidence <개념> --json`** — 개념 하나의 이해 증거(노트 위치 · 복습 기록 · 🔁 기억함 여부와 날짜 · 10분 만들기 기록)를 JSON으로 낸다. 다른 도구가 카드를 닫기 전에 근거로 읽는다. 기록이 없는 개념이면 빈 값과 종료 코드 0

- **`evidence --json`에 `unknown` 칸** — Brainware에 남긴 모름이면 `{"since": 남긴 날}`, 아니면 `null`. 모름만 있어도 `found`는 true. 칸을 더한 것이라 `brainware.evidence/1` 그대로
- **`brainware unknown <개념>`** — 모르는 개념을 Brainware 기록(`~/.brainware`)에 남긴다. MCP는 지금의 `checkpoint(known=개념, yes=false)`를 쓰고, AI는 사용자가 남겨 달라고 할 때만 부른다
- **Claude Desktop 묶음(.mcpb)** — `make mcpb`가 `dist/brainware-<버전>.mcpb`를 만든다. Desktop 설정 → 확장 프로그램에 설치하면 플러그인 화면에 이름 "Brainware" · 설명 · 아이콘이 보인다 (전에는 설정 파일 이름 `bw`와 기본 아이콘만). 설명은 영어, 제작자는 서명 전이라 "알 수 없는 개발자"로 보인다. 설정 파일로 더한 `bw`가 있으면 지운다

### 바뀜

- **상황판은 이제 "학습 대시보드", 내 공부는 "학습 목록"** — 화면 · 글 응답 · MCP 도구 설명 · 도움말이 새 이름으로 부른다. 매번 다시 쓰는 파일은 `~/.brainware/dashboard.html`이 되고, 옛 `board.html`은 새 파일을 쓸 때 지운다. 로컬 화면의 데이터 주소는 `/api/dashboard`다
- **학습 대시보드를 프로젝트마다 한 페이지로 넘겨 본다** — 등록한 프로젝트가 2개 이상이면 화면 대시보드(`dashboard.html` · 채팅 안 화면 · 로컬 화면) 오른쪽 위 `‹ n / N ›`로 프로젝트를 넘긴다. 1페이지는 할 일이 가장 최근에 움직인 프로젝트이고, 페이지마다 오늘 먼저 · 7일 안에 숙지가 그 프로젝트에서 물은 것만으로 나온다 (전에는 다른 프로젝트에서 물은 개념이 섞일 수 있었다). 글 학습 대시보드은 1페이지 아래에 "다른 프로젝트: …" 한 줄. 프로젝트가 하나 이하면 그대로
- **이미 앎 · 모름이 프로젝트에 없는 개념도 받는다** — 전에는 "이 프로젝트의 개념이 아니다"로 거절했다. 프로젝트가 있는데 그 밖의 개념이면 "프로젝트 대시보드에는 나오지 않는다"고 한 줄 알린다. 되돌릴 때 나오던 "다시 배울 것으로"는 "모름으로 남김"이 됐다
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

[Unreleased]: https://github.com/Jungjihyuk/Brainware/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/Jungjihyuk/Brainware/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Jungjihyuk/Brainware/releases/tag/v0.1.0
