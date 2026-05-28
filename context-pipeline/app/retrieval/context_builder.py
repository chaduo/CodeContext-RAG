from __future__ import annotations

import re
import os
from dataclasses import asdict
from pathlib import Path

from app.cache.redis_cache import cache_get_or_compute
from app.graph.codegraph import trace_code_decision
from app.graph.codegraph_adapter import CodeGraphAdapter
from app.models.asset import KnowledgeAsset
from app.models.retrieve import RetrieveRequest
from app.retrieval.evidence_gate import evaluate_evidence_gate, extract_claims
from app.retrieval.hybrid_retriever import retrieve_assets
from app.retrieval.query_planner import QueryPlan, build_query_plan
from app.retrieval.ragflow_retriever import retrieve_ragflow_results
from app.retrieval.reranker import rerank_results
from app.storage.repository import AssetRepository


TYPE_BUCKETS = {
    "issue": "related_issues",
    "experiment": "related_experiments",
    "code_symbol": "related_symbols",
    "harness_report": "related_harness_reports",
    "ragflow_chunk": "ragflow_evidence",
    "codegraph_trace": "codegraph_assets",
}

CONSTRAINT_RE = re.compile(r"\b(must|should)\b|do not", re.IGNORECASE)


def build_context(payload: dict, db_path: Path | None = None) -> dict:
    task = payload.get("task") or payload.get("query") or ""
    project_id = payload.get("project_id", "news-opinion-analysis")
    fingerprint = AssetRepository(db_path).index_fingerprint(project_id)
    cache_payload = {
        "payload": payload,
        "db_path": str(db_path) if db_path else "default",
        "index_fingerprint": fingerprint,
    }
    result, cache_hit = cache_get_or_compute(
        "context",
        cache_payload,
        lambda: _build_context_uncached(payload, db_path),
        ttl_seconds=int(os.getenv("CONTEXT_RESPONSE_CACHE_TTL_SECONDS", os.getenv("CONTEXT_CACHE_TTL_SECONDS", "300"))),
    )
    result = dict(result)
    result["cache"] = {
        "backend": "redis",
        "hit": cache_hit,
        "namespace": "context",
    }
    return result


