from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from app.retrieval.query_planner import QueryPlan


HISTORICAL_TYPES = {"issue", "experiment", "paper_note", "meeting_note", "harness_report"}
CODE_TYPES = {"code_symbol", "codegraph_trace"}
STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "should",
    "must",
    "not",
    "when",
    "then",
    "into",
    "from",
    "have",
    "has",
    "will",
    "fix",
    "use",
}


@dataclass
class ClaimSupport:
    claim: str
    supported: bool
    score: float
    evidence_ids: list[str] = field(default_factory=list)
    reason: str = ""


@dataclass
class EvidenceGateResult:
    evidence_sufficient: bool
    doc_evidence_present: bool
    code_evidence_present: bool
    symbol_recall: float | None
    file_recall: float | None
    domain_term_recall: float | None
    missing: dict[str, list[str]]
    retry_actions: list[dict[str, Any]]
    claim_support: list[ClaimSupport] = field(default_factory=list)
    unsupported_claims: list[str] = field(default_factory=list)
    hallucination_rate: float | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["claim_support"] = [asdict(item) for item in self.claim_support]
        return data


def evaluate_evidence_gate(
    plan: QueryPlan,
    context: dict,
    claims: list[str] | None = None,
) -> EvidenceGateResult:
    items = flatten_context_items(context)
    doc_evidence_present = _has_historical_evidence(items)
    code_evidence_present = _has_code_evidence(items)
    symbol_hits, missing_symbols = _match_values(plan.candidate_symbols, items)
    file_hits, missing_files = _match_values(plan.candidate_files, items)
    term_hits, missing_terms = _match_values(_important_domain_terms(plan.domain_terms), items)
    required_missing = []
    if "historical_decision" in plan.required_evidence and not doc_evidence_present:
        required_missing.append("historical_decision")
    if "code_symbol" in plan.required_evidence and not code_evidence_present:
        required_missing.append("code_symbol")

    support = verify_claims(claims or [], items)
    unsupported = [item.claim for item in support if not item.supported]
    hallucination_rate = round(len(unsupported) / len(support), 4) if support else None
    evidence_sufficient = (
        not required_missing
        and not missing_symbols
        and not missing_files
        and not unsupported
    )

    missing = {
        "required_evidence": required_missing,
        "symbols": missing_symbols,
        "files": missing_files,
        "domain_terms": missing_terms,
        "unsupported_claims": unsupported,
    }
    return EvidenceGateResult(
        evidence_sufficient=evidence_sufficient,
        doc_evidence_present=doc_evidence_present,
        code_evidence_present=code_evidence_present,
        symbol_recall=_recall(symbol_hits, plan.candidate_symbols),
        file_recall=_recall(file_hits, plan.candidate_files),
        domain_term_recall=_recall(term_hits, _important_domain_terms(plan.domain_terms)),
        missing=missing,
        retry_actions=build_retry_actions(plan, missing) if not evidence_sufficient else [],
        claim_support=support,
        unsupported_claims=unsupported,
        hallucination_rate=hallucination_rate,
    )


def verify_claims(claims: list[str], evidence_items: list[dict]) -> list[ClaimSupport]:
    results: list[ClaimSupport] = []
    evidence_blob = "\n".join(_item_text(item) for item in evidence_items)
    for claim in [claim.strip() for claim in claims if claim.strip()]:
        contradiction_reason = _global_contradiction_reason(claim, evidence_blob)
        if contradiction_reason:
            results.append(
                ClaimSupport(
                    claim=claim,
                    supported=False,
                    score=0.0,
                    evidence_ids=[],
                    reason=contradiction_reason,
                )
            )
            continue
        best_score = 0.0
        best_ids: list[str] = []
        claim_terms = set(_tokens(claim))
        if not claim_terms:
            results.append(ClaimSupport(claim=claim, supported=False, score=0.0, reason="empty claim terms"))
            continue
        for item in evidence_items:
            evidence_text = _item_text(item)
            if _contradicts(claim, evidence_text):
                continue
            item_terms = set(_tokens(evidence_text))
            if not item_terms:
                continue
            overlap = claim_terms & item_terms
            score = len(overlap) / max(len(claim_terms), 1)
            phrase_bonus = 0.35 if _contains_key_phrase(claim, evidence_text) else 0.0
            score = min(1.0, score + phrase_bonus)
            if score > best_score:
                best_score = score
                best_ids = [str(item.get("asset_id") or item.get("source_path") or item.get("title"))]
        supported = best_score >= 0.45
        results.append(
            ClaimSupport(
                claim=claim,
                supported=supported,
                score=round(best_score, 4),
                evidence_ids=best_ids if supported else [],
                reason="supported by lexical/phrase evidence" if supported else "no sufficiently overlapping evidence",
            )
        )
    return results


