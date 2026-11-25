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
프로젝트 문서가 바뀌면 저절로 다시 그린다. 복습은 AI가 없으니 "내 판정"으로 남고 채점 대기가 된다.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, ClassVar, cast

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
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
from brainware.pace import Board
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


class ReviewScreen(ModalScreen[str]):
    """복습 한 번: 질문(먼저 고정) → 답 → 힌트(채점 기준 한 줄씩) → 기준 보기 → 내 판정."""

    BINDINGS: ClassVar[list[Binding | tuple[str, str] | tuple[str, str, str]]] = [
        Binding("escape", "dismiss('')", "닫기"),
    ]
    DEFAULT_CSS = """
    ReviewScreen { align: center middle; }
    #card { width: 84; max-width: 95%; height: auto; border: round $accent; padding: 1 2;
            background: $surface; }
    #card Label { width: 100%; }
    #rubric { color: $text-muted; margin: 1 0; }
    .row { height: auto; margin-top: 1; }
    .row Button { margin-right: 1; }
    """

    def __init__(self, home: Path, q: dict[str, Any], roots: tuple[Path, ...]) -> None:
        super().__init__()
        self.home, self.q, self.roots = home, q, roots
        self.hints: list[str] = []
        self.answered = False

    def compose(self) -> ComposeResult:
        with Vertical(id="card"):
            yield Label(Text(f"🎯 {self.q['concept']}", style="bold"))
            yield Label(self.q["question"])
            yield Input(placeholder="노트를 보지 않고 답을 적고 Enter", id="answer")
            yield Static("", id="rubric")
            with Horizontal(classes="row", id="ask"):
                yield Button("힌트", id="hint")
                yield Button("답 제출 · 기준 보기", id="submit", variant="primary")
            with Horizontal(classes="row", id="judge"):
                yield Button("맞음", id="correct", variant="success")
                yield Button("일부", id="partial", variant="warning")
                yield Button("틀림", id="wrong", variant="error")

    def on_mount(self) -> None:
        self.query_one("#judge").display = False
        self.query_one("#answer", Input).focus()

    def _show_rubric(self, items: list[str], title: str) -> None:
        body = "\n".join(f"  {i}. {r}" for i, r in enumerate(items, 1))
        self.query_one("#rubric", Static).update(f"{title}\n{body}")

    def on_input_submitted(self, _: Input.Submitted) -> None:
        self._submit()

    def _submit(self) -> None:
        self.answered = True
        self._show_rubric(self.q["rubric"], "채점 기준 (스스로 판정)")
        self.query_one("#ask").display = False
        self.query_one("#judge").display = True
        self.query_one("#correct", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "hint":
            rubric: list[str] = self.q["rubric"]
            if len(self.hints) < len(rubric):
                self.hints.append(rubric[len(self.hints)])
            self._show_rubric(self.hints, f"힌트 {len(self.hints)}/{len(rubric)}")
        elif bid == "submit":
            self._submit()
        elif bid in review.RESULTS:
            answer = self.query_one("#answer", Input).value
            v = review.record_answer(
                self.home, self.q["id"], answer, bid, hints=self.hints, judged_by="self",
                surface="tui", knowledge_roots=self.roots,
            )  # fmt: skip
            self.dismiss(
                f"🧑 내 판정 {review.RESULT_KO[bid]} · 다음 {v['next_due']} · AI 채점 대기"
            )


class BrainwareTUI(App[None]):
    TITLE = "Brainware"
    CSS = """
    Screen { layout: grid; grid-size: 2 3; grid-rows: 9 1fr 9; grid-columns: 1fr 1fr; }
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
        from brainware.adapters import load_graph

        try:
            q = review.start_for_concept(self.home, self.selected, load_graph(self.home),
                                         surface="tui", knowledge_roots=self.roots)  # fmt: skip
        except review.ReviewError as e:
            self.notify(str(e), severity="error")
            return

        def done(msg: str | None) -> None:
            if msg:
                self.notify(msg)
            self.action_refresh()

        self.push_screen(ReviewScreen(self.home, q, self.roots), done)


def run(home: Path, on: date | None = None, roots: tuple[Path, ...] = ()) -> None:
    BrainwareTUI(home, on=on, roots=roots).run()
