"""터미널 상황판 `brainware tui` (P12의 네 번째 그림): 터미널 칸 하나에 띄워 두는 상황판.

판단은 `pace`, 데이터는 `surfaces.board.load` — 글 · `board.html` · MCP Apps와 같은 한 벌을 그린다.

| 칸 | 보이는 것 |
|---|---|
| 따라가고 있나 | 🤝 · 🐢 · 🛑, 진행 막대 · 이해 막대, 이유 한 줄 |
| 오늘 | 최대 3개 (↑↓로 고르면 지나온 길이 바뀐다) |
| 이해 흐름도 | 프로젝트 → 작업(진행) → 막힌 것(단계) → 노트 |
| 지나온 길 | 고른 막힌 것의 생김 · 물음 · 초안 · 옮김 · 연결 · 복습 |
| 언제까지 | 기한과 이유, 💡 연결 제안 |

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

from brainware import review
from brainware.core.model import Section
from brainware.pace import Board
from brainware.secret import redact
from brainware.surfaces import board as boards

WATCH_SECONDS = 3.0
BAR = 24


def _bar(n: int, scale: int) -> str:
    filled = round(BAR * n / scale) if scale else 0
    return "█" * filled + "░" * (BAR - filled)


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
        """단추 줄은 늘 화면 안에: 내용이 길면 그 위만 스크롤한다 (F-003)."""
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
    #board { layout: grid; grid-size: 2 3; grid-rows: 9 1fr 9; grid-columns: 1fr 1fr; }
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
        self.board: Board | None = None
        self.selected: str | None = None
        self._sig: tuple[float, ...] = ()

    # ---- 그리기 ----
    def compose(self) -> ComposeResult:
        yield Header()
        with Container(id="board"):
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
        for wid, title in (("walk", "따라가고 있나"), ("today_box", "오늘 (최대 3) · ↑↓ 고르기"),
                           ("flow", "이해 흐름도"), ("trail_box", "지나온 길"),
                           ("deadlines", "언제까지 · 💡 연결 제안")):  # fmt: skip
            self.query_one(f"#{wid}").border_title = title
        self.action_refresh()
        self.set_interval(WATCH_SECONDS, self._watch)

    def _watch(self) -> None:
        if _signature(self.home) != self._sig:
            self.action_refresh()

    def action_refresh(self) -> None:
        self._sig = _signature(self.home)
        self.board, _ = boards.load(self.home, self.on)
        self._draw()

    def _draw(self) -> None:
        b = self.board
        walk = self.query_one("#walk", Static)
        if b is None:
            walk.update("등록한 프로젝트가 없다 — ~/.brainware/config.toml 의 [projects] paths")
            return
        self.sub_title = (
            f"{b.project} · 「{b.work}」 {b.work_tag} · 할 일 {b.work_done}/{b.work_total}"
        )
        p = b.pace
        scale = max(p.done, p.opened, p.understood, 1)
        t = Text()
        t.append(f"{p.walk.icon} {p.walk.label}\n", style="bold")
        t.append(f"진행 {_bar(p.done, scale)} 할 일 {p.done}개 끝")
        t.append(f" · AI만 {p.done_ai}\n" if p.done_ai else "\n")
        t.append(f"이해 {_bar(p.understood, scale)} 기억함 {p.understood} · 새로 막힘 {p.opened}\n")
        t.append(f"열린 막힌 것 {p.balance_before} → {p.balance_now} (최근 {p.window}일)\n")
        t.append(f"이유: {p.reason}", style="dim")
        walk.update(t)

        today = self.query_one("#today", ListView)
        today.clear()
        for it in b.today:
            tag = f" [{it.tag}]" if it.tag else ""
            line = Text(f"{it.icon} {it.label} · {it.concept}{tag}\n", style="bold")
            line.append(f"   {it.reason} → {it.action}", style="dim")
            item = ListItem(Label(line))
            item.data_concept = it.concept  # type: ignore[attr-defined]
            today.append(item)
        if not b.today:
            today.append(ListItem(Label("오늘 할 것이 없다")))

        tree = cast("Tree[str]", self.query_one("#flow", Tree))
        tree.clear()
        tree.root.set_label(f"🏗 {b.project}")
        for w in b.works:
            mark = " ◀ 지금" if w.tag == b.work_tag else ""
            frac = (
                f"{'█' * w.done}{'░' * (w.total - w.done)}"
                if w.total <= 12
                else f"{w.done}/{w.total}"
            )
            node = tree.root.add(
                f"{w.title} [{w.tag}] {frac}" + (" · AI만" if w.ai_only else "") + mark,
                expand=True,
            )
            for v in w.debts:
                leaf = node.add(f"{v.stage.split(' ')[0]} {v.card.name} [{v.card.id}]",
                                data=v.card.name, expand=True)  # fmt: skip
                if v.note:
                    leaf.add_leaf(f"📄 {v.note}")
        tree.root.expand()

        if self.selected not in b.timelines:
            self.selected = next((i.concept for i in b.today if i.concept in b.timelines), None)
            if self.selected is None and b.timelines:
                self.selected = next(iter(b.timelines))
        self._draw_trail()

        d = Text()
        for x in b.deadlines:
            when = x.on.isoformat() if x.on else "날짜 없음"
            flag = " 지남" if x.overdue else (" 곧" if x.soon else "")
            d.append(f"{when}{flag}", style="bold red" if x.overdue else "bold")
            d.append(f"  {x.stage} {x.debt.name} [{x.debt.id}] — {x.why}")
            if x.deferred:
                d.append(f" · ⏸ 미룸: {x.deferred.why}", style="dim")
            d.append("\n")
        if not b.deadlines:
            d.append("열린 막힌 것이 없다\n")
        for s in b.suggestions:
            d.append(f"💡 {s.id}  {s.debt_name} ↔ 노트 「{s.doc_title}」 — {s.why}"
                     f" (승인: brainware link --yes {s.id})\n")  # fmt: skip
        self.query_one("#dl", Static).update(d)

    def _draw_trail(self) -> None:
        b = self.board
        box = self.query_one("#trail_box")
        trail = self.query_one("#trail", Static)
        if b is None or self.selected is None:
            box.border_title = "지나온 길"
            trail.update("막힌 것이 없다")
            return
        box.border_title = f"지나온 길: {self.selected}"
        evs = b.timelines.get(self.selected, [])
        if not evs:
            trail.update("시각을 아는 사건이 아직 없다")
            return
        from brainware.events import ICON

        t = Text()
        last = None
        for e in evs:
            day = e.at.date()
            stamp = (
                (day.isoformat()[5:] if day != last else "     ")
                + " "
                + (e.at.strftime("%H:%M") if e.exact else "  —  ")
            )
            last = day
            t.append(f"{stamp}  ", style="dim")
            t.append(f"{ICON.get(e.kind, '·')} {e.kind}  ", style="bold")
            t.append(e.what if len(e.what) <= 34 else e.what[:33] + "…")
            who = e.who if len(e.who) <= 18 else e.who[:17] + "…"
            if who:
                t.append(f"  · {who}", style="dim")
            t.append("\n")
        near = cast("list[dict[str, Any]]", (b.maps.get(self.selected) or {}).get("near", []))
        if near:
            t.append("\n이어진 것 (주변 지도)\n", style="bold")
            for x in near[:6]:
                strong = " 💪" if x.get("strong") else ""
                kinds = "".join(str(k) for k in x.get("kinds", []))
                t.append(f"  {kinds} {x.get('name')}{strong}\n")
        trail.update(t)

    # ---- 고르기 · 복습 ----
    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        name = getattr(event.item, "data_concept", None) if event.item else None
        if name and self.board and name in self.board.timelines:
            self.selected = name
            self._draw_trail()

    def on_tree_node_highlighted(self, event: Tree.NodeHighlighted[str]) -> None:
        name = event.node.data
        if isinstance(name, str) and self.board and name in self.board.timelines:
            self.selected = name
            self._draw_trail()

    def action_review(self) -> None:
        if not self.selected:
            self.notify("고른 막힌 것이 없다", severity="warning")
            return
        from brainware.adapters import load_graph, material
        from brainware.graph.show import find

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
