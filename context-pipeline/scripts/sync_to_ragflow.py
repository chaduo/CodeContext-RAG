from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import RAGFLOW_CONFIG
from app.ingest.ragflow_sync import sync_to_ragflow


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--asset-type", dest="asset_types", action="append")
    parser.add_argument("--asset-types", dest="asset_types_csv", default="")
    parser.add_argument("--no-skip-unchanged", action="store_true")
    parser.add_argument("--no-parse", action="store_true")
    args = parser.parse_args()
    asset_types = []
    if args.asset_types:
        asset_types.extend(args.asset_types)
    if args.asset_types_csv:
        asset_types.extend(item.strip() for item in args.asset_types_csv.split(",") if item.strip())
    print(
        json.dumps(
            sync_to_ragflow(
                RAGFLOW_CONFIG,
                dry_run=args.dry_run,
                limit=args.limit,
                asset_types=asset_types or None,
                skip_unchanged=not args.no_skip_unchanged,
                parse=not args.no_parse,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
