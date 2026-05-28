from __future__ import annotations

import re
from dataclasses import replace

from app.models.retrieve import RetrieveResult
from app.retrieval.query_planner import QueryPlan


TYPE_BONUS = {
    "issue": 0.32,
    "experiment": 0.3,
    "harness_report": 0.22,
    "code_symbol": 0.28,
    "codegraph_trace": 0.18,
    "ragflow_chunk": 0.16,
}


def rerank_results(
    query: str,
    results: list[RetrieveResult],
    plan: QueryPlan,
    top_k: int,
) -> list[RetrieveResult]:
    deduped = _dedupe_results(results)
    scored = []
    query_terms = set(_tokens(" ".join([query, plan.expanded_query])))
    for result in deduped:
        score = float(result.score)
        score += _term_overlap_score(query_terms, result)
        score += _candidate_match_bonus(result, plan)
        score += _asset_type_bonus(result, plan)
        metadata = dict(result.metadata or {})
        metadata["rerank"] = {
            "strategy": "rule_domain_symbol_evidence_rerank",
            "original_score": result.score,
            "rerank_score": round(score, 4),
            "matched_symbols": _matched(result, plan.candidate_symbols),
            "matched_files": _matched(result, plan.candidate_files),
        }
        scored.append((replace(result, score=round(score, 4), metadata=metadata), score))
    scored.sort(key=lambda item: item[1], reverse=True)
    return _diversify([item for item, _score in scored], top_k)


def _term_overlap_score(query_terms: set[str], result: RetrieveResult) -> float:
    if not query_terms:
        return 0.0
    text_terms = set(_tokens(_result_text(result)))
    if not text_terms:
        return 0.0
    overlap = query_terms & text_terms
    return min(0.5, len(overlap) / max(len(query_terms), 1))


def _candidate_match_bonus(result: RetrieveResult, plan: QueryPlan) -> float:
    text = _result_text(result).lower()
    bonus = 0.0
    if any(symbol.lower() in text for symbol in plan.candidate_symbols):
        bonus += 0.45
    if any(file_path.lower().replace("\\", "/") in text.replace("\\", "/") for file_path in plan.candidate_files):
        bonus += 0.25
    return bonus


def _asset_type_bonus(result: RetrieveResult, plan: QueryPlan) -> float:
    asset_type = result.asset_type
    metadata_type = (result.metadata or {}).get("asset_type")
    if asset_type == "ragflow_chunk" and metadata_type:
        asset_type = str(metadata_type)
    bonus = TYPE_BONUS.get(asset_type, 0.0)
    if asset_type in plan.preferred_asset_types:
        bonus += 0.18
    return bonus


def _diversify(results: list[RetrieveResult], top_k: int) -> list[RetrieveResult]:
    if top_k <= 0:
        return []
    selected: list[RetrieveResult] = []
    seen_ids: set[str] = set()

    def add(item: RetrieveResult) -> None:
        if item.asset_id in seen_ids or len(selected) >= top_k:
            return
        selected.append(item)
        seen_ids.add(item.asset_id)

    if results:
        add(results[0])
    for preferred in ("issue", "experiment", "code_symbol", "harness_report", "codegraph_trace"):
        for item in results:
            effective_type = item.asset_type
            if item.asset_type == "ragflow_chunk":
                effective_type = str((item.metadata or {}).get("asset_type") or effective_type)
            if effective_type == preferred:
                add(item)
                break
    for item in results:
        add(item)
    return selected[:top_k]


def _dedupe_results(results: list[RetrieveResult]) -> list[RetrieveResult]:
    deduped: list[RetrieveResult] = []
    seen: set[str] = set()
    for result in results:
        key = result.asset_id
        if key.startswith("ragflow:"):
            meta_asset_id = (result.metadata or {}).get("asset_id")
            if meta_asset_id:
                key = f"asset:{meta_asset_id}"
        fallback = "\n".join([result.title, result.source_path, result.content[:120]])
        key = key or fallback
        if key in seen:
            continue
        seen.add(key)
        deduped.append(result)
    return deduped


def _matched(result: RetrieveResult, values: list[str]) -> list[str]:
    text = _result_text(result).lower()
    return [value for value in values if value.lower() in text]


def _result_text(result: RetrieveResult) -> str:
    metadata = result.metadata or {}
    return "\n".join(
        [
            result.title,
            result.content,
            result.source_path,
            str(metadata.get("asset_type", "")),
            str(metadata.get("symbol_name", "")),
            str(metadata.get("file_path", "")),
            " ".join(metadata.get("related_symbols", []) or []),
            " ".join(metadata.get("related_files", []) or []),
            " ".join(metadata.get("tags", []) or []),
        ]
    )


def _tokens(text: str) -> list[str]:
    raw = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]+", text.lower())
    tokens: list[str] = []
    for token in raw:
        tokens.append(token)
        if "_" in token:
            tokens.extend(part for part in token.split("_") if part)
    return tokens
