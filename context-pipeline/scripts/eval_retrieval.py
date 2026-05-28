from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.models.retrieve import RetrieveRequest
from app.retrieval.hybrid_retriever import retrieve_assets


def evaluate(eval_path: Path, top_k: int = 5) -> dict:
    cases = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = []
    for case in cases:
        response = retrieve_assets(RetrieveRequest(query=case["query"], top_k=top_k))
        results = response.results
        target_symbol = case.get("target_symbol")
        target_keywords = case.get("target_keywords", [])
        target_asset_type = case.get("target_asset_type")
        target_file = case.get("target_file")
        symbol_rank = (
            _rank(results, lambda item: _contains(item, target_symbol))
            if target_symbol
            else None
        )
        file_rank = (
            _rank(results, lambda item: _contains(item, target_file))
            if target_file
            else None
        )
        doc_hit = any((not target_asset_type or item.asset_type == target_asset_type) for item in results)
        keyword_hit = all(any(_contains(item, keyword) for item in results) for keyword in target_keywords)
        first_match = _rank(
            results,
            lambda item: (
                (not target_asset_type or item.asset_type == target_asset_type)
                and (not target_symbol or _contains(item, target_symbol))
                and (not target_file or _contains(item, target_file))
            ),
        )
        rows.append(
            {
                "query": case["query"],
                "doc_hit@k": bool(doc_hit),
                "symbol_applicable": bool(target_symbol),
                "symbol_hit@k": symbol_rank is not None if target_symbol else None,
                "file_applicable": bool(target_file),
                "file_hit@k": file_rank is not None if target_file else None,
                "keyword_hit@k": bool(keyword_hit),
                "mrr": 1 / first_match if first_match else 0,
            }
        )
    return {
        "cases": len(rows),
        "doc_hit@k": sum(row["doc_hit@k"] for row in rows) / len(rows) if rows else 0,
        "symbol_hit@k": _avg_bool(row["symbol_hit@k"] for row in rows if row["symbol_hit@k"] is not None),
        "file_hit@k": _avg_bool(row["file_hit@k"] for row in rows if row["file_hit@k"] is not None),
        "keyword_hit@k": sum(row["keyword_hit@k"] for row in rows) / len(rows) if rows else 0,
        "mrr": round(
            sum(row["mrr"] for row in rows)
            / max(len(rows), 1),
            4,
        )
        if rows
        else 0,
        "results": rows,
    }


def _rank(results, pred) -> int | None:
    for index, item in enumerate(results, start=1):
        if pred(item):
            return index
    return None


def _avg_bool(values) -> float:
    items = list(values)
    if not items:
        return 0
    return sum(bool(item) for item in items) / len(items)


def _contains(item, value: str) -> bool:
    if not value:
        return False
    metadata = item.metadata or {}
    text = "\n".join(
        [
            item.title,
            item.content,
            item.source_path,
            str(metadata.get("symbol_name", "")),
            str(metadata.get("file_path", "")),
            " ".join(metadata.get("related_symbols", []) or []),
            " ".join(metadata.get("related_files", []) or []),
        ]
    ).lower()
    return value.lower() in text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval", default="tests/eval_cases.jsonl")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    print(json.dumps(evaluate(ROOT / args.eval, args.top_k), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