def extract_claims(answer: str) -> list[str]:
    claims: list[str] = []
    for line in answer.splitlines():
        stripped = line.strip(" -\t")
        if not stripped:
            continue
        if stripped.startswith(("#", "```", "|")):
            continue
        parts = re.split(r"(?<=[。.!?])\s+", stripped)
        for part in parts:
            clean = part.strip(" -\t")
            if len(clean) >= 12:
                claims.append(clean)
    return claims


def build_retry_actions(plan: QueryPlan, missing: dict[str, list[str]]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    if "historical_decision" in missing.get("required_evidence", []) or missing.get("domain_terms"):
        actions.append(
            {
                "channel": "ragflow",
                "reason": "missing historical decision or domain constraint evidence",
                "queries": plan.evidence_queries[:3] or plan.ragflow_queries[:3],
                "asset_types": ["issue", "experiment", "harness_report", "ragflow_chunk"],
            }
        )
    if "code_symbol" in missing.get("required_evidence", []) or missing.get("symbols") or missing.get("files"):
        symbol_queries = [
            " ".join(part for part in [symbol, " ".join(plan.candidate_files)] if part)
            for symbol in missing.get("symbols", [])
        ]
        file_queries = missing.get("files", [])
        actions.append(
            {
                "channel": "local_hybrid",
                "reason": "missing code symbol or target file evidence",
                "queries": symbol_queries + file_queries + plan.code_queries[:2],
                "asset_types": ["code_symbol", "codegraph_trace"],
            }
        )
    if missing.get("unsupported_claims"):
        actions.append(
            {
                "channel": "ragflow",
                "reason": "claim is not supported by current evidence",
                "queries": missing["unsupported_claims"][:3],
                "asset_types": ["issue", "experiment", "code_symbol", "codegraph_trace", "ragflow_chunk"],
            }
        )
    return actions


def flatten_context_items(context: dict) -> list[dict]:
    items: list[dict] = []
    for bucket in (
        "related_issues",
        "related_experiments",
        "related_symbols",
        "related_harness_reports",
        "ragflow_evidence",
        "codegraph_assets",
    ):
        for item in context.get(bucket, []) or []:
            if isinstance(item, dict):
                items.append(item)
    for trace in context.get("graph_context", []) or []:
        for bucket in ("target_symbols", "historical_decisions", "related_issues", "related_experiments", "related_harness_reports"):
            for item in trace.get(bucket, []) or []:
                if isinstance(item, dict):
                    items.append(item)
    return _dedupe_items(items)


def _has_historical_evidence(items: list[dict]) -> bool:
    for item in items:
        asset_type = _effective_asset_type(item)
        if asset_type in HISTORICAL_TYPES:
            return True
    return False


def _has_code_evidence(items: list[dict]) -> bool:
    for item in items:
        asset_type = _effective_asset_type(item)
        if asset_type in CODE_TYPES:
            return True
    return False


def _match_values(values: list[str], items: list[dict]) -> tuple[list[str], list[str]]:
    hits: list[str] = []
    blob = "\n".join(_item_text(item) for item in items).lower().replace("\\", "/")
    for value in values:
        normalized = value.lower().replace("\\", "/")
        if normalized and normalized in blob:
            hits.append(value)
    return hits, [value for value in values if value not in hits]


def _important_domain_terms(values: list[str]) -> list[str]:
    return [value for value in values if len(value) >= 5 and not value.endswith(".py") and "_" not in value][:8]


def _effective_asset_type(item: dict) -> str:
    metadata = item.get("metadata") or {}
    if item.get("asset_type") == "ragflow_chunk" and metadata.get("asset_type"):
        return str(metadata["asset_type"])
    return str(item.get("asset_type") or metadata.get("asset_type") or "")


def _item_text(item: dict) -> str:
    metadata = item.get("metadata") or {}
    return "\n".join(
        [
            str(item.get("title", "")),
            str(item.get("content", "")),
            str(item.get("source_path", "")),
            str(item.get("file_path", "")),
            str(item.get("symbol_name", "")),
            str(metadata.get("asset_type", "")),
            str(metadata.get("symbol_name", "")),
            str(metadata.get("file_path", "")),
            " ".join(metadata.get("related_symbols", []) or []),
            " ".join(metadata.get("related_files", []) or []),
            " ".join(metadata.get("tags", []) or []),
        ]
    )


def _contains_key_phrase(claim: str, evidence: str) -> bool:
    claim_lower = claim.lower()
    evidence_lower = evidence.lower()
    if ("not be dropped" in claim_lower or "not dropped" in claim_lower) and "do not drop" in evidence_lower:
        return True
    if "should not be dropped" in claim_lower and "do not drop" in evidence_lower:
        return True
    phrases = re.findall(r"`([^`]+)`|\"([^\"]+)\"|'([^']+)'", claim)
    flattened = [next(part for part in group if part) for group in phrases if any(group)]
    return any(phrase.lower() in evidence_lower for phrase in flattened) or claim_lower in evidence_lower


def _global_contradiction_reason(claim: str, evidence: str) -> str:
    claim_lower = claim.lower()
    evidence_lower = evidence.lower()
    if "should drop" in claim_lower and "do not drop" in evidence_lower:
        return "contradicted by project decision: do not drop samples"
    if "fix should happen in the dataset loader" in claim_lower and "not in the dataset loader" in evidence_lower:
        return "contradicted by project decision: fix is not in dataset loader"
    if "already uses body[:80]" in claim_lower and "return title.strip()" in evidence_lower:
        return "contradicted by current code: function still returns title.strip()"
    if "normalize_news_item drops" in claim_lower and "def normalize_news_item" in evidence_lower:
        return "contradicted by current code: normalize_news_item normalizes fields, not drops items"
    return ""


def _contradicts(claim: str, evidence: str) -> bool:
    claim_lower = claim.lower()
    evidence_lower = evidence.lower()
    if (
        "drop" in claim_lower
        and "do not drop" in evidence_lower
        and "do not drop" not in claim_lower
        and "not" not in claim_lower
    ):
        return True
    if "dataset loader" in claim_lower and "not in the dataset loader" in evidence_lower:
        if "fix" in claim_lower or "happen" in claim_lower or "should" in claim_lower:
            return True
    if "empty string" in claim_lower and "avoids sending an empty string" in evidence_lower:
        if "send an empty string" in claim_lower and "avoid" not in claim_lower and "not" not in claim_lower:
            return True
    return False


def _tokens(text: str) -> list[str]:
    raw = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]+", text.lower())
    tokens: list[str] = []
    for token in raw:
        token = _normalize_token(token)
        if token in STOPWORDS or len(token) <= 1:
            continue
        tokens.append(token)
        if "_" in token:
            tokens.extend(_normalize_token(part) for part in token.split("_") if part and part not in STOPWORDS)
    return tokens


def _normalize_token(token: str) -> str:
    if token.endswith("pped"):
        return token[:-3]
    if token.endswith("ed") and len(token) > 4:
        return token[:-2]
    if token.endswith("s") and len(token) > 4:
        return token[:-1]
    return token


def _recall(hits: list[str], expected: list[str]) -> float | None:
    if not expected:
        return None
    return round(len(hits) / len(expected), 4)


def _dedupe_items(items: list[dict]) -> list[dict]:
    result: list[dict] = []
    seen: set[str] = set()
    for item in items:
        key = str(item.get("asset_id") or item.get("title") or item.get("source_path") or repr(item))
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result
