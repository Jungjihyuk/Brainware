# 변경 이력

Brainware의 버전별 변경 사항을 기록합니다.
형식은 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/)를 따르고, 버전은 [유의적 버전](https://semver.org/lang/ko/)을 따릅니다.

## [Unreleased]

## [0.1.0] - 2026-12-01

### 추가

- **PyPI 첫 배포 — `uvx --from brainware …`로 저장소 없이 설치한다.** `uvx --from brainware brainware init`으로 처음 설정하고, `claude mcp add bw -s user -- uvx --from brainware brainware-mcp`로 Claude Code에 붙인다.
- **MCP 도구 다섯 개** — `brain_map`(뇌 지도) · `checkpoint`(상황판) · `review`(복습 시작, 질문 고정) · `grade`(답 채점 · 기록) · `document`(이해한 것을 노트 초안으로 내밀기).
  - 새 노트는 사람이 승인할 때만, 설정에 적은 쓰기 폴더에 새 파일로만 생긴다.
- **Obsidian 볼트 · Notion 읽기** — 읽을 폴더(`allow`)만 읽고 닫은 폴더(`deny`)는 열지도 나열하지도 않는다. Notion은 읽기 전용 요청만 보낸다.
- **세 길로 같은 기록** — MCP(AI 앱 안) · 로컬 화면(`brainware web`) · 터미널(`brainware checkpoint` · `tui` · `review` …).
- **LanternSpec 프로젝트 읽기** — 부채 카드 · 할 일 문서로 프로젝트에서 쓰는 개념을 모은다 (없어도 된다).
- **원천이 바뀌지 않았는지 확인** — `brainware audit snapshot` · `compare`.

[Unreleased]: https://github.com/Jungjihyuk/Brainware/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Jungjihyuk/Brainware/releases/tag/v0.1.0
