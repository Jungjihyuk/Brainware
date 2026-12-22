"""brainware 명령 (글 화면)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from brainware import __version__, audit
from brainware.config import INIT_HINT, UnsafeHomeError, VaultConfig, start
from brainware.secret import install_log_filter, redact

if TYPE_CHECKING:
    from brainware.sources.notion import NotionClient
from brainware.sources.readonly import ScopeError

WAIT_STEP = 1.0  # 확인 화면에서 정해졌는지 보는 간격 (초)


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
    from brainware.workflows import notes

    made = {d.path: d.sha256 for d in notes.created(cfg.home)}
    res = audit.compare(before, after, made)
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
        print(f"볼트 경로가 없다. {INIT_HINT} (또는 --vault)")
        return 4
    if not cfg.vault.allow:
        print(f"⚙ 읽을 폴더가 없어 볼트를 읽지 않았다. {INIT_HINT}.")
        return 4
    _, stats = index.build(cfg.home, cfg.vault, cfg.knowledge_roots)
    print(f"Obsidian 색인: {stats.line()}")
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    from brainware.interfaces import init

    return init.run(Path(args.home).expanduser() if args.home else None)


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
    from brainware.interfaces import dashboard

    cfg = start(Path(args.home).expanduser() if args.home else None)
    print(dashboard.concept_text(cfg.home, " ".join(args.concept), limit=args.limit))
    return 0


def _cmd_dashboard(args: argparse.Namespace) -> int:
    from datetime import date

    from brainware.interfaces import dashboard
    from brainware.status.gaps import Gap, Mark

    cfg = start(Path(args.home).expanduser() if args.home else None)
    if value := getattr(args, "set_open", None):
        from brainware.interfaces.surface import save_open

        path = save_open(cfg.home, value, cfg.knowledge_roots)
        print(f"🖼 화면 대시보드 열기: {value} ({path} [dashboard] open)")
        return 0
    on = date.fromisoformat(args.on) if getattr(args, "on", None) else None
    bs, gaps = dashboard.pages(cfg.home, on)
    b = bs[0] if bs else None
    if args.command == "dashboard" and getattr(args, "line", False):
        from brainware.status.pace import line

        dashboard.write(cfg.home, bs, cfg.knowledge_roots)
        print(line(b) if b else "🧬 프로젝트 기록 없음 — 노트 · 복습으로 본다")
        return 0
    if args.command == "dashboard":
        print(dashboard.text(b, gaps, [x.project for x in bs[1:]]))
        path = dashboard.write(cfg.home, bs, cfg.knowledge_roots)
        if not getattr(args, "open", False):
            print(f"\n🖼 학습 대시보드: {path}")
            return 0
        from brainware.interfaces import dashboard_open, note_screen, surface

        if surface.kind() == surface.Kind.REMOTE:  # 사람이 친 명령이라 원격만 막는다
            print("\n" + dashboard_open.REMOTE.format(path=path))
        elif note_screen.open_browser(path.as_uri()):
            print("\n" + dashboard_open.OPENED)
        else:
            print("\n" + dashboard_open.FAILED.format(path=path))
        return 0
    gs = [g for g in gaps if isinstance(g, Gap)]
    for m in Mark:
        items = [g for g in gs if g.mark == m]
        print(f"{m.icon} {m.label} {len(items)}개 — 할 일: {m.action}")
        for g in items[: args.limit]:
            print(f"  · {g.concept} — {g.reason}")
        if len(items) > args.limit:
            print(f"  … 그 밖에 {len(items) - args.limit}개")
    return 0


def _cmd_link(args: argparse.Namespace) -> int:
    from brainware.interfaces import dashboard
    from brainware.interfaces.load import load_graph

    cfg = start(Path(args.home).expanduser() if args.home else None)
    if args.undo:
        try:
            s = dashboard.undo(cfg.home, args.undo, who="cli", knowledge_roots=cfg.knowledge_roots)
        except ValueError as e:
            print(e)
            return 4
        print(f"↩ 되돌림: {s.debt_name} [{s.debt_tag}] ↔ 노트 「{s.doc_title}」")
        return 0
    sid = args.yes or args.no
    if sid:
        try:
            s = dashboard.decide(cfg.home, sid, bool(args.yes), who="cli",
                             knowledge_roots=cfg.knowledge_roots)  # fmt: skip
        except ValueError as e:
            print(e)
            return 4
        done = "👍 연결 승인" if args.yes else "✋ 연결 거절"
        print(f"{done}: {s.debt_name} [{s.debt_tag}] ↔ 노트 「{s.doc_title}」 (Brainware 기록에만)")
        return 0
    from brainware.workflows import links

    graph = load_graph(cfg.home)
    items = dashboard.suggestions(cfg.home, graph)
    if not items:
        print("💡 연결 제안이 없다")
    else:
        print("💡 연결 제안 — 승인: brainware link --yes <번호> · 거절: --no <번호>")
        for x in items:
            print(f"  {x.id}  {x.debt_name} [{x.debt_tag}] ↔ 노트 「{x.doc_title}」 — {x.why}")
    done = links.decided_links(cfg.home, graph)
    if done:
        print("\n정한 연결 — 되돌리기: brainware link --undo <번호>")
        for x, kind in done:
            mark = "👍 승인" if kind == links.YES else "✋ 거절"
            print(f"  {x.id}  {mark}  {x.debt_name} [{x.debt_tag}] ↔ 노트 「{x.doc_title}」")
    return 0


def _cmd_defer(args: argparse.Namespace) -> int:
    from datetime import date, timedelta

    from brainware.interfaces import dashboard

    cfg = start(Path(args.home).expanduser() if args.home else None)
    until = date.fromisoformat(args.until) if args.until else date.today() + timedelta(days=1)
    name = " ".join(args.concept)
    try:
        dashboard.defer(
            cfg.home, name, args.why, until, who="cli", knowledge_roots=cfg.knowledge_roots
        )
    except ValueError as e:
        print(e)
        return 4
    print(
        f"⏸ 미룸: {name} — {args.why} (~{until.isoformat()}). 판정은 그대로, 그날까지 오늘에서 뺀다"
    )
    return 0


def _cmd_known(args: argparse.Namespace) -> int:
    from brainware.interfaces import dashboard

    cfg = start(Path(args.home).expanduser() if args.home else None)
    undo = args.undo or args.command == "unknown"
    try:
        got = dashboard.set_known(cfg.home, " ".join(args.concept), not undo, who="cli",
                              knowledge_roots=cfg.knowledge_roots, where=Path.cwd())  # fmt: skip
    except ValueError as e:
        print(e)
        return 4
    place = f" — {dashboard.place(got)}" if undo else ""
    print(f"{'🌱 모름으로 남김' if undo else '🙆 이미 아는 것으로'}: {redact(got.name)}{place}")
    if got.hidden:
        print(f"  ({dashboard.HIDDEN})")
    return 0


def _cmd_make(args: argparse.Namespace) -> int:
    """10분 만들기: 열린 과제 보기 · 재료와 부탁 문장 · 끝냄(--done) · 기록(--log)."""
    from brainware.graph.show import find
    from brainware.interfaces.load import load_graph
    from brainware.workflows import make, material

    cfg = start(Path(args.home).expanduser() if args.home else None)
    if args.log:
        rows = make.made(cfg.home)
        if not rows:
            print("끝낸 만들기가 아직 없다")
        for m in rows:
            feel = f" · 「{m.feeling}」" if m.feeling else ""
            print(redact(f"{m.on}  🛠 {m.concept} · {m.link}{feel}  ({m.surface} · {m.id})"))
        return 0
    if args.done:
        try:
            d = make.finish(cfg.home, args.done, args.link or "", args.note or "",
                            surface="terminal", knowledge_roots=cfg.knowledge_roots)  # fmt: skip
        except make.MakeError as e:
            print(e)
            return 4
        print(redact(f"🛠 만듦 기록: {d['concept']} · 결과 {d['link']} · AI 없이 (본인 표시)"))
        return 0
    name = " ".join(args.concept)
    if not name.strip():
        print("개념 이름을 주세요: brainware make <개념>  (끝내기 --done m-… --link …, 기록 --log)")
        return 2
    graph = load_graph(cfg.home)
    c, cands = find(graph, name)
    if c is None:
        hint = (" 비슷한 개념: " + ", ".join(x.names[0] for x in cands)) if cands else ""
        print(f"「{name}」 개념이 없다.{hint}")
        return 4
    found = make.open_task(cfg.home, c.names[0])
    if found is not None:
        print(redact(make.task_text(found)))
        print(f'다 만들면: brainware make --done {found["id"]} --link <결과> --note "소감"')
        return 0
    sections = material.read(cfg.home, graph, c)
    print(f"🛠 「{c.names[0]}」 10분 만들기 — 아직 고정된 과제가 없다")
    for sec in sections:
        print(redact(f"\n📄 {sec.doc} › {sec.heading}\n{sec.text}"))
    if not sections:
        print("(노트 · 이어 둔 노트 · 프로젝트 노트 초안이 없다)")
    print(
        "\nAI에게 붙여 넣을 부탁:\n"
        f"  Brainware의 review를 concept=「{c.names[0]}」, make=true로 불러 "
        "AI 없이 10분 안에 끝나는 과제 하나와 다 됨 기준을 만들어 고정해 줘."
    )
    return 0


def _cmd_review(args: argparse.Namespace) -> int:
    from brainware.graph.show import find
    from brainware.interfaces.load import load_graph
    from brainware.workflows import material, review

    cfg = start(Path(args.home).expanduser() if args.home else None)
    name = " ".join(args.concept)
    graph = load_graph(cfg.home)
    concept, _ = find(graph, name)
    sections = material.read(cfg.home, graph, concept) if concept is not None else []
    try:
        q = review.start_for_concept(
            cfg.home, name, graph, sections=sections, knowledge_roots=cfg.knowledge_roots
        )
    except review.ReviewError as e:
        print(e)
        return 4
    question, rubric = q["question"], q["rubric"]
    question, rubric = redact(question), [redact(r) for r in rubric]
    print(f"🧩 {redact(q['concept'])}  (질문 고정 {q['fixed'][:8]} · {q['id']})")
    print(f"질문: {question}")
    print("채점 기준: " + " / ".join(rubric))
    hints: list[str] = list(args.hint or [])
    answer = args.answer if args.answer is not None else ""
    while not answer.strip() and args.answer is None:
        answer = input("답 (힌트 h · 모르면 ?)> ")
        if answer.strip() == "h":
            answer = ""
            got = review.next_hint(sections, hints)
            print(f"힌트: {got}" if got else "힌트가 더 없다")
    if answer.strip() == "?":
        answer = review.DONT_KNOW
    if args.answer is None:
        for s in sections:
            print(f"\n📄 {s.doc} › {s.heading}\n{s.text}")
    if answer == review.DONT_KNOW:
        result = "wrong"
    elif args.result:
        result = args.result
    else:  # 항목마다 말했는지 → 판정
        said = sum(input(f"말했다: {r} (y/n)> ").strip().lower() == "y" for r in rubric)
        result = review.verdict_from_checks(said, len(rubric))
    try:
        v = review.record_answer(
            cfg.home, q["id"], answer, result, hints=hints, judged_by=args.judged_by,
            surface="cli", knowledge_roots=cfg.knowledge_roots,
        )  # fmt: skip
    except review.ReviewError as e:
        print(e)
        return 4
    who = "내 판정" if v["judged_by"] == "self" else "AI 판정"
    wait = " · ⏳ AI 채점 대기" if v["pending_ai"] else ""
    print(
        f"기록: {who} {review.RESULT_KO[v['result']]}{wait} · "
        f"다음 복습 {v['next_due']} ({v['interval_days']}일 뒤)"
    )
    return 0


def _cmd_log(args: argparse.Namespace) -> int:
    from brainware.workflows import review

    cfg = start(Path(args.home).expanduser() if args.home else None)
    if args.notes:
        _print_notes_log(cfg.home)
        return 0
    views = review.history(cfg.home, " ".join(args.concept) if args.concept else None)
    if args.pending:
        views = [v for v in views if v.pending]
    if args.by_surface:
        from collections import Counter

        c = Counter(v.verdict["surface"] for v in views if v.verdict is not None)
        print(f"복습 {sum(c.values())}번 · 한 기록: {review.log_path(cfg.home)}")
        for surface, n in sorted(c.items()):
            print(f"  {surface} {n}")
        return 0
    if not views:
        print("복습 기록이 없다.")
    for v in views:
        print(review.format_view(v))
    return 0


def is_terminal() -> bool:
    """표준 입력 · 출력이 모두 사람이 쓰는 터미널인가 (AI의 셸 · 파이프는 아니다)."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def _cmd_note(args: argparse.Namespace) -> int:
    """노트 초안: 목록 · 보기 · 터미널에서 제목을 입력해 승인 · --no 거절."""
    from brainware.workflows import notes

    cfg = start(Path(args.home).expanduser() if args.home else None)
    roots = cfg.knowledge_roots
    if not args.id:
        waiting = notes.pending(cfg.home)
        if not waiting:
            print("기다리는 노트 초안이 없다.")
            return 0
        print(f"기다리는 노트 초안 {len(waiting)}개")
        for d in waiting:
            print(f"  {d.id}  {d.title}  {d.at[:10]} {d.at[11:16]}  ({d.client or '-'})")
        print("열기: brainware note <번호> · 거절: brainware note <번호> --no")
        return 0
    d = notes.drafts(cfg.home).get(args.id)
    if d is None:
        print(f"초안이 없다: {args.id}")
        return 1
    if not d.open:
        print(f"{d.id}는 이미 정해졌다 ({d.status})")
        return 1
    if args.no:
        notes.decline(cfg.home, d.id, "terminal", roots, reason="사람이 터미널에서 거절")
        print(f"만들지 않기로 했다: {d.id} 「{d.title}」")
        return 0
    v = cfg.vault
    if v is None or not v.write_dir:
        print("설정에 쓰기 폴더(`[vault] write_dir`)가 없어 만들기가 꺼져 있다.")
        return 1
    if w := v.write_warning():
        print(f"⚠ {w}")
    if not is_terminal():
        print("터미널에서 직접 실행할 때만 확인 화면을 연다. 열지 않았다.")
        return 2
    return _wait_note_screen(cfg.home, v, roots, d.id)


