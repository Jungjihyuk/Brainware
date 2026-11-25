"""Brainware MCP 서버 (stdio). 도구는 다섯 개 (AC-B9, 정의서 7-7).

| 도구 | 하는 일 |
|---|---|
| `show_map` | 지도 요약 (분야 · 연결이 많은 개념). 화면이 되는 앱에는 `ui://brainware/map.html` |
| `today` | 상황판 (지금 · 따라가나 · 오늘 · 언제까지) · 미룸. 화면 `ui://…/board.html` |
| `show_concept` | 개념 하나: 문서 · 이어진 것과 근거 · 복습 기록 |
| `start_question` | 질문과 채점 기준을 **답하기 전에** 고정 |
| `record_answer` | 답 · 힌트 · 판정 기록. 채점 대기인 내 판정을 AI가 채점할 때도 이것 |

- 모든 도구는 **글로 된 결과만으로** 일을 마칠 수 있다 (화면이 없는 앱도). 화면은 덧붙이는 것이다
- 시작할 때 `config.start()` (기록 폴더 안전 확인), 결과 글은 토큰 가리기를 거친다
- 판정은 이 도구를 부른 AI가 한다 → `judged_by="ai"`. 부른 앱 이름을 `surface`에 남긴다 (AC-C6)
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from mcp.server.apps import Apps, client_supports_apps
from mcp.server.mcpserver import Context, MCPServer
from mcp_types import CallToolResult, TextContent

from brainware import review
from brainware.adapters import load_graph
from brainware.config import Config, start
from brainware.graph.edges import Graph
from brainware.graph.show import find
from brainware.secret import install_log_filter, redact
from brainware.surfaces import board

MAP_URI = "ui://brainware/map.html"
BOARD_URI = "ui://brainware/board.html"
BOARD_META = "brainware/board"  # 도구 결과 _meta 안의 화면 데이터 열쇠
TOOL_NAMES = ("show_map", "today", "show_concept", "start_question", "record_answer")

INSTRUCTIONS = """Brainware는 사용자의 Obsidian · Notion 노트와 LanternSpec 기록을 읽기만 해서
뇌 지도 · 부족한 곳 · 복습을 돕는다. 노트를 고치지 않는다.
복습할 때: start_question으로 질문과 채점 기준을 먼저 고정하고, 사용자에게는 **질문만** 보여 준 뒤
(채점 기준은 답을 받은 다음에) 답을 받아 record_answer로 판정을 남긴다.
채점하면 질문 · 답 · 근거가 이 AI 회사로 간다는 것을 처음 한 번 사용자에게 알린다."""


def _client(ctx: Context[Any] | None) -> str:
    if ctx is None:
        return "mcp"
    try:
        params = ctx.session.client_params
        name = params.client_info.name if params is not None else ""
    except Exception:  # noqa: BLE001
        name = ""
    return f"mcp:{name}" if name else "mcp"


def _areas(graph: Graph) -> Counter[str]:
    c: Counter[str] = Counter()
    for concept in graph.concepts.values():
        for m in concept.members:
            c[m.area] += 1
    return c


def map_text(graph: Graph, area: str = "", limit: int = 10) -> str:
    edges = list(graph.edges.values())
    strong = sum(e.strong for e in edges)
    lines = [
        f"🧬 지도: 개념 {len(graph.concepts)} · 선 {len(edges)} (강한 연결 {strong})",
        "분야 (문서 수):",
    ]
    for name, n in _areas(graph).most_common(limit):
        lines.append(f"  🗂 {name} {n}")
    degree: Counter[str] = Counter()
    for e in edges:
        if area and not any(
            area.casefold() in m.ref.casefold()
            for k in (e.a, e.b)
            for m in graph.concepts[k].members
        ):
            continue
        if e.strong:
            degree[e.a] += 1
            degree[e.b] += 1
    title = f"「{area}」 안에서 " if area else ""
    lines.append(f"{title}강한 연결이 많은 개념:")
    for key, n in degree.most_common(limit):
        lines.append(f"  🧩 {graph.concepts[key].names[0]} — 강한 연결 {n}")
    lines.append("자세히: show_concept(이름). 로컬 화면: 터미널에서 `brainware web`")
    return "\n".join(lines)


def build_server(home: Path | None = None) -> MCPServer:
    """MCP 서버를 만든다. 기록 폴더가 위험하면 여기서 거부한다 (AC-S3)."""
    install_log_filter()
    cfg: Config = start(home)
    apps = Apps()
    html = (Path(__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    apps.add_html_resource(MAP_URI, html, name="Brainware 지도")

    @apps.tool(
        resource_uri=MAP_URI,
        name="show_map",
        description=(
            "뇌 지도 요약: 분야와 강한 연결이 많은 개념. area로 분야를 좁힌다 (예: 'LangGraph')."
        ),
    )
    def show_map(area: str = "") -> str:
        return redact(map_text(load_graph(cfg.home), area))

    apps.add_html_resource(BOARD_URI, board.template(), name="Brainware 상황판")

    @apps.tool(
        resource_uri=BOARD_URI,
        name="today",
        title="오늘 상황판",
        description=(
            "상황판: 지금 프로젝트 · 따라가고 있나(🤝 나란히 · 🐢 뒤처짐 · 🛑 멈추고 복습) · "
            "오늘 할 것 최대 3개 · 언제까지(마감과 이유) · 앞으로 막힐 곳. "
            "사용자가 미루고 싶다고 하면 defer_concept와 defer_why(이유 한 줄)를 함께 준다 "
            "(defer_until은 YYYY-MM-DD, 기본 내일). 미뤄도 판정은 그대로다. "
            "💡 연결 제안(L-xxxxxx)은 사용자가 승인하면 link_yes, 거절하면 link_no에 "
            "그 번호를 준다 — 사용자의 말 없이 승인하지 않는다."
        ),
    )
    def today_tool(
        defer_concept: str = "",
        defer_why: str = "",
        defer_until: str = "",
        link_yes: str = "",
        link_no: str = "",
        ctx: Context[Any] | None = None,
    ) -> CallToolResult:
        note = ""
        for sid, yes in ((link_yes, True), (link_no, False)):
            if sid.strip():
                try:
                    x = board.decide(cfg.home, sid, yes, who=_client(ctx),
                                     knowledge_roots=cfg.knowledge_roots)  # fmt: skip
                    done = "👍 연결 승인" if yes else "✋ 연결 거절"
                    note += f"{done}: {x.debt_name} ↔ 노트 「{x.doc_title}」\n\n"
                except ValueError as e:
                    note += f"{e}\n\n"
        if defer_concept.strip():
            try:
                until = (
                    date.fromisoformat(defer_until)
                    if defer_until
                    else date.today() + timedelta(days=1)
                )
                board.defer(cfg.home, defer_concept.strip(), defer_why, until, who=_client(ctx),
                            knowledge_roots=cfg.knowledge_roots)  # fmt: skip
                note = f"⏸ 미룸 기록: {defer_concept.strip()} — {defer_why.strip()} (~{until})\n\n"
            except ValueError as e:
                note = f"미룸을 기록하지 못했다: {e}\n\n"
        b, gaps = board.load(cfg.home)
        path = board.write(cfg.home, b, cfg.knowledge_roots)
        text = redact(note + board.text(b, gaps) + f"\n\n🖼 그림 상황판 파일: {path}")
        data: dict[str, Any] = {"board": json.loads(board.data_json(b)) if b else None}
        content = [TextContent(type="text", text=text)]
        # 화면 데이터는 _meta로 화면에만 (모델은 글을 읽는다). MCP Apps를 협상한 앱에는
        # structuredContent로도 준다 — 그렇지 않은 앱(터미널)은 structuredContent를 모델에 넘긴다
        result: dict[str, Any] = {"content": content, "_meta": {BOARD_META: data["board"]}}
        if ctx is not None and client_supports_apps(ctx):
            result["structuredContent"] = data
            # 화면에 상황판 그림이 이미 떠 있다: 모델이 같은 내용을 다시 옮겨 적지 않게 한다
            lead = (
                "(사용자 화면에 이 상황판이 그림으로 떠 있다. 표 · 목록으로 다시 옮겨 적지 말고, "
                "판정 한 줄과 '오늘' 첫 항목을 지금 할지만 물어라.)\n\n"
            )
            content = [TextContent(type="text", text=lead + text)]
            result["content"] = content
        return CallToolResult.model_validate(result)

    server = MCPServer("brainware", instructions=INSTRUCTIONS, extensions=[apps])

    @server.tool(
        description=(
            "개념 하나: 문서, 이어진 것과 근거(강한 연결 · 추정), 지나온 길(생김 · 물음 · 초안 · "
            "옮김 · 연결 · 복습, 시각 · 누가 · 왜), 복습 기록."
        )
    )
    def show_concept(name: str, limit: int = 15) -> str:
        graph = load_graph(cfg.home)
        out = board.concept_text(cfg.home, name, limit=limit, graph=graph)
        c, _ = find(graph, name)
        if c is not None:
            views = review.history(cfg.home, c.names[0])
            out += f"\n복습 {len(views)}번"
            if views:
                out += "\n" + review.format_view(views[-1])
        return redact(out)

    @server.tool(
        description=(
            "복습 시작: 질문과 채점 기준을 답하기 전에 고정한다. question · rubric을 주면 그대로, "
            "비우면 노트 제목줄로 만든다. 돌려준 id를 record_answer에 쓴다. "
            "사용자에게는 질문만 먼저 보여 준다."
        )
    )
    def start_question(
        concept: str,
        question: str = "",
        rubric: list[str] | None = None,
        ctx: Context[Any] | None = None,
    ) -> str:
        surface = _client(ctx)
        try:
            if question.strip() and rubric:
                graph = load_graph(cfg.home)
                c, cands = find(graph, concept)
                if c is None:
                    hint = (
                        (" 비슷한 개념: " + ", ".join(x.names[0] for x in cands)) if cands else ""
                    )
                    return f"「{concept}」 개념이 없다.{hint}"
                q = review.start_question(
                    cfg.home, c.names[0], question, rubric,
                    source=c.members[0].ref if c.members else "",
                    asked_by="ai", surface=surface, knowledge_roots=cfg.knowledge_roots,
                )  # fmt: skip
            else:
                q = review.start_for_concept(
                    cfg.home, concept, load_graph(cfg.home), asked_by="brainware", surface=surface,
                    knowledge_roots=cfg.knowledge_roots,
                )  # fmt: skip
        except review.ReviewError as e:
            return str(e)
        rub = "\n".join(f"  {i}. {r}" for i, r in enumerate(q["rubric"], 1))
        return redact(
            f"질문 고정 · id {q['id']} · 고정값 {q['fixed'][:8]}\n"
            f"개념: {q['concept']}\n질문: {q['question']}\n"
            f"채점 기준 (사용자가 답하기 전에는 보여 주지 않는다):\n{rub}"
        )

    @server.tool(
        description=(
            "답 · 힌트 · 판정(correct · partial · wrong)을 기록하고 다음 복습 날짜를 돌려준다. "
            "로컬 화면에서 사용자가 스스로 판정해 '채점 대기'인 질문을 채점할 때는 answer를 비우고 "
            "같은 id로 부른다 (사용자 판정은 그대로 남고 AI 채점이 따로 붙는다)."
        )
    )
    def record_answer(
        id: str,  # noqa: A002
        result: str,
        answer: str = "",
        hints: list[str] | None = None,
        note: str = "",
        ctx: Context[Any] | None = None,
    ) -> str:
        surface = _client(ctx)
        pending = {v.question["id"] for v in review.pending(cfg.home)}
        try:
            if id in pending and not answer:
                g = review.grade_pending(
                    cfg.home, id, result, note=note, surface=surface,
                    knowledge_roots=cfg.knowledge_roots,
                )  # fmt: skip
                same = "같음" if g["result"] == g["self_result"] else "다름"
                return (
                    f"AI 채점 기록: {review.RESULT_KO[g['result']]} "
                    f"(사용자 판정 {review.RESULT_KO[g['self_result']]}과 {same}) · "
                    f"다음 복습 {g['next_due']} ({g['interval_days']}일 뒤)"
                )
            v = review.record_answer(
                cfg.home, id, answer, result, hints=hints or [], judged_by="ai",
                note=note, surface=surface, on=date.today(), knowledge_roots=cfg.knowledge_roots,
            )  # fmt: skip
        except review.ReviewError as e:
            return str(e)
        hint = f" · 힌트 {len(v['hints'])}개" if v["hints"] else ""
        return redact(
            f"기록: {review.RESULT_KO[v['result']]} (AI 판정){hint} · "
            f"다음 복습 {v['next_due']} ({v['interval_days']}일 뒤)"
        )

    # ---- 프롬프트 = 슬래시 명령 (Claude Code: /mcp__bw__today 등), 도구 수에 안 듦 ----
    @server.prompt(
        name="today", title="오늘 상황판", description="상황판: 따라가나 · 오늘 · 언제까지"
    )
    def today_prompt() -> str:
        return (
            "Brainware의 today 도구를 불러 상황판을 받아.\n"
            "- 화면에 상황판 그림(위젯)이 뜨는 앱이면: 다시 옮겨 적지 마.\n"
            "- 그림이 뜨지 않는 곳(터미널 등)이면: 결과 끝의 '그림 상황판 파일'을 옆에 열어 줘 — "
            "지금 쓰는 ADE에 브라우저 탭을 여는 명령이 있으면 그것으로, "
            "없으면 기본 브라우저로(macOS `open <경로>`). 열었으면 글 상황판을 다시 쓰지 말고 "
            "판정 한 줄(예: 🐢 이해가 뒤처지는 중 — 이유)과 '오늘' 첫 항목만 말해. "
            "열지 못했을 때만 결과 글을 고치지 말고 그대로 보여 줘.\n"
            "그다음 '오늘' 첫 항목을 지금 할지 한 줄로 물어봐."
        )

    @server.prompt(name="review", title="복습", description="개념 하나 복습: 질문 고정 → 답 → 판정")
    def review_prompt(concept: str = "") -> str:
        target = f"「{concept}」" if concept.strip() else "상황판 '오늘'의 첫 항목"
        return (
            f"{target}을 복습하자. Brainware의 start_question으로 질문과 채점 기준을 "
            "먼저 고정하고, 나에게는 질문만 보여 줘. 내가 답하면 채점 기준으로 판정해 "
            "record_answer로 남기고, 다음 복습 날짜를 알려 줘. "
            "답하기 전에는 채점 기준을 보여 주지 마."
        )

    @server.prompt(
        name="defer", title="미루기", description="미룸(이유): 판정은 그대로, 오늘에서만 뺀다"
    )
    def defer_prompt(concept: str, why: str, until: str = "") -> str:
        when = f", defer_until={until}" if until.strip() else ""
        return (
            f"Brainware의 today를 defer_concept={concept}, defer_why={why}{when}로 불러 "
            "미룸을 기록하고, 결과 상황판을 그대로 보여 줘."
        )

    return server


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
