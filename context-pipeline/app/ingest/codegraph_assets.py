from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from app.graph.codegraph_adapter import CodeGraphAdapter
from app.ingest.common import sha256_text, stable_asset_id
from app.models.asset import KnowledgeAsset
from app.models.relation import Relation
from app.storage.repository import AssetRepository


def ingest_codegraph_assets(
    repo: AssetRepository | None = None,
    project_id: str = "news-opinion-analysis",
    limit: int | None = None,
    adapter: CodeGraphAdapter | None = None,
) -> dict:
    repository = repo or AssetRepository()
    codegraph = adapter or CodeGraphAdapter.from_sources_config(timeout_seconds=30)
    symbols = repository.list_assets(project_id=project_id, asset_types=["code_symbol"])
    if limit is not None:
        symbols = symbols[: max(limit, 0)]
    summary = {
        "symbols": len(symbols),
        "trace_assets_changed": 0,
        "symbols_enriched": 0,
        "relations": 0,
        "skipped": 0,
        "errors": 0,
    }
    for symbol in symbols:
        target = symbol.symbol_name or ""
        if not target:
            summary["skipped"] += 1
            continue
        try:
            trace = codegraph.trace(target, limit=8, depth=2)
        except Exception:
            logging.exception("failed to run codegraph trace for %s", target)
            summary["errors"] += 1
            continue
        if not trace.get("ok"):
            summary["skipped"] += 1
            continue

        node = _first_query_node(trace)
        impact = _result_data(trace.get("impact"))
        callers = _result_data(trace.get("callers"))
        callees = _result_data(trace.get("callees"))
        trace_content = _render_trace_content(symbol, node, callers, callees, impact, trace)
        trace_asset = KnowledgeAsset(
            asset_id=stable_asset_id("codegraph", symbol.source_path, target),
            project_id=symbol.project_id,
            kb_id=symbol.kb_id,
            asset_type="codegraph_trace",
            title=f"CodeGraph trace: {target}",
            content=trace_content,
            source_path=f"codegraph://{symbol.source_path}#{target}",
            source_type="codegraph_cli",
            doc_version=symbol.commit_hash or symbol.doc_version,
            content_hash=sha256_text(json.dumps(trace, ensure_ascii=False, sort_keys=True)),
            file_path=symbol.file_path,
            symbol_name=target,
            symbol_type=node.get("kind") if node else symbol.symbol_type,
            start_line=node.get("startLine") if node else symbol.start_line,
            end_line=node.get("endLine") if node else symbol.end_line,
            commit_hash=symbol.commit_hash,
            related_files=sorted(_related_files(symbol, node, impact)),
            related_symbols=sorted(_related_symbols(target, callers, callees, impact)),
            related_tests=symbol.related_tests,
            tags=["codegraph", "trace", "open_source_codegraph"],
            extra={"codegraph": _compact_trace(trace)},
        )
        if repository.upsert_asset(trace_asset):
            summary["trace_assets_changed"] += 1

        symbol.extra["codegraph"] = {
            "node": node,
            "impact": impact,
            "trace_asset_id": trace_asset.asset_id,
        }
        if repository.upsert_asset(symbol):
            summary["symbols_enriched"] += 1

        repository.insert_relation(Relation(trace_asset.asset_id, "related_to", symbol.asset_id, "codegraph_trace"))
        summary["relations"] += 1
        for callee_name in _names_from_result(callees, "callees"):
            repository.insert_relation(Relation(symbol.asset_id, "calls", callee_name, "codegraph_callees"))
            summary["relations"] += 1
        for caller_name in _names_from_result(callers, "callers"):
            caller_assets = repository.find_code_symbols(project_id, symbol_name=caller_name)
            if caller_assets:
                for caller_asset in caller_assets:
                    repository.insert_relation(Relation(caller_asset.asset_id, "calls", symbol.symbol_name or target, "codegraph_callers"))
                    summary["relations"] += 1
            else:
                repository.insert_relation(Relation(trace_asset.asset_id, "mentions", caller_name, "codegraph_callers"))
                summary["relations"] += 1
    return summary


def _render_trace_content(
    symbol: KnowledgeAsset,
    node: dict,
    callers: Any,
    callees: Any,
    impact: Any,
    trace: dict,
) -> str:
    caller_lines = [f"- {name}" for name in _names_from_result(callers, "callers")] or ["- (none)"]
    callee_lines = [f"- {name}" for name in _names_from_result(callees, "callees")] or ["- (none)"]
    lines = [
        f"# CodeGraph Trace: {symbol.symbol_name}",
        "",
        "## Target",
        f"- File: {symbol.file_path or symbol.source_path}",
        f"- Symbol: {symbol.symbol_name}",
        f"- Kind: {node.get('kind') or symbol.symbol_type}",
        f"- Lines: {node.get('startLine') or symbol.start_line}-{node.get('endLine') or symbol.end_line}",
        "",
        "## Callers",
        *caller_lines,
        "",
        "## Callees",
        *callee_lines,
        "",
        "## Impact",
    ]
    affected = impact.get("affected", []) if isinstance(impact, dict) else []
    if affected:
        for item in affected:
            lines.append(f"- {item.get('kind')}: {item.get('name')} ({item.get('filePath')})")
    else:
        lines.append("- (none)")
    lines.extend(
        [
            "",
            "## Raw Summary",
            "```json",
            json.dumps(_compact_trace(trace), ensure_ascii=False, indent=2),
            "```",
        ]
    )
    return "\n".join(lines)


def _compact_trace(trace: dict) -> dict:
    return {
        "target": trace.get("target"),
        "backend": trace.get("backend"),
        "query": _result_data(trace.get("query")),
        "callers": _result_data(trace.get("callers")),
        "callees": _result_data(trace.get("callees")),
        "impact": _result_data(trace.get("impact")),
    }


def _first_query_node(trace: dict) -> dict:
    data = _result_data(trace.get("query"))
    if isinstance(data, list) and data:
        first = data[0]
        if isinstance(first, dict):
            return first.get("node") or first
    if isinstance(data, dict):
        nodes = data.get("nodes") or data.get("results") or []
        if nodes and isinstance(nodes[0], dict):
            return nodes[0].get("node") or nodes[0]
    return {}


def _result_data(result: Any) -> Any:
    if isinstance(result, dict):
        return result.get("data")
    return None


def _names_from_result(data: Any, key: str) -> list[str]:
    values = []
    if isinstance(data, dict):
        values = data.get(key) or data.get("nodes") or []
    elif isinstance(data, list):
        values = data
    names: list[str] = []
    for item in values:
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict):
            node = item.get("node") or item
            name = node.get("name") or node.get("qualifiedName") or node.get("symbol")
            if name:
                names.append(str(name))
    return sorted(set(names))


def _related_files(symbol: KnowledgeAsset, node: dict, impact: Any) -> set[str]:
    files = set(symbol.related_files)
    if symbol.file_path:
        files.add(symbol.file_path)
    if node.get("filePath"):
        files.add(str(node["filePath"]))
    if isinstance(impact, dict):
        for item in impact.get("affected", []):
            if isinstance(item, dict) and item.get("filePath"):
                files.add(str(item["filePath"]))
    return files


def _related_symbols(target: str, callers: Any, callees: Any, impact: Any) -> set[str]:
    symbols = {target}
    symbols.update(_names_from_result(callers, "callers"))
    symbols.update(_names_from_result(callees, "callees"))
    if isinstance(impact, dict):
        for item in impact.get("affected", []):
            if isinstance(item, dict) and item.get("kind") != "file" and item.get("name"):
                symbols.add(str(item["name"]))
    return symbols