def _build_context_uncached(payload: dict, db_path: Path | None = None) -> dict:
    task = payload.get("task") or payload.get("query") or ""
    budget_tokens = int(payload.get("budget_tokens", 4000))
    project_id = payload.get("project_id", "news-opinion-analysis")
    top_k = int(payload.get("top_k", 12))
    plan = build_query_plan(task, project_id=project_id)
    local_results = _retrieve_local_with_plan(plan, top_k=max(top_k, 12), db_path=db_path)
    if payload.get("use_rerank", True):
        local_results = rerank_results(task, local_results, plan, top_k=top_k)
    else:
        local_results = local_results[:top_k]
    buckets: dict[str, list[dict]] = {
        "query_plan": plan.to_dict(),
        "related_issues": [],
        "related_experiments": [],
        "related_symbols": [],
        "related_tests": [],
        "related_harness_reports": [],
        "ragflow_evidence": [],
        "codegraph_assets": [],
        "graph_context": [],
        "codegraph_context": {},
        "retrieval_backends": ["local_hybrid"],
        "retrieval_errors": [],
        "constraints": [],
        "suggested_steps": [],
    }
    used_tokens = 0
    used_tokens = _append_results_to_buckets(buckets, local_results, budget_tokens, used_tokens)

    if payload.get("use_ragflow", True) and used_tokens < budget_tokens:
        try:
            ragflow_results = _retrieve_ragflow_with_plan(plan, top_k=int(payload.get("ragflow_top_k", 5)))
            if payload.get("use_rerank", True):
                ragflow_results = rerank_results(task, ragflow_results, plan, top_k=int(payload.get("ragflow_top_k", 5)))
            if ragflow_results:
                buckets["retrieval_backends"].append("ragflow")
                used_tokens = _append_results_to_buckets(
                    buckets,
                    ragflow_results,
                    budget_tokens,
                    used_tokens,
                )
        except Exception as error:
            buckets["retrieval_errors"].append({"backend": "ragflow", "error": str(error)})

    used_tokens = _append_linked_code_symbols(
        buckets,
        project_id,
        db_path,
        budget_tokens,
        used_tokens,
    )
    buckets["graph_context"] = _build_graph_context(buckets, project_id, db_path)
    if payload.get("use_codegraph", True):
        buckets["codegraph_context"] = _build_codegraph_context(task, buckets)
        if buckets["codegraph_context"]:
            buckets["retrieval_backends"].append("codegraph")
    claims = _claims_from_payload(payload)
    buckets["evidence_gate"] = evaluate_evidence_gate(plan, buckets, claims=claims).to_dict()
    if payload.get("retry_on_insufficient_evidence", True) and not buckets["evidence_gate"]["evidence_sufficient"]:
        retry_results = _retry_retrieve(plan, buckets["evidence_gate"], project_id, db_path, top_k=top_k)
        if retry_results:
            retry_results = rerank_results(task, retry_results, plan, top_k=top_k)
            used_tokens = _append_results_to_buckets(buckets, retry_results, budget_tokens, used_tokens)
            buckets["retrieval_backends"].append("retry_recall")
            used_tokens = _append_linked_code_symbols(
                buckets,
                project_id,
                db_path,
                budget_tokens,
                used_tokens,
            )
            buckets["graph_context"] = _build_graph_context(buckets, project_id, db_path)
            buckets["evidence_gate"] = evaluate_evidence_gate(plan, buckets, claims=claims).to_dict()
    buckets["suggested_steps"] = [
        "Review related issue and experiment constraints.",
        "Check evidence_gate before trusting generated claims.",
        "If evidence_gate has retry_actions, recall those channels before editing.",
        "Use graph_context to understand why the target symbol is linked to prior decisions.",
        "Inspect the top related code symbols before editing.",
        "Run the related tests after patching.",
    ]
    buckets["used_tokens_estimate"] = used_tokens
    return buckets


def _retrieve_local_with_plan(
    plan: QueryPlan,
    top_k: int,
    db_path: Path | None,
) -> list:
    results = []
    for query in plan.local_queries[:3]:
        response = retrieve_assets(
            RetrieveRequest(query=query, project_id=plan.project_id, top_k=top_k),
            db_path,
        )
        results.extend(response.results)
    return results


def _retrieve_ragflow_with_plan(plan: QueryPlan, top_k: int) -> list:
    results = []
    for query in plan.ragflow_queries[:3]:
        results.extend(retrieve_ragflow_results(query, top_k=top_k))
    return results


def _retry_retrieve(
    plan: QueryPlan,
    gate: dict,
    project_id: str,
    db_path: Path | None,
    top_k: int,
) -> list:
    results = []
    for action in gate.get("retry_actions", [])[:4]:
        queries = action.get("queries") or []
        asset_types = action.get("asset_types")
        for query in queries[:3]:
            if not query:
                continue
            if action.get("channel") == "ragflow":
                try:
                    results.extend(retrieve_ragflow_results(query, top_k=min(top_k, 6)))
                except Exception:
                    continue
            else:
                local_asset_types = None
                if asset_types:
                    local_asset_types = [item for item in asset_types if item != "ragflow_chunk"]
                response = retrieve_assets(
                    RetrieveRequest(
                        query=query,
                        project_id=project_id,
                        top_k=min(top_k, 6),
                        asset_types=local_asset_types or None,
                    ),
                    db_path,
                )
                results.extend(response.results)
    return results


def _claims_from_payload(payload: dict) -> list[str]:
    claims = payload.get("claims")
    if isinstance(claims, list):
        return [str(item) for item in claims]
    if isinstance(claims, str):
        return extract_claims(claims)
    answer = payload.get("answer") or payload.get("draft_answer") or ""
    if answer:
        return extract_claims(str(answer))
    return []


