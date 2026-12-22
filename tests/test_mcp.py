"""MCP 도구는 다섯 개 이하이고, 화면이 없는 앱에서도 도구의 글 결과만으로 일을 마칠 수 있다.

(+ 위험한 기록 폴더면 시작 거부, 도구 응답에 닫힌 범위 · 토큰 없음)
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

from brainware import index
from brainware.config import UnsafeHomeError, VaultConfig
from brainware.interfaces.mcp_server import MAP_META, MAP_URI, TOOL_NAMES, build_server, map_result
from brainware.secret import Secret
from brainware.workflows import review
from leak import find_leaks
from tool_list import model_tools
from vault_defaults import ALLOW, DENY, DIARY, NOTES, PRIVATE, TOML

FAKE_TOKEN = "ntn_FAKE_TOKEN_mcp_9f0e1d2c3b4a"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    root = tmp_path / "vault"
    files = {
        f"{NOTES}/LangGraph/MOC.md": "---\ntype: moc\n---\n# MOC\n[[Checkpoint]] [[State]]\n",
        f"{NOTES}/LangGraph/Checkpoint.md": (
            "#langgraph\n# Checkpoint\n## SqliteSaver\n## thread_id\n[[State]]\n"
        ),
        f"{NOTES}/LangGraph/State.md": "#langgraph\n# State\n## 리듀서\n",
        f"{PRIVATE}/Secret.md": "SECRET-WORK-7f3a [[Checkpoint]]\n",
        f"{DIARY}/d.md": "SECRET-DIARY-91c2\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    h = tmp_path / "home"
    index.build(h, VaultConfig(root, ALLOW, DENY), (root,))
    (h / "config.toml").write_text(
        f'[vault]\npath = "{root}"\n{TOML}',
        encoding="utf-8",
    )
    return h


def run(home: Path, body: Callable[[Any], Awaitable[Any]]) -> Any:
    from mcp import Client

    async def go() -> Any:
        async with Client(build_server(home)) as c:
            return await body(c)

    return asyncio.run(go())


def text(result: Any) -> str:
    return "\n".join(getattr(x, "text", "") for x in result.content)


def test_five_tools_or_fewer(home: Path) -> None:
    async def body(c: Any) -> list[str]:
        return [t.name for t in model_tools((await c.list_tools()).tools)]

    names = run(home, body)
    assert sorted(names) == sorted(TOOL_NAMES)
    assert len(names) == 5
    assert "show_map" not in names and "show_concept" not in names
    # 하는 일로 지은 이름, 옛 이름은 별칭 없이 없앴다
    assert set(names) == {"brain_map", "dashboard", "review", "grade", "document"}
    assert not {"today", "start_question", "record_answer"} & set(names)


def test_dashboard_args_are_grouped(home: Path) -> None:
    """dashboard의 짝 인자를 묶어 9개를 넘지 않는다 (작업 폴더 where, 말로 다시 여는 open)."""

    async def body(c: Any) -> dict[str, Any]:
        tools = {t.name: t for t in (await c.list_tools()).tools}
        return dict(tools["dashboard"].input_schema["properties"])

    props = run(home, body)
    assert set(props) == {
        "defer", "why", "until", "link", "known", "yes", "where", "organize", "open",
    }  # fmt: skip
    assert len(props) <= 9


def test_map_has_ui_but_text_is_enough(home: Path) -> None:
    async def body(c: Any) -> tuple[Any, Any, Any]:
        tools = {t.name: t for t in (await c.list_tools()).tools}
        res = await c.call_tool("brain_map", {})
        ui = await c.read_resource(MAP_URI)
        return tools["brain_map"], res, ui

    tool, res, ui = run(home, body)
    meta: dict[str, Any] = dict(tool.meta or {})
    ui_meta: dict[str, Any] = meta.get("ui") or {}
    assert ui_meta.get("resourceUri") == MAP_URI
    t = text(res)
    assert t.startswith("🧬 지도: 개념 3") and "강한 연결이 많은 개념" in t
    assert "Brainware" in ui.contents[0].text


def test_review_done_with_text_only(home: Path) -> None:
    """화면 없이: 오늘 할 것 → 개념 보기 → 질문 고정 → 답 기록 → 다시 오늘 할 것."""

    async def body(c: Any) -> list[str]:
        out = [text(await c.call_tool("dashboard", {}))]
        out.append(text(await c.call_tool("brain_map", {"name": "Checkpoint"})))
        q = text(
            await c.call_tool(
                "review",
                {
                    "concept": "Checkpoint",
                    "question": "스레드가 둘일 때 상태는 어디에 남나?",
                    "rubric": ["SqliteSaver에 thread_id별로 남는다"],
                },
            )
        )
        out.append(q)
        qid = re.search(r"id (q-[0-9a-f]+)", q)
        assert qid
        out.append(
            text(
                await c.call_tool(
                    "grade",
                    {
                        "id": qid.group(1),
                        "answer": "상태를 thread별로 저장",
                        "result": "partial",
                        "hints": ["SqliteSaver"],
                        "note": "SqliteSaver를 빠뜨림",
                    },
                )  # fmt: skip
            )
        )
        out.append(text(await c.call_tool("dashboard", {})))
        out.append(text(await c.call_tool("brain_map", {"name": "Checkpoint"})))
        return out

    grow, concept, q, rec, grow2, concept2 = run(home, body)
    lead, grow = grow.split("\n\n", 1)  # 화면을 그리지 못하는 세션: 맨 앞은 모델에게 주는 줄
    assert lead.startswith("(AI에게) 화면 대시보드는 Brainware가 이미 처리했다")
    assert grow.startswith("오늘 할 것")
    assert "🧩 Checkpoint" in concept and "강한 연결" in concept
    assert "질문:" in q and "1. SqliteSaver에 thread_id별로" in q
    assert rec.startswith("기록: 일부 (AI 판정) · 힌트 1개 · 다음 복습")
    assert "⚠ 헷갈림 · Checkpoint" in grow2
    assert "복습 1번" in concept2 and "AI 판정: 일부" in concept2
    (v,) = review.history(home)
    assert v.question["asked_by"] == "ai" and v.verdict is not None
    assert v.verdict["judged_by"] == "ai" and v.verdict["surface"].startswith("mcp")


def test_ai_supplied_question(home: Path) -> None:
    async def body(c: Any) -> str:
        return text(
            await c.call_tool(
                "review",
                {
                    "concept": "State",
                    "question": "리듀서는 왜 필요한가?",
                    "rubric": ["병합", "동시 갱신"],
                },
            )
        )

    q = run(home, body)
    assert "리듀서는 왜 필요한가?" in q and "2. 동시 갱신" in q
    assert review.read_log(home)[0]["asked_by"] == "ai"


def test_grade_pending_through_grade_tool(home: Path) -> None:
    q = review.start_question(home, "Checkpoint", "질문", ["기준"], surface="web")
    review.record_answer(home, q["id"], "답", "correct", judged_by="self", surface="web")

    async def body(c: Any) -> str:
        return text(await c.call_tool("grade", {"id": q["id"], "result": "wrong", "note": "틀림"}))

    out = run(home, body)
    assert "AI 채점 기록: 틀림 (사용자 판정 맞음과 다름)" in out
    (v,) = review.history(home)
    assert v.grade is not None and v.verdict is not None and v.verdict["result"] == "correct"


def test_errors_are_text(home: Path) -> None:
    async def body(c: Any) -> list[str]:
        return [
            text(await c.call_tool("review", {"concept": "없는 개념"})),
            text(await c.call_tool("grade", {"id": "q-x", "answer": "a", "result": "correct"})),
            text(await c.call_tool("brain_map", {"name": "checkpoint"})),
        ]

    a, b, c = run(home, body)
    assert "개념이 없다" in a and "질문이 먼저" in b and "비슷한 개념" in c


def test_no_denied_and_no_token_in_responses(home: Path) -> None:
    Secret(FAKE_TOKEN)  # 지금 들고 있는 토큰으로 등록 → 응답에 섞이면 가려져야 한다
    review.start_question(home, "Checkpoint", f"질문 {FAKE_TOKEN}", ["기준"])

    async def body(c: Any) -> str:
        parts = [text(await c.call_tool("brain_map", {}))]
        parts.append(text(await c.call_tool("dashboard", {})))
        for n in ("Checkpoint", "State", "MOC", "Secret"):
            parts.append(text(await c.call_tool("brain_map", {"name": n})))
        parts.append(text(await c.call_tool("review", {"concept": "State"})))
        return "\n".join(parts)

    out = run(home, body)
    assert find_leaks(out) == []
    assert FAKE_TOKEN not in out


def test_refuses_home_inside_vault(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    h = vault / ".bw"
    h.mkdir(parents=True)
    (h / "config.toml").write_text(
        f'[vault]\npath = "{vault}"\n{TOML}',
        encoding="utf-8",
    )
    with pytest.raises(UnsafeHomeError):
        build_server(h)


def test_brain_map_by_name(home: Path) -> None:
    """빈 이름 → 지도, 개념 → 확대, 분야 → 좁힌 지도, 없음 → 후보."""

    async def body(c: Any) -> list[Any]:
        return [
            await c.call_tool("brain_map", {}),
            await c.call_tool("brain_map", {"name": "Checkpoint"}),
            await c.call_tool("brain_map", {"name": "langgraph"}),
            await c.call_tool("brain_map", {"name": "Checkpo"}),
        ]

    whole, one, area, miss = run(home, body)
    t = text(whole)
    assert (
        t.startswith("🧬 지도: 개념 3") and "분야 (문서 수)" in t and "강한 연결이 많은 개념" in t
    )
    assert "brain_map(이름)" in t
    t = text(one)
    assert "🧩 Checkpoint" in t and "이어진 것" in t and "복습 0번" in t
    assert "「langgraph」 안에서" in text(area)
    assert "개념이 없다" in text(miss) and "비슷한 개념: Checkpoint" in text(miss)
    for res in (whole, one, area):
        data: dict[str, Any] = dict(res.meta or {})[MAP_META]
        assert res.structured_content is None  # 화면을 못 띄우는 앱에는 글만
        assert "{" not in text(res)  # 지도 데이터가 글에 섞이지 않는다
        assert data["nodes"] is not None
    focus: dict[str, Any] = dict(one.meta or {})[MAP_META]
    assert focus["focus"] == "Checkpoint"
    assert focus["details"]["Checkpoint"]["review"]["count"] == 0


def test_brain_map_for_apps_has_structured(home: Path) -> None:
    """MCP Apps 앱에는 structuredContent로도 지도 데이터를 준다."""
    res = map_result(home, "", apps=True)
    assert res.structured_content is not None
    data = res.structured_content["map"]
    assert {n["name"] for n in data["nodes"]} >= {"Checkpoint", "State"}
    assert "그림으로 떠 있다" in text(res)


def test_map_screen_uses_tool_result_only(home: Path) -> None:
    """지도 화면은 /api 서버를 부르지 않고 도구 결과(_meta brainware/map)로 그린다."""

    async def body(c: Any) -> str:
        return (await c.read_resource(MAP_URI)).contents[0].text

    html = run(home, body)
    assert "/api/" not in html and "fetch(" not in html
    assert '"brainware/map" in meta' in html and "ui/notifications/tool-result" in html
    assert "<script src" not in html  # 바깥 스크립트 없음


def test_no_old_names_in_guides(home: Path) -> None:
    """안내문 · 도구 설명 · 프롬프트 · README에 옛 도구 · 인자 이름이 없다."""
    from brainware.interfaces.mcp_server import INSTRUCTIONS

    old = ("show_map", "show_concept", "defer_concept", "defer_why", "link_yes", "known_concept")

    async def body(c: Any) -> str:
        tools = (await c.list_tools()).tools
        prompts = (await c.list_prompts()).prompts
        defer = await c.get_prompt("defer", {"concept": "X", "why": "Y"})
        return "\n".join(
            [*(f"{t.name} {t.description}" for t in tools), *(p.description or "" for p in prompts),
             getattr(defer.messages[0].content, "text", "")]
        )  # fmt: skip

    text_all = run(home, body) + INSTRUCTIONS
    text_all += (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    assert not [w for w in old if w in text_all]
    assert "brain_map" in text_all and "defer=X" in text_all


def test_old_tool_names_are_gone_from_guides(home: Path) -> None:
    """안내 글 · 프롬프트 · README · 대시보드에 옛 이름이 없고, 버전은 pyproject.toml과 같다."""
    import ast
    import re
    import tomllib

    import brainware
    from brainware.interfaces import cli
    from brainware.interfaces import dashboard as dashboard_mod
    from brainware.interfaces import mcp_server as mcp_mod

    old = re.compile(r"\b(today|start_question|record_answer)\b")

    async def body(c: Any) -> tuple[str, str]:
        tools = (await c.list_tools()).tools
        prompts = (await c.list_prompts()).prompts
        texts = [f"{t.name} {t.title} {t.description}" for t in tools]
        texts += [f"{p.name} {p.title} {p.description}" for p in prompts]
        for name, args in (("dashboard", {}), ("review", {"concept": "X"}),
                           ("defer", {"concept": "X", "why": "Y"})):  # fmt: skip
            got = await c.get_prompt(name, args)
            texts.append(getattr(got.messages[0].content, "text", ""))
        return "\n".join(texts), c.server_info.version

    seen, version = run(home, body)
    # 도구가 돌려주는 안내 글은 이 세 파일의 글자열에서 나온다 (코드 안쪽 이름은 세지 않는다)
    for mod in (mcp_mod, cli, dashboard_mod):
        tree = ast.parse(Path(str(mod.__file__)).read_text(encoding="utf-8"))
        seen += "\n".join(
            n.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
        )
    root = Path(__file__).parent.parent
    readme = (root / "README.md").read_text(encoding="utf-8")
    page = (root / "src/brainware/interfaces/web/dashboard.html").read_text(encoding="utf-8")
    assert not old.findall(seen)
    # README는 바뀐 이름을 알리는 한 줄에만 옛 이름이 있다
    lines = [ln for ln in readme.splitlines() if old.search(ln)]
    assert len(lines) == 1 and "0.1.0" in lines[0] and "`today` → `checkpoint`" in lines[0]
    assert "brainware today" not in page and "brainware dashboard" in page
    # checkpoint → dashboard (0.2.0): README는 바뀐 이름을 알리는 두 줄에만, 대시보드 화면에는 없다
    renamed = [ln for ln in readme.splitlines() if re.search(r"\bcheckpoint\b", ln)]
    assert len(renamed) == 2 and "0.2.0" in renamed[0] and "0.3.0" in renamed[0]
    assert renamed[1] == lines[0] and "checkpoint" not in page
    with (root / "pyproject.toml").open("rb") as f:
        declared = tomllib.load(f)["project"]["version"]
    assert brainware.__version__ == declared == version  # 버전은 pyproject.toml 한 곳에서


def test_make_mode_through_review_tools(home: Path) -> None:
    """재료 → 과제 고정 → 다시 시작하면 같은 과제 → 링크로 끝냄."""
    from brainware.workflows import make

    async def body(c: Any) -> list[str]:
        out = [text(await c.call_tool("review", {"concept": "Checkpoint", "make": True}))]
        out.append(
            text(
                await c.call_tool(
                    "review",
                    {
                        "concept": "Checkpoint",
                        "make": True,
                        "question": "대화 두 개 저장",
                        "rubric": ["thread_id 둘", "다시 읽힘"],
                    },
                )  # fmt: skip
            )
        )
        out.append(text(await c.call_tool("review", {"concept": "Checkpoint", "make": True})))
        mid = re.search(r"id (m-[0-9a-f]+)", out[1])
        assert mid
        out.append(text(await c.call_tool("grade", {"id": mid.group(1)})))
        out.append(
            text(
                await c.call_tool("grade", {"id": mid.group(1), "answer": "~/a.py", "note": "됐다"})
            )
        )
        return out

    material, fixed, again, no_link, done = run(home, body)
    assert "10분 만들기 재료" in material and "thread_id" in material and "make=true" in material
    assert "🛠 10분 만들기 · id m-" in fixed and "1. thread_id 둘" in fixed
    assert "끝나지 않은 과제가 있어" in again and "대화 두 개 저장" in again
    assert "결과 링크" in no_link and "있어야" in no_link
    assert "🛠 만듦 기록: Checkpoint · 결과 ~/a.py" in done
    (m,) = make.made(home)
    assert m.surface.startswith("mcp") and m.feeling == "됐다"
    assert review.read_log(home) == []  # 복습 기록과 섞이지 않는다


def test_make_without_material_asks_user() -> None:
    """재료가 하나도 없으면 사용자에게 무엇을 만들지 물으라고 안내한다."""
    from brainware.interfaces.mcp_server import make_prepare_text

    t = make_prepare_text("Serde", [])
    assert "재료가 없다" in t and "무엇을 만들어 보고 싶은지 물어" in t


def test_four_tools_work_without_any_project(home: Path) -> None:
    """프로젝트가 없어도 네 도구가 오류 없이 답하고, 도구를 깔라 · 등록하라고 하지 않는다."""

    async def body(c: Any) -> list[Any]:
        return [
            await c.call_tool("dashboard", {}),
            await c.call_tool("review", {"concept": "Checkpoint"}),
            await c.call_tool("brain_map", {"name": "Checkpoint"}),
            await c.call_tool(
                "document", {"title": "State 정리", "body": "# State\n상태를 담는다\n"}
            ),
        ]

    results = run(home, body)
    for r in results:
        assert not r.is_error, text(r)
        out = text(r)
        assert out.strip()
        assert "LanternSpec" not in out and "lantern" not in out.casefold()
        assert "[projects]" not in out and "등록" not in out, out


def test_unknown_is_recorded_only_when_asked_without_any_project(home: Path) -> None:
    """프로젝트가 없어도 known + yes=false가 모름 한 줄을 남기고, 인자 없는 부름은 남기지 않는다."""
    from brainware.status import events, learning

    vault = home.parent / "vault"
    before = sorted((p, p.read_bytes()) for p in vault.rglob("*") if p.is_file())

    async def body(c: Any) -> list[Any]:
        return [
            await c.call_tool("dashboard", {}),
            await c.call_tool("review", {"concept": "MoE"}),
            await c.call_tool("brain_map", {"name": "MoE"}),
            await c.call_tool("document", {"title": "MoE 정리", "body": "# MoE\n전문가 여럿\n"}),
        ]

    run(home, body)
    assert not events.log_path(home).exists()  # 말하지 않았으면 아무것도 남기지 않는다

    r = run(home, lambda c: c.call_tool("dashboard", {"known": "MoE", "yes": False}))
    assert not r.is_error and "🌱 모름으로 남김: MoE" in text(r)
    got = learning.unknowns(events.from_own(home))
    assert [(u.name, u.who.startswith("mcp")) for u in got.values()] == [("MoE", True)]
    assert len(events.log_path(home).read_text(encoding="utf-8").splitlines()) == 1
    assert sorted((p, p.read_bytes()) for p in vault.rglob("*") if p.is_file()) == before
    out = text(run(home, lambda c: c.call_tool("dashboard", {})))
    assert "학습 목록" in out and "MoE" in out  # 채팅에도 같은 학습 목록 판


def test_unknown_goes_to_project_of_where(home: Path) -> None:
    """where가 등록한 프로젝트 안이면 그 프로젝트의 모름, 없거나 밖이면 학습 목록."""
    from brainware.status import events, learning

    proj = home.parent / "app"
    (proj / "src").mkdir(parents=True)
    cfg = home / "config.toml"
    cfg.write_text(cfg.read_text("utf-8") + f'\n[projects]\npaths = ["{proj}"]\n', "utf-8")

    async def body(c: Any) -> list[Any]:
        return [
            await c.call_tool("dashboard", {"known": "MoE", "yes": False,
                                             "where": str(proj / "src")}),
            await c.call_tool("dashboard", {"known": "KV 캐시", "yes": False}),
            await c.call_tool("dashboard", {"known": "양자화", "yes": False,
                                             "where": str(home.parent)}),
        ]  # fmt: skip

    a, b, c = (text(r) for r in run(home, body))
    assert "🌱 모름으로 남김: MoE — 프로젝트 app" in a
    assert "— 학습 목록" in b and "— 학습 목록" in c
    split = learning.by_project(events.from_own(home))
    assert set(split) == {str(proj.resolve()), ""}
    assert [u.name for u in split[str(proj.resolve())].values()] == ["MoE"]
    assert [u.name for u in split[""].values()] == ["KV 캐시", "양자화"]


def test_ai_asks_in_one_line_before_recording_unknown() -> None:
    """안내문: 한 줄로 묻고 사용자가 고를 때만 남기며, 작업 폴더를 where로 넘긴다."""
    from brainware.interfaces.mcp_server import INSTRUCTIONS

    assert "이 프로젝트의 모름으로" in INSTRUCTIONS and "남길까요?" in INSTRUCTIONS
    assert "where=" in INSTRUCTIONS and "묻지 않고 남기지 않는다" in INSTRUCTIONS


def test_unknown_paragraph_suggests_only_when_sure_and_defers_to_hook() -> None:
    """안내문: 확실할 때만 한 줄로 제안하고 훅 지시를 따른다 ("꼭"은 없다). 앞쪽에 둔다."""
    from brainware.interfaces.mcp_server import INSTRUCTIONS

    assert "무엇인지" in INSTRUCTIONS and "어떻게 동작하는지" in INSTRUCTIONS
    assert "꼭" not in INSTRUCTIONS.split("모름 (")[1].split("복습할 때")[0]
    assert "확실할 때만 한 줄로 제안한다" in INSTRUCTIONS
    assert "Brainware 훅 지시가 있으면 그것을 따른다" in INSTRUCTIONS
    assert "도구를 부르지 않은 답에도" in INSTRUCTIONS
    assert "한 번만 묻고" in INSTRUCTIONS


def test_unknown_paragraph_names_three_questions_and_registered_projects(tmp_path: Path) -> None:
    """안내문: 물음 세 가지 · 사람 말에만 · 서버를 띄울 때 등록 프로젝트 이름 한 줄."""
    from brainware.interfaces.mcp_server import INSTRUCTIONS, instructions

    for ask in ("이 프로젝트의 모름으로 남길까요?", "〈이름〉 프로젝트의 모름으로 남길까요?",
                "「개념」을 학습 목록에 남길까요?"):  # fmt: skip
        assert ask in INSTRUCTIONS
    assert "에이전트 메일" in INSTRUCTIONS
    (tmp_path / "config.toml").write_text(
        f'[projects]\npaths = ["{tmp_path / "Lantern"}", "{tmp_path / "Brainware"}"]\n',
        encoding="utf-8",
    )
    assert instructions(tmp_path).endswith("\n등록 프로젝트: Lantern · Brainware")
    assert instructions(tmp_path / "none") == INSTRUCTIONS
    assert INSTRUCTIONS.index("모름 (") < INSTRUCTIONS.index("복습할 때")


def test_dashboard_request_goes_to_dashboard_not_map(home: Path) -> None:
    """학습 대시보드 요청은 dashboard로: 안내문 첫머리 · 고르기 문장 · 두 설명이 서로를 가른다."""
    from brainware.interfaces.mcp_server import INSTRUCTIONS

    async def body(c: Any) -> dict[str, str]:
        return {t.name: t.description or "" for t in (await c.list_tools()).tools}

    desc = run(home, body)
    assert "checkpoint" not in desc  # 옛 이름은 별칭 없이 없앴다
    first = INSTRUCTIONS.split("\n고르기:")[0]
    assert "학습 대시보드(dashboard)" in first and "뇌 지도(brain_map)" in first
    pick = next(ln for ln in INSTRUCTIONS.splitlines() if ln.startswith("고르기:"))
    assert pick.index("학습 대시보드") < pick.index("dashboard를 인자 없이")
    assert "뇌 지도 · 지도" in INSTRUCTIONS and "요청은 brain_map" in INSTRUCTIONS
    assert desc["dashboard"].startswith("학습 대시보드를 보여 준다 — 인자 없이 부르면")
    assert "학습 대시보드 · 오늘 할 공부 요청에는 쓰지 않는다 (dashboard)" in desc["brain_map"]


def test_prompt_and_unknown_directions_use_dashboard(home: Path) -> None:
    """슬래시 명령은 /mcp__<서버>__dashboard, 모름을 남기라는 안내는 모두 dashboard(known=…)."""
    from brainware.interfaces.mcp_server import INSTRUCTIONS
    from brainware.status import signals

    async def body(c: Any) -> list[str]:
        return [p.name for p in (await c.list_prompts()).prompts]

    prompts = run(home, body)
    assert "dashboard" in prompts and "checkpoint" not in prompts
    for guide in (INSTRUCTIONS, signals.directive()):
        assert "dashboard(known=" in guide and "checkpoint" not in guide