def _wait_note_screen(home: Path, vault: VaultConfig, roots: tuple[Path, ...], nid: str) -> int:
    """그 초안의 확인 화면을 브라우저로 열고, 화면에서 정해질 때까지 (또는 Ctrl-C) 기다린다."""
    import time

    from brainware.interfaces import note_screen
    from brainware.workflows import notes

    url, opened = note_screen.open_local(home, vault, roots, nid)
    print(f"📝 확인 화면: {url}" + ("" if opened else " (브라우저를 열지 못했다)"), flush=True)
    print("화면에서 저장하거나 버리면 끝난다. 그만 기다리려면 Ctrl-C", flush=True)
    try:
        while (d := notes.drafts(home)[nid]).open or d.status == notes.APPROVED:  # 만드는 중
            time.sleep(WAIT_STEP)
    except KeyboardInterrupt:
        print("\n그만 기다렸다. 초안은 그대로 기다린다.")
        return 1
    if d.status == notes.CREATED:
        print(f"📝 만들었다: {d.path}")
        return 0
    print(f"만들지 않기로 했다: {d.id} 「{d.title}」")
    return 0


def _print_notes_log(home: Path) -> None:
    from brainware.workflows import notes

    decided = [d for d in notes.drafts(home).values() if d.status != notes.PROPOSED]
    if not decided:
        print("노트 기록이 없다.")
    for d in decided:
        when = f"{d.decided_at[:10]} {d.decided_at[11:16]}"
        where = d.surface or "-"
        tail = d.path if d.status == notes.CREATED else d.reason
        print(f"{d.id}  {d.status}  {when}  {where}  {d.title}  {tail}")


