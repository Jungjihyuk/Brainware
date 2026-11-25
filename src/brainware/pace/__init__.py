"""이해 페이스와 마감, 상황판 데이터 (2차 방향 P11, AC-D2 · D3 · D4).

- **진행 속도:** 최근 7일에 끝난 할 일 수 (그중 AI만 한 수)
- **이해 속도:** 최근 7일에 🔁 기억함에 닿은 막힌 것 수. 기억함은 `graph.project.remembered_on`
  하나로 센다: 생긴 다음 날 이후의 복습 중 가장 최근 것이 힌트 없이 맞음 (뒤에 틀리면 다시 열림).
  `review._stage`(연속으로 맞힌 횟수)는 복습 간격용이라 여기에 쓰지 않는다
- **잔고:** 아직 🔁 기억함 · 🚀 씀에 닿지 않은 막힌 것 수, 7일 전과 견줌
- **마감 (막힌 것마다, 가장 이른 것과 이유):**
  ① 생긴 날 + 7일 확인 ② 그것을 쓰는 다음 할 일의 시작 예정 ③ 그 할 일의 마감 예정.
  ②③은 **사람이 적은 날짜만** 쓴다. 날짜가 없으면 "「할 일」 시작 전"이라고 글로만 (지어내지 않는다)
- **앞으로 막힐 곳:** 아직 안 끝난 할 일이 **아직 모르는**(🔁 · 🚀가 아닌) 막힌 것을 쓰면.
  같은 작업이면 확실, 제목에 이름 · 별칭이 보이면 **추정**
- 상황판(`Board`)은 P12의 세 그림(글 · 파일 · 채팅 화면)이 똑같이 쓰는 데이터 한 벌이다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from brainware.core.model import Debt, Event, Project, Task
from brainware.core.text import concept_key
from brainware.gaps import TODAY_MAX, Gap, Mark, Review, today_list
from brainware.graph.edges import Graph
from brainware.graph.project import ConceptView, classify, remembered_on
from brainware.links import Suggestion
from brainware.pace.rules import CHECK_DAYS, SOON_DAYS, WINDOW_DAYS, Walk, judge

KNOWN = ("🚀 씀", "🔁 기억함")
STAGES = ("🌱 물음", "📝 앎", "🔁 기억함", "🛠 만듦", "🚀 씀")  # 정의서 6장 순서 (덜 자란 것부터)


def _rank(stage: str) -> int:
    return STAGES.index(stage) if stage in STAGES else 0


@dataclass
class Use:
    """할 일이 막힌 것을 쓴다."""

    task: Task
    debt: Debt
    guess: bool  # 제목 글자로만 맞췄다 (추정)


@dataclass
class Deadline:
    debt: Debt
    stage: str
    on: date | None  # 날짜를 아는 가장 이른 기한. 모르면 None
    why: str  # 그 기한의 이유 한 줄
    before: str = ""  # 날짜 없는 기한: "「할 일」 시작 전"
    overdue: bool = False
    soon: bool = False
    deferred: Defer | None = None


@dataclass
class Pace:
    window: int
    done: int
    done_ai: int
    opened: int
    understood: int
    balance_before: int
    balance_now: int
    walk: Walk
    reason: str


@dataclass
class TodayItem:
    icon: str
    label: str
    concept: str
    reason: str
    action: str
    tag: str = ""  # 도구의 번호 (작은 꼬리표)


@dataclass
class Defer:
    """사람이 남긴 미룸: 이 날까지 오늘 목록에서 빼고, 판정 옆에 이유를 함께 보인다."""

    why: str
    until: date


@dataclass
class WorkView:
    """흐름도의 작업 한 칸: 진행 막대와 그 작업에서 생긴 막힌 것들."""

    tag: str
    title: str
    done: int
    total: int
    ai_only: bool  # 끝난 할 일이 있고 모두 AI가 했다
    debts: list[ConceptView] = field(default_factory=list[ConceptView])


@dataclass
class Board:
    project: str
    work: str  # 지금 작업의 제목
    work_tag: str  # 지금 작업의 번호
    work_done: int
    work_total: int
    pace: Pace
    today: list[TodayItem] = field(default_factory=list[TodayItem])
    deadlines: list[Deadline] = field(default_factory=list[Deadline])
    ahead: list[Use] = field(default_factory=list[Use])
    views: list[ConceptView] = field(default_factory=list[ConceptView])
    works: list[WorkView] = field(default_factory=list[WorkView])
    today_date: date | None = None
    timelines: dict[str, list[Event]] = field(default_factory=dict[str, list[Event]])
    # 막힌 것 이름 → 지나온 길 (P13, 그리는 쪽이 채운다)
    suggestions: list[Suggestion] = field(default_factory=list["Suggestion"])  # 💡 연결 제안 (P14)
    maps: dict[str, dict[str, object]] = field(default_factory=dict[str, dict[str, object]])
    # 막힌 것 이름 → 주변 지도 (P15, 그리는 쪽이 채운다)


# --- 무엇이 무엇을 쓰나 ---------------------------------------------------------


def _names(d: Debt) -> list[str]:
    return [n for n in [d.name, *d.aliases] if len(n) >= 3]


def uses(project: Project) -> list[Use]:
    """안 끝난 할 일이 막힌 것을 쓰는가: 같은 작업이면 확실, 제목에 이름 · 별칭이 보이면 추정."""
    out: list[Use] = []
    for t in project.tasks:
        if t.done:
            continue
        for d in project.debts:
            if t.work in d.works:
                out.append(Use(t, d, guess=False))
            elif any(n.casefold() in t.title.casefold() for n in _names(d)):
                out.append(Use(t, d, guess=True))
    return out


def _ready(t: Task, tasks: dict[str, Task]) -> bool:
    """먼저 끝나야 할 일이 모두 끝났다 (곧 시작할 수 있다)."""
    return all(tasks[a].done for a in t.after if a in tasks)


def _soon(t: Task, tasks: dict[str, Task], today: date) -> bool:
    if t.planned_start is not None:
        return t.planned_start <= today + timedelta(days=SOON_DAYS)
    return _ready(t, tasks)


# --- 생긴 날 ------------------------------------------------------------------------


def born_on(d: Debt) -> date | None:
    """막힌 것이 생긴 날 (원천에 적힌 것만). 기억함은 `graph.project.remembered_on` 하나로 센다."""
    return d.created


# --- 마감 ------------------------------------------------------------------------


def deadlines(
    project: Project, views: list[ConceptView], reviews: list[Review], today: date
) -> list[Deadline]:
    stage = {v.card.ref: v.stage for v in views}
    by_debt: dict[str, list[Use]] = {}
    for u in uses(project):
        by_debt.setdefault(u.debt.ref, []).append(u)
    out: list[Deadline] = []
    for d in project.debts:
        st = stage.get(d.ref, "")
        if st in KNOWN:
            continue
        cands: list[tuple[date, str]] = []
        start = born_on(d)
        if start is not None and remembered_on(d, reviews) is None:
            cands.append((start + timedelta(days=CHECK_DAYS), f"생긴 지 {CHECK_DAYS}일 안에 확인"))
        before = ""
        for u in sorted(by_debt.get(d.ref, []), key=lambda u: (u.guess, u.task.id)):
            t = u.task
            mark = " (추정)" if u.guess else ""
            if t.planned_start is not None:
                cands.append((t.planned_start, f"「{t.title}」 시작 예정{mark}"))
            if t.due is not None:
                cands.append((t.due, f"「{t.title}」 마감 예정{mark}"))
            if not before and t.planned_start is None:
                before = f"「{t.title}」 시작 전{mark}"
        if not cands and not before:
            continue
        on, why = min(cands) if cands else (None, before)
        out.append(
            Deadline(
                d,
                st,
                on,
                why,
                before=before if cands else "",
                overdue=on is not None and on < today,
                soon=on is not None and today <= on <= today + timedelta(days=SOON_DAYS),
            )
        )
    out.sort(key=lambda x: (x.on is None, x.on or date.max, _rank(x.stage), x.debt.name))
    return out


# --- 페이스 -----------------------------------------------------------------------


def pace(
    project: Project,
    views: list[ConceptView],
    reviews: list[Review],
    dls: list[Deadline],
    today: date,
) -> Pace:
    since = today - timedelta(days=WINDOW_DAYS - 1)
    before_day = today - timedelta(days=WINDOW_DAYS)
    done = [t for t in project.tasks if t.finished and since <= t.finished.date() <= today]
    stage = {v.card.ref: v.stage for v in views}

    def open_on(d: Debt, day: date) -> bool:
        """그날 열려 있었나. 생긴 날을 모르면 두 날 모두 열린 것으로 센다 (견줌에는 영향 없음)."""
        b = born_on(d)
        if b is not None and b > day:
            return False
        if remembered_on(d, reviews, until=day) is not None:
            return False
        return not (day == today and stage.get(d.ref) == "🚀 씀")

    opened = sum(1 for d in project.debts if (b := born_on(d)) and since <= b <= today)
    understood = sum(
        1 for d in project.debts if (r := remembered_on(d, reviews)) and since <= r <= today
    )
    tasks = {t.id: t for t in project.tasks}
    used_soon = {u.debt.ref for u in uses(project) if not u.guess and _soon(u.task, tasks, today)}
    before = sum(open_on(d, before_day) for d in project.debts)
    now = sum(open_on(d, today) for d in project.debts)
    walk, reason = judge(
        overdue_used_soon=[x.debt.name for x in dls if x.overdue and x.debt.ref in used_soon],
        overdue=[x.debt.name for x in dls if x.overdue],
        soon=[x.debt.name for x in dls if x.soon],
        opened=opened,
        understood=understood,
        balance_before=before,
        balance_now=now,
    )
    done_ai = sum(1 for t in done if t.who == "AI만")
    return Pace(WINDOW_DAYS, len(done), done_ai, opened, understood, before, now, walk, reason)


# --- 상황판 -----------------------------------------------------------------------


def current_work(project: Project) -> str:
    """지금 작업: 시작했지만 안 끝난 할 일의 작업 → 가장 최근에 끝난 할 일의 작업 → 첫 작업."""
    open_started = [(t.started, t.work) for t in project.tasks if t.started and not t.done]
    if open_started:
        return max(open_started)[1]
    finished = [(t.finished, t.work) for t in project.tasks if t.finished]
    if finished:
        return max(finished)[1]
    return project.tasks[0].work if project.tasks else ""


def board(
    project: Project,
    graph: Graph,
    reviews: list[Review],
    gaps: list[Gap],
    today: date,
    defers: dict[str, Defer] | None = None,
    suggestions: list[Suggestion] | None = None,
) -> Board:
    """상황판 데이터 한 벌. `defers`는 개념 이름 열쇠(`concept_key`) → 미룸."""
    views = classify(project, graph, reviews)
    dls = deadlines(project, views, reviews, today)
    active = {k: d for k, d in (defers or {}).items() if d.until >= today}
    for d in project.debts:  # 별칭으로 미뤄도 그 막힌 것의 모든 이름에 미룸이 닿는다
        keys = {concept_key(n) for n in [d.name, *d.aliases]}
        hit = next((active[k] for k in keys if k in active), None)
        if hit is not None:
            for k in keys:
                active.setdefault(k, hit)

    def deferred(names: list[str]) -> Defer | None:
        return next((active[k] for k in (concept_key(n) for n in names) if k in active), None)

    for x in dls:
        x.deferred = deferred([x.debt.name, *x.debt.aliases])
    p = pace(project, views, reviews, dls, today)
    n_def = sum(1 for x in dls if x.deferred and (x.overdue or x.soon))
    if n_def:
        p.reason += f" · ⏸ 미룸 {n_def}개"
    work = current_work(project)
    in_work = [t for t in project.tasks if t.work == work]
    stage = {v.card.ref: v.stage for v in views}
    ahead = [u for u in uses(project) if stage.get(u.debt.ref) not in KNOWN]  # 아직 모르는 것만
    # 오늘: 지금 작업의 급한 것(마감 · 헷갈림 · 때가 됨 · 노트 없음) → 마감 지남 · 곧 →
    #       부족한 곳의 순서 (최근 틀림 → 날 지남 → 나머지)
    cur = {concept_key(n) for d in project.debts if work in d.works for n in [d.name, *d.aliases]}
    ranked: list[tuple[int, int, TodayItem, set[str]]] = []
    for i, x in enumerate(dls):
        if x.overdue or x.soon:
            when = "지났다" if x.overdue else "곧"
            keys = {concept_key(n) for n in [x.debt.name, *x.debt.aliases]}
            item = TodayItem("⏳", "확인할 때", x.debt.name,
                             f"{x.why} ({x.on.isoformat() if x.on else ''}, {when})", "복습",
                             tag=x.debt.id)  # fmt: skip
            ranked.append((0 if keys & cur else 1, i, item, keys))
    for s in suggestions or []:  # 💡 연결 제안: 승인 한 번이면 끝나는 일이라 기한 옆에
        keys = {concept_key(s.debt_name)}
        item = TodayItem("💡", "연결 제안", s.debt_name, f"노트 「{s.doc_title}」 — {s.why}",
                         f"승인? ({s.id})", tag=s.debt_tag)  # fmt: skip
        ranked.append(
            (0 if keys & cur else 1, len(dls), item, keys)
        )  # 같은 개념의 ⏳를 가리지 않게
    for i, g in enumerate(today_list(gaps, limit=len(gaps))):
        k = concept_key(g.concept)
        item = TodayItem(g.mark.icon, g.mark.label, g.concept, g.reason, g.mark.action, g.tag)
        urgent = g.mark in (Mark.CONFUSED, Mark.DUE, Mark.ASKED_NO_NOTE)  # 복습 · 정리가 급한 것만
        ranked.append((0 if urgent and (g.current or k in cur) else 2, len(dls) + i, item, {k}))
    items: list[TodayItem] = []
    seen: set[str] = set()
    for _, _, item, keys in sorted(ranked, key=lambda r: (r[0], r[1])):
        if keys & seen or any(k in active for k in keys):  # 미룬 것은 그날까지 오늘에서 뺀다
            continue
        seen |= keys
        items.append(item)
    by_concept = {concept_key(x.debt_name): x for x in suggestions or []}
    for it in items:  # 같은 개념의 💡가 가려졌으면 그 항목 이유 줄에 함께
        x = by_concept.get(concept_key(it.concept))
        if x is not None and it.icon != "💡":
            it.reason += f" · 💡 노트 「{x.doc_title}」 연결 제안 ({x.id})"
    tasks_by_work: dict[str, list[Task]] = {}
    for t in project.tasks:
        tasks_by_work.setdefault(t.work, []).append(t)
    order = list(project.works) + [w for w in tasks_by_work if w not in project.works]
    wviews: list[WorkView] = []
    for w in order:
        ts = tasks_by_work.get(w, [])
        fin = [t for t in ts if t.done]
        wviews.append(
            WorkView(
                tag=w,
                title=project.works.get(w, w),
                done=len(fin),
                total=len(ts),
                ai_only=bool(fin) and all(t.who == "AI만" for t in fin),
                debts=[v for v in views if w in v.card.works],
            )
        )
    return Board(
        project=project.name,
        work=project.works.get(work, work),
        work_tag=work if work in project.works else "",
        work_done=sum(t.done for t in in_work),
        work_total=len(in_work),
        pace=p,
        today=items[:TODAY_MAX],
        deadlines=dls,
        ahead=ahead,
        views=views,
        works=wviews,
        today_date=today,
        suggestions=list(suggestions or []),
    )


def render(b: Board) -> str:
    """상황판의 글 그림 (터미널 · MCP 글 결과)."""
    p = b.pace
    tag = f" [{b.work_tag}]" if b.work_tag else ""
    lines = [
        f"🏗 지금: {b.project} · 「{b.work}」{tag} (할 일 {b.work_done}/{b.work_total})",
        "",
        f"따라가나  {p.walk.icon} {p.walk.label}",
        f"  진행  할 일 {p.done}개 끝 (최근 {p.window}일"
        + (f", AI만 {p.done_ai}" if p.done_ai else "")
        + ")",
        f"  이해  막힌 것 {p.understood}개 기억함 (최근 {p.window}일) · 새로 막힌 것 {p.opened}개",
        f"  이유: {p.reason}",
        "",
        "오늘" + (" (최대 3)" if b.today else ": 없음"),
    ]
    for it in b.today:
        t = f" [{it.tag}]" if it.tag else ""
        lines.append(f"  {it.icon} {it.label} · {it.concept}{t} — {it.reason} → {it.action}")
    lines += ["", "언제까지" + ("" if b.deadlines else ": 열린 막힌 것 없음")]
    for x in b.deadlines:
        when = x.on.isoformat() if x.on else "날짜 없음"
        flag = " ⚠ 지남" if x.overdue else (" · 곧" if x.soon else "")
        extra = f" · {x.before}" if x.before else ""
        if x.deferred:
            extra += f" · ⏸ 미룸: {x.deferred.why} (~{x.deferred.until.isoformat()})"
        lines.append(f"  {when}{flag}  {x.stage} {x.debt.name} [{x.debt.id}] — {x.why}{extra}")
    if b.suggestions:
        lines += ["", "💡 연결 제안 (승인하면 Brainware 기록에만 남는다)"]
        for x in b.suggestions:
            lines.append(
                f"  {x.id}  {x.debt_name} [{x.debt_tag}] ↔ 노트 「{x.doc_title}」 — {x.why}"
            )
    if b.ahead:
        lines += ["", "앞으로 막힐 곳"]
        for u in b.ahead:
            g = " (추정)" if u.guess else ""
            lines.append(f"  「{u.task.title}」 [{u.task.id}] 가 「{u.debt.name}」를 씀{g}")
    return "\n".join(lines)


def to_dict(b: Board) -> dict[str, object]:
    """상황판을 그림용 데이터로 (이름 · 숫자 · 날짜 · 단계만, 노트 본문 없음 — 정의서 7-8).

    글 · 파일(`board.html`) · 채팅 화면(MCP Apps)이 모두 이것 하나를 그린다.
    """

    def iso(d: date | None) -> str:
        return d.isoformat() if d else ""

    p = b.pace
    return {
        "version": 1,
        "today": iso(b.today_date),
        "project": b.project,
        "work": {"title": b.work, "tag": b.work_tag, "done": b.work_done, "total": b.work_total},
        "pace": {
            "walk": p.walk.name.lower(),
            "icon": p.walk.icon,
            "label": p.walk.label,
            "reason": p.reason,
            "window": p.window,
            "done": p.done,
            "done_ai": p.done_ai,
            "understood": p.understood,
            "opened": p.opened,
            "balance_before": p.balance_before,
            "balance_now": p.balance_now,
        },
        "items": [
            {
                "icon": i.icon,
                "label": i.label,
                "concept": i.concept,
                "reason": i.reason,
                "action": i.action,
                "tag": i.tag,
            }
            for i in b.today
        ],  # fmt: skip
        "deadlines": [
            {
                "concept": x.debt.name,
                "tag": x.debt.id,
                "stage": x.stage,
                "on": iso(x.on),
                "why": x.why,
                "before": x.before,
                "overdue": x.overdue,
                "soon": x.soon,
                "deferred": {"why": x.deferred.why, "until": iso(x.deferred.until)}
                if x.deferred
                else None,
            }
            for x in b.deadlines
        ],
        "ahead": [
            {
                "task": u.task.title,
                "task_tag": u.task.id,
                "concept": u.debt.name,
                "tag": u.debt.id,
                "guess": u.guess,
            }
            for u in b.ahead
        ],  # fmt: skip
        "works": [
            {
                "tag": w.tag,
                "title": w.title,
                "done": w.done,
                "total": w.total,
                "ai_only": w.ai_only,
                "current": w.tag == b.work_tag,
                "debts": [
                    {
                        "concept": v.card.name,
                        "tag": v.card.id,
                        "stage": v.stage,
                        "note": v.note or "",
                        "ai_only": v.ai_only,
                    }
                    for v in w.debts
                ],  # fmt: skip
            }
            for w in b.works
        ],
        "timelines": {name: [_event(e) for e in line] for name, line in b.timelines.items()},
        "maps": b.maps,
        "suggestions": [
            {
                "id": x.id,
                "concept": x.debt_name,
                "tag": x.debt_tag,
                "doc": x.doc_title,
                "why": x.why,
            }
            for x in b.suggestions
        ],  # fmt: skip
    }


def _event(e: Event) -> dict[str, object]:
    """타임라인 한 칸 (본문은 줄여서, 이름 · 시각 · 누가 · 왜)."""
    from brainware.events import ICON

    def clip(s: str, n: int) -> str:
        return s if len(s) <= n else s[: n - 1] + "…"

    return {
        "at": e.at.isoformat(timespec="minutes"),
        "exact": e.exact,
        "kind": e.kind,
        "icon": ICON.get(e.kind, "·"),
        "what": clip(e.what, 60),
        "who": clip(e.who, 30),
        "why": clip(e.why, 40),
    }


def line(b: Board) -> str:
    """한 줄 알림 (할 일이 끝날 때 hook · 자동화가 부른다): 판정 · 오늘 첫 할 것."""
    first = b.today[0] if b.today else None
    todo = f" · 오늘: {first.icon} {first.concept} → {first.action}" if first else ""
    more = f" 외 {len(b.today) - 1}" if len(b.today) > 1 else ""
    return f"🧬 {b.pace.walk.icon} {b.pace.walk.label}{todo}{more}"
