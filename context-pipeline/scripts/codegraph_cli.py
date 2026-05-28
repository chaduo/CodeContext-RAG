from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.graph.codegraph_adapter import CodeGraphAdapter


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Run open-source CodeGraph adapter commands.")
    parser.add_argument(
        "action",
        choices=[
            "status",
            "init",
            "index",
            "sync",
            "query",
            "context",
            "callers",
            "callees",
            "impact",
            "trace",
        ],
    )
    parser.add_argument("target", nargs="?", default="")
    parser.add_argument("--command", default="codegraph", help="CLI command, e.g. codegraph or 'npx -y @colbymchenry/codegraph'")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--max-nodes", type=int, default=8)
    parser.add_argument("--timeout-seconds", type=int, default=60)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    adapter = CodeGraphAdapter.from_sources_config(
        command=args.command,
        timeout_seconds=args.timeout_seconds,
    )

    if args.action == "status":
        payload = adapter.status().to_dict()
    elif args.action == "init":
        payload = adapter.init().to_dict()
    elif args.action == "index":
        payload = adapter.index(force=args.force).to_dict()
    elif args.action == "sync":
        payload = adapter.sync().to_dict()
    elif args.action == "query":
        payload = adapter.query(args.target, limit=args.limit).to_dict()
    elif args.action == "context":
        payload = adapter.context(args.target, max_nodes=args.max_nodes).to_dict()
    elif args.action == "callers":
        payload = adapter.callers(args.target, limit=args.limit).to_dict()
    elif args.action == "callees":
        payload = adapter.callees(args.target, limit=args.limit).to_dict()
    elif args.action == "impact":
        payload = adapter.impact(args.target, depth=args.depth).to_dict()
    else:
        payload = adapter.trace(args.target, limit=args.limit, depth=args.depth)

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if not payload.get("ok") and args.action not in ("status", "trace"):
        sys.exit(1)


if __name__ == "__main__":
    main()
