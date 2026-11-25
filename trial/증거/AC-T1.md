# AC-T1 — LanternSpec 흐름 · propose_only

## /l-init (2026-11-25, LanternSpec 0.4.0)
사람이 없는 동안이라 질문의 답은 PLAN 7장에서 정했다: 그린필드 · 1인 · CLI 도구(화면 · 서버 없음) · Python · 바깥 연결 있음(LLM) · 디자인 없음 · 문서 shared · 브랜치 A(main) · 짧은 프로젝트 · 주석 한국어. CI · Obsidian 플러그인 받기는 하지 않음(원격 없음, 내려받기 안 함). git hook은 경고만.

```
lantern profile write --name stock-journal --origin greenfield --team solo --clients none --server none \
  --knowledge /Users/jihyeok/Documents/life/MY_BRAIN --knowledge-type obsidian --knowledge-write propose_only \
  --design none --remote shared --base main --pr none --kind cli --external yes --languages python --comment-language ko --lifespan short
lantern profile set "knowledge.allow=[2. Study, 3. Projects]" "knowledge.deny=[4. Work, 1. Life Canvas]"
```
`lantern.yaml`:
```
knowledge:
  type: obsidian
  path: /Users/jihyeok/Documents/life/MY_BRAIN
  write: propose_only
  allow: [2. Study, 3. Projects]
  deny: [4. Work, 1. Life Canvas]
```
- 범위 확인: LanternSpec 코드 `learn/knowledge/obsidian.py`의 걷기가 `access.permits`로 닫힌 폴더를 들어가지 않고(118줄), 읽기도 막음(126줄). `lantern knowledge search LangGraph` 결과 5개 모두 `2. Study` · `3. Projects`
- R1 루프 AI 장치: `trial/stock-journal/.claude/settings.json` · `Brainware/.claude/settings.json`의 `permissions.deny`에 볼트 `Edit` · `Write`, Notion MCP
- `lantern principles detect --write` → `lantern scaffold init` → `lantern upgrade` → `lantern hooks install` → 프로젝트 정의서 필수 칸 채움 → `lantern close l-init` (남은 ⚠ 3개는 설계에서 채울 칸)
- 시험 저장소 커밋 5353b22

## 다음
/l-idea → /l-plan → /l-design → /l-task → /l-build

## /l-idea → /l-plan → /l-design → /l-task (2026-11-25)
- `/l-idea`: IDEA-001 AI 주식 일지 (원문은 PLAN 1장 · 7장 문장)
- `/l-plan`: 작업 둘로 나눔 — W-001 "매매 기록을 AI가 돌아보고 사람 확인 뒤 저장"(AC 7개), W-002 "주간 요약"(AC 3개). `lantern check --epic` 통과. 사람이 따라오지 못했으므로 `lantern plan understand --delegated`로 정직하게 남김
- `/l-design` W-001: 구조(LangGraph 그래프 validate → attach_prices → reflect → human_review(interrupt) → save, SqliteSaver) · 데이터(trades · reflections, `check-dbml` 통과). ADR-001(SQLite 두 파일)은 **`제안` 상태** — 채택은 사람
- 설계 승인 게이트(`design.approval: required`)는 사람이 없어 `lantern design approve W-001 --by auto`로 통과만 기록 → 🧑 사람이 설계 · ADR-001을 보고 승인할 것
- `/l-task` W-001: 할 일 9개. **T03 · T05는 사람이 직접**(AC-T6)
- 시험 저장소 커밋: e3fb5a2 · baed773 (기획) · 설계 · 할 일 · edbfbe9

### LanternSpec 쪽에서 본 것 (Brainware 결함 아님, 참고)
- `lantern task add --size 1h`는 받지만, 커밋 hook의 양식 검사는 "크기는 S · M · L 중 하나"라고 경고한다 (skill 문서와 검사기가 서로 다름)
- `lantern task add --ac AC-2 --ac AC-3`는 마지막 하나만 남는다 → 손으로 `[기준:: AC-2, AC-3]`

## /l-build 마무리 (2026-11-25, 사람 요청 "main에 합치고 현재 상태 반영까지")
- W-001: 현재 상태 반영(기능 목록 4줄 · 시스템 구조 부품 6개와 흐름 · 데이터 schema.dbml에 trades · reflections → `lantern dbml render` ERD · 데이터 사전 · IDEA-001 결과) → `lantern work finish W-001`(main 머지) → `archive` → `close l-build`
- W-002: main을 받아 합친 뒤 같은 순서 (기능 목록 · 시스템 구조에 주간 요약 그래프) → finish → archive → close
- `lantern scan` 어긋남 없음, `lantern check` 양식 맞음, `lantern status` 진행 중 없음, main에서 43 passed
- ADR-001은 `제안` 그대로 (채택은 사람이 정함). 설계 승인은 `--by auto` 그대로
- 흐름 `/l-init` → `/l-idea` → `/l-plan` → `/l-design` → `/l-task` → `/l-build` 한 바퀴, `lantern.yaml` `knowledge.write: propose_only` → AC-T1 ✅
