"""brainware 명령 (글 화면)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from brainware import audit
from brainware.config import UnsafeHomeError, start
from brainware.secret import install_log_filter, redact

if TYPE_CHECKING:
    from brainware.sources.notion import NotionClient
from brainware.sources.readonly import ScopeError


def _notion_now(home: Path) -> dict[str, str] | None:
    """색인한 Notion 페이지가 있고 토큰이 있으면 지금의 last_edited_time.

    아니면 None(확인 안 함).
    """
    from brainware.index import notion as notion_index

    pages = notion_index.load(home)
    if not pages:
        return None
    client = _notion_client()
    if client is None:
        print(NO_TOKEN)
        return None
    return notion_index.live_last_edited(client, set(pages))


def _cmd_audit(args: argparse.Namespace) -> int:
    cfg = start(
        Path(args.home).expanduser() if args.home else None,
        Path(args.vault) if args.vault else None,
    )
    vault = cfg.vault
    if vault is None:
        print("볼트 경로가 없다: --vault 를 주거나 config.toml 에 [vault] path 를 적는다")
        return 4
    notion_now = _notion_now(cfg.home)
    if args.action == "snapshot":
        snap = audit.take_snapshot(vault, notion_now)
        out = audit.save_snapshot(cfg.home, snap, cfg.knowledge_roots)
        print(f"사전 지문 저장: {out}")
        print(f"볼트 커밋 {snap['vault']['commit']} · 파일 {len(snap['vault']['files'])}")
        return 0
    before = audit.load_snapshot(cfg.home)
    after = audit.take_snapshot(vault, notion_now)
    res = audit.compare(before, after)
    print(audit.format_result(res, before, after))
    if not res.commit_same:
        return 2
    return 0 if res.change_count == 0 else 1


def _cmd_index(args: argparse.Namespace) -> int:
    from brainware import index

    cfg = start(
        Path(args.home).expanduser() if args.home else None,
        Path(args.vault) if args.vault else None,
    )
    if cfg.vault is None:
        print("볼트 경로가 없다: --vault 를 주거나 config.toml 에 [vault] path 를 적는다")
        return 4
    _, stats = index.build(cfg.home, cfg.vault, cfg.knowledge_roots)
    print(f"Obsidian 색인: {stats.line()}")
    return 0


def _notion_client() -> NotionClient | None:
    from brainware.secret import notion_token_from_keychain
    from brainware.sources.notion import NotionClient

    token = notion_token_from_keychain()
    return NotionClient(token) if token else None


NO_TOKEN = (
    "🧑 키체인에 Notion 토큰이 없다 (서비스 이름 brainware-notion). "
    "읽기 전용 통합을 만들고 사람이 직접 넣는다."
)


def _cmd_notion(args: argparse.Namespace) -> int:
    from brainware.index import notion as notion_index

    cfg = start(Path(args.home).expanduser() if args.home else None)
    client = _notion_client()
    if client is None:
        print(NO_TOKEN)
        return 5
    _, stats = notion_index.build(cfg.home, client, cfg.knowledge_roots)
    print(f"Notion 색인: {stats.line()}")
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    from brainware.graph.show import load_graph, render

    cfg = start(Path(args.home).expanduser() if args.home else None)
    print(render(load_graph(cfg.home), " ".join(args.concept), limit=args.limit))
    return 0


def _cmd_today(args: argparse.Namespace) -> int:
    from brainware.gaps import Mark, Signals, find_gaps, summary, today_list
    from brainware.graph.show import load_graph
    from brainware.review import signals_reviews

    cfg = start(Path(args.home).expanduser() if args.home else None)
    gaps = find_gaps(load_graph(cfg.home), Signals(reviews=signals_reviews(cfg.home)))
    if args.command == "today":
        print(summary(gaps, today_list(gaps)))
        return 0
    for m in Mark:
        items = [g for g in gaps if g.mark == m]
        print(f"{m.icon} {m.label} {len(items)}개 — 할 일: {m.action}")
        for g in items[: args.limit]:
            print(f"  · {g.concept} — {g.reason}")
        if len(items) > args.limit:
            print(f"  … 그 밖에 {len(items) - args.limit}개")
    return 0


def _cmd_review(args: argparse.Namespace) -> int:
    from brainware import review
    from brainware.graph.show import find, load_graph
    from brainware.index import load as load_obsidian

    cfg = start(Path(args.home).expanduser() if args.home else None)
    name = " ".join(args.concept)
    graph = load_graph(cfg.home)
    concept, cands = find(graph, name)
    if concept is None:
        print(
            f"「{name}」 개념이 없다."
            + (" 비슷한 개념: " + ", ".join(c.names[0] for c in cands) if cands else "")
        )
        return 4
    entries = load_obsidian(cfg.home).get("entries", {})
    headings: list[str] = []
    for m in concept.members:
        if m.source == "obsidian" and m.ref in entries:
            headings += entries[m.ref]["note"]["headings"]
    question, rubric = review.default_question(concept.names[0], headings)
    q = review.start_question(
        cfg.home, concept.names[0], question, rubric,
        source=concept.members[0].ref if concept.members else "",
        asked_by="brainware", surface="cli", knowledge_roots=cfg.knowledge_roots,
    )  # fmt: skip
    print(f"🧩 {concept.names[0]}  (질문 고정 {q['fixed'][:8]} · {q['id']})")
    print(f"질문: {question}")
    print("채점 기준: " + " / ".join(rubric))
    answer = args.answer if args.answer is not None else input("답> ")
    hints: list[str] = list(args.hint or [])
    if args.answer is None:
        for item in rubric:
            if input("힌트가 필요하면 h, 아니면 Enter> ").strip().lower() != "h":
                break
            hints.append(item)
            print(f"힌트: {item}")
    result = args.result or {"y": "correct", "p": "partial", "n": "wrong"}.get(
        input("내 판정 (y 맞음 / p 부분 / n 틀림)> ").strip().lower(), "wrong"
    )
    v = review.record_answer(
        cfg.home, q["id"], answer, result, hints=hints, judged_by=args.judged_by,
        surface="cli", knowledge_roots=cfg.knowledge_roots,
    )  # fmt: skip
    print(
        f"기록: {review.RESULT_KO[v['result']]} ({v['judged_by']}) · "
        f"다음 복습 {v['next_due']} ({v['interval_days']}일 뒤)"
    )
    return 0


def _cmd_log(args: argparse.Namespace) -> int:
    from brainware import review

    cfg = start(Path(args.home).expanduser() if args.home else None)
    views = review.history(cfg.home, " ".join(args.concept) if args.concept else None)
    if not views:
        print("복습 기록이 없다.")
    for v in views:
        print(review.format_view(v))
    return 0


def _cmd_web(args: argparse.Namespace) -> int:
    from brainware.surfaces.web.server import BrainwareServer

    start(Path(args.home).expanduser() if args.home else None)
    srv = BrainwareServer(port=args.port)
    print(f"로컬 화면: {srv.url()}", flush=True)
    print("(이 주소의 열쇠는 이번 실행에서만 쓴다. 끝내려면 Ctrl-C)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="brainware")
    parser.add_argument("--home", help="기록 폴더 (기본 ~/.brainware)")
    sub = parser.add_subparsers(dest="command", required=True)
    p_audit = sub.add_parser("audit", help="원천 지문 (시험 전후 비교)")
    p_audit.add_argument("action", choices=["snapshot", "compare"])
    p_audit.add_argument("--vault", help="볼트 경로 (기본: config.toml)")
    p_audit.set_defaults(func=_cmd_audit)
    p_index = sub.add_parser("index", help="볼트 색인 (바뀐 것만 다시 읽기)")
    p_index.add_argument("--vault", help="볼트 경로 (기본: config.toml)")
    p_index.set_defaults(func=_cmd_index)
    p_notion = sub.add_parser("notion", help="Notion 색인 (읽기 전용 통합, 토큰은 키체인)")
    p_notion.set_defaults(func=_cmd_notion)
    p_show = sub.add_parser("show", help="개념 하나와 이어진 것 (근거와 함께)")
    p_show.add_argument("concept", nargs="+")
    p_show.add_argument("--limit", type=int, default=20)
    p_show.set_defaults(func=_cmd_show)
    p_today = sub.add_parser("today", help="오늘 할 것 (최대 3개)과 부족한 곳 요약")
    p_today.set_defaults(func=_cmd_today)
    p_gaps = sub.add_parser("gaps", help="부족한 곳 일곱 가지를 이유와 함께")
    p_gaps.add_argument("--limit", type=int, default=5)
    p_gaps.set_defaults(func=_cmd_today)
    p_review = sub.add_parser("review", help="복습: 질문 고정 → 답 → 힌트 → 판정 → 간격")
    p_review.add_argument("concept", nargs="+")
    p_review.add_argument("--answer", help="답 (주면 묻지 않는다)")
    p_review.add_argument("--hint", action="append", help="쓴 힌트 (여러 번)")
    p_review.add_argument("--result", choices=["correct", "partial", "wrong"])
    p_review.add_argument("--judged-by", default="self", choices=["self", "ai"])
    p_review.set_defaults(func=_cmd_review)
    p_log = sub.add_parser("log", help="복습 기록")
    p_log.add_argument("concept", nargs="*")
    p_log.set_defaults(func=_cmd_log)
    p_web = sub.add_parser("web", help="로컬 화면 (127.0.0.1)")
    p_web.add_argument("--port", type=int, default=0, help="포트 (기본: 빈 포트)")
    p_web.set_defaults(func=_cmd_web)
    args = parser.parse_args(argv)
    install_log_filter()
    try:
        return args.func(args)
    except (UnsafeHomeError, ScopeError) as e:
        print(redact(f"거부: {e}"), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
