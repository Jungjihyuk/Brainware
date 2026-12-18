"""이해 페이스와 마감, 글 대시보드.

- 세 상황(나란히 · 뒤처짐 · 멈춤)에서 맞는 판정과 이유 한 줄. 점수 없이 사실 숫자만
- 열린 막힌 것마다 마감과 이유. 사람이 적은 예정일이 없으면 지어낸 날짜 0
- 안 끝난 할 일이 열린 막힌 것을 쓰면 짚는다. 제목 글자로만 맞춘 것은 추정
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from brainware.core.model import Debt, Doc, Project, Task
from brainware.graph.concepts import build_concepts
from brainware.graph.edges import Graph, build_graph
from brainware.graph.project import project_signals
from brainware.status import pace
from brainware.status.gaps import Review, Signals, find_gaps
from brainware.status.pace_rules import CHECK_DAYS, Walk

TODAY = date(2026, 12, 10)
AI = "claude-opus-5-5"


def day(n: int) -> date:
    """오늘에서 n일 전."""
    return TODAY - timedelta(days=n)


def at(n: int, hour: int = 10) -> datetime:
    return datetime.combine(day(n), datetime.min.time()).replace(hour=hour)


def debt(i: int, name: str, born: date | None, works: list[str], **kw: object) -> Debt:
    return Debt(ref=f"p:D-{i:03}", id=f"D-{i:03}", name=name, project="p", source="도구",
                works=works, created=born, **kw)  # type: ignore[arg-type]  # fmt: skip


def task(tid: str, title: str, *, done_days_ago: int | None = None, **kw: object) -> Task:
    finished = at(done_days_ago) if done_days_ago is not None else None
    return Task(tid, tid.rsplit("-T", 1)[0], title, finished is not None, [AI],
                finished=finished, **kw)  # type: ignore[arg-type]  # fmt: skip


def project(debts: list[Debt], tasks: list[Task]) -> Project:
    works = {t.work: f"작업 {t.work}" for t in tasks}
    return Project(Path("p"), "p", "도구", debts, tasks, works)


def graph(p: Project, docs: list[Doc] | None = None) -> Graph:
    docs = docs or []
    return build_graph(build_concepts(docs, p.debts), docs, p.debts)


def dashboard(p: Project, reviews: list[Review] | None = None) -> pace.Dashboard:
    g = graph(p)
    reviews = reviews or []
    asked, uses = project_signals(p, TODAY)
    gaps = find_gaps(g, Signals(reviews=reviews, asked=asked, uses=uses), TODAY)
    return pace.dashboard(p, g, reviews, gaps, TODAY)


# --- 세 상황 ----------------------------------------------------------------------


def test_together_when_understanding_keeps_up() -> None:
    p = project(
        [debt(1, "체크포인터", day(3), ["W-001"])],
        [
            task("W-001-T01", "저장", done_days_ago=3),
            task("W-001-T02", "이어 쓰기", done_days_ago=2),
        ],
    )
    # 생긴 다음 날 이후 힌트 없이 맞혔다 → 🔁 기억함
    b = dashboard(p, [Review("체크포인터", day(1), correct=True)])
    assert b.pace.walk == Walk.TOGETHER
    assert (b.pace.done, b.pace.understood, b.pace.opened) == (2, 1, 1)
    assert b.pace.reason == "열린 막힌 것이 없다"
    assert b.deadlines == []


def test_behind_when_debts_pile_up() -> None:
    p = project(
        [debt(1, "체크포인터", day(3), ["W-001"]), debt(2, "리듀서", day(2), ["W-001"])],
        [task("W-001-T01", "저장", done_days_ago=2)],
    )
    b = dashboard(p)
    assert b.pace.walk == Walk.BEHIND
    assert (b.pace.balance_before, b.pace.balance_now) == (0, 2)
    assert "막힌 것 2개 생김 · 이해 0개" in b.pace.reason and "0 → 2" in b.pace.reason


def test_behind_when_same_day_hint_does_not_count() -> None:
    # 생긴 날 바로 맞힌 것 · 힌트를 쓴 것은 기억함이 아니다
    p = project([debt(1, "체크포인터", day(3), ["W-001"])], [task("W-001-T01", "저장")])
    b = dashboard(p, [Review("체크포인터", day(3), correct=True),
                  Review("체크포인터", day(1), correct=True, hint_used=True)])  # fmt: skip
    assert b.pace.understood == 0 and b.pace.walk == Walk.BEHIND


def test_stop_when_overdue_and_used_soon() -> None:
    p = project(
        [debt(1, "노드 다시 시도", day(CHECK_DAYS + 3), ["W-002"], aliases=["RetryPolicy"])],
        [
            task("W-002-T01", "가격 읽기", done_days_ago=9),
            task("W-002-T02", "재시도 붙이기", after=["W-002-T01"]),  # 먼저 할 일이 끝나 곧 시작
        ],
    )
    b = dashboard(p)
    assert b.pace.walk == Walk.STOP
    assert "「노드 다시 시도」 확인 기한이 지났고" in b.pace.reason
    # 오늘 맨 위는 ⏳ 확인할 때
    assert b.today[0].label == "확인할 때" and b.today[0].concept == "노드 다시 시도"


def test_overdue_but_not_used_soon_is_behind_not_stop() -> None:
    p = project(
        [debt(1, "노드 다시 시도", day(CHECK_DAYS + 3), ["W-002"])],
        [
            task("W-002-T01", "가격 읽기", done_days_ago=9),
            task("W-002-T02", "재시도 붙이기", after=["W-005-T01"]),  # 다른 작업의 일이 먼저
            task("W-005-T01", "먼저 할 일"),  # 이 막힌 것과 상관없는 작업
        ],
    )
    b = dashboard(p)
    assert b.pace.walk == Walk.BEHIND and "확인 기한이 지났다" in b.pace.reason


# --- 마감 · 지어낸 날짜 0 ----------------------------------------------------------


def test_deadline_uses_only_written_dates() -> None:
    p = project(
        [
            debt(1, "체크포인터", day(2), ["W-001"]),  # ① 생긴 날 + 7일
            debt(2, "리듀서", None, ["W-003"]),  # 날짜 없음 · 쓰는 할 일에 예정일 없음
            debt(3, "인터럽트", day(1), ["W-004"]),
        ],
        [
            task("W-001-T05", "남은 일"),
            task("W-003-T01", "주간 합치기"),
            task("W-004-T01", "사람 확인", planned_start=day(-1), due=day(-3)),  # 사람이 적은 날짜
        ],
    )
    dls = {d.debt.id: d for d in dashboard(p).deadlines}
    assert dls["D-001"].on == day(2) + timedelta(days=CHECK_DAYS)
    assert dls["D-001"].why == f"생긴 지 {CHECK_DAYS}일 안에 확인"
    assert dls["D-001"].before == "「남은 일」 시작 전"  # 날짜 없는 기한은 글로만
    assert dls["D-002"].on is None and dls["D-002"].why == "「주간 합치기」 시작 전"
    assert dls["D-003"].on == day(-1) and dls["D-003"].why == "「사람 확인」 시작 예정"
    assert dls["D-003"].soon and not dls["D-003"].overdue
    # 지어낸 날짜 0: 나온 날짜는 모두 생긴 날 + 7 또는 사람이 적은 예정일
    allowed = {day(2) + timedelta(days=CHECK_DAYS), day(1) + timedelta(days=CHECK_DAYS),
               day(-1), day(-3)}  # fmt: skip
    assert {d.on for d in dls.values() if d.on} <= allowed


def test_known_debts_have_no_deadline() -> None:
    p = project([debt(1, "체크포인터", day(5), ["W-001"])], [task("W-001-T02", "남은 일")])
    b = dashboard(p, [Review("체크포인터", day(1), correct=True)])
    assert b.deadlines == []


# --- 앞으로 막힐 곳 ----------------------------------------------------------------


def test_ahead_marks_guesses() -> None:
    p = project(
        [debt(1, "노드 다시 시도", day(1), ["W-002"], aliases=["RetryPolicy"])],
        [
            task("W-002-T03", "남은 정리"),  # 같은 작업 → 확실
            task("W-007-T01", "RetryPolicy 시간 늘리기"),  # 제목에 별칭 → 추정
            task("W-007-T02", "상관없는 일"),
            task("W-002-T01", "끝난 일", done_days_ago=1),  # 끝난 것은 아니다
        ],
    )
    ahead = {(u.task.id, u.guess) for u in dashboard(p).ahead}
    assert ahead == {("W-002-T03", False), ("W-007-T01", True)}


# --- 글 대시보드: 네 가지가 한 판에 -----------------------------------------------


def test_text_dashboard_has_four_parts() -> None:
    p = project(
        [debt(1, "노드 다시 시도", day(CHECK_DAYS + 3), ["W-002"])],
        [task("W-002-T01", "가격 읽기", done_days_ago=9, started=at(9, 9)),
         task("W-002-T02", "재시도 붙이기", after=["W-002-T01"])],
    )  # fmt: skip
    text = pace.render(dashboard(p))
    assert text.startswith("🏗 지금: p · 「작업 W-002」 [W-002] (할 일 1/2)")
    for part in ("따라가나  🛑 멈추고 복습할 때", "오늘 먼저 이해할", "언제까지", "앞으로 막힐 곳"):
        assert part in text
    assert "점수" not in text


# --- 검토 뒤 더한 경우: 기억함 정의 한 곳 · 잔고 · 앞으로 막힐 곳 · 오늘 순서 -------------


def test_known_debt_is_not_ahead() -> None:
    p = project([debt(1, "체크포인터", day(5), ["W-001"])], [task("W-001-T02", "남은 일")])
    b = dashboard(p, [Review("체크포인터", day(1), correct=True)])
    assert b.views[0].stage == "🔁 기억함" and b.ahead == []


def test_same_day_correct_is_not_remembered_anywhere() -> None:
    # 생긴 날 바로 맞힘: 프로젝트 보기도 페이스도 기억함이 아니다 (정의가 한 곳)
    p = project([debt(1, "체크포인터", day(3), ["W-001"])], [task("W-001-T02", "남은 일")])
    b = dashboard(p, [Review("체크포인터", day(3), correct=True)])
    assert b.views[0].stage != "🔁 기억함"
    assert b.pace.understood == 0 and b.pace.balance_now == 1
    assert [d.debt.id for d in b.deadlines] == ["D-001"]


def test_forgotten_debt_reopens() -> None:
    # 다음 날 맞혔다가 그 뒤 틀렸다 → 잊었다: 다시 열리고 기한이 다시 보인다
    p = project([debt(1, "체크포인터", day(6), ["W-001"])], [task("W-001-T02", "남은 일")])
    b = dashboard(p, [Review("체크포인터", day(4), correct=True),
                  Review("체크포인터", day(1), correct=False)])  # fmt: skip
    assert b.views[0].stage != "🔁 기억함"
    assert b.pace.balance_now == 1 and b.deadlines
    assert ("체크포인터", "W-001-T02") in {(u.debt.name, u.task.id) for u in b.ahead}


def test_undated_open_debt_counts_in_balance() -> None:
    p = project([debt(1, "리듀서", None, ["W-003"])], [task("W-003-T01", "주간 합치기",
                                                            after=["W-009-T01"]),
                                                       task("W-009-T01", "먼저")])  # fmt: skip
    b = dashboard(p)
    assert b.pace.balance_now == 1 and b.pace.walk == Walk.TOGETHER
    assert b.pace.reason != "열린 막힌 것이 없다"
    assert "열린 막힌 것 1개" in b.pace.reason


def test_today_puts_current_work_first() -> None:
    p = project(
        [
            debt(1, "오래된 것", day(CHECK_DAYS + 5), ["W-001"]),  # 다른 작업, 기한 지남
            debt(2, "지금 쓰는 것", day(1), ["W-002"]),  # 지금 작업, 기한 안 → 🌱
        ],
        [
            task("W-001-T01", "예전 일", done_days_ago=12),
            task("W-002-T01", "지금 일", started=at(0, 9)),
        ],
    )
    b = dashboard(p)
    assert b.work_tag == "W-002"
    assert [i.concept for i in b.today[:2]] == ["지금 쓰는 것", "오래된 것"]
    assert b.today[1].label == "확인할 때"


def test_current_work_non_urgent_marks_do_not_push_out_overdue() -> None:
    # 지금 작업의 막힌 것은 🤖 AI만 함 · 🌱 없음(노트 있음)뿐, 다른 작업의 확인 기한은 지났다
    note = Doc(ref="n/지금 쓰는 것.md", title="지금 쓰는 것", source="노트", area="n")
    p = project(
        [
            debt(1, "오래된 것", day(CHECK_DAYS + 5), ["W-001"]),
            debt(2, "지금 쓰는 것", day(1), ["W-002"]),
        ],
        [
            task("W-001-T01", "예전 일", done_days_ago=12),
            task("W-002-T01", "지금 일", done_days_ago=0, started=at(0, 9)),
        ],
    )
    g = graph(p, [note])
    asked, uses = project_signals(p, TODAY)
    gaps = find_gaps(g, Signals(asked=asked, uses=uses), TODAY)
    assert any(x.concept == "지금 쓰는 것" and x.mark.name == "AI_ONLY" for x in gaps)
    b = pace.dashboard(p, g, [], gaps, TODAY)
    assert b.work_tag == "W-002"
    assert b.today[0].concept == "오래된 것" and b.today[0].label == "확인할 때"


def test_defer_by_alias_hides_every_name() -> None:
    p = project(
        [debt(1, "노드 다시 시도", day(CHECK_DAYS + 3), ["W-002"], aliases=["RetryPolicy"])],
        [task("W-002-T01", "가격 읽기", done_days_ago=9)],
    )
    g = graph(p)
    asked, uses = project_signals(p, TODAY)
    gaps = find_gaps(g, Signals(asked=asked, uses=uses), TODAY)
    defers = {"RetryPolicy": pace.Defer("이번 주는 구현", TODAY + timedelta(days=1))}
    b = pace.dashboard(p, g, [], gaps, TODAY, defers)
    assert all(i.concept != "노드 다시 시도" for i in b.today)  # ⏳도 🌱도 빠진다
    assert b.deadlines[0].deferred is not None


def test_one_line() -> None:
    p = project(
        [debt(1, "노드 다시 시도", day(CHECK_DAYS + 3), ["W-002"])],
        [task("W-002-T01", "가격 읽기", done_days_ago=9),
         task("W-002-T02", "재시도 붙이기", after=["W-002-T01"])],
    )  # fmt: skip
    assert pace.line(dashboard(p)) == "🧬 🛑 멈추고 복습할 때 · 오늘: ⏳ 노드 다시 시도 → 복습"


def test_resolved_card_without_evidence_is_one_quiet_row() -> None:
    """카드는 해결인데 복습 통과가 없으면 "언제까지"에 한 줄로만, 기한 · 오늘 목록 없이."""
    p = project([debt(1, "Reducer", day(20), ["W-001"], status="resolved")],
                [task("W-001-T01", "리듀서 쓰기")])  # fmt: skip
    b = dashboard(p)
    rows = [r for r in pace.due_rows(b) if r["concept"] == "Reducer"]
    assert len(rows) == 1 and rows[0]["why"] == pace.NO_EVIDENCE and rows[0]["on"] == ""
    assert rows[0]["card"] == "resolved" and rows[0]["flag"] == ""
    assert all(it.concept != "Reducer" for it in b.today)
    text = pace.render(b)
    assert text.count(pace.NO_EVIDENCE) == 1
    assert not [ln for ln in text.splitlines() if "Reducer" in ln and ("지남" in ln or "⏳" in ln)]


def test_open_card_remembered_gets_a_close_suggestion() -> None:
    """카드는 열렸고 생긴 뒤 힌트 없이 통과했으면 💡 닫기 제안 (날짜 · 노트). 카드는 그대로."""
    d = debt(1, "Reducer", day(10), ["W-001"])
    p = project([d], [task("W-001-T01", "리듀서 쓰기", done_days_ago=1)])
    doc = Doc(ref="n/Reducer.md", title="Reducer", source="노트", area="n")
    g = graph(p, [doc])
    reviews = [Review("Reducer", day(2), correct=True)]
    asked, uses = project_signals(p, TODAY)
    gaps = find_gaps(g, Signals(reviews=reviews, asked=asked, uses=uses), TODAY)
    b = pace.dashboard(p, g, reviews, gaps, TODAY)
    (it,) = [i for i in b.today if i.label == "닫기 제안"]
    assert it.tag == "D-001" and it.action == pace.CLOSE
    assert day(2).isoformat() in it.reason and "n/Reducer.md" in it.reason
    assert d.status == "new"  # Brainware는 카드를 바꾸지 않는다
    p.debts[0].status = "resolved"
    assert [
        i for i in pace.dashboard(p, g, reviews, gaps, TODAY).today if i.label == "닫기 제안"
    ] == []


def test_practicing_card_is_tagged_on_its_row() -> None:
    p = project([debt(1, "Reducer", day(2), ["W-001"], status="practicing")],
                [task("W-001-T01", "리듀서 쓰기")])  # fmt: skip
    (row,) = pace.due_rows(dashboard(p))
    assert row["why"].endswith("카드 연습 중") and row["card"] == "practicing"