def _cmd_project(args: argparse.Namespace) -> int:
    from brainware.adapters import read_project, registered_projects
    from brainware.graph.project import classify, render
    from brainware.interfaces.load import load_graph
    from brainware.workflows import make
    from brainware.workflows.review import signals_reviews

    cfg = start(Path(args.home).expanduser() if args.home else None)
    roots = [Path(args.path)] if args.path else registered_projects(cfg.home)
    if not roots:
        print("프로젝트가 없다: brainware project <폴더> 또는 config.toml 의 [projects] paths")
        return 4
    graph = load_graph(cfg.home)
    reviews = signals_reviews(cfg.home)
    for root in roots:
        if not (root / "lantern.yaml").is_file():
            print(f"LanternSpec 프로젝트가 아니다 (lantern.yaml 없음): {root}")
            return 4
        proj = read_project(root)
        print(render(proj, classify(proj, graph, reviews, make.made_on(cfg.home))))
    return 0


def _print_json(data: object) -> None:
    import json

    print(redact(json.dumps(data, ensure_ascii=False, indent=2)))


def _cmd_find(args: argparse.Namespace) -> int:
    """용어 하나에 닿는 노트: 사람에게는 글로, 다른 도구에는 --json으로."""
    from brainware.interfaces import contract
    from brainware.interfaces.load import load_graph

    cfg = start(Path(args.home).expanduser() if args.home else None)
    data = contract.find(cfg, load_graph(cfg.home), " ".join(args.term), args.alias)
    if args.json:
        _print_json(data)
        return 0
    if not data["notes"]:
        print(f"「{data['query']}」 노트가 없다")
    for n in data["notes"]:
        where = n.get("file") or n.get("url") or n["ref"]
        print(redact(f"{n['title']}  ({n['state']} · {n['basis']})  {where}"))
    return 0


