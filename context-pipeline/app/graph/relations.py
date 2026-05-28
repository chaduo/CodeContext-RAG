from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.asset import KnowledgeAsset
from app.models.relation import Relation
from app.storage.repository import AssetRepository


EXPERIENCE_ASSET_TYPES = {
    "paper",
    "paper_note",
    "readme",
    "experiment",
    "issue",
    "meeting_note",
    "harness_report",
    "runbook",
}

STOPWORDS = {
    "a",
    "an",
    "and",
    "by",
    "class",
    "def",
    "do",
    "file",
    "for",
    "from",
    "get",
    "in",
    "is",
    "it",
    "not",
    "of",
    "on",
    "or",
    "py",
    "return",
    "set",
    "should",
    "test",
    "the",
    "to",
    "use",
    "with",
}


@dataclass(frozen=True)
class CodeMention:
    asset: KnowledgeAsset
    score: float
    reason: str


def link_experience_assets(
    repo: AssetRepository | None = None,
    project_id: str = "news-opinion-analysis",
    max_links_per_asset: int = 8,
) -> dict:
    """Link docs/reports to code symbols using lightweight rules.

    This is the first version of "experience asset anchoring": it does not try
    to infer deep semantics. It turns explicit file mentions, exact symbol
    mentions, and strong identifier-token overlap into metadata + relations.
    """

    repository = repo or AssetRepository()
    symbols = repository.list_assets(
        project_id=project_id,
        asset_types=["code_symbol"],
    )
    experiences = [
        asset
        for asset in repository.list_assets(project_id=project_id)
        if asset.asset_type in EXPERIENCE_ASSET_TYPES
    ]
    summary = {
        "experience_assets": len(experiences),
        "code_symbols": len(symbols),
        "linked_assets": 0,
        "relations": 0,
    }

    for asset in experiences:
        mentions = find_code_mentions(asset, symbols, max_links=max_links_per_asset)
        if not mentions:
            continue

        related_files = list(asset.related_files)
        related_symbols = list(asset.related_symbols)
        linked_code_assets = list(asset.extra.get("linked_code_assets", []))
        changed = False

        for mention in mentions:
            symbol = mention.asset
            if symbol.file_path and symbol.file_path not in related_files:
                related_files.append(symbol.file_path)
                changed = True
            if symbol.symbol_name and symbol.symbol_name not in related_symbols:
                related_symbols.append(symbol.symbol_name)
                changed = True
            link_record = {
                "asset_id": symbol.asset_id,
                "file_path": symbol.file_path,
                "symbol_name": symbol.symbol_name,
                "symbol_type": symbol.symbol_type,
                "score": round(mention.score, 4),
                "reason": mention.reason,
            }
            if link_record not in linked_code_assets:
                linked_code_assets.append(link_record)
                changed = True
            repository.insert_relation(
                Relation(
                    src_asset_id=asset.asset_id,
                    relation_type="mentions",
                    dst_asset_id=symbol.asset_id,
                    evidence_source=mention.reason,
                )
            )
            summary["relations"] += 1

        if changed:
            asset.related_files = related_files
            asset.related_symbols = related_symbols
            asset.tags = _append_unique(asset.tags, "linked_code")
            asset.extra["linked_code_assets"] = linked_code_assets
            if repository.upsert_asset(asset):
                summary["linked_assets"] += 1

    return summary


def find_code_mentions(
    asset: KnowledgeAsset,
    code_symbols: list[KnowledgeAsset],
    max_links: int = 8,
) -> list[CodeMention]:
    haystack = _normalize_text("\n".join([asset.title, asset.content, asset.source_path]))
    doc_tokens = set(_tokens(haystack))
    mentions: list[CodeMention] = []

    for symbol in code_symbols:
        score = 0.0
        reasons: list[str] = []

        file_path = (symbol.file_path or symbol.source_path or "").lower()
        file_name = file_path.rsplit("/", 1)[-1]
        if file_path and file_path in haystack:
            score += 1.0
            reasons.append(f"file:{file_path}")
        elif file_name and file_name in haystack:
            score += 0.8
            reasons.append(f"file:{file_name}")

        symbol_name = (symbol.symbol_name or "").lower()
        if symbol_name and symbol_name in haystack:
            score += 1.0
            reasons.append(f"symbol:{symbol_name}")

        symbol_tokens = set(_identifier_tokens(symbol.symbol_name or ""))
        if symbol_tokens:
            overlap = len(symbol_tokens & doc_tokens) / len(symbol_tokens)
            if overlap >= 0.5 and len(symbol_tokens & doc_tokens) >= 2:
                score += overlap
                reasons.append(
                    "symbol_tokens:" + ",".join(sorted(symbol_tokens & doc_tokens))
                )

        if score > 0:
            mentions.append(
                CodeMention(
                    asset=symbol,
                    score=score,
                    reason=";".join(reasons),
                )
            )

    mentions.sort(key=lambda item: item.score, reverse=True)
    return mentions[:max_links]


def _append_unique(items: list[str], value: str) -> list[str]:
    return items if value in items else [*items, value]


def _identifier_tokens(value: str) -> list[str]:
    return [
        token
        for token in _tokens(value.replace("_", " "))
        if token not in STOPWORDS and len(token) > 1
    ]


def _tokens(text: str) -> list[str]:
    raw = re.findall(r"[A-Za-z][A-Za-z0-9]*|[\u4e00-\u9fff]+", text.lower())
    tokens: list[str] = []
    for token in raw:
        token = _normalize_token(token)
        if token and token not in STOPWORDS:
            tokens.append(token)
    return tokens


def _normalize_text(text: str) -> str:
    return text.replace("\\", "/").lower()


def _normalize_token(token: str) -> str:
    if token == "builder":
        return "build"
    if token.endswith("builder") and len(token) > 7:
        return token[:-3]
    if token.endswith("ing") and len(token) > 5:
        return token[:-3]
    if token.endswith("ed") and len(token) > 4:
        return token[:-2]
    if token.endswith("s") and len(token) > 4:
        return token[:-1]
    return token
