from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.retrieval.ragflow_retriever import retrieve_ragflow_results


def main() -> None:
    parser = argparse.ArgumentParser(description="Retrieve chunks from configured RAGFlow dataset.")
    parser.add_argument("query")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    rows = retrieve_ragflow_results(args.query, top_k=args.top_k)
    print(json.dumps([asdict(row) for row in rows], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