def _cmd_evidence(args: argparse.Namespace) -> int:
    """개념 하나의 이해 증거: 노트 · 복습 · 7일 통과 · 만듦 (--json: 다른 도구용)."""
    from brainware.interfaces import contract
    from brainware.interfaces.load import load_graph, load_projects
    from brainware.status import events, learning
    from brainware.workflows import make
    from brainware.workflows.review import signals_reviews

    cfg = start(Path(args.home).expanduser() if args.home else None)
    cards = [d for p in load_projects(cfg.home) for d in [*p.debts, *p.topics]]
    data = contract.evidence(
        cfg, load_graph(cfg.home), " ".join(args.concept), args.alias,
        reviews=signals_reviews(cfg.home),
        made=[(m.concept, m.on, m.link) for m in make.made(cfg.home)],
        cards=cards,
        unknowns=learning.unknowns(events.from_own(cfg.home)),
    )  # fmt: skip
    if args.json:
        _print_json(data)
        return 0
    if not data["found"]:
        print(f"「{data['concept']}」 기록이 없다")
        return 0
    n = data["note"]
    print(redact(f"📄 노트: {n['title']} ({n['state']} · {n['basis']})" if n else "📄 노트: 없음"))
    rs = ", ".join(f"{r['on']} {r['result']}" for r in data["reviews"]) or "없음"
    print(f"🧩 복습: {rs}")
    rem = data["remembered"]
    print(f"🔁 기억함: {rem['on']}부터" if rem["passed"] else "🔁 기억함: 아직")
    for m in data["made"]:
        print(redact(f"🛠 만듦: {m['on']} · {m['link']}"))
    if data["unknown"]:
        print(f"🌱 모름: {data['unknown']['since']}에 남김")
    return 0


