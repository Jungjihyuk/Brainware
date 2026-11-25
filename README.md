# 🧬 Brainware

Obsidian · Notion 문서와 LanternSpec 기록을 **읽기만** 해서 뇌 지도로 잇고, 부족한 곳을 보여 주고, 바로 복습하게 하는 도구.
MCP(AI 앱 안) · 로컬 화면(브라우저) · 터미널, 세 길로 같은 기록을 쓴다.

> 무엇을 왜 만드는지: 볼트의 `3. Projects/LanternSpec/01-Definition/Brainware MCP 정의서.md`
> 만드는 순서와 수락 기준: [PLAN.md](PLAN.md)

---

## 읽기 전용 약속

Brainware는 **당신의 노트를 고치지도, 지우지도 않는다.** Brainware 코드에는 볼트 · Notion에 쓰는 길이 아예 없다.
새 노트는 사람이 승인하면 원천 도구(LanternSpec `knowledge write`)가 새로 만들기만 하고, Brainware는 그것을 알아채 연결을 제안한다. 승인된 연결은 Brainware 자기 기록(`~/.brainware/`)에만 남는다. (2차 방향: [`docs/정의서 보충.md`](docs/정의서%20보충.md))

| 무엇 | 어떻게 지키나 |
|---|---|
| Obsidian 볼트 | 파일을 읽기 모드로만 연다. 볼트를 읽는 길은 `Scope` 하나뿐이고, 파일을 쓰는 코드는 `store/`(기록 폴더)에만 있다 — 테스트가 가로채기 · 코드 검사로 확인한다 |
| 닫힌 폴더 | `4. Work` · `1. Life Canvas`는 열지도 · 나열하지도 않는다. 색인 · 화면 · 도구 응답 어디에도 나오지 않는다 |
| Notion | `GET` · `POST /v1/search` · `POST /v1/databases/{id}/query`만 보낸다. 그 밖의 요청은 보내기 전에 거부한다. 통합은 **콘텐츠 읽기 권한만** 주고 만든다 |
| LanternSpec 프로젝트 | 부채 카드 · 할 일 문서를 읽기만 한다 (`lanternspec` 패키지를 import하지 않음) |
| 자기 기록 | `~/.brainware/`에만 쓴다. 기록 폴더가 볼트 안이거나 볼트를 품으면 **시작하지 않는다** |
| 토큰 | Notion 토큰은 macOS 키체인에서만 읽고, 로그 · 기록 · 화면 · 도구 응답에 나오면 가린다 |
| 로컬 화면 | `127.0.0.1`에서만 열고, 실행마다 새 열쇠, 다른 출처 · 다른 Host 요청은 거절 |
| 확인 | `brainware audit snapshot` → … → `brainware audit compare`가 "변경 0"이면 그 사이 원천이 바뀌지 않았다 |

---

## 설치

[uv](https://docs.astral.sh/uv/)가 필요하다.

```sh
git clone <이 저장소> Brainware && cd Brainware
uv sync
```

기록 폴더와 볼트 경로를 적는다 (`~/.brainware/config.toml`):

```toml
[vault]
path = "/Users/<나>/Documents/life/MY_BRAIN"
allow = ["2. Study", "3. Projects"]
deny = ["4. Work", "1. Life Canvas"]

# LanternSpec 프로젝트를 등록하면 오늘 할 것에 🌱 · 🤖가 들어간다 (선택)
[projects]
paths = ["/Users/<나>/Documents/GitHub/Brainware/trial/stock-journal"]
```

색인하고 확인한다:

```sh
uv run brainware index          # 두 번째부터는 바뀐 파일만 다시 읽는다
uv run brainware today          # 오늘 할 것 (최대 3개)
uv run brainware show "Checkpoint"
```

### Notion (선택)
1. Notion에서 Brainware 전용 통합을 **콘텐츠 읽기만** 켜서 만들고, 읽힐 페이지에 연결한다
2. 토큰은 직접 키체인에 넣는다 (값을 AI에게 주지 않는다. 끝의 `-w`가 값을 묻는다):
   ```sh
   security add-generic-password -s brainware-notion -a brainware -w
   ```
3. `uv run brainware notion`

---

## 세 앱에 연결하기 (MCP)

MCP 서버는 `brainware-mcp`(stdio)이고, 도구는 다섯 개다:
`show_map` · `what_to_grow` · `show_concept` · `start_question` · `record_answer`.
화면을 못 띄우는 앱에서도 도구의 글 결과만으로 복습까지 끝낼 수 있다.

### 1. Claude Code
이 저장소에는 프로젝트 범위 설정 [`.mcp.json`](.mcp.json)이 있다. 이 폴더에서 `claude`를 열면 `brainware` 서버를 쓸지 묻는다 → 허용.

다른 폴더에서도 쓰려면:
```sh
claude mcp add brainware -- uv run --directory /Users/<나>/Documents/GitHub/Brainware brainware-mcp
```

### 2. Codex (CLI · 데스크톱)
`~/.codex/config.toml`에 더한다:
```toml
[mcp_servers.brainware]
command = "uv"
args = ["run", "--directory", "/Users/<나>/Documents/GitHub/Brainware", "brainware-mcp"]
```
설정을 고치지 않고 한 번만 쓰려면 `codex -c 'mcp_servers.brainware.command="uv"' -c 'mcp_servers.brainware.args=[…]'`.

### 3. Claude Desktop
`~/Library/Application Support/Claude/claude_desktop_config.json`의 `mcpServers`에 더한다.
Desktop은 셸의 PATH를 모를 수 있어 `uv`를 **절대 경로**로 적는다 (`which uv`):
```json
{
  "mcpServers": {
    "brainware": {
      "command": "/opt/homebrew/bin/uv",
      "args": ["run", "--directory", "/Users/<나>/Documents/GitHub/Brainware", "brainware-mcp"]
    }
  }
}
```
채팅 안 화면(MCP Apps)을 지원하는 판이면 `show_map`이 지도 화면을 함께 띄운다. 안 떠도 글과 로컬 화면으로 끝낼 수 있다.

### 로컬 화면 (브라우저 · Hide)
```sh
uv run brainware web     # 출력된 http://127.0.0.1:<포트>/?key=… 를 연다
```
지도 → 개념 → 복습 카드. AI가 없으므로 판정은 "내 판정"으로 남고, 다음에 MCP로 AI가 채점하면 따로 보인다.

---

## 명령

| 명령 | 하는 일 |
|---|---|
| `brainware index` | 볼트 색인 (바뀐 것만) |
| `brainware notion` | Notion 색인 (읽기 전용 통합) |
| `brainware today` · `gaps` | 오늘 할 것 · 부족한 곳 일곱 가지 |
| `brainware show <개념>` | 이어진 것과 근거 (🔗 링크 · 🗂 같은 묶음 · 👻 드문 말 = 추정) |
| `brainware project [폴더]` | LanternSpec 프로젝트: 아는 것 / 자라는 중 / 모르는 것, 🤖 AI만 함 |
| `brainware review <개념>` | 질문 고정 → 답 → 힌트 → 판정 → 1 · 7 · 30일 |
| `brainware log [--pending] [--by-surface]` | 복습 기록 (모든 앱이 한 기록에) |
| `brainware web` | 로컬 화면 |
| `brainware audit snapshot` · `compare` | 원천 지문 — 노트가 바뀌지 않았는지 |

## 개발

```sh
uv run ruff format --check . && uv run ruff check . && uv run pyright && uv run pytest
```
테스트는 실제 볼트 · Notion · 네트워크 없이 돈다 (가짜 볼트 · 가짜 Notion API).
