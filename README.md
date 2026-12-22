# 🧬 Brainware

Obsidian · Notion을 second brain으로 쓰는 사람을 위한 MCP.
프로젝트를 하며 쓰는 개념을 내 노트와 견주어 **얼마나 이해하고 있는지** 가늠하고, 부족한 곳은 복습과 노트로 채우게 돕는다.
MCP(AI 앱 안) · 로컬 화면(브라우저) · 터미널, 세 길로 같은 기록을 쓴다.

## 🗺️ 큰 그림

![Brainware 큰 그림: 프로젝트와 second brain 사이에서 이해를 가늠하고 채운다](https://raw.githubusercontent.com/Jungjihyuk/Brainware/main/assets/big-picture.svg)

1. **모으기** — 프로젝트에서 쓰는 개념과, 하다가 생긴 궁금증을 모은다.
2. **가늠하기** — second brain의 노트를 증거로 "이 개념은 이 정도 이해하고 있구나"를 본다. 노트는 읽기만 한다.
3. **채우기** — 부족한 곳을 짚고 복습 질문과 노트 초안을 만든다. 새 노트는 **사람이 초안 확인 화면에서 보고 저장할 때만** second brain에 생긴다 (AI가 스스로 만들지 않는다). 그렇게 쌓인 노트가 다음 가늠의 증거가 된다.

그림 원본은 [`assets/big-picture.excalidraw`](https://github.com/Jungjihyuk/Brainware/blob/main/assets/big-picture.excalidraw) (excalidraw.com에서 열어 고친다).
아이콘: [Microsoft Fluent Emoji](https://github.com/microsoft/fluentui-emoji) (MIT) · [Simple Icons](https://simpleicons.org) (CC0). Obsidian · Notion 로고는 각 회사의 상표다.

> 개발 문서(기획 · 설계 · 결정 기록)는 이 저장소에 올리지 않는다

---

## 🔒 노트를 지키는 약속

Brainware는 **당신의 노트를 고치지도, 지우지도 않는다.**
새 노트는 **사람이 초안 확인 화면에서 저장을 누를 때만**, 설정에 적은 쓰기 폴더(또는 그 아래 두 단계까지의 하위 폴더)에 **새 파일로만** 만든다. AI가 스스로 만들 수 없다. 쓰기 폴더를 적지 않으면 만들기는 꺼져 있다. 승인된 연결 · 복습 같은 나머지 기록은 Brainware 자기 기록(`~/.brainware/`)에만 남는다.

| 무엇 | 어떻게 지키나 |
|---|---|
| Obsidian 볼트 | 파일을 읽기 모드로만 연다. 볼트를 읽는 길은 `Scope` 하나뿐이다. 볼트에 쓰는 코드는 `store/note_writer.py` 한 곳이고, 쓰기 폴더 안(하위 폴더는 두 단계까지)에 **같은 이름이 없을 때만** 새 파일을 만든다 (덮어쓰기 · 폴더 밖 · 링크 따라가기 · 닫힌 범위 거부, 거부되면 새로 만든 빈 폴더도 남기지 않음) — 테스트가 가로채기 · 코드 검사로 확인한다 |
| 새 노트 저장 | AI는 `document`로 초안을 내밀기만 한다. 사람이 초안 확인 화면에서 미리보기를 보고 · 고치고 · 위치를 골라 저장하거나 버린다. 채팅 안 화면(MCP Apps)은 모델에게 보이지 않는 앱 전용 도구와 초안마다 한 번 쓰는 표로만, 브라우저 로컬 화면(127.0.0.1)은 실행마다 새 열쇠로만 저장을 받는다. 열쇠 · 표는 AI가 읽는 글에 없다 |
| 보호할 폴더 | 설정에서 보호할 폴더(`deny`)는 열지도 · 나열하지도 않는다. 색인 · 화면 · 도구 응답 어디에도 나오지 않는다. 읽을 폴더(`allow`)를 고르지 않으면 아무것도 읽지 않는다. 예외는 사람이 `brainware init`에서 허락한 템플릿 폴더(`templates`) 하나뿐이다 — 그 폴더 바로 안의 `.md`만 읽기만 하고, 템플릿 원문은 노트 초안을 만들 때 AI에게 간다. Obsidian 설정은 `.obsidian/templates.json` 하나만 읽는다 |
| Notion | `GET` · `POST /v1/search` · `POST /v1/databases/{id}/query`만 보낸다. 그 밖의 요청은 보내기 전에 거부한다. 통합은 **콘텐츠 읽기 권한만** 주고 만든다 |
| 자기 기록 | `~/.brainware/`에만 쓴다. 기록 폴더가 볼트 안이거나 볼트를 품으면 **시작하지 않는다** |
| 토큰 | Notion 토큰은 macOS 키체인에서만 읽고, 로그 · 기록 · 화면 · 도구 응답에 나오면 가린다 |
| 로컬 화면 | `127.0.0.1`에서만 열고, 실행마다 새 열쇠, 다른 출처 · 다른 Host 요청은 거절 |
| 확인 | `brainware audit snapshot` → … → `brainware audit compare`가 "변경 0"이면 그 사이 원천이 바뀌지 않았다. 사람 승인으로 만든 노트는 따로 보인다 |

> ⚠️ 남는 위험: 이 컴퓨터에서 셸 · 브라우저를 조종할 수 있는 AI가 열린 확인 화면의 버튼을 대신 누르는 것까지는 코드로 완전히 막을 수 없다. 만든 노트는 모두 `brainware log --notes`와 `audit compare`에 드러난다.

---

## 설치

[uv](https://docs.astral.sh/uv/)만 있으면 된다. 저장소를 받지 않아도 된다.

### Claude Code 플러그인 (추천)

터미널 `claude` · Desktop Code 탭 · Orca에서 쓴다. 두 줄로 MCP 서버와 훅이 같은 판으로 붙고, 처음 한 번 설정한다:

```sh
claude plugin marketplace add Jungjihyuk/Brainware    # 마켓 co-lantern 추가 (한 번)
claude plugin install brainware@co-lantern            # MCP 서버 + 모름 훅 두 개
uvx --from brainware brainware init                   # 처음 설정 (~/.brainware/config.toml, 한 번)
```

- 플러그인은 PyPI의 `brainware`를 판까지 고정해 `uvx`로 띄운다 (`uvx --from brainware==<판> brainware-mcp`, 훅도 같은 판). 플러그인 판을 올려야 Brainware 판이 바뀌므로 MCP와 훅의 판이 늘 같다. `uvx`가 Claude Code가 띄우는 프로세스의 PATH에 있어야 한다. 처음 한 번 PyPI에서 받는 데 몇 초, 그 뒤는 캐시로 바로 뜬다.
- 새 세션의 `/mcp`에 `plugin:brainware:brainware`로 보이고, 도구 이름은 `mcp__plugin_brainware_brainware__dashboard`처럼 된다. 훅(사람이 개념을 물으면 AI가 확실할 때만 모름으로 남길지 묻기)도 함께 켜진다 — 아래 [훅](#1-claude-code-터미널--desktop-code-탭--orca) 설명.
- 한 줄로도 된다: `claude plugin install brainware --marketplace Jungjihyuk/Brainware` (마켓을 함께 추가한다).
- 끄기: `claude plugin disable brainware@co-lantern` (MCP와 훅이 함께 빠진다) · 지우기: `claude plugin uninstall brainware@co-lantern`.
- Desktop Chat 탭은 플러그인을 읽지 않는다 — Chat 탭에서 쓰려면 [Brainware Chat 확장](#3-claude-desktop-chat-탭)을 깐다.

**직접 등록해 쓰던 사람이 플러그인으로 옮기기** — 플러그인과 직접 등록이 함께 있으면 같은 도구가 두 묶음 뜨고 훅도 두 번 불린다 (Brainware는 전역 설정 쪽 훅을 쉬게 해 지시 · 기록이 두 번 되지는 않게 한다). 플러그인을 깐 뒤 겹치는 것을 지운다:
```sh
brainware hooks status                 # 플러그인과 겹치는 등록 · 훅 줄마다 지울 명령을 보여 준다
claude mcp remove brainware -s user    # 직접 등록 빼기 (옛 이름이면 bw)
brainware hooks uninstall              # 전역 ~/.claude/settings.json의 Brainware 훅 줄 빼기
```
`uv tool`로 깐 `brainware` 명령은 터미널에서 쓰려면 남겨 두고, 아니면 `uv tool uninstall brainware`로 지워도 플러그인은 돈다.

### 직접 등록 (플러그인 없이)

플러그인을 쓰지 않거나, 받은 코드를 앱에서 써 보려면 설치본을 직접 등록한다:

```sh
uv tool install brainware                                          # brainware · brainware-mcp를 ~/.local/bin에 설치
brainware init                                                     # 처음 설정 (~/.brainware/config.toml)
claude mcp add brainware -s user -- ~/.local/bin/brainware-mcp     # Claude Code에 MCP 서버 등록
```

- **`uv tool install brainware`** — PyPI의 `brainware` 패키지를 따로 둔 환경 하나에 설치하고 명령(`brainware` · `brainware-mcp`)을 `~/.local/bin`에 놓는다. MCP 서버와 훅이 이 설치본 하나를 같이 쓰므로 판이 늘 같고, `uv tool upgrade`를 하기 전에는 바뀌지 않는다.
- **`brainware init`** — 볼트 경로를 묻고, 볼트 맨 위 폴더를 번호로 보여 준다. 읽을 폴더 · 보호할 폴더(Brainware가 열지 않을 폴더)를 번호로 고르고, 승인한 새 노트를 만들 쓰기 폴더를 넣는다 (볼트 안 경로나 폴더를 끌어다 놓기, 비우면 노트 만들기는 꺼진다). 쓰기 폴더가 읽을 폴더 안에 있어야 거기 만든 노트도 읽혀서, 정리한 개념이 이해한 개념에 들어간다. 이어서 템플릿 폴더 후보(Obsidian 설정 `.obsidian/templates.json`의 폴더, 없으면 이름에 Template · 템플릿이 든 폴더)를 보여 주고 읽어도 될지 묻는다 — 허락하면 보호할 폴더 안이어도 그 폴더 바로 안의 `.md`만 읽는다. 볼트에는 아무것도 쓰지 않는다. 설정이 이미 있으면 보여 주고 덮어쓸지 묻는다.
- **`claude mcp add brainware -s user -- …`** — 서버 이름을 `brainware`로 Claude Code에 등록한다. `-s user`면 어느 폴더에서 `claude`를 열어도(터미널 · Desktop Code 탭 · Orca) 쓴다. `--` 뒤는 Claude Code가 서버를 띄울 때 실행할 명령이다.

설정이 없거나 읽을 폴더가 없으면 MCP 도구는 `brainware init`을 하라고 안내한다.

설치한 명령은 터미널에서 바로 쓴다:

```sh
brainware index                  # 두 번째부터는 바뀐 파일만 다시 읽는다
brainware dashboard              # 학습 대시보드: 지금 · 따라가나 · 오늘 (최대 3) · 언제까지
brainware show "Checkpoint"
brainware --version              # 설치된 버전 (예: brainware 0.2.0)
```

설치하지 않고 한 번만 쓰려면 `uvx --from brainware brainware <명령>`.

**예전에 `bw`로 등록했다면** — 같은 도구가 두 이름으로 보이지 않게 바꾼다:
```sh
claude mcp remove bw -s user                                       # 옛 등록 빼기 (프로젝트 .mcp.json에 넣었으면 그 항목도 지운다)
claude mcp add brainware -s user -- ~/.local/bin/brainware-mcp
brainware hooks install                                            # 훅을 켰다면 설치본 경로로 다시
brainware hooks status                                             # 훅 · 등록 · 판을 보여 주고, 남은 bw나 판 차이를 고칠 명령을 알려 준다
```

### 새 버전 받기

바뀐 점은 [CHANGELOG](https://github.com/Jungjihyuk/Brainware/blob/main/CHANGELOG.md)에 있다. 설정 · 기록(`~/.brainware/`)은 그대로 남는다.

| 쓰는 방법 | 새 버전으로 |
|---|---|
| Claude Code 플러그인 | `claude plugin update brainware@co-lantern` — MCP와 훅이 함께 바뀐다. 우리 마켓은 자동 업데이트가 기본으로 꺼져 있다 (`/plugin` → Marketplaces에서 켤 수 있다). 새 세션부터 적용 |
| `uv tool install`로 설치 (Claude Code MCP · 훅 · 명령) | `uv tool upgrade brainware` — MCP와 훅이 같은 설치본이라 함께 바뀐다. 열린 세션은 `/mcp` → `brainware` → 다시 연결 |
| 판 하나에 고정 | `uv tool install --force brainware==0.3.0` |
| `uvx`로 등록한 앱 (Codex 등) | `uvx`는 한 번 받은 판을 캐시에 두고 계속 쓴다. `uvx --refresh --from brainware brainware --help`로 한 번 새로 받은 뒤 앱을 다시 연다 |
| Claude Desktop 확장 (Brainware Chat) | 새 묶음을 `make mcpb`로 만들어 다시 설치한다 |

지금 판 보기: `brainware --version` · 플러그인 판, 또는 훅과 MCP 등록이 같은 판인지는 `brainware hooks status`.

### Notion (선택)
1. Notion에서 Brainware 전용 통합을 **콘텐츠 읽기만** 켜서 만들고, 읽힐 페이지에 연결한다
2. 토큰은 직접 키체인에 넣는다 (값을 AI에게 주지 않는다. 끝의 `-w`가 값을 묻는다):
   ```sh
   security add-generic-password -s brainware-notion -a brainware -w
   ```
3. `brainware notion`

---

## 세 앱에 연결하기 (MCP)

MCP 서버는 `brainware-mcp`(stdio)이고, 도구는 다섯 개다:
`brain_map` · `dashboard` · `review` · `grade` · `document`.
`dashboard`는 학습 대시보드, `review`는 복습 시작(질문 고정), `grade`는 답 채점 · 기록이다.
0.2.0에서 `checkpoint` → `dashboard`로 바뀌었다 (MCP 도구 · 슬래시 명령은 옛 이름 없음). 터미널 `brainware checkpoint`는 0.3.0까지 경고와 함께 `brainware dashboard`로 돈다.
0.1.0에서 이름이 바뀌었다 (옛 이름은 없음): `today` → `checkpoint`, `start_question` → `review`, `record_answer` → `grade`. 터미널 `brainware today`도 `brainware checkpoint`가 됐다.
`document`는 이해한 것을 노트로 남기자고 내미는 도구다. 두 단계로 부른다 — 먼저 본문 없이 부르면 이웃 노트가 많이 모인 추천 위치와 템플릿 후보 · 사용 가이드(템플릿이 없으면 같은 폴더 이웃 노트의 속성 · 소제목 형식)를 돌려주고, AI가 내용에 맞는 템플릿을 골라 그 틀대로 본문을 채워 다시 부르면 초안이 생긴다. Claude Desktop처럼 화면을 그리는 앱이면 채팅 안에, 아니면 브라우저에 초안 확인 화면이 열린다. 화면에서 속성 표(이웃 노트에서 본 값 고르기) · 추천 위치와 이유 · 고른 템플릿과 이유를 보고, 위치 · 속성 · 템플릿을 바꿀 수 있다. 노트는 사용자가 그 화면에서 저장할 때만 생기고, 템플릿의 날짜 · 시각 · 제목 칸(`{{date}}` · `{{time}}` · `{{title}}`)은 저장할 때 채워진다 (다시 열기: `brainware note <번호>`).
화면을 못 띄우는 앱에서도 도구의 글 결과만으로 복습까지 끝낼 수 있다.

### 1. Claude Code (터미널 · Desktop Code 탭 · Orca)
[플러그인](#claude-code-플러그인-추천)으로 깔았으면 더 할 것이 없다 — 서버는 `plugin:brainware:brainware`, 도구는 `mcp__plugin_brainware_brainware__*`다.
직접 등록하면 서버 이름은 **`brainware`** 하나 (`-s user`면 어느 폴더에서 `claude`를 열어도 쓴다):
```sh
claude mcp add brainware -s user -- ~/.local/bin/brainware-mcp
```
`claude mcp list`에 `brainware`가 보이면 연결된 것이다. 이미 열린 세션에서는 `/mcp` → `brainware` → 다시 연결. 플러그인과 직접 등록 중 **하나만** 둔다.
Desktop Code 탭은 이 등록(또는 플러그인)을 쓰고 학습 대시보드 · 뇌 지도 · 노트 초안을 채팅 안 화면으로 띄운다. 터미널 · Orca는 글로 나오고, 학습 대시보드는 처음 한 번 물은 뒤 Brainware가 기본 브라우저로 연다 ([터미널에서 화면 보기](#터미널에서-화면-보기), 노트 초안은 브라우저 확인 화면).

슬래시 명령 (MCP 프롬프트, 도구 수에 들지 않는다). 플러그인이면 `/mcp__plugin_brainware_brainware__…`, 직접 등록이면 `/mcp__brainware__…`로 시작한다 — `/`를 치고 `brainware`로 찾으면 보인다:

| 명령 (직접 등록 이름) | 하는 일 |
|---|---|
| `/mcp__brainware__dashboard` | 학습 대시보드 (따라가나 · 오늘 · 언제까지) |
| `/mcp__brainware__review [개념]` | 복습: 질문 고정 → 답 → 판정 → 다음 날짜 (개념을 비우면 오늘 첫 항목) |
| `/mcp__brainware__defer <개념> <이유> [날짜]` | 미룸(이유) |

말로 해도 된다: "오늘 뭐 해야 해?", "D-002 복습하자", "이거 이번 주는 미룰게".

**모름을 사람의 말에만 묻기 (훅)** — 플러그인에는 들어 있다 (끄려면 플러그인을 끈다). 직접 등록이면 아래 명령으로 켠다 (선택). 사람이 직접 Claude Code(터미널 `claude` · Desktop Code 탭 · VS Code · Orca 봇 대화)에 개념을 물으면, AI가 확실할 때만 답 끝에 한 줄로 남길지 묻게 한다. 물을지 · 어떤 개념인지 · 어느 프로젝트에 남길지는 AI가 정하고, 훅은 사람 말이 아닌 입력을 거르고 묻지 않을 개념 목록과 등록 프로젝트 이름을 건넨다:
```sh
brainware hooks install    # 바꿀 내용을 보여 주고 승인하면 전역 ~/.claude/settings.json에 Brainware 훅 두 줄만 더한다
brainware hooks status     # 플러그인 켜짐(과 겹치는 등록 · 훅 줄), 또는 전역 설치 · 훅 명령과 판 · Claude Code brainware 등록과 판 · 최근 7일 (게이트 지남 · 물음 · 비율 · 멈춤 · 거절)
brainware hooks uninstall  # Brainware 줄만 뺀다
```
- 묻는 말은 셋이다: 작업 폴더가 든 등록 프로젝트 이야기면 "「X」를 이 프로젝트의 모름으로 남길까요?", 다른 등록 프로젝트 이야기거나 작업 폴더가 등록 밖이면 "「X」를 Lantern 프로젝트의 모름으로 남길까요?", 어느 프로젝트인지 확실하지 않으면 "「X」를 학습 목록에 남길까요?". 남기면 그 말대로 그 프로젝트(또는 학습 목록)에 들어간다.
- 등록 프로젝트의 git 작업 폴더(worktree)는 그 프로젝트로 본다. 예전에 등록 프로젝트의 `.claude/settings.local.json`에 넣은 Brainware 줄이 있으면 빼자고 함께 보여 준다.
- 다른 훅 · 설정은 그대로 두고, 쓰기 전 원본을 `~/.brainware/backup/`에 남긴다. 새로 여는 세션부터 적용된다.
- 플러그인이 켜져 있으면 `hooks install`은 쓰지 않는다. 전역 설정에 남은 Brainware 훅 줄은 플러그인이 켜져 있는 동안 아무것도 하지 않는다 (플러그인 훅만 일한다).
- 훅은 `hooks install`을 실행한 그 `brainware`를 부른다. git 작업 폴더 안의 판(예: 받은 저장소의 `.venv`)이면 브랜치를 따라 바뀐다고 먼저 알린다 — 설치본(`~/.local/bin/brainware hooks install`)으로 실행한다.
- `claude -p` · SDK 세션, Orca 작업자 세션, 에이전트 메일 · 작업 알림 · Orca 자동 실행 같은 기계 입력, 500자 또는 12줄이 넘는 붙여넣기에는 아무것도 하지 않는다. Orca 봇 대화는 Orca가 붙인 안내 묶음을 걷어 낸 사람의 말로 잰다.
- 이미 아는 개념 · 이 대화에서 이미 물은 개념 · 거절한 개념(다른 대화 포함)은 묻지 않게 목록으로 건넨다. 질문을 빼먹어도 다시 쓰게 하지 않는다.
- 게이트 · 물음 · 거절은 `~/.brainware/signals.jsonl`에 남는다 — 입력 문장은 적지 않는다.

### 2. Codex (CLI · 데스크톱)
`~/.codex/config.toml`에 더한다:
```toml
[mcp_servers.brainware]
command = "uvx"
args = ["--from", "brainware", "brainware-mcp"]
```

### 3. Claude Desktop (Chat 탭)
**Chat 탭에서 쓸 때만** 설치한다. Desktop Code 탭은 Claude Code와 같아서 위 1번(플러그인 또는 `brainware` 등록)을 쓰고, 화면도 그쪽에서 뜬다. Chat 탭은 Claude Code 플러그인을 읽지 않으므로 이 확장이 따로 필요하다.

**묶음(.mcpb)으로 설치** — 확장 프로그램 화면에 이름 "Brainware Chat" · 설명 · 아이콘이 보인다.
받은 저장소에서 묶음을 만들고 (Node.js의 `npx`가 필요하다. 묶음을 만들 때만):
```sh
make mcpb        # → dist/brainware-<버전>.mcpb
```
만든 파일을 Finder에서 열거나, Desktop **설정 → 확장 프로그램**에 끌어다 놓고 설치한다 (전에 "Brainware"로 깐 확장은 같은 확장이라 새 판으로 바뀐다).
Python과 의존성은 Desktop이 uv로 알아서 준비한다 (처음 켤 때 몇십 초 걸릴 수 있다).
- 이름이 "Brainware Chat"인 까닭: Desktop은 자기 확장을 Code 탭 세션에도 함께 넘기는데, Code 탭은 그 확장과 이름이 같은(대소문자 · `-` · `_`를 가리지 않음) Claude Code 서버의 화면을 그리지 않는다. 이름을 비켜 Code 탭의 `brainware` 화면을 지킨다 (플러그인 서버 `plugin:brainware:brainware`와도 겹치지 않는다). 그래서 `make mcpb`는 Desktop 이름이 `brainware`와 겹치면 멈춘다.
- 옛 이름 "Brainware" 확장에서 바꿨다면 Desktop을 **Cmd+Q로 완전히 껐다 켠다**. Desktop은 켜진 뒤로 본 확장 이름을 기억해, 다시 켜기 전까지는 옛 이름이 Code 탭의 `brainware` 화면을 계속 막는다 (확장 끄고 켜기 · 창 닫기로는 안 풀린다).
- Code 탭 도구 목록에 "Brainware Chat"이 함께 보이면, Code 탭에서는 플러그인(또는 `brainware`) 쪽만 화면이 뜬다 (Brainware Chat 쪽은 글로만 나온다).
- 채팅에서는 "Brainware 학습 대시보드 보여 줘"처럼 말로 부른다.
- 설명은 영어로 보인다 — 묶음에 한국어 설명도 넣었지만 Desktop이 아직 언어별 설명을 읽지 않는다.
- 제작자는 "알 수 없는 개발자"로 보인다 — 서명하지 않은 묶음이라서다 (지금 Desktop은 서명한 묶음을 열지 못한다).
- 설정 파일(`claude_desktop_config.json`)에 `bw`를 더해 둔 적이 있으면 그 항목을 지운다. 둘 다 있으면 같은 서버가 두 번 뜬다.
- Desktop은 훅이 없어서, 모름은 서버 안내문대로 AI가 확실할 때만 묻는다.

채팅 안 화면(MCP Apps)을 지원하는 판이면 `brain_map`이 점과 선 지도를 함께 띄운다 (점을 누르면 그 개념이 확대된다). 이름을 주면 그 개념(`brain_map("LangGraph")`)이나 그 분야만 본다. 안 떠도 글과 로컬 화면으로 끝낼 수 있다.

### 로컬 화면 (브라우저 · Hide)
```sh
brainware web     # 출력된 http://127.0.0.1:<포트>/?key=… 를 연다
```
첫 화면은 학습 대시보드, "깊이 보기"(`/deep`)에 지도 → 개념 → 복습 카드. AI가 없으므로 판정은 "내 판정"으로 남고, 다음에 MCP로 AI가 채점하면 따로 보인다.

### 학습 대시보드 (서버 없이)
`brainware dashboard` · MCP `dashboard`가 돌 때마다 `~/.brainware/dashboard.html` 한 파일을 다시 쓴다. 터미널에서는 아래 "터미널에서 화면 보기"대로 Brainware가 기본 브라우저로 열어 준다. 채팅 안 화면을 띄우는 앱(MCP Apps)에서는 `dashboard`를 부르면 같은 학습 대시보드이 채팅 안에 뜬다. 프로젝트를 2개 이상 등록했으면 오른쪽 위 `‹ n / N ›`로 프로젝트마다 넘겨 본다 (글 학습 대시보드은 가장 최근 프로젝트 하나와 다른 프로젝트 이름 한 줄).

### 터미널에서 화면 보기
터미널 `claude`처럼 채팅 안 화면이 뜨지 않는 곳에서 "학습 대시보드 보여 줘"라고 하면, 글 대시보드와 함께 대화마다 처음 한 번 묻는다: **🖼 화면 대시보드를 기본 브라우저로 열까요? [이번만 / 늘 열기 / 열지 않기]**. 고른 대로 Brainware가 직접 기본 브라우저에 열고, 답 끝에 열었는지 한 줄이 나온다. 같은 대화에서 다시 부르면 새 탭을 열지 않는다 (열려 있는 탭을 새로 고치면 지금 내용).

- 다시 열기: "화면 대시보드 열어 줘"라고 말하면 Brainware가 연다 (플러그인 · 직접 등록 어느 쪽이든). 터미널 명령으로는 `brainware dashboard --open` (플러그인만 깔았으면 `uvx --from brainware brainware dashboard --open`).
- 설정: "늘 열기 · 열지 않기"는 `~/.brainware/config.toml`에 남는다. 바꾸려면 `brainware dashboard --set-open ask|always|never` 또는 파일을 직접 고친다:
  ```toml
  [dashboard]
  open = "always"   # ask = 대화마다 처음 한 번 묻기 (기본) · always = 늘 열기 · never = 열지 않기
  ```
- 열지 않는 곳: 채팅 안 화면이 뜨는 앱(Desktop Code · Chat 탭 등, 채팅 안에 뜸), SSH · 원격 세션("원격 세션이라 열지 않았습니다"와 파일 경로), Orca 작업자 · `claude -p`(글만).
- AI가 다른 명령이나 다른 도구로 이 파일을 열지 않게, 결과 글에 "Brainware가 이미 처리했다"는 지시가 함께 간다.

| 칸 | 보이는 것 |
|---|---|
| 지금 | 프로젝트 · 지금 하는 작업 · 할 일 n/m |
| 따라가나 | 🤝 나란히 가는 중 · 🐢 이해가 뒤처지는 중 · 🛑 멈추고 복습할 때 + 한 문장 + 근거 셋(내 노트에 없는 개념 · 내가 남긴 부채 · 복습에서 맞힌 개념) |
| 오늘 먼저 이해할 3가지 | 펼치면 쓰인 곳 · 정리된 곳 · 지난 복습 · 복사해 쓰는 복습 명령 |
| 개념 지도 | 묶음 → 개념(있음 · 일부 · 없음) ↔ 정리된 노트. 노트는 제목 · 소제목으로만 맞춘 추정 |
| 7일 안에 숙지할 개념 | 노트가 없거나 복습에서 못 맞힌 것, 처음 쓴 날 + 7일 (모르면 날짜를 쓰지 않음). 사람이 남긴 막힌 것의 기한도 같은 표 |

- **개념**은 프로젝트 문서의 `시스템 구조` 표 "기술" 칸에서 뽑는다. 처음 쓴 날과 작업은 git 기록에서 (코드 위치의 첫 커밋).
- **AI가 막힌 것은 보이지 않는다.** 물은 대화가 모두 무인 반복(`loop-`)인 카드는 부채로 세지 않는다. 기술 칸의 기술과 짝이 맞으면 그 이름만 빌려 쓰고, 짝이 없으면 어디에도 나오지 않는다. 사람이 한 번이라도 물었거나 애매하면 사람의 것으로 남긴다.
- 쉬운 제목과 묶음은 AI가 `dashboard(organize=…)`로 붙인다 (`~/.brainware/topics.jsonl`에만, 개념을 새로 만들지 못함).
- 이미 아는 개념은 `brainware known <개념>`으로 뺀다 (MCP `dashboard`의 `known`). 모르는 개념은 `brainware unknown <개념>`으로 남긴다 (`known --undo`와 같다, MCP는 `known` + `yes=false` + `where=작업 폴더`). 구현하다 모르거나 막힌 개념이 보이면 AI가 "「개념」을 이 프로젝트의 모름으로 남길까요?"를 한 줄로 묻고, 고를 때만 남긴다. 작업 폴더(터미널은 지금 폴더)가 등록한 프로젝트 안이면 그 프로젝트 페이지에, 아니면 마지막 "학습 목록" 페이지에 보인다. 기록은 `~/.brainware`에만 남는다.
- 프로젝트 페이지에는 그 프로젝트의 카드 · 개념 · 남긴 모름만 나온다. 볼트 전체의 🕳 빈 개념 · 🏝 외딴 문서는 `brain_map`의 "노트 정리 거리"에서 본다.

할 일이 끝날 때 한 줄만 보려면 `brainware dashboard --line` (예: `🧬 🐢 이해가 뒤처지는 중 · 오늘: 🌱 … → 정리하기`). hook이나 자동화에서 부르면 된다.

💡 연결 제안은 학습 대시보드 오늘에도 뜬다. AI에게 "연결해"라고 하면 MCP `dashboard`의 `link`로 승인한다 (거절은 `yes=false`) (노트 · 카드는 그대로).

미루고 싶으면 `brainware defer <개념> --why "이유" [--until YYYY-MM-DD]` (MCP는 `dashboard`의 `defer` · `why` · `until`). 판정은 그대로, 그날까지 오늘 목록에서만 빠진다.

### 🛠 10분 만들기

복습을 맞힌 개념에도 "🛠 만든 적 없음"이 뜬다면, 그 개념으로 **AI 없이 10분 안에 끝나는 과제** 하나를 만들어 본다.
AI에게 "Checkpoint로 10분 만들기 하자"라고 하면 `review(make=true)`로 노트의 그 절을 받아 과제와 "다 됨" 기준을 만들고 고정한다 (`m-` 번호, 같은 개념으로 다시 시작하면 그 과제가 그대로 온다).
다 만들면 결과 링크(파일 경로 · 저장소 주소)와 한 줄 소감으로 `grade(id=m-…)` — 링크가 없으면 끝나지 않는다. "AI 없이"는 본인 표시다.
끝낸 기록은 `~/.brainware/makes.jsonl`에만 남고, 부족한 곳 · 개념 보기(지나온 길 🛠) · 프로젝트 보기(🛠 만듦)의 증거가 된다. 만든 것을 노트로 남기고 싶으면 "노트로 남겨 줘" (승인 뒤 `document`).

---

## 명령

| 명령 | 하는 일 |
|---|---|
| `brainware --version` | 설치된 버전 한 줄 |
| `brainware init` | 처음 설정: 볼트 경로 · 읽을 · 보호할 · 쓰기 폴더 · 템플릿 폴더를 묻고 `config.toml`을 만든다 |
| `brainware index` | 볼트 색인 (바뀐 것만) |
| `brainware notion` | Notion 색인 (읽기 전용 통합) |
| `brainware dashboard [--on 날짜] [--open] [--set-open ask·always·never]` · `gaps` | 학습 대시보드 (+ `~/.brainware/dashboard.html`, `--open`이면 기본 브라우저로 열기, `--set-open`은 터미널에서 열지 설정) · 부족한 곳 일곱 가지 |
| `brainware link [--yes · --no · --undo 번호]` | 💡 연결 제안: 노트 초안이 (이름을 바꿔도) 지식 저장소로 옮겨지면 알아채 제안, 승인하면 Brainware 기록(`links.jsonl`)에만 남는다. 정한 것은 `--undo`로 되돌린다 |
| `brainware known <개념> [--undo]` | 이미 아는 개념: 숙지할 것에서 뺀다 |
| `brainware unknown <개념>` | 모르는 개념을 남긴다 (지금 폴더가 든 등록 프로젝트 몫, 밖이면 학습 목록): 남긴 날 + 7일이 마감 |
| `brainware hooks install · uninstall · status [--yes] [--command …]` | Claude Code 훅 켜기 · 끄기 · 보기: 사람이 개념을 물으면 AI가 확실할 때만 답 끝에 남길지 묻게 한다. 승인 뒤 전역 `~/.claude/settings.json`에 Brainware 줄만 쓴다 (플러그인이 켜져 있으면 쓰지 않는다). `status`는 플러그인 켜짐과 겹치는 등록 · 훅 줄, 또는 훅 · MCP 등록의 판과 남은 옛 `bw` 등록을 보여 준다 |
| `brainware defer <개념> --why …` | 미룸(이유): 판정은 그대로, 그날까지 오늘에서 뺀다 |
| `brainware find <용어> [--alias <별칭> …] [--json]` | 용어에 닿는 노트와 이은 근거 (`same_title` · `same_concept` · `linked` · `title_has` · `heading_has`). `--json`은 다른 도구가 읽는 형식이고 `schema` 값(`brainware.find/1`)이 붙는다 — 칸을 더할 때는 번호가 그대로, 빼거나 뜻을 바꾸면 큰 번호가 오른다 |
| `brainware evidence <개념> [--alias <별칭> …] [--json]` | 개념의 이해 증거: 노트 · 복습 기록(날짜 · 결과) · 🔁 기억함(생긴 다음 날 이후 힌트 없이 맞힘)과 그날 · 10분 만들기 기록 · Brainware에 남긴 모름(`unknown`, 남긴 날). `--json`은 `brainware.evidence/1`. 카드를 닫을지는 적지 않는다 — 카드 주인(사람 · LanternSpec)이 정한다 |
| `brainware show <개념>` | 이어진 것과 근거 (🔗 링크 · 🗂 같은 묶음 · 👻 드문 말 = 추정) + 지나온 길 (생김 · 물음 · 초안 · 옮김 · 연결 · 복습 · 🛠 만듦) |
| `brainware make <개념> · --done m-… --link <결과> [--note 소감] · --log` | 10분 만들기: 고정된 과제 보기(없으면 노트 절과 AI에게 붙여 넣을 부탁) · 끝내기 · 끝낸 기록 |
| `brainware review <개념>` | 질문 고정 → 답(힌트 h · 모르면 ?) → 노트와 견주어 말한 항목 표시 → 1 · 7 · 30일 |
| `brainware log [--pending] [--by-surface] [--notes]` | 복습 기록 (모든 앱이 한 기록에). `--notes`는 만든 · 거절한 노트 |
| `brainware note [번호] [--no]` | 노트 초안: 목록 · 그 초안의 확인 화면을 브라우저로 열고 정해질 때까지 기다림 (화면에서 고쳐 저장 · 버리기) · `--no` 거절 |
| `brainware web` | 로컬 화면 (첫 화면 학습 대시보드, `/deep` 지도 · 복습) |
| `brainware audit snapshot` · `compare` | 노트 · Notion이 바뀌지 않았는지 전후로 견준다 (파일 해시 비교) |

## 개발

저장소를 받아 고칠 때:

```sh
git clone https://github.com/Jungjihyuk/Brainware.git && cd Brainware
uv sync
uv run brainware init            # 받은 코드로 실행할 때는 uv run을 붙인다
uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest
```

받은 코드를 앱에서 써 보려면 설치본을 그 코드의 사본으로 바꾼다: `uv tool install --force --reinstall --from <받은 폴더> brainware` (`--reinstall`은 같은 판 번호여도 코드를 새로 짓게 한다. MCP · 훅이 함께 바뀐다, 이후 받은 폴더의 브랜치를 바꿔도 설치본은 그대로). 배포판으로 되돌리기: `uv tool install --force brainware`.
플러그인 파일(`plugin/`)을 고쳐 보려면 한 세션만 `claude --plugin-dir <받은 폴더>/plugin`으로 띄우거나, 받은 폴더를 마켓으로 더해 깐다: `claude plugin marketplace add <받은 폴더>` → `claude plugin install brainware@co-lantern`. 플러그인은 받은 코드가 아니라 `plugin/`에 적힌 PyPI 판을 부른다. 판은 `make release`가 `scripts/plugin_version.py`로 `pyproject.toml`과 함께 맞춘다.
테스트는 실제 볼트 · Notion · 네트워크 없이 돈다 (가짜 볼트 · 가짜 Notion API).
