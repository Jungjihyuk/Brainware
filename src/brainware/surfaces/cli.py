"""brainware 명령 (글 화면)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from brainware import audit
from brainware.config import UnsafeHomeError, start
from brainware.secret import install_log_filter, redact
from brainware.sources.readonly import ScopeError


def _cmd_audit(args: argparse.Namespace) -> int:
    cfg = start(
        Path(args.home).expanduser() if args.home else None,
        Path(args.vault) if args.vault else None,
    )
    vault = cfg.vault
    if vault is None:
        print("볼트 경로가 없다: --vault 를 주거나 config.toml 에 [vault] path 를 적는다")
        return 4
    if args.action == "snapshot":
        snap = audit.take_snapshot(vault)
        out = audit.save_snapshot(cfg.home, snap, cfg.knowledge_roots)
        print(f"사전 지문 저장: {out}")
        print(f"볼트 커밋 {snap['vault']['commit']} · 파일 {len(snap['vault']['files'])}")
        return 0
    before = audit.load_snapshot(cfg.home)
    after = audit.take_snapshot(vault)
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
