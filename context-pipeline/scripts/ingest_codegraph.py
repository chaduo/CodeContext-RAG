from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ingest.codegraph_assets import ingest_codegraph_assets


def main() -> None:
    parser = argparse.ArgumentParser(description="Assetize open-source CodeGraph traces into KnowledgeAsset.")
    parser.add_argument("--project-id", default="news-opinion-analysis")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    payload = ingest_codegraph_assets(project_id=args.project_id, limit=args.limit)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
