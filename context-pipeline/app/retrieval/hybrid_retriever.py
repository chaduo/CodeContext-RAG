from __future__ import annotations

import re
from dataclasses import asdict
from pathlib import Path

from app.models.asset import KnowledgeAsset
from app.models.retrieve import RetrieveRequest, RetrieveResponse, RetrieveResult
from app.storage.repository import AssetRepository


GRAPH_RELATION_WEIGHTS = {
    "mentions": 0.55,
    "related_to": 0.5,
    "tested_by": 0.4,
    "fixed_by": 0.45,
    "implements": 0.4,
    "calls": 0.25,
    "imports": 0.15,
    "derived_from": 0.35,
}


def retrieve_assets(req: RetrieveRequest, db_path: Path | None = None) -> RetrieveResponse:
    repo = AssetRepository(db_path)
    rows = hybrid_search_assets(repo, req)
    return RetrieveResponse(
        results=[
            _to_result(asset, score, trace)
            for asset, score, trace in rows
        ]
    )


def hybrid_search_assets(
    repo: AssetRepository,
    req: RetrieveRequest,
) -> list[tuple[KnowledgeAsset, float, dict]]:
    """Hybrid retrieval: lexical scoring + symbol anchoring + graph expansion."""

    candidates = repo.list_assets(project_id=req.project_id, asset_types=req.asset_types)
    candidate_by_id = {asset.asset_id: asset for asset in candidates}
    scores: dict[str, float] = {}
    traces: dict[str, dict] = {}
    query_terms = set(_tokens(req.query))

    for asset in candidates:
        lexical = _lexical_score(req.query, query_terms, asset)
        if lexical <= 0:
            continue
        _add_score(scores, traces, asset.asset_id, lexical, "lexical")

    for asset in candidates:
        if asset.asset_type != "code_symbol":
            continue
        symbol_score = _symbol_anchor_score(query_terms, asset)
        if symbol_score <= 0:
            continue
        _add_score(scores, traces, asset.asset_id, symbol_score, "symbol_anchor")

    seed_ids = [
        asset_id
        for asset_id, _score in sorted(scores.items(), key=lambda item: item[1], reverse=True)[: max(req.top_k * 3, 12)]
    ]
    for seed_id in seed_ids:
        seed = candidate_by_id.get(seed_id) or repo.get_asset(seed_id)
        if not seed:
            continue
        _expand_graph(repo, req, seed, scores, traces, candidate_by_id)

    ranked: list[tuple[KnowledgeAsset, float, dict]] = []
    for asset_id, score in scores.items():
        asset = candidate_by_id.get(asset_id) or repo.get_asset(asset_id)
        if not asset:
            continue
        if req.asset_types and asset.asset_type not in req.asset_types:
            continue
        ranked.append((asset, score, traces.get(asset_id, {})))
    ranked.sort(key=lambda item: item[1], reverse=True)
    return _diversify(ranked, req.top_k)


def retrieve_assets_dict(payload: dict, db_path: Path | None = None) -> dict:
    req = RetrieveRequest(
        query=payload["query"],
        project_id=payload.get("project_id", "news-opinion-analysis"),
        top_k=int(payload.get("top_k", 5)),
        asset_types=payload.get("asset_types"),
    )
    return {"results": [asdict(item) for item in retrieve_assets(req, db_path).results]}


def _to_result(asset: KnowledgeAsset, score: float, trace: dict) -> RetrieveResult:
    metadata = asset.metadata()
    metadata["file_path"] = asset.file_path
    metadata["symbol_name"] = asset.symbol_name
    metadata["symbol_type"] = asset.symbol_type
    metadata["start_line"] = asset.start_line
    metadata["end_line"] = asset.end_line
    metadata["retrieval"] = {
        "strategy": "hybrid_lexical_symbol_graph",
        "channels": trace.get("channels", []),
        "graph_sources": trace.get("graph_sources", []),
        "score": round(score, 4),
    }
    return RetrieveResult(
        asset_id=asset.asset_id,
        title=asset.title,
        asset_type=asset.asset_type,
        content=asset.content,
        score=round(score, 4),
        source_path=asset.source_path,
        metadata=metadata,
    )