def _cmd_web(args: argparse.Namespace) -> int:
    from brainware.interfaces.web.server import BrainwareServer

    cfg = start(Path(args.home).expanduser() if args.home else None)
    srv = BrainwareServer(
        port=args.port, home=cfg.home, knowledge_roots=cfg.knowledge_roots, vault=cfg.vault
    )
    print(f"로컬 화면: {srv.url()}", flush=True)
    print("(이 주소의 열쇠는 이번 실행에서만 쓴다. 끝내려면 Ctrl-C)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def _cmd_hook(args: argparse.Namespace) -> int:
    from brainware.interfaces import hooks

    home = Path(args.home).expanduser() if args.home else None
    return hooks.run(args.kind, sys.stdin, sys.stdout, home)


def _cmd_hooks(args: argparse.Namespace) -> int:
    from brainware.interfaces import hooks

    cfg = start(Path(args.home).expanduser() if args.home else None)

    def confirm(question: str) -> bool:
        if not sys.stdin.isatty():
            print(question.rsplit("\n", 1)[0])
            print("터미널이 아니라 묻지 못했습니다. 승인하려면 --yes를 붙여 다시 실행하세요")
            return False
        return input(question).strip().lower() in ("y", "yes", "예", "네")

    roots = cfg.knowledge_roots
    try:
        if args.action == "install":
            out = hooks.install(cfg.home, command=args.command, yes=args.yes, confirm=confirm,
                                roots=roots)  # fmt: skip
        elif args.action == "uninstall":
            out = hooks.uninstall(cfg.home, yes=args.yes, confirm=confirm, roots=roots)
        else:
            out = hooks.status(cfg.home)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    print(out)
    return 0


OLD_COMMANDS = {"checkpoint": "dashboard"}  # 옛 하위 명령 → 새 이름. 0.3.0에서 없앤다


def _renamed(argv: list[str]) -> list[str]:
    """옛 하위 명령 이름을 새 이름으로 바꾸고 표준 오류에 한 줄 알린다 (도움말 목록에는 없다)."""
    out = list(argv)
    i = 0
    while i < len(out):
        word = out[i]
        if word == "--home":
            i += 2
            continue
        if word.startswith("-"):
            i += 1
            continue
        if new := OLD_COMMANDS.get(word):
            print(
                f"`brainware {word}`는 `brainware {new}`로 바뀌었다. 0.3.0에서 없어진다",
                file=sys.stderr,
            )
            out[i] = new
        break
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="brainware")
    parser.add_argument("--home", help="기록 폴더 (기본 ~/.brainware)")
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}", help="설치된 버전"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p_init = sub.add_parser(
        "init", help="처음 설정: 볼트 경로 · 읽을 · 보호할 · 쓰기 폴더를 묻는다"
    )
    p_init.set_defaults(func=_cmd_init)
    p_audit = sub.add_parser("audit", help="원천 지문 (시험 전후 비교)")
    p_audit.add_argument("action", choices=["snapshot", "compare"])
    p_audit.add_argument("--vault", help="볼트 경로 (기본: config.toml)")
    p_audit.set_defaults(func=_cmd_audit)
    p_index = sub.add_parser("index", help="볼트 색인 (바뀐 것만 다시 읽기)")
    p_index.add_argument("--vault", help="볼트 경로 (기본: config.toml)")
    p_index.set_defaults(func=_cmd_index)
    p_notion = sub.add_parser("notion", help="Notion 색인 (읽기 전용 통합, 토큰은 키체인)")
    p_notion.set_defaults(func=_cmd_notion)
    p_show = sub.add_parser("show", help="개념 하나: 이어진 것과 근거 + 지나온 길")
    p_show.add_argument("concept", nargs="+")
    p_show.add_argument("--limit", type=int, default=20)
    p_show.set_defaults(func=_cmd_show)
    p_dashboard = sub.add_parser(
        "dashboard",
        help=(
            "학습 대시보드: 지금 · 따라가나 · 오늘 (최대 3) · 언제까지 "
            "(~/.brainware/dashboard.html도)"
        ),
    )
    p_dashboard.add_argument("--on", help="이 날을 오늘로 보고 계산 (YYYY-MM-DD)")
    p_dashboard.add_argument(
        "--line", action="store_true", help="한 줄만 (할 일이 끝날 때 hook · 자동화에서 부른다)"
    )
    p_dashboard.add_argument(
        "--open",
        action="store_true",
        help="화면 대시보드를 기본 브라우저로 연다 (설정과 상관없이, 원격 세션이면 열지 않음)",
    )
    p_dashboard.add_argument(
        "--set-open",
        choices=["ask", "always", "never"],
        help="화면이 뜨지 않는 곳(터미널 등)에서 화면 대시보드를 기본 브라우저로 열지: "
        "ask 대화마다 처음 한 번 묻기 · always 늘 열기 · never 열지 않기 (config.toml [dashboard])",
    )
    p_dashboard.set_defaults(func=_cmd_dashboard)
    p_link = sub.add_parser("link", help="💡 연결 제안 보기 · 승인(--yes) · 거절(--no)")
    g_link = p_link.add_mutually_exclusive_group()
    g_link.add_argument("--yes", metavar="번호", help="이 제안을 승인 (L-xxxxxx)")
    g_link.add_argument("--no", metavar="번호", help="이 제안을 거절")
    g_link.add_argument("--undo", metavar="번호", help="정한 연결(승인 · 거절)을 되돌린다")
    p_link.set_defaults(func=_cmd_link)
    p_defer = sub.add_parser("defer", help="미룸(이유): 판정은 그대로, 그날까지 오늘 목록에서 뺀다")
    p_defer.add_argument("concept", nargs="+")
    p_defer.add_argument("--why", required=True, help="미루는 이유 한 줄")
    p_defer.add_argument("--until", help="이 날까지 (YYYY-MM-DD, 기본: 내일)")
    p_defer.set_defaults(func=_cmd_defer)
    p_gaps = sub.add_parser("gaps", help="부족한 곳 일곱 가지를 이유와 함께")
    p_gaps.add_argument("--limit", type=int, default=5)
    p_gaps.set_defaults(func=_cmd_dashboard)
    p_known = sub.add_parser("known", help="이미 아는 개념: 숙지할 것에서 뺀다 (기록에만 남는다)")
    p_known.add_argument("concept", nargs="+")
    p_known.add_argument("--undo", action="store_true", help="되돌린다")
    p_known.set_defaults(func=_cmd_known)
    p_unknown = sub.add_parser(
        "unknown",
        help="모름으로 남긴다 (기록에만, 지금 폴더가 든 등록 프로젝트 몫): 마감은 남긴 날 + 7일",
    )
    p_unknown.add_argument("concept", nargs="+")
    p_unknown.set_defaults(func=_cmd_known, undo=False)

    p_make = sub.add_parser("make", help="10분 만들기: 과제 보기 · 끝내기(--done) · 기록(--log)")
    p_make.add_argument("concept", nargs="*", help="개념 이름")
    p_make.add_argument("--done", metavar="ID", help="끝낼 과제 번호 (m-…)")
    p_make.add_argument("--link", help="결과 링크 (파일 경로 · 저장소 주소)")
    p_make.add_argument("--note", help="한 줄 소감")
    p_make.add_argument("--log", action="store_true", help="끝낸 만들기 기록")
    p_make.set_defaults(func=_cmd_make)
    p_review = sub.add_parser("review", help="복습: 질문 고정 → 답 → 힌트 → 판정 → 간격")
    p_review.add_argument("concept", nargs="+")
    p_review.add_argument("--answer", help="답 (주면 묻지 않는다)")
    p_review.add_argument("--hint", action="append", help="쓴 힌트 (여러 번)")
    p_review.add_argument("--result", choices=["correct", "partial", "wrong"])
    p_review.add_argument("--judged-by", default="self", choices=["self", "ai"])
    p_review.set_defaults(func=_cmd_review)
    p_log = sub.add_parser("log", help="복습 기록")
    p_log.add_argument("concept", nargs="*")
    p_log.add_argument("--pending", action="store_true", help="AI 채점 대기만")
    p_log.add_argument("--by-surface", action="store_true", help="어느 앱에서 했는지 세기")
    p_log.add_argument(
        "--notes", action="store_true", help="만든 · 거절한 노트 (경로 · 시각 · 승인한 화면)"
    )
    p_log.set_defaults(func=_cmd_log)
    p_note = sub.add_parser(
        "note", help="노트 초안: 목록 · 확인 화면 열기 (화면에서 고쳐 저장 · 버리기) · 거절"
    )
    p_note.add_argument("id", nargs="?", help="초안 번호 (N-001)")
    p_note.add_argument("--no", action="store_true", help="만들지 않기로 한다")
    p_note.set_defaults(func=_cmd_note)
    p_project = sub.add_parser("project", help="프로젝트 보기: 아는 것 / 자라는 중 / 모르는 것")
    p_project.add_argument("path", nargs="?", help="LanternSpec 프로젝트 폴더 (기본: config.toml)")
    p_project.set_defaults(func=_cmd_project)
    p_find = sub.add_parser("find", help="용어에 닿는 노트와 이은 근거 (--json: 다른 도구용)")
    p_find.add_argument("term", nargs="+", help="찾을 용어")
    p_find.add_argument("--alias", action="append", help="다른 이름 (여러 번)")
    p_find.add_argument("--json", action="store_true", help="JSON으로 (schema 값이 붙는다)")
    p_find.set_defaults(func=_cmd_find)
    p_evidence = sub.add_parser(
        "evidence", help="개념의 이해 증거: 노트 · 복습 · 7일 통과 · 만듦 (--json: 다른 도구용)"
    )
    p_evidence.add_argument("concept", nargs="+", help="개념 이름")
    p_evidence.add_argument("--alias", action="append", help="다른 이름 (여러 번)")
    p_evidence.add_argument("--json", action="store_true", help="JSON으로 (schema 값이 붙는다)")
    p_evidence.set_defaults(func=_cmd_evidence)
    p_hook = sub.add_parser("hook", help="Claude Code 훅 입구 (표준 입력 JSON → 표준 출력 JSON)")
    p_hook.add_argument(
        "kind", choices=["prompt", "stop"], help="prompt: 입력 훅 · stop: 끝내기 훅"
    )
    p_hook.set_defaults(func=_cmd_hook)
    p_hooks = sub.add_parser(
        "hooks", help="Claude Code 훅 켜기 · 끄기 · 보기 (전역 설정, 모름을 물을 때)"
    )
    p_hooks.add_argument("action", choices=["install", "uninstall", "status"])
    p_hooks.add_argument("--yes", action="store_true", help="묻지 않고 쓴다")
    p_hooks.add_argument("--command", default="", help="훅이 부를 brainware 명령 (기본: 지금 것)")
    p_hooks.set_defaults(func=_cmd_hooks)
    p_web = sub.add_parser("web", help="로컬 화면 (127.0.0.1)")
    p_web.add_argument("--port", type=int, default=0, help="포트 (기본: 빈 포트)")
    p_web.set_defaults(func=_cmd_web)
    args = parser.parse_args(_renamed(sys.argv[1:] if argv is None else argv))
    install_log_filter()
    try:
        return args.func(args)
    except (UnsafeHomeError, ScopeError) as e:
        print(redact(f"거부: {e}"), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
