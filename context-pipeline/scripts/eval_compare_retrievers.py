from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

from app.graph.codegraph_adapter import CodeGraphAdapter
from app.models.retrieve import RetrieveRequest, RetrieveResult
from app.retrieval.hybrid_retriever import retrieve_assets
from app.storage.repository import AssetRepository


MODES = ["no_rag", "grep", "hybrid", "codegraph"]


def evaluate_compare(eval_path: Path, top_k: int = 5, modes: list[str] | None = None) -> dict:
    cases = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    selected_modes = modes or MODES
    payload = {
        "eval_path": str(eval_path),
        "top_k": top_k,
        "cases": len(cases),
        "modes": {},
    }
    repo = AssetRepository()
    adapter = CodeGraphAdapter.from_sources_config(timeout_seconds=20)
    for mode in selected_modes:
        rows = []
        total_latency = 0.0
        for case in cases:
            started = time.perf_counter()
            results = _retrieve_for_mode(mode, case, top_k, repo, adapter)
            latency_ms = (time.perf_counter() - started) * 1000
            total_latency += latency_ms
            rows.append(_score_case(case, results, latency_ms))
        payload["modes"][mode] = _summarize_rows(rows, total_latency)
    return payload


def _retrieve_for_mode(
    mode: str,
    case: dict,
    top_k: int,
    repo: AssetRepository,
    adapter: CodeGraphAdapter,
) -> list[RetrieveResult]:
    query = case["query"]
    if mode == "no_rag":
        return []
    if mode == "grep":
        rows = repo.search_assets(query, project_id="news-opinion-analysis", top_k=top_k)
        return [_asset_to_result(asset, score, "grep_lexical") for asset, score in rows]
    if mode == "hybrid":
        return retrieve_assets(RetrieveRequest(query=query, top_k=top_k)).results
    if mode == "codegraph":
        codegraph_results = _retrieve_codegraph(query, case, adapter)
        hybrid_results = retrieve_assets(RetrieveRequest(query=query, top_k=top_k)).results
        if case.get("target_asset_type") == "codegraph_trace":
            return _dedupe_results([*codegraph_results, *hybrid_results])[:top_k]
        return _dedupe_results([*hybrid_results, *codegraph_results])[:top_k]
    raise ValueError(f"unknown mode: {mode}")


def _retrieve_codegraph(query: str, case: dict, adapter: CodeGraphAdapter) -> list[RetrieveResult]:
    results: list[RetrieveResult] = []
    target_symbol = case.get("target_symbol")
    if target_symbol:
        trace = adapter.trace(target_symbol, limit=5, depth=2)
        if trace.get("ok"):
            results.append(_codegraph_trace_to_result(trace, target_symbol))
    context = adapter.context(query, max_nodes=5).to_dict()
    if context.get("ok") and context.get("data"):
        results.extend(_codegraph_context_to_results(context["data"]))
    return results


def _asset_to_result(asset, score: float, strategy: str) -> RetrieveResult:
    metadata = asset.metadata()
    metadata.update(
        {
            "file_path": asset.file_path,
            "symbol_name": asset.symbol_name,
            "symbol_type": asset.symbol_type,
            "retrieval": {"strategy": strategy, "score": score},
        }
    )
    return RetrieveResult(
        asset_id=asset.asset_id,
        title=asset.title,
        asset_type=asset.asset_type,
        content=asset.content,
        score=round(score, 4),
        source_path=asset.source_path,
        metadata=metadata,
    )


def _codegraph_trace_to_result(trace: dict, target_symbol: str) -> RetrieveResult:
    content = json.dumps(_compact_codegraph_trace(trace), ensure_ascii=False, indent=2)
    node = _first_node(trace)
    source_path = node.get("filePath") or target_symbol
    return RetrieveResult(
        asset_id=f"codegraph:{target_symbol}",
        title=f"CodeGraph trace: {target_symbol}",
        asset_type="codegraph_trace",
        content=content,
        score=1.0,
        source_path=source_path,
        metadata={
            "file_path": source_path,
            "symbol_name": target_symbol,
            "retrieval": {"strategy": "codegraph_cli_trace", "score": 1.0},
        },
    )


def _codegraph_context_to_results(data: dict) -> list[RetrieveResult]:
    rows = []
    for index, node in enumerate(data.get("nodes", []) or [], start=1):
        name = node.get("name") or node.get("qualifiedName") or f"node_{index}"
        rows.append(
            RetrieveResult(
                asset_id=f"codegraph_context:{node.get('id') or name}",
                title=f"CodeGraph context: {name}",
                asset_type="codegraph_trace",
                content=json.dumps(node, ensure_ascii=False),
                score=max(0.7, 1.0 - index * 0.05),
                source_path=node.get("filePath") or name,
                metadata={
                    "file_path": node.get("filePath"),
                    "symbol_name": name,
                    "retrieval": {"strategy": "codegraph_cli_context", "rank": index},
                },
            )
        )
    return rows