def _expand_graph(
    repo: AssetRepository,
    req: RetrieveRequest,
    seed: KnowledgeAsset,
    scores: dict[str, float],
    traces: dict[str, dict],
    candidate_by_id: dict[str, KnowledgeAsset],
) -> None:
    seed_score = scores.get(seed.asset_id, 0.1)
    relations = repo.list_relations(src_asset_id=seed.asset_id) + repo.list_relations(dst_asset_id=seed.asset_id)
    if seed.symbol_name:
        relations += repo.list_relations(dst_asset_id=seed.symbol_name)

    for relation in relations:
        related_id = relation.dst_asset_id if relation.src_asset_id == seed.asset_id else relation.src_asset_id
        related_asset = candidate_by_id.get(related_id) or repo.get_asset(related_id)
        if not related_asset and relation.dst_asset_id == (seed.symbol_name or ""):
            related_asset = repo.get_asset(relation.src_asset_id)
        if not related_asset:
            continue
        graph_score = seed_score * GRAPH_RELATION_WEIGHTS.get(relation.relation_type, 0.25)
        _add_score(
            scores,
            traces,
            related_asset.asset_id,
            graph_score,
            "graph",
            graph_source={
                "seed_asset_id": seed.asset_id,
                "relation_type": relation.relation_type,
                "evidence_source": relation.evidence_source,
            },
        )

    if seed.asset_type != "code_symbol":
        _expand_metadata_links(repo, req, seed, scores, traces)
    elif seed.symbol_name:
        for asset in repo.find_assets_linking_symbol(req.project_id, seed.symbol_name):
            _add_score(
                scores,
                traces,
                asset.asset_id,
                seed_score * 0.55,
                "graph_metadata",
                graph_source={
                    "seed_asset_id": seed.asset_id,
                    "relation_type": "metadata.related_symbols",
                    "evidence_source": seed.symbol_name,
                },
            )


def _expand_metadata_links(
    repo: AssetRepository,
    req: RetrieveRequest,
    seed: KnowledgeAsset,
    scores: dict[str, float],
    traces: dict[str, dict],
) -> None:
    seed_score = scores.get(seed.asset_id, 0.1)
    linked_symbol_names = set(seed.related_symbols)
    linked_files = set(seed.related_files)
    for linked in seed.extra.get("linked_code_assets", []):
        if linked.get("symbol_name"):
            linked_symbol_names.add(linked["symbol_name"])
        if linked.get("file_path"):
            linked_files.add(linked["file_path"])

    for symbol_name in linked_symbol_names:
        for symbol in repo.find_code_symbols(req.project_id, symbol_name=symbol_name):
            _add_score(
                scores,
                traces,
                symbol.asset_id,
                seed_score * 0.6,
                "graph_metadata",
                graph_source={
                    "seed_asset_id": seed.asset_id,
                    "relation_type": "metadata.related_symbols",
                    "evidence_source": symbol_name,
                },
            )

    for file_path in linked_files:
        for symbol in repo.find_code_symbols(req.project_id, file_path=file_path):
            _add_score(
                scores,
                traces,
                symbol.asset_id,
                seed_score * 0.4,
                "graph_metadata",
                graph_source={
                    "seed_asset_id": seed.asset_id,
                    "relation_type": "metadata.related_files",
                    "evidence_source": file_path,
                },
            )


