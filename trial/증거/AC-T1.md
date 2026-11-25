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
