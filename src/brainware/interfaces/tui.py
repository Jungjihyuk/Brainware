"""터미널 대시보드 `brainware tui` (학습 대시보드의 네 번째 그림): 터미널 칸 하나에 띄워 둔다.

판단은 `status.pace`, 데이터는 `interfaces.dashboard.load` — 글 · `dashboard.html` · MCP Apps가
같은 한 벌을 그린다.

| 칸 | 보이는 것 |
|---|---|
| 따라가고 있나 | 🤝 · 🐢 · 🛑, 이유 한 줄, 근거 셋 (노트 · 부채 · 복습) |
| 오늘 | 최대 3개 (↑↓로 고르면 고른 개념이 바뀐다) |
| 개념 지도 | 묶음 → 개념(있음 · 일부 · 없음) → 정리된 노트 |
| 고른 개념 | 쓰인 곳 · 정리된 곳 · 지난 복습 · 지나온 길 |
| 언제까지 | 숙지할 개념과 기한, 💡 연결 제안 |

키: ↑↓ · Enter 고르기 · `v` 복습 · `r` 새로 고침 · `q` 끝. 기록(`~/.brainware`)이나 등록한
프로젝트 문서가 바뀌면 저절로 다시 그린다. 복습은 AI가 없으니 "내 판정"으로 남고 채점 대기가 된다
(노트의 그 절을 보며 말한 항목에 표시하면 판정이 정해진다).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, ClassVar, cast

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Checkbox,
    Footer,
    Header,
    Input,
    Label,
    ListItem,
    ListView,
    Static,
    Tree,
)

from brainware.core.model import Section
from brainware.interfaces import dashboard
from brainware.secret import redact
from brainware.status.pace import Dashboard, due_rows, due_title, learning_line
from brainware.status.topics import RESULT_KO, STATE_KO
from brainware.workflows import review

WATCH_SECONDS = 3.0
BAR = 24


def _bar(parts: tuple[tuple[int, str, str], ...]) -> Text:
    """색 막대 + 글자 이름 (색만으로 말하지 않는다)."""
    total = sum(n for n, _, _ in parts)
    t = Text()
    for n, color, _ in parts:
        t.append("█" * round(BAR * n / total) if total else "", style=color)
    if not total:
        t.append("░" * BAR, style="dim")
    t.append("  " + " · ".join(f"{name} {n}" for n, _, name in parts) + "\n", style="dim")
    return t


def _signature(home: Path) -> tuple[float, ...]:
    """다시 그릴지 볼 값: 기록 폴더 · 등록한 프로젝트 문서의 마지막 고친 때."""
    from brainware.adapters import registered_projects

    times: list[float] = []
    for p in [home, home / "index"]:
        if p.is_dir():
            times += [f.stat().st_mtime for f in p.iterdir() if f.is_file()]
    for root in registered_projects(home):
        docs = root / "docs"
        if docs.is_dir():
            times.append(max((f.stat().st_mtime for f in docs.rglob("*.md")), default=0.0))
    return (max(times, default=0.0), float(len(times)))


class Said(Checkbox):
    """고르지 않은 칸은 비어 보이고, 고르면 ✓."""

    BUTTON_INNER = "✓"


class ReviewScreen(ModalScreen[str]):
    """복습 한 번: 질문(먼저 고정) → 답 또는 모르겠어요 → 노트와 견주어 항목마다 표시 → 판정 저장.

    판정은 단추로 고르지 않고 "말했다"고 표시한 항목 수로 정한다 (전부 · 일부 · 없음).
    """

    BINDINGS: ClassVar[list[Binding | tuple[str, str] | tuple[str, str, str]]] = [
        Binding("escape", "dismiss('')", "닫기"),
    ]

    def __init__(
        self,
        home: Path,
        q: dict[str, Any],
        roots: tuple[Path, ...],
        sections: list[Section] | None = None,
    ) -> None:
        super().__init__()
        self.home, self.q, self.roots = home, q, roots
        self.sections = sections or []
        self.answer = ""
        self.hints: list[str] = []
        self.recorded = False

    def compose(self) -> ComposeResult:
        with Vertical(id="card"):
            with VerticalScroll(id="body", can_focus=False):
                yield Label(Text(redact(f"🎯 {self.q['concept']}"), style="bold"))
                yield Label(Text(redact(str(self.q["question"]))))
                yield Input(placeholder="노트를 보지 않고 답을 적고 Enter", id="answer")
                yield Label("", id="say")
                with VerticalScroll(id="note"):
                    yield Static("", id="note_text")
                with Vertical(id="checks"):
                    for i, r in enumerate(self.q["rubric"]):
                        yield Said(Text(redact(f"말했다: {r}")), id=f"c{i}", compact=True)
            with Horizontal(classes="row", id="ask"):
                yield Button("답 제출", id="submit", variant="primary")
                yield Button("힌트", id="hint")
                yield Button("모르겠어요", id="dunno")
            with Horizontal(classes="row", id="done"):
                yield Button("판정 저장", id="save", variant="primary")

    def on_mount(self) -> None:
        for wid in ("#note", "#checks", "#done"):
            self.query_one(wid).display = False
        self._fit()
        self.query_one("#answer", Input).focus()

    def on_resize(self) -> None:
        self._fit()

    def _fit(self) -> None:
        """단추 줄은 늘 화면 안에: 내용이 길면 그 위만 스크롤한다."""
        h = self.screen.size.height
        self.query_one("#body").styles.max_height = max(4, h - 10)
        self.query_one("#note").styles.max_height = max(3, min(12, h - 18))

    def on_input_submitted(self, _: Input.Submitted) -> None:
        self._submit()

    def _say(self, msg: str) -> None:
        self.query_one("#say", Label).update(Text(msg))

    def _show_note(self) -> None:
        t = Text()
        for s in self.sections:
            t.append(f"📄 {s.doc} › {s.heading}\n", style="bold")
            t.append(s.text + "\n\n")
        self.query_one("#note_text", Static).update(
            t if self.sections else "정리한 노트가 없습니다"
        )
        self.query_one("#note").display = True
        self.query_one("#ask").display = False
        self.query_one("#done").display = True

    def _submit(self) -> None:
        answer = self.query_one("#answer", Input).value.strip()
        if self.answer:
            return
        if not answer:
            self._say("답이 비어 있습니다. 모르면 「모르겠어요」를 누르세요.")
            return
        self.answer = answer
        self.query_one("#answer").display = False
        self._say(f"내 답: {answer}\n노트와 견주어 말한 것에 표시하세요.")
        self._show_note()
        self.query_one("#checks").display = True
        self.query_one("#c0", Checkbox).focus()

    def _record(self, answer: str, result: str) -> dict[str, Any] | None:
        """판정을 한 번만 남긴다 (두 번 눌러도 한 번)."""
        if self.recorded:
            return None
        self.recorded = True
        try:
            return review.record_answer(
                self.home, self.q["id"], answer, result, hints=self.hints, judged_by="self",
                surface="tui", knowledge_roots=self.roots,
            )  # fmt: skip
        except review.ReviewError as e:
            self._say(str(e))
            return None

    def _dunno(self) -> None:
        if self.answer:
            return
        self.answer = review.DONT_KNOW
        v = self._record(review.DONT_KNOW, "wrong")
        self.query_one("#answer").display = False
        if v is not None:
            self._say(f"노트를 읽어 두세요. 다음 복습은 {v['next_due']}입니다.")
        self._show_note()
        self.query_one("#save", Button).label = "닫기"
        self.query_one("#save", Button).focus()

    def _save(self) -> None:
        if self.answer == review.DONT_KNOW:
            self.dismiss("모르겠어요로 기록했습니다")
            return
        if self.recorded:
            return
        boxes = list(self.query(Checkbox))
        result = review.verdict_from_checks(sum(b.value for b in boxes), len(boxes))
        v = self._record(self.answer, result)
        if v is not None:
            self.dismiss(f"🧑 내 판정 {review.RESULT_KO[v['result']]} · 다음 복습 {v['next_due']}")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        match event.button.id:
            case "submit":
                self._submit()
            case "hint":
                got = review.next_hint(self.sections, self.hints)
                self._say(f"💡 {got}" if got else "힌트가 더 없습니다")
            case "dunno":
                self._dunno()
            case "save":
                self._save()
            case _:
                pass


class BrainwareTUI(App[None]):
    TITLE = "Brainware"
    CSS = """
    #dashboard { layout: grid; grid-size: 2 3; grid-rows: 12 1fr 9; grid-columns: 1fr 1fr; }
    ReviewScreen { align: center middle; }
    ReviewScreen #card { width: 88; max-width: 96%; height: auto; max-height: 96%;
                         border: round $accent; padding: 1 2; background: $surface; }
    ReviewScreen #body { height: auto; }
    ReviewScreen #card Label { width: 100%; height: auto; }
    ReviewScreen #answer { height: 3; margin-top: 1; }
    ReviewScreen #note { height: auto; max-height: 12; margin-top: 1; padding: 0 1;
                         border-left: thick $panel-lighten-2; }
    ReviewScreen #note_text { height: auto; }
    ReviewScreen #checks { height: auto; margin-top: 1; }
    Said > .toggle--button { color: $panel; background: $panel; }
    Said:focus > .toggle--button { color: $panel; background: $panel; }
    Said.-on > .toggle--button { color: $text; background: $success; }
    Said.-on:focus > .toggle--button { color: $text; background: $success; }
    ReviewScreen .row { height: 3; margin-top: 1; }
    ReviewScreen .row Button { margin-right: 1; }
    .panel { border: round $panel-lighten-2; padding: 0 1; height: 100%; }
    .panel:focus-within { border: round $accent; }
    #deadlines { column-span: 2; }
    ListView { height: auto; background: transparent; }
    ListItem { padding: 0 1; }
    Tree { background: transparent; }
    """
    BINDINGS: ClassVar[list[Binding | tuple[str, str] | tuple[str, str, str]]] = [
        Binding("v", "review", "복습"),
        Binding("r", "refresh", "새로 고침"),
        Binding("q", "quit", "끝"),
    ]

    def __init__(self, home: Path, *, on: date | None = None, roots: tuple[Path, ...] = ()) -> None:
        super().__init__()
        self.home, self.on, self.roots = home, on, roots
        self.dashboard: Dashboard | None = None
        self.selected: str | None = None
        self._sig: tuple[float, ...] = ()

    # ---- 그리기 ----
    def compose(self) -> ComposeResult:
        yield Header()
        with Container(id="dashboard"):
            yield Static(id="walk", classes="panel")
            with VerticalScroll(id="today_box", classes="panel"):
                yield ListView(id="today")
            yield Tree[str]("🏗", id="flow", classes="panel")
            with VerticalScroll(id="trail_box", classes="panel"):
                yield Static(id="trail")
            with VerticalScroll(id="deadlines", classes="panel"):
                yield Static(id="dl")
        yield Footer()

    def on_mount(self) -> None:
        for wid, title in (("walk", "따라가고 있나"), ("today_box", "오늘 먼저 이해할 것 (v 복습)"),
                           ("flow", "개념 지도"), ("trail_box", "고른 개념"),
                           ("deadlines", "언제까지")):  # fmt: skip
            self.query_one(f"#{wid}").border_title = title
        self.action_refresh()
        self.set_interval(WATCH_SECONDS, self._watch)

    def _watch(self) -> None:
        if _signature(self.home) != self._sig:
            self.action_refresh()

    def action_refresh(self) -> None:
        self._sig = _signature(self.home)
        self.dashboard, _ = dashboard.load(self.home, self.on)
        self._draw()

    def _draw(self) -> None:
        b = self.dashboard
        walk = self.query_one("#walk", Static)
        if b is None:
            walk.update("프로젝트 기록 없음 — 노트 지도와 복습은 그대로 쓸 수 있다")
            return
        self.sub_title = (
            f"{b.project} · {learning_line(b.learning)}"
            if b.learning
            else f"{b.project} · 지금 「{b.work}」 할 일 {b.work_done}/{b.work_total}"
        )
        p, e = b.pace, b.evidence
        t = Text()
        t.append(f"{p.walk.icon} {p.walk.label}\n", style="bold")
        t.append(f"{p.reason}\n\n")
        t.append("내 노트에 없는 개념  ")
        t.append(f"{e.no} / {e.total}\n", style="bold")
        t.append_text(
            _bar(((e.ok, "green", "있음"), (e.part, "yellow", "일부"), (e.no, "red", "없음")))
        )
        kinds = " · ".join(f"{k} {n}" for k, n in e.debts.items())
        t.append("내가 남긴 모름  " if b.learning else "내가 남긴 부채  ")
        t.append(f"{sum(e.debts.values())}개", style="bold")
        t.append(f"  {'' if b.learning else kinds}\n", style="dim")
        t.append("복습에서 맞힌 개념  ")
        t.append(f"{e.correct} / {e.reviewed}\n", style="bold")
        t.append_text(
            _bar(
                (
                    (e.correct, "green", "맞음"),
                    (e.partial, "yellow", "일부"),
                    (e.wrong, "red", "틀림"),
                )
            )
        )
        walk.update(t)

        today = self.query_one("#today", ListView)
        today.clear()
        for n, it in enumerate(b.today, 1):
            line = Text(f"{n}. {it.title or it.concept}\n", style="bold")
            line.append(f"   {it.reason} → {it.action}", style="dim")
            item = ListItem(Label(line))
            item.data_concept = it.concept  # type: ignore[attr-defined]
            today.append(item)
        if not b.today:
            today.append(ListItem(Label("오늘 할 것이 없다")))

        tree = cast("Tree[str]", self.query_one("#flow", Tree))
        tree.clear()
        tree.root.set_label(f"{'모름으로 남긴' if b.learning else '필요한'} 개념 {len(b.topics)}개")
        groups: dict[str, Any] = {}
        for v in b.topics:
            if v.group not in groups:
                groups[v.group] = tree.root.add(v.group, expand=True)
            color = {"ok": "green", "part": "yellow", "no": "red"}[v.state]
            label = Text()
            label.append(f"{'🙆' if v.known else STATE_KO[v.state]} ", style=color)
            label.append(v.title)
            leaf = groups[v.group].add(label, data=v.item.name, expand=True, allow_expand=False)
            for n in v.notes:
                leaf.add_leaf(Text(f"📄 {n.title}", style="dim"))
        tree.root.expand()

        names = {v.item.name for v in b.topics} | set(b.timelines)
        if self.selected not in names:
            self.selected = next((i.concept for i in b.today if i.concept in names), None)
            if self.selected is None and names:
                self.selected = b.topics[0].item.name if b.topics else next(iter(b.timelines))
        self._draw_trail()

        rows = due_rows(b)
        self.query_one("#deadlines").border_title = due_title(b)
        d = Text()
        for r in rows:
            late = r["flag"] == "지남"
            d.append(f"{r['on'] or '날짜 모름'} {r['flag']}".ljust(14),
                     style="bold red" if late else "bold")  # fmt: skip
            d.append(f" {r['title']}")
            d.append(f" — 노트 {STATE_KO.get(r['state'], '-')} · 복습 {RESULT_KO[r['review']]}",
                     style="dim")  # fmt: skip
            d.append(f" · {r['why']}\n" if r["tag"] else "\n", style="dim")
        if not rows:
            d.append("숙지할 것이 없다\n")
        for s in b.suggestions:
            d.append(f"💡 {s.id}  {s.debt_name} ↔ 노트 「{s.doc_title}」 — {s.why}"
                     f" (승인: brainware link --yes {s.id})\n")  # fmt: skip
        self.query_one("#dl", Static).update(d)

    def _draw_trail(self) -> None:
        """고른 개념: 쓰인 곳 · 정리된 곳 · 지난 복습 + 지나온 길."""
        b = self.dashboard
        box = self.query_one("#trail_box")
        trail = self.query_one("#trail", Static)
        if b is None or self.selected is None:
            box.border_title = "고른 개념"
            trail.update("고른 개념이 없다")
            return
        v = b.topic(self.selected)
        box.border_title = f"고른 개념: {v.title if v else self.selected}"
        t = Text()
        if v is not None:
            if v.title != v.item.name:
                t.append(f"원래 이름  {v.item.name}\n", style="dim")
            where = " · ".join([*(f"「{w}」" for w in v.works), *([v.part] if v.part else [])])
            t.append(f"쓰인 곳    {where or '-'}\n")
            notes = " · ".join(f"「{n.title}」" for n in v.notes)
            notes = notes or ("초안만 있음" if v.draft else "정리된 곳 없음")
            t.append(f"정리된 곳  {STATE_KO[v.state]}: {notes}\n")
            last = f"{v.review.on.isoformat()} {RESULT_KO[v.result]}" if v.review else "-"
            t.append(f"지난 복습  {last}\n")
        evs = b.timelines.get(self.selected, [])
        if evs:
            from brainware.status.events import kind_label

            t.append("\n지나온 길\n", style="bold")
            last_day = None
            for e in evs:
                day = e.at.date()
                head = day.isoformat()[5:] if day != last_day else "     "
                last_day = day
                stamp = e.at.strftime("%H:%M") if e.exact else "  —  "
                t.append(f"{head} {stamp}  ", style="dim")
                t.append(f"{kind_label(e.kind)}  ", style="bold")
                t.append((e.what if len(e.what) <= 34 else e.what[:33] + "…") + "\n")
        near = cast("list[dict[str, Any]]", (b.maps.get(self.selected) or {}).get("near", []))
        if near:
            t.append("\n이어진 것\n", style="bold")
            for x in near[:6]:
                strong = " 💪" if x.get("strong") else ""
                t.append(
                    f"  {''.join(str(k) for k in x.get('kinds', []))} {x.get('name')}{strong}\n"
                )
        trail.update(t)

    # ---- 고르기 · 복습 ----
    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        name = getattr(event.item, "data_concept", None) if event.item else None
        if (
            name
            and self.dashboard
            and (self.dashboard.topic(name) or name in self.dashboard.timelines)
        ):
            self.selected = name
            self._draw_trail()

    def on_tree_node_highlighted(self, event: Tree.NodeHighlighted[str]) -> None:
        name = event.node.data
        if isinstance(name, str) and self.dashboard and self.dashboard.topic(name):
            self.selected = name
            self._draw_trail()

    def action_review(self) -> None:
        if not self.selected:
            self.notify("고른 개념이 없다", severity="warning")
            return
        from brainware.graph.show import find
        from brainware.interfaces.load import load_graph
        from brainware.workflows import material

        graph = load_graph(self.home)
        c, _ = find(graph, self.selected)
        sections = material.read(self.home, graph, c) if c is not None else []
        try:
            q = review.start_for_concept(self.home, self.selected, graph, sections=sections,
                                         surface="tui", knowledge_roots=self.roots)  # fmt: skip
        except review.ReviewError as e:
            self.notify(str(e), severity="error")
            return

        def done(msg: str | None) -> None:
            if msg:
                self.notify(msg)
            self.action_refresh()

        self.push_screen(ReviewScreen(self.home, q, self.roots, sections), done)


def run(home: Path, on: date | None = None, roots: tuple[Path, ...] = ()) -> None:
    BrainwareTUI(home, on=on, roots=roots).run()