def _add_score(
    scores: dict[str, float],
    traces: dict[str, dict],
    asset_id: str,
    value: float,
    channel: str,
    graph_source: dict | None = None,
) -> None:
    trace = traces.setdefault(asset_id, {"channels": [], "graph_sources": []})
    if channel in ("graph", "graph_metadata"):
        value = min(value, 0.75)
        if channel in trace["channels"]:
            value = min(value, 0.05)
    scores[asset_id] = scores.get(asset_id, 0.0) + value
    if channel not in trace["channels"]:
        trace["channels"].append(channel)
    if graph_source and graph_source not in trace["graph_sources"]:
        trace["graph_sources"].append(graph_source)


def _diversify(
    ranked: list[tuple[KnowledgeAsset, float, dict]],
    top_k: int,
) -> list[tuple[KnowledgeAsset, float, dict]]:
    if top_k <= 0:
        return []
    selected: list[tuple[KnowledgeAsset, float, dict]] = []
    selected_ids: set[str] = set()

    def add(item: tuple[KnowledgeAsset, float, dict]) -> bool:
        if item[0].asset_id in selected_ids:
            return False
        selected.append(item)
        selected_ids.add(item[0].asset_id)
        return len(selected) >= top_k

    if ranked:
        add(ranked[0])

    # Mini Claude Code needs both edit targets and prior decisions. Keep a
    # small evidence mix near the top instead of letting one high-scoring type
    # crowd out issue/experiment/harness context.
    for preferred_type in ("issue", "experiment", "harness_report", "codegraph_trace"):
        for item in ranked:
            if item[0].asset_type == preferred_type:
                if add(item):
                    return selected
                break

    soft_caps = {
        "code_symbol": 2,
        "harness_report": 2,
        "codegraph_trace": 2,
        "issue": 2,
        "experiment": 2,
    }
    counts: dict[str, int] = {}
    for item in selected:
        counts[item[0].asset_type] = counts.get(item[0].asset_type, 0) + 1
    for item in ranked:
        asset = item[0]
        if asset.asset_id in selected_ids:
            continue
        cap = soft_caps.get(asset.asset_type, 2)
        if counts.get(asset.asset_type, 0) >= cap:
            continue
        selected.append(item)
        selected_ids.add(asset.asset_id)
        counts[asset.asset_type] = counts.get(asset.asset_type, 0) + 1
        if len(selected) >= top_k:
            return selected
    for item in ranked:
        if item[0].asset_id in selected_ids:
            continue
        selected.append(item)
        if len(selected) >= top_k:
            break
    return selected


def _lexical_score(query: str, query_terms: set[str], asset: KnowledgeAsset) -> float:
    if not query_terms:
        return 0.0
    text = "\n".join(
        [
            asset.title,
            asset.content,
            asset.source_path,
            asset.file_path or "",
            asset.symbol_name or "",
            " ".join(asset.related_symbols),
            " ".join(asset.related_files),
        ]
    )
    terms = _tokens(text)
    if not terms:
        return 0.0
    unique_terms = set(terms)
    overlap = query_terms & unique_terms
    if not overlap:
        return 0.0
    score = len(overlap) / max(len(query_terms), 1)
    phrase_bonus = 0.25 if query.lower() in text.lower() else 0.0
    type_bonus = 0.1 if asset.asset_type in ("issue", "experiment", "harness_report") else 0.0
    return score + phrase_bonus + type_bonus


def _symbol_anchor_score(query_terms: set[str], asset: KnowledgeAsset) -> float:
    symbol_terms = set(_tokens(" ".join([asset.symbol_name or "", asset.file_path or "", asset.title])))
    if not symbol_terms:
        return 0.0
    overlap = query_terms & symbol_terms
    if not overlap:
        return 0.0
    return 0.35 + (len(overlap) / max(len(symbol_terms), 1))


def _tokens(text: str) -> list[str]:
    raw = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]+", text.lower())
    tokens: list[str] = []
    for token in raw:
        token = _normalize_token(token)
        tokens.append(token)
        if "_" in token:
            tokens.extend(_normalize_token(part) for part in token.split("_") if part)
    return [token for token in tokens if token]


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