def _append_results_to_buckets(
    buckets: dict[str, list],
    results: list,
    budget_tokens: int,
    used_tokens: int,
) -> int:
    existing_ids = {
        item.get("asset_id")
        for bucket_name in TYPE_BUCKETS.values()
        for item in buckets.get(bucket_name, [])
        if isinstance(item, dict)
    }
    for result in results:
        if result.asset_id in existing_ids:
            continue
        item = asdict(result)
        tokens = len(result.content.split())
        if used_tokens + tokens > budget_tokens:
            remaining = max(0, budget_tokens - used_tokens)
            if remaining <= 0:
                break
            item["content"] = " ".join(result.content.split()[:remaining])
            tokens = len(item["content"].split())
        bucket = TYPE_BUCKETS.get(result.asset_type)
        if bucket:
            buckets[bucket].append(item)
        metadata = result.metadata or {}
        for test in metadata.get("related_tests", []):
            if test not in buckets["related_tests"]:
                buckets["related_tests"].append(test)
        for line in result.content.splitlines():
            if result.asset_type == "code_symbol":
                continue
            if CONSTRAINT_RE.search(line):
                constraint = line.strip("- ").strip()
                if constraint and constraint not in buckets["constraints"]:
                    buckets["constraints"].append(constraint)
        used_tokens += tokens
        existing_ids.add(result.asset_id)
        if used_tokens >= budget_tokens:
            break
    return used_tokens


def _append_linked_code_symbols(
    buckets: dict[str, list],
    project_id: str,
    db_path: Path | None,
    budget_tokens: int,
    used_tokens: int,
) -> int:
    linked_symbol_names: set[str] = set()
    linked_files: set[str] = set()
    for bucket_name in ("related_issues", "related_experiments", "related_harness_reports", "ragflow_evidence"):
        for item in buckets.get(bucket_name, []):
            metadata = item.get("metadata") or {}
            linked_symbol_names.update(metadata.get("related_symbols") or [])
            linked_files.update(metadata.get("related_files") or [])
            for linked in metadata.get("extra", {}).get("linked_code_assets", []):
                if linked.get("symbol_name"):
                    linked_symbol_names.add(linked["symbol_name"])
                if linked.get("file_path"):
                    linked_files.add(linked["file_path"])

    if not linked_symbol_names and not linked_files:
        return used_tokens

    existing_ids = {item.get("asset_id") for item in buckets.get("related_symbols", [])}
    repo = AssetRepository(db_path)
    for symbol in repo.list_assets(project_id=project_id, asset_types=["code_symbol"]):
        if symbol.asset_id in existing_ids:
            continue
        if symbol.symbol_name not in linked_symbol_names and symbol.file_path not in linked_files:
            continue
        tokens = len(symbol.content.split())
        if used_tokens + tokens > budget_tokens:
            continue
        buckets["related_symbols"].append(_asset_to_context_item(symbol))
        existing_ids.add(symbol.asset_id)
        used_tokens += tokens
    return used_tokens


def _asset_to_context_item(asset: KnowledgeAsset) -> dict:
    return {
        "asset_id": asset.asset_id,
        "title": asset.title,
        "asset_type": asset.asset_type,
        "content": asset.content,
        "score": 0.0,
        "source_path": asset.source_path,
        "metadata": asset.metadata(),
    }


def _build_graph_context(
    buckets: dict[str, list],
    project_id: str,
    db_path: Path | None,
) -> list[dict]:
    targets: list[str] = []
    for item in buckets.get("related_symbols", []):
        metadata = item.get("metadata") or {}
        symbol_name = (
            item.get("symbol_name")
            or metadata.get("symbol_name")
            or _symbol_from_title(item.get("title", ""))
        )
        if symbol_name and symbol_name not in targets:
            targets.append(symbol_name)
    for bucket_name in ("related_issues", "related_experiments", "related_harness_reports"):
        for item in buckets.get(bucket_name, []):
            metadata = item.get("metadata") or {}
            for symbol_name in metadata.get("related_symbols") or []:
                if symbol_name not in targets:
                    targets.append(symbol_name)
    context = []
    repo = AssetRepository(db_path)
    for target in targets[:3]:
        trace = trace_code_decision(target, project_id=project_id, repo=repo, max_items=5)
        if trace.get("historical_decisions") or trace.get("callers") or trace.get("callees"):
            context.append(_compact_trace_for_context(trace))
    return context


