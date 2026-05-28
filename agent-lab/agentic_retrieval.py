from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from run_agent_task import (
    retrieve_code_context,
    retrieve_knowledge_context,
    tokenize,
)


@dataclass
class QueryPlan:
    task: str
    doc_queries: list[str]
    code_queries: list[str]
    issue_queries: list[str]
    candidate_symbols: list[str]
    candidate_files: list[str]
    expected_constraints: list[str]


def load_expected_context(case_dir: Path) -> dict:
    path = case_dir / "expected_context.json"
    if not path.exists():
        return {"expected_docs": [], "expected_symbols": [], "expected_constraints": []}
    return json.loads(path.read_text(encoding="utf-8"))


def build_query_plan(case_dir: Path, issue: str) -> QueryPlan:
    """Create deterministic sub-queries for document and code retrieval."""
    manifest = _load_manifest(case_dir)
    issue_terms = set(tokenize(issue))
    candidate_symbols: list[str] = []
    candidate_files: list[str] = []
    constraints: list[str] = []
    doc_queries = [issue.strip()]
    issue_queries = [issue.strip()]

    for entry in _rank_manifest_entries(manifest, issue_terms):
        tags = " ".join(entry.get("tags", [])[:8])
        source_type = entry.get("source_type", "")
        title = entry.get("title", "")
        if title or tags:
            doc_queries.append(" ".join(part for part in [title, source_type, tags, issue] if part))
        if source_type in {"issue", "experiment"}:
            issue_queries.append(" ".join(part for part in [title, tags, issue] if part))
        for constraint in entry.get("constraints", []):
            _append_unique(constraints, constraint)
        for linked_symbol in entry.get("linked_symbols", []):
            file_path, symbol_name = _split_linked_symbol(linked_symbol)
            if file_path:
                _append_unique(candidate_files, file_path)
            if symbol_name:
                _append_unique(candidate_symbols, symbol_name)

    symbol_terms = " ".join(candidate_symbols + candidate_files)
    code_queries = [issue.strip()]
    if symbol_terms:
        code_queries.insert(0, f"{issue.strip()}\n{symbol_terms}")

    return QueryPlan(
        task=issue.strip(),
        doc_queries=_dedupe(doc_queries),
        code_queries=_dedupe(code_queries),
        issue_queries=_dedupe(issue_queries),
        candidate_symbols=candidate_symbols,
        candidate_files=candidate_files,
        expected_constraints=constraints,
    )


def hybrid_retrieve(case_dir: Path, issue: str, top_k: int = 3) -> tuple[QueryPlan, list[dict]]:
    plan = build_query_plan(case_dir, issue)
    knowledge = _merge_ranked(
        retrieve_knowledge_context(case_dir, query, top_k=top_k)
        for query in plan.doc_queries[:3]
    )
    code = _merge_ranked(
        _boost_code_results(
            retrieve_code_context(case_dir, query, use_ast=True, top_k=top_k),
            plan,
        )
        for query in plan.code_queries[:2]
    )
    return plan, knowledge[:top_k] + code[:top_k]


def evaluate_evidence_gate(case_dir: Path, context: list[dict], plan: QueryPlan) -> dict:
    expected = load_expected_context(case_dir)
    expected_docs = set(expected.get("expected_docs", []))
    expected_symbols = set(expected.get("expected_symbols", []))
    expected_constraints = list(expected.get("expected_constraints", []))

    returned_docs = {
        item.get("file_path")
        for item in context
        if item.get("source_type") == "knowledge_doc"
    }
    returned_symbols = {
        item.get("symbol_name")
        for item in context
        if item.get("symbol_name")
    }
    linked_symbols = {
        symbol.split("::")[-1]
        for item in context
        for symbol in item.get("linked_symbols", [])
        if symbol
    }
    blob = "\n".join(
        str(item.get(key, ""))
        for item in context
        for key in ["file_path", "symbol_name", "content", "constraints", "linked_symbols"]
    )

    doc_hits = sorted(expected_docs & returned_docs)
    symbol_hits = sorted(expected_symbols & (returned_symbols | linked_symbols))
    constraint_hits = sorted(text for text in expected_constraints if text in blob)

    missing_docs = sorted(expected_docs - set(doc_hits))
    missing_symbols = sorted(expected_symbols - set(symbol_hits))
    missing_constraints = sorted(set(expected_constraints) - set(constraint_hits))
    evidence_sufficient = not missing_docs and not missing_symbols and not missing_constraints

    return {
        "evidence_sufficient": evidence_sufficient,
        "doc_recall": _recall(doc_hits, expected_docs),
        "symbol_recall": _recall(symbol_hits, expected_symbols),
        "constraint_recall": _recall(constraint_hits, expected_constraints),
        "context_token_count": sum(len(tokenize(str(item.get("content", "")))) for item in context),
        "hits": {
            "docs": doc_hits,
            "symbols": symbol_hits,
            "constraints": constraint_hits,
        },
        "missing": {
            "docs": missing_docs,
            "symbols": missing_symbols,
            "constraints": missing_constraints,
        },
        "retry_actions": _build_retry_actions(missing_docs, missing_symbols, missing_constraints, plan),
    }


