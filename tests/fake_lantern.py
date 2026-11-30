"""가짜 LanternSpec 프로젝트 (LanternSpec 0.2.x 템플릿 형식을 따름)."""

from __future__ import annotations

from pathlib import Path

from vault_defaults import PERSON

CARD = """---
id: {id}
type: debt
kind: 이해
status: {status}
created: 2026-11-20
updated: 2026-11-24
links: ["[[{work}]]"]
template: 부채 카드
area: ai
aliases: {aliases}
owner: ""
ask_count: {asks}
note: ""
work: ["[[{work}]]"]
last_asked: 2026-11-24
---
# 📒 {id} {name}

> [!abstract] 한눈에 보기
> {{{{이 기술이 무엇이고 왜 쓰는지 한 줄 (필수)}}}}

## 어디서 나왔나
- 2026-11-20 [[{work}]] · 체크포인터 설정하다가

## 지금 이해한 것
> [!guide]- ✍️ 문서 작성법 — 이해한 만큼 내 말로
> 지금 이해한 만큼을 내 말로 쓴다.

{explain}

## 복습 · 공부 제안
- 나중에
"""

TASKS = f"""---
type: tasks
---
# 할 일

- [x] W-001-T01 상태 스키마 정하기 [크기:: 1h] [한 사람:: claude-opus-5-5]
- [x] W-001-T02 체크포인터 붙이기 [크기:: 4h] [한 사람:: {PERSON}]
- [ ] W-001-T03 재개 흐름 [크기:: 4h] [먼저:: T02]
```
- [x] W-001-T99 코드 블록 안은 할 일이 아님 [한 사람:: {PERSON}]
```
"""

TASKS2 = f"""# 할 일
- [x] W-002-T01 구조화된 출력 스키마 [한 사람:: gpt-5, claude-sonnet-5-5]
- [x] W-002-T02 프롬프트 다듬기 [한 사람:: codex]
- [x] W-002-T03 리듀서 [한 사람:: {PERSON}, claude-opus-5-5]
"""


def make_project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "lantern.yaml").write_text(
        "project:\n  name: sample-app\ndocs:\n  root: docs/\n  remote: local\n"
        "knowledge:\n  write: propose_only\n",
        encoding="utf-8",
    )
    docs = root / "docs"
    cards = docs / "📒 부채" / "카드"
    cards.mkdir(parents=True)
    w1 = "W-001 체크포인트로 이어 쓰기"
    w2 = "W-002 AI 돌아보기"
    specs = [
        ("D-001", "Checkpoint", "처음", '["체크포인터"]', 1, w1, ""),
        ("D-002", "Structured Output", "되물음", "[]", 3, w2, ""),
        ("D-003", "Reducer", "처음", "[]", 1, "W-009 없는 작업", "리듀서는 상태를 합치는 함수다."),
        ("D-004", "Interrupt", "연습 중", "[]", 2, "W-009 없는 작업", ""),
        ("D-005", "Prompt Template", "처음", "[]", 1, w2, ""),
    ]
    for cid, name, status, aliases, asks, work, explain in specs:
        (cards / f"{cid} {name}.md").write_text(
            CARD.format(
                id=cid,
                name=name,
                status=status,
                aliases=aliases,
                asks=asks,
                work=work,
                explain=explain,
            ),
            encoding="utf-8",
        )
    for w, text in ((w1, TASKS), (w2, TASKS2)):
        d = docs / "2. 작업" / w
        d.mkdir(parents=True)
        (d / "할 일.md").write_text(text, encoding="utf-8")
    return root
