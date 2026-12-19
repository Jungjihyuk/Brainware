"""이해 페이스와 마감, 학습 대시보드 데이터.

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
- 학습 대시보드(`Dashboard`)은 세 그림(글 · 파일 · 채팅 화면)이 똑같이 쓰는 데이터 한 벌이다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from brainware.core.model import Debt, Event, Project, Task
from brainware.core.text import concept_key
from brainware.graph.edges import Graph
from brainware.graph.project import (
    CARD_PRACTICING,
    CARD_RESOLVED,
    ConceptView,
    card_state,
    classify,
    remembered_on,
)
from brainware.status import topics as tp
from brainware.status.gaps import TODAY_MAX, Gap, Mark, Review, today_list
from brainware.status.learning import SOURCE as OWN_SOURCE
from brainware.status.learning import is_learning
from brainware.status.pace_rules import CHECK_DAYS, SOON_DAYS, WINDOW_DAYS, Walk, judge
from brainware.workflows.links import Suggestion

KNOWN = ("🚀 씀", "🔁 기억함")
NO_EVIDENCE = "카드는 해결 · 복습 증거 없음"  # 카드 주인은 닫았지만 Brainware 복습 증거는 아직
CLOSE = "프로젝트 쪽에서 닫기"  # 닫기 제안의 할 일 (Brainware는 카드를 고치지 않는다)
EMPTY_REASON = "이 프로젝트에서 남긴 모르는 개념이 없다"
EMPTY_HINT = (
    "아직 비어 있어요 — 구현하다 모르거나 막힌 개념이 나오면 AI가 남길지 묻고, "
    "남긴 것이 여기에 쌓여요"
)
STAGES = ("🌱 물음", "📝 앎", "🔁 기억함", "🛠 만듦", "🚀 씀")  # 자라는 순서 (덜 자란 것부터)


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
    title: str = ""  # 쉬운 제목 (없으면 concept)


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
class Learning:
    """학습 목록 페이지(프로젝트 없이 직접 남긴 모름)의 맨 위: 모름 수 · 최근 남긴 것."""

    count: int
    last: str
    last_on: date


@dataclass
class Dashboard:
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
    # 막힌 것 이름 → 지나온 길 (그리는 쪽이 채운다)
    suggestions: list[Suggestion] = field(default_factory=list["Suggestion"])  # 💡 연결 제안
    maps: dict[str, dict[str, object]] = field(default_factory=dict[str, dict[str, object]])
    # 막힌 것 이름 → 주변 지도 (그리는 쪽이 채운다)
    topics: list[tp.TopicView] = field(default_factory=list[tp.TopicView])  # 개념 지도
    evidence: tp.Evidence = field(default_factory=tp.Evidence)
    missing: list[str] = field(default_factory=list[str])  # 아직 연결하지 않은 지식 저장소
    learning: Learning | None = None  # 프로젝트 대신 직접 남긴 모름으로 그린 학습 대시보드면 채운다
    empty: bool = False  # 프로젝트에 카드 · 할 일 · 개념 · 남긴 모름이 하나도 없다 (처음 안내)

    def topic(self, concept: str) -> tp.TopicView | None:
        k = concept_key(concept)
        hit = next((v for v in self.topics if k in v.keys), None)
        return hit or next((v for v in self.topics if concept_key(v.title) == k), None)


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
        if card_state(d) == CARD_RESOLVED:  # 카드 주인이 닫았다: 기한 없이 한 줄로만
            out.append(Deadline(d, st, None, NO_EVIDENCE))
            continue
        cands: list[tuple[date, str]] = []
        start = born_on(d)
        if start is not None and remembered_on(d, reviews) is None:
            born = "남긴" if is_learning(project) else "생긴"
            cands.append(
                (start + timedelta(days=CHECK_DAYS), f"{born} 지 {CHECK_DAYS}일 안에 확인")
            )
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
    vs: list[tp.TopicView] | None = None,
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
    mine = [v for v in vs or [] if not v.is_debt]  # 막힌 것은 dls가 맡는다
    late = [v.title for v in mine if v.overdue]
    near = [v.title for v in mine if tp.due_soon(v, today)]
    done_ai = sum(1 for t in done if t.who == "AI만")
    ev = tp.evidence(project, vs or [])
    walk, reason = judge(
        overdue_used_soon=[x.debt.name for x in dls if x.overdue and x.debt.ref in used_soon],
        overdue=[x.debt.name for x in dls if x.overdue] + late,
        soon=[x.debt.name for x in dls if x.soon] + near,
        opened=opened,
        understood=understood,
        balance_before=before,
        balance_now=now,
        done=len(done),
        done_ai=done_ai,
        topics=ev.total,
        understood_topics=ev.correct,
    )
    return Pace(WINDOW_DAYS, len(done), done_ai, opened, understood, before, now, walk, reason)


# --- 학습 대시보드 -----------------------------------------------------------------------


def current_work(project: Project) -> str:
    """지금 작업: 시작했지만 안 끝난 할 일의 작업 → 가장 최근에 끝난 할 일의 작업 → 첫 작업."""
    open_started = [(t.started, t.work) for t in project.tasks if t.started and not t.done]
    if open_started:
        return max(open_started)[1]
    finished = [(t.finished, t.work) for t in project.tasks if t.finished]
    if finished:
        return max(finished)[1]
    return project.tasks[0].work if project.tasks else ""


def dashboard(
    project: Project,
    graph: Graph,
    reviews: list[Review],
    gaps: list[Gap],
    today: date,
    defers: dict[str, Defer] | None = None,
    suggestions: list[Suggestion] | None = None,
    known: set[str] | None = None,
    labels: dict[str, tp.Label] | None = None,
    made: dict[str, date] | None = None,
    learning: bool = False,
) -> Dashboard:
    """학습 대시보드 데이터 한 벌. `defers`는 개념 이름 열쇠(`concept_key`) → 미룸.

    `learning`이면 프로젝트가 직접 남긴 모름의 가상 프로젝트다: 모든 모름을 지금 작업처럼 앞에 둔다.
    """
    views = classify(project, graph, reviews, made)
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
    vs = tp.views(project, graph, reviews, today, known, labels)
    done_with = {v.item.ref for v in vs if v.known}  # 사람이 이미 안다고 한 막힌 것은 뺀다
    dls = [x for x in dls if x.debt.ref not in done_with]
    p = pace(project, views, reviews, dls, today, vs)
    empty = not learning and not (project.debts or project.tasks or project.topics)
    if empty:
        p.walk, p.reason = Walk.TOGETHER, EMPTY_REASON
    n_def = sum(1 for x in dls if x.deferred and (x.overdue or x.soon))
    if n_def:
        p.reason += f" · ⏸ 미룸 {n_def}개"
    work = current_work(project)
    in_work = [t for t in project.tasks if t.work == work]
    stage = {v.card.ref: v.stage for v in views}
    ahead = [u for u in uses(project)
             if stage.get(u.debt.ref) not in KNOWN and u.debt.ref not in done_with]  # fmt: skip
    # 오늘: 지금 작업의 급한 것(마감 · 헷갈림 · 때가 됨 · 노트 없음) → 마감 지남 · 곧 →
    #       부족한 곳의 순서 (최근 틀림 → 날 지남 → 나머지)
    cur = {concept_key(n) for d in project.debts
           if learning or work in d.works or d.source == OWN_SOURCE
           for n in [d.name, *d.aliases]}  # fmt: skip
    ranked: list[tuple[int, int, TodayItem, set[str]]] = []
    for i, x in enumerate(dls):
        left = x.debt.source == OWN_SOURCE  # 사람이 직접 남긴 모름: 마감 전이어도 오늘에
        if x.overdue or x.soon or left:
            when = "지났다" if x.overdue else "곧" if x.soon else _days_left(x.on, today)
            keys = {concept_key(n) for n in [x.debt.name, *x.debt.aliases]}
            item = TodayItem("⏳", "확인할 때", x.debt.name,
                             f"{x.why} ({x.on.isoformat() if x.on else ''}, {when})", "복습",
                             tag=x.debt.id)  # fmt: skip
            urgent = x.overdue or x.soon  # 급하지 않은 모름은 같은 개념의 🌱 · ⚠ 뒤에
            ranked.append((0 if keys & cur or left else 1, i if urgent else 10_000 + i, item, keys))
    for s in suggestions or []:  # 💡 연결 제안: 승인 한 번이면 끝나는 일이라 기한 옆에
        keys = {concept_key(s.debt_name)}
        item = TodayItem("💡", "연결 제안", s.debt_name, f"노트 「{s.doc_title}」 — {s.why}",
                         f"승인? ({s.id})", tag=s.debt_tag)  # fmt: skip
        ranked.append(
            (0 if keys & cur else 1, len(dls), item, keys)
        )  # 같은 개념의 ⏳를 가리지 않게
    notes = {v.item.ref: v.notes for v in vs}
    for v in views:  # 💡 닫기 제안: 카드는 열렸는데 복습 증거로는 🔁 기억함
        if v.remembered is None or v.stage != "🔁 기억함" or v.card_state == CARD_RESOLVED:
            continue
        where = next((f" · 노트 {n.ref}" for n in notes.get(v.card.ref, [])), "")
        item = TodayItem("💡", "닫기 제안", v.card.name,
                         f"{v.remembered.isoformat()} 힌트 없이 통과 (🔁 기억함){where}", CLOSE,
                         tag=v.card.id)  # fmt: skip
        keys = {concept_key(n) for n in [v.card.name, *v.card.aliases]}
        ranked.append((1, len(dls), item, keys))
    quiet = {concept_key(n) for d in project.debts if card_state(d) == CARD_RESOLVED
             and stage.get(d.ref) not in KNOWN for n in [d.name, *d.aliases]}  # fmt: skip
    need = sorted(tp.dues(vs), key=lambda v: tp.priority(v, today, work))
    for i, v in enumerate(need):
        item = TodayItem("📖", "숙지할 때", v.item.name, tp.why(v), "복습", title=v.title)
        ranked.append((1, 1000 + i, item, v.keys))
    known_keys = {k for v in vs if v.understood for k in v.keys}
    for i, g in enumerate(today_list(gaps, limit=len(gaps))):
        k = concept_key(g.concept)
        if k in known_keys and g.mark not in (Mark.DUE, Mark.NEVER_MADE):
            continue
        item = TodayItem(g.mark.icon, g.mark.label, g.concept, g.reason, g.mark.action, g.tag)
        urgent = g.mark in (Mark.CONFUSED, Mark.DUE, Mark.ASKED_NO_NOTE)  # 복습 · 정리가 급한 것만
        ranked.append((0 if urgent and (g.current or k in cur) else 2, len(dls) + i, item, {k}))
    items: list[TodayItem] = []
    seen: set[str] = set()
    for _, _, item, keys in sorted(ranked, key=lambda r: (r[0], r[1])):
        if keys & seen or any(k in active for k in keys):  # 미룬 것은 그날까지 오늘에서 뺀다
            continue
        if keys & quiet:  # 카드는 해결 · 증거 없음: "언제까지"에 한 줄로만 보인다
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
    return Dashboard(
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
        topics=vs,
        evidence=tp.evidence(project, vs, project.debt_kinds),
        learning=_learning(project) if learning else None,
        empty=empty,
    )


def _days_left(on: date | None, today: date) -> str:
    return f"{(on - today).days}일 남음" if on else "기한 없음"


def learning_line(s: Learning) -> str:
    """학습 목록 맨 위 한 줄: 모름 수 · 최근 남긴 것."""
    return f"모름 {s.count}개 · 최근 남긴 것 「{s.last}」 ({s.last_on.strftime('%m-%d')})"


def _learning(project: Project) -> Learning | None:
    # 모름은 남긴 순서대로 있다: 같은 날이면 나중에 남긴 것
    last = max(reversed(project.debts), key=lambda d: d.created or date.min, default=None)
    if last is None or last.created is None:
        return None
    return Learning(len(project.debts), last.name, last.created)


def _evidence_lines(b: Dashboard) -> list[str]:
    e = b.evidence
    debts = sum(e.debts.values())
    kinds = " · ".join(f"{k} {n}" for k, n in e.debts.items())
    left = (
        f"  내가 남긴 모름  {debts}개"
        if b.learning
        else (f"  내가 남긴 부채  {debts}개" + (f" ({kinds})" if kinds else ""))
    )
    out = [
        f"  내 노트에 없는 개념  {e.no} / {e.total}개 (있음 {e.ok} · 일부 {e.part} · 없음 {e.no})",
        left,
        f"  복습에서 맞힌 개념  {e.correct} / {e.reviewed}개"
        + (f" (일부 {e.partial} · 틀림 {e.wrong})" if e.reviewed else ""),
    ]
    if e.known:
        out.append(f"  이미 안다고 한 개념 {e.known}개는 뺐다")
    tail = "실력이 아니라 남은 기록으로 판단한다."
    if b.missing:
        tail += f" {' · '.join(b.missing)}은 연결 전이다."
    return [*out, f"  ({tail})"]


def due_title(b: Dashboard) -> str:
    rows = due_rows(b)
    end = ((b.today_date or date.min) + timedelta(days=CHECK_DAYS)).isoformat()
    near = [r["on"] for r in rows if r["on"] and r["on"] <= end]
    out = f"{CHECK_DAYS}일 안에 숙지할 개념 {len(near)}개" + (f" ({max(near)}까지)" if near else "")
    rest = len(rows) - len(near)
    return out + (f" · 그 밖 {rest}개" if rest else "")


def due_rows(b: Dashboard) -> list[dict[str, str]]:
    """숙지할 것 한 줄씩: 사람이 남긴 막힌 것(마감) + 프로젝트가 쓰는 개념."""
    out: list[dict[str, str]] = []
    for x in b.deadlines:
        v = b.topic(x.debt.name)
        why_ = x.why + (f" · {x.before}" if x.before else "")
        if card_state(x.debt) == CARD_PRACTICING:
            why_ += " · 카드 연습 중"
        if x.deferred:
            why_ += f" · ⏸ 미룸: {x.deferred.why} (~{x.deferred.until.isoformat()})"
        out.append({
            "concept": x.debt.name, "title": v.title if v else x.debt.name, "tag": x.debt.id,
            "state": v.state if v else "", "review": v.result if v else "",
            "on": x.on.isoformat() if x.on else "", "why": why_,
            "flag": "지남" if x.overdue else ("곧" if x.soon else ""),
            "card": card_state(x.debt),
        })  # fmt: skip
    today = b.today_date or date.min
    for v in tp.dues(b.topics):
        soon = tp.due_soon(v, today)
        out.append({
            "concept": v.item.name, "title": v.title, "tag": "", "state": v.state,
            "review": v.result, "on": v.due.isoformat() if v.due else "",
            "why": f"처음 쓴 지 {CHECK_DAYS}일 안에" if v.due else "처음 쓴 날을 모름",
            "flag": "지남" if v.overdue else ("곧" if soon else ""),
            "card": "",
        })  # fmt: skip
    return out


def _alt(title: str, name: str) -> str:
    """쉬운 제목 옆의 원래 이름 (명령에 쓸 이름). 제목에 이미 들어 있으면 안 붙인다."""
    return f" ({name})" if title and name not in title else ""


def render(b: Dashboard) -> str:
    """학습 대시보드의 글 그림: 지금 → 따라가나와 근거 → 오늘 → 개념 지도 → 언제까지."""
    p = b.pace
    tag = f" [{b.work_tag}]" if b.work_tag else ""
    lines = [
        f"🏗 지금: {b.project} · {learning_line(b.learning)}"
        if b.learning
        else f"🏗 지금: {b.project} · 「{b.work}」{tag} (할 일 {b.work_done}/{b.work_total})",
        "",
        f"따라가나  {p.walk.icon} {p.walk.label}",
        f"  {p.reason}",
        *_evidence_lines(b),
        "",
        f"오늘 먼저 이해할 {len(b.today)}가지"
        if b.today
        else f"오늘: {EMPTY_HINT}"
        if b.empty
        else "오늘: 없음",
    ]
    for n, it in enumerate(b.today, 1):
        t = f" [{it.tag}]" if it.tag else ""
        alt = _alt(it.title, it.concept)
        has, where = note_of(b, it.concept)
        note = "" if has is None else f" ({'노트 있음' if has else '노트 없음'}{where})"
        lines.append(
            f"  {n}. {it.icon} {it.title or it.concept}{alt}{t}{note} — {it.reason} → {it.action}"
        )
    if b.topics:
        what = "모름으로 남긴" if b.learning else "필요한"
        lines += ["", f"개념 지도: {what} 개념 {len(b.topics)}개와 정리된 곳 (제목으로 맞춘 추정)"]
        group = ""
        for v in b.topics:
            if v.group != group:
                group = v.group
                lines.append(f"  [{group}]")
            where = " · ".join(f"「{n.title}」" for n in v.notes)
            if not where:
                where = "초안만 있음" if v.draft else "정리된 곳 없음"
            mark = "🙆" if v.known else {"ok": "●", "part": "◐", "no": "○"}[v.state]
            alt = _alt(v.title, v.item.name)
            lines.append(f"    {mark} {v.title}{alt} — {tp.STATE_KO[v.state]}: {where}")
    rows = due_rows(b)
    lines += ["", f"언제까지: {due_title(b)}" if rows else "언제까지: 숙지할 것 없음"]
    for r in rows:
        t = f" [{r['tag']}]" if r["tag"] else ""
        flag = " ⚠ 지남" if r["flag"] == "지남" else (" · 곧" if r["flag"] else "")
        state = tp.STATE_KO.get(r["state"], "-")
        alt = _alt(r["title"], r["concept"])
        lines.append(
            f"  {r['on'] or '날짜 없음'}{flag}  {r['title']}{alt}{t} — 노트 {state} · "
            f"복습 {tp.RESULT_KO[r['review']]} · {r['why']}"
        )
    if b.suggestions:
        lines += ["", "💡 연결 제안 (승인하면 Brainware 기록에만 남는다)"]
        for x in b.suggestions:
            t = f" [{x.debt_tag}]" if x.debt_tag else ""
            lines.append(f"  {x.id}  {x.debt_name}{t} ↔ 노트 「{x.doc_title}」 — {x.why}")
    if b.ahead:
        lines += ["", "앞으로 막힐 곳"]
        for u in b.ahead:
            g = " (추정)" if u.guess else ""
            lines.append(f"  「{u.task.title}」 [{u.task.id}] 가 「{u.debt.name}」를 씀{g}")
    return "\n".join(lines)


def note_of(b: Dashboard, concept: str) -> tuple[bool | None, str]:
    """오늘 항목의 노트: (있나, 위치 글). 개념 지도에 없는 개념이면 (None, "")."""
    v = b.topic(concept)
    if v is None:
        return None, ""
    where = " · ".join(f"「{n.title}」" for n in v.notes[:2])
    return bool(v.notes), (f": {where}" if where else "")


def to_dict(b: Dashboard) -> dict[str, object]:
    """학습 대시보드를 그림용 데이터로 (이름 · 숫자 · 날짜 · 단계만, 노트 본문 없음).

    글 · 파일(`dashboard.html`) · 채팅 화면(MCP Apps)이 모두 이것 하나를 그린다.
    """

    def iso(d: date | None) -> str:
        return d.isoformat() if d else ""

    p = b.pace
    return {
        "version": 2,
        "today": iso(b.today_date),
        "project": b.project,
        "work": {"title": b.work, "tag": b.work_tag, "done": b.work_done, "total": b.work_total},
        "learning": {"count": s.count, "last": s.last, "on": iso(s.last_on)}
        if (s := b.learning)
        else None,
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
        "evidence": {
            "ok": b.evidence.ok,
            "part": b.evidence.part,
            "no": b.evidence.no,
            "known": b.evidence.known,
            "debts": b.evidence.debts,
            "correct": b.evidence.correct,
            "partial": b.evidence.partial,
            "wrong": b.evidence.wrong,
            "missing": b.missing,
        },
        "empty": EMPTY_HINT if b.empty else "",
        "items": [_item(b, i) for i in b.today],
        "topics": [_topic(v) for v in b.topics],
        "dues": due_rows(b),
        "due_title": due_title(b),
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


def _topic(v: tp.TopicView) -> dict[str, object]:
    return {
        "concept": v.item.name,
        "title": v.title,
        "group": v.group,
        "state": v.state,
        "known": v.known,
        "draft": v.draft,
        "review": v.result,
        "notes": [{"title": n.title, "source": n.source} for n in v.notes],
    }


def _item(b: Dashboard, i: TodayItem) -> dict[str, object]:
    """오늘 한 가지: 펼치면 보일 것(쓰인 작업 · 정리된 곳 · 지난 복습)까지."""
    v = b.topic(i.concept)
    last = v.review if v else None
    return {
        "icon": i.icon,
        "label": i.label,
        "concept": i.concept,
        "title": i.title or (v.title if v else i.concept),
        "reason": i.reason,
        "action": i.action,
        "tag": i.tag,
        "works": v.works if v else [],
        "part": v.part if v else "",
        "state": v.state if v else "",
        "draft": v.draft if v else False,
        "notes": [n.title for n in v.notes] if v else [],
        "has_note": None if v is None else bool(v.notes),
        "last": f"{last.on.isoformat()} {tp.RESULT_KO[v.result]}" if v and last else "",
    }


def line(b: Dashboard) -> str:
    """한 줄 알림 (할 일이 끝날 때 hook · 자동화가 부른다): 판정 · 오늘 첫 할 것."""
    first = b.today[0] if b.today else None
    todo = f" · 오늘: {first.icon} {first.title or first.concept} → {first.action}" if first else ""
    more = f" 외 {len(b.today) - 1}" if len(b.today) > 1 else ""
    return f"🧬 {b.pace.walk.icon} {b.pace.walk.label}{todo}{more}"
