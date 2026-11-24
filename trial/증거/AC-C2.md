# AC-C2 증거 — Codex CLI에서 같은 일 (MCP로 오늘 할 것 · 복습 하나)

상태: 🧑 (2026-11-25). Codex CLI는 Brainware MCP 서버를 알아본다. **모델을 쓸 수 없어** 대화로 도구를 부르는 데까지는 못 갔다.

## 막힌 것
- 사용자 설정의 기본 모델 `gpt-6.1-sol`(`~/.codex/config.toml` 1줄, 읽기만 함)로 `codex exec`를 돌리면:
  `ERROR: The 'gpt-6.1-sol' model is not supported when using Codex with a ChatGPT account.`
- 이번 실행에서만 `-m`으로 `gpt-6.1` · `gpt-6` · `gpt-5.5` · `gpt-5`도 시도했지만 같은 오류 → 계정 · 요금제에서 쓸 수 있는 모델을 사람이 골라야 한다 (8장: 로그인 · 설정은 🧑)

## 된 것 (설정 파일을 고치지 않고 `-c`로 이번 실행에만)
```
$ codex -c 'mcp_servers.brainware.command="uv"' -c 'mcp_servers.brainware.args=[…, "brainware-mcp"]' -c 'mcp_servers.brainware.env={BRAINWARE_HOME=…}' mcp list
Name       Command  Args                                                                     Env                   Cwd  Status   Auth       
brainware  uv       run --directory /Users/jihyeok/Documents/GitHub/Brainware brainware-mcp  BRAINWARE_HOME=*****  -    enabled  Unsupported
```
Codex CLI 0.167.2.

## 사람이 할 일
1. Codex에서 쓸 수 있는 모델을 정한다 (`codex`를 열어 `/model`, 또는 로그인 방식 확인)
2. `~/.codex/config.toml`에 아래를 **직접** 더한다 (루프는 사용자 앱 설정을 고치지 않는다):
   ```toml
   [mcp_servers.brainware]
   command = "uv"
   args = ["run", "--directory", "/Users/jihyeok/Documents/GitHub/Brainware", "brainware-mcp"]
   ```
3. `codex`에서 "brainware로 오늘 키울 것 보여 줘" → 복습 하나 → `brainware log`에서 `surface`가 `mcp:codex…`인지 본다
   - 설정을 더하기 싫으면 위의 `-c` 세 줄을 붙여 `codex`를 열어도 된다