def _build_codegraph_context(task: str, buckets: dict[str, list]) -> dict:
    try:
        adapter = CodeGraphAdapter.from_sources_config(timeout_seconds=20)
        target = ""
        related_symbols = buckets.get("related_symbols") or []
        if related_symbols:
            target = _symbol_from_title(related_symbols[0].get("title", ""))

        def compute() -> dict:
            context_result = adapter.context(task, max_nodes=6).to_dict()
            trace_result = adapter.trace(target, limit=6, depth=2) if target else {}
            if not context_result.get("available") and not trace_result.get("available"):
                return {}
            return {
                "backend": "colbymchenry/codegraph",
                "context": _compact_codegraph_result(context_result),
                "trace": {
                    key: _compact_codegraph_result(value)
                    for key, value in trace_result.items()
                    if key in {"query", "callers", "callees", "impact"}
                } | {
                    "target": trace_result.get("target"),
                    "available": trace_result.get("available"),
                    "ok": trace_result.get("ok"),
                },
            }

        result, cache_hit = cache_get_or_compute(
            "codegraph_context",
            {
                "repo_root": str(adapter.repo_root),
                "task": task,
                "target": target,
                "max_nodes": 6,
                "limit": 6,
                "depth": 2,
            },
            compute,
            ttl_seconds=int(os.getenv("CODEGRAPH_CACHE_TTL_SECONDS", os.getenv("CONTEXT_CACHE_TTL_SECONDS", "300"))),
        )
        if result:
            result = dict(result)
            result["cache"] = {"backend": "redis", "hit": cache_hit, "namespace": "codegraph_context"}
        return result
    except Exception as error:
        return {
            "backend": "colbymchenry/codegraph",
            "available": False,
            "ok": False,
            "error": str(error),
        }


def _compact_codegraph_result(result: dict) -> dict:
    if not result:
        return {}
    return {
        "ok": result.get("ok"),
        "available": result.get("available"),
        "data": result.get("data"),
        "returncode": result.get("returncode"),
        "error": result.get("error"),
    }


def _symbol_from_title(title: str) -> str:
    if "::" in title:
        return title.rsplit("::", 1)[-1].strip()
    return ""


def _compact_trace_for_context(trace: dict) -> dict:
    return {
        "target": trace.get("target"),
        "target_symbols": [
            _compact_asset(item)
            for item in trace.get("target_symbols", [])[:3]
        ],
        "historical_decisions": [
            _compact_asset(item)
            for item in trace.get("historical_decisions", [])[:5]
        ],
        "related_issues": [
            _compact_asset(item)
            for item in trace.get("related_issues", [])[:3]
        ],
        "related_experiments": [
            _compact_asset(item)
            for item in trace.get("related_experiments", [])[:3]
        ],
        "related_harness_reports": [
            _compact_asset(item)
            for item in trace.get("related_harness_reports", [])[:3]
        ],
        "callers": trace.get("callers", [])[:5],
        "callees": trace.get("callees", [])[:5],
        "edges": trace.get("edges", [])[:8],
    }


def _compact_asset(item: dict) -> dict:
    content = item.get("content") or ""
    if len(content) > 500:
        content = content[:500].rstrip() + "\n..."
    metadata = item.get("metadata") or {}
    return {
        "asset_id": item.get("asset_id"),
        "title": item.get("title"),
        "asset_type": item.get("asset_type"),
        "source_path": item.get("source_path"),
        "file_path": item.get("file_path"),
        "symbol_name": item.get("symbol_name"),
        "symbol_type": item.get("symbol_type"),
        "content": content,
        "related_files": metadata.get("related_files", []),
        "related_symbols": metadata.get("related_symbols", []),
    }