def build_agentic_context(case_dir: Path, issue: str, top_k: int = 3) -> dict:
    plan, context = hybrid_retrieve(case_dir, issue, top_k=top_k)
    gate = evaluate_evidence_gate(case_dir, context, plan)
    return {
        "query_plan": asdict(plan),
        "context": context,
        "evidence_gate": gate,
    }


def _load_manifest(case_dir: Path) -> dict:
    path = case_dir / "knowledge" / "manifest.json"
    if not path.exists():
        return {"entries": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _rank_manifest_entries(manifest: dict, issue_terms: set[str]) -> list[dict]:
    entries = [entry for entry in manifest.get("entries", []) if entry.get("status", "active") == "active"]

    def score(entry: dict) -> int:
        fields = [
            entry.get("title", ""),
            entry.get("source_type", ""),
            " ".join(entry.get("tags", [])),
            " ".join(entry.get("constraints", [])),
            " ".join(entry.get("linked_symbols", [])),
        ]
        entry_terms = set(tokenize("\n".join(fields)))
        return len(issue_terms & entry_terms)

    return sorted(entries, key=score, reverse=True)


def _boost_code_results(items: list[dict], plan: QueryPlan) -> list[dict]:
    candidate_symbols = set(plan.candidate_symbols)
    candidate_files = set(plan.candidate_files)
    boosted = []
    for item in items:
        score = float(item.get("score", 0.0))
        if item.get("symbol_name") in candidate_symbols:
            score += 0.35
        if item.get("file_path") in candidate_files:
            score += 0.15
        boosted.append({**item, "score": score})
    return boosted


def _merge_ranked(result_sets) -> list[dict]:
    merged: dict[tuple[str, str, str], dict] = {}
    for results in result_sets:
        for item in results:
            key = (
                str(item.get("source_type", "")),
                str(item.get("file_path", "")),
                str(item.get("symbol_name", "")),
            )
            current = merged.get(key)
            if current is None or float(item.get("score", 0.0)) > float(current.get("score", 0.0)):
                merged[key] = item
    return sorted(merged.values(), key=lambda item: float(item.get("score", 0.0)), reverse=True)


def _build_retry_actions(
    missing_docs: list[str],
    missing_symbols: list[str],
    missing_constraints: list[str],
    plan: QueryPlan,
) -> list[dict]:
    actions = []
    if missing_docs or missing_constraints:
        actions.append(
            {
                "channel": "knowledge",
                "reason": "missing document or constraint evidence",
                "queries": plan.issue_queries[:3],
            }
        )
    if missing_symbols:
        actions.append(
            {
                "channel": "code_ast",
                "reason": "missing target code symbol",
                "queries": [f"{symbol} {' '.join(plan.candidate_files)}".strip() for symbol in missing_symbols],
            }
        )
    return actions


def _split_linked_symbol(value: str) -> tuple[str, str]:
    if "::" not in value:
        return "", value
    file_path, symbol_name = value.split("::", 1)
    return file_path, symbol_name


def _append_unique(items: list[str], value: str) -> None:
    if value and value not in items:
        items.append(value)


def _dedupe(items: list[str]) -> list[str]:
    deduped = []
    for item in items:
        item = re.sub(r"\s+", " ", item).strip()
        _append_unique(deduped, item)
    return deduped


def _recall(hits, expected) -> float | None:
    if not expected:
        return None
    return round(len(hits) / len(expected), 4)
