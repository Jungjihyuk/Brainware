# Brainware — Claude Code 플러그인

Second Brain(Obsidian · Notion) 노트를 읽기만 하며 학습 대시보드 · 뇌 지도 · 복습을 돕는 Brainware를 Claude Code에 붙인다.

- MCP 서버 `brainware` — PyPI의 `brainware`를 판까지 고정해 `uvx`로 띄운다 (도구 `mcp__plugin_brainware_brainware__*`)
- 훅 두 개 (UserPromptSubmit · Stop) — 사람이 개념을 물으면 AI가 확실할 때만 답 끝에 모름으로 남길지 묻게 하고, 물은 것을 기록한다. 같은 판을 부른다

필요한 것: [uv](https://docs.astral.sh/uv/) (`uvx`가 PATH에). 처음 한 번 `uvx --from brainware brainware init`으로 볼트를 설정한다.

설치 · 옮기기 · 노트를 지키는 약속은 저장소 [README](https://github.com/Jungjihyuk/Brainware#설치)에 있다.
