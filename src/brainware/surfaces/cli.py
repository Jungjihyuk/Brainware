"""brainware 명령 (글 화면)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from brainware import audit
from brainware.config import UnsafeHomeError, VaultConfig, load_config


def _vault_from(args: argparse.Namespace, cfg_vault: VaultConfig | None) -> VaultConfig:
    if args.vault:
        return VaultConfig(path=Path(args.vault).expanduser())
    if cfg_vault is None:
        raise SystemExit(
            "볼트 경로가 없다: --vault 를 주거나 config.toml 에 [vault] path 를 적는다"
        )
    return cfg_vault


def _cmd_audit(args: argparse.Namespace) -> int:
    home = Path(args.home).expanduser() if args.home else None
    cfg = load_config(home)
    vault = _vault_from(args, cfg.vault)
    if args.action == "snapshot":
        snap = audit.take_snapshot(vault)
        out = audit.save_snapshot(cfg.home, snap, vault.path)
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="brainware")
    parser.add_argument("--home", help="기록 폴더 (기본 ~/.brainware)")
    sub = parser.add_subparsers(dest="command", required=True)
    p_audit = sub.add_parser("audit", help="원천 지문 (시험 전후 비교)")
    p_audit.add_argument("action", choices=["snapshot", "compare"])
    p_audit.add_argument("--vault", help="볼트 경로 (기본: config.toml)")
    p_audit.set_defaults(func=_cmd_audit)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except UnsafeHomeError as e:
        print(f"거부: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