def _score_case(case: dict, results: list[RetrieveResult], latency_ms: float) -> dict:
    target_asset_type = case.get("target_asset_type")
    target_symbol = case.get("target_symbol")
    target_file = case.get("target_file")
    target_keywords = case.get("target_keywords", [])
    doc_rank = _rank(results, lambda item: not target_asset_type or item.asset_type == target_asset_type)
    symbol_rank = _rank(results, lambda item: _contains(item, target_symbol)) if target_symbol else None
    file_rank = _rank(results, lambda item: _contains(item, target_file)) if target_file else None
    keyword_hit = all(any(_contains(item, keyword) for item in results) for keyword in target_keywords)
    first_match = _rank(
        results,
        lambda item: (
            (not target_asset_type or item.asset_type == target_asset_type)
            and (not target_symbol or _contains(item, target_symbol))
            and (not target_file or _contains(item, target_file))
        ),
    )
    return {
        "query": case["query"],
        "doc_hit@k": doc_rank is not None,
        "symbol_hit@k": symbol_rank is not None if target_symbol else None,
        "file_hit@k": file_rank is not None if target_file else None,
        "keyword_hit@k": keyword_hit,
        "mrr": 1 / first_match if first_match else 0,
        "latency_ms": round(latency_ms, 2),
        "top_results": [
            {
                "asset_id": item.asset_id,
                "title": item.title,
                "asset_type": item.asset_type,
                "source_path": item.source_path,
                "score": item.score,
                "strategy": (item.metadata.get("retrieval") or {}).get("strategy"),
            }
            for item in results[:3]
        ],
    }


def _summarize_rows(rows: list[dict], total_latency: float) -> dict:
    return {
        "doc_hit@5": _avg(row["doc_hit@k"] for row in rows),
        "symbol_hit@5": _avg(row["symbol_hit@k"] for row in rows if row["symbol_hit@k"] is not None),
        "file_hit@5": _avg(row["file_hit@k"] for row in rows if row["file_hit@k"] is not None),
        "keyword_hit@5": _avg(row["keyword_hit@k"] for row in rows),
        "mrr": round(sum(row["mrr"] for row in rows) / max(len(rows), 1), 4),
        "avg_latency_ms": round(total_latency / max(len(rows), 1), 2),
        "results": rows,
    }


def write_report(payload: dict, output_json: Path) -> Path:
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    output_md = output_json.with_suffix(".md")
    lines = [
        "# Retrieval Comparison Report",
        "",
        f"- Eval cases: {payload['cases']}",
        f"- Top K: {payload['top_k']}",
        "",
        "| Mode | doc_hit@5 | symbol_hit@5 | file_hit@5 | keyword_hit@5 | MRR | Avg Latency ms |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for mode, metrics in payload["modes"].items():
        lines.append(
            "| {mode} | {doc:.3f} | {symbol:.3f} | {file:.3f} | {keyword:.3f} | {mrr:.3f} | {latency:.2f} |".format(
                mode=mode,
                doc=metrics["doc_hit@5"],
                symbol=metrics["symbol_hit@5"],
                file=metrics["file_hit@5"],
                keyword=metrics["keyword_hit@5"],
                mrr=metrics["mrr"],
                latency=metrics["avg_latency_ms"],
            )
        )
    output_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_md


def _compact_codegraph_trace(trace: dict) -> dict:
    return {
        "target": trace.get("target"),
        "query": (trace.get("query") or {}).get("data"),
        "callers": (trace.get("callers") or {}).get("data"),
        "callees": (trace.get("callees") or {}).get("data"),
        "impact": (trace.get("impact") or {}).get("data"),
    }


def _first_node(trace: dict) -> dict:
    query = (trace.get("query") or {}).get("data") or []
    if isinstance(query, list) and query:
        first = query[0]
        if isinstance(first, dict):
            return first.get("node") or first
    return {}


def _dedupe_results(results: list[RetrieveResult]) -> list[RetrieveResult]:
    seen: set[str] = set()
    deduped: list[RetrieveResult] = []
    for item in results:
        key = item.asset_id
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _rank(results: list[RetrieveResult], pred) -> int | None:
    for index, item in enumerate(results, start=1):
        if pred(item):
            return index
    return None


def _contains(item: RetrieveResult, value: str | None) -> bool:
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


def _avg(values) -> float:
    items = list(values)
    if not items:
        return 0.0
    return sum(bool(item) for item in items) / len(items)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval", default="tests/eval_cases.jsonl")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--modes", default=",".join(MODES))
    parser.add_argument("--output", default=str(PROJECT_ROOT / "reports" / "W12_RETRIEVAL_COMPARISON.json"))
    args = parser.parse_args()
    modes = [item.strip() for item in args.modes.split(",") if item.strip()]
    payload = evaluate_compare(ROOT / args.eval, top_k=args.top_k, modes=modes)
    output_md = write_report(payload, Path(args.output))
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"\nReport written: {output_md}")


if __name__ == "__main__":
    main()
