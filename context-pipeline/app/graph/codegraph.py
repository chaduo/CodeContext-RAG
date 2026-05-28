from __future__ import annotations

from dataclasses import asdict

from app.models.asset import KnowledgeAsset
from app.models.relation import Relation
from app.storage.repository import AssetRepository


def relation_edges_to_adjacency(relations: list[Relation]) -> dict[str, list[str]]:
    graph: dict[str, list[str]] = {}
    for relation in relations:
        graph.setdefault(relation.src_asset_id, []).append(relation.dst_asset_id)
    return graph


def trace_code_decision(
    target: str,
    project_id: str = "news-opinion-analysis",
    repo: AssetRepository | None = None,
    max_items: int = 8,
) -> dict:
    """Trace why a code symbol may matter through relations and metadata.

    This is a lightweight graph query over SQLite relations. It supports the
    most useful Agent question: "before editing this symbol, what historical
    issue/experiment/report explains it?"
    """

    repository = repo or AssetRepository()
    targets = _find_target_symbols(repository, project_id, target)
    historical_assets: list[KnowledgeAsset] = []
    callers: list[dict] = []
    callees: list[dict] = []
    edges: list[dict] = []

    for symbol in targets:
        inbound = repository.list_relations(dst_asset_id=symbol.asset_id)
        inbound += repository.list_relations(dst_asset_id=symbol.symbol_name or "")
        outbound = repository.list_relations(src_asset_id=symbol.asset_id)
        for relation in inbound + outbound:
            edges.append(asdict(relation))

        for relation in inbound:
            src_asset = repository.get_asset(relation.src_asset_id)
            if src_asset and src_asset.asset_type != "code_symbol":
                historical_assets.append(src_asset)
            elif src_asset and src_asset.asset_type == "code_symbol":
                callers.append(_asset_brief(src_asset, relation.evidence_source))

        for asset in repository.find_assets_linking_symbol(project_id, symbol.symbol_name or ""):
            historical_assets.append(asset)

        for relation in outbound:
            if relation.relation_type == "calls":
                resolved = repository.find_code_symbols(project_id, symbol_name=relation.dst_asset_id)
                if resolved:
                    callees.extend(_asset_brief(item, relation.evidence_source) for item in resolved)
                else:
                    callees.append(
                        {
                            "symbol_name": relation.dst_asset_id,
                            "relation_type": "calls",
                            "evidence_source": relation.evidence_source,
                        }
                    )
            elif relation.relation_type == "imports":
                callees.append(
                    {
                        "symbol_name": relation.dst_asset_id,
                        "relation_type": "imports",
                        "evidence_source": relation.evidence_source,
                    }
                )

        if symbol.symbol_name:
            for relation in repository.list_relations(dst_asset_id=symbol.symbol_name, relation_types=["calls"]):
                src_asset = repository.get_asset(relation.src_asset_id)
                if src_asset:
                    callers.append(_asset_brief(src_asset, relation.evidence_source))

    historical_assets = _sort_historical_assets(_dedupe_assets(historical_assets))[:max_items]
    return {
        "target": target,
        "target_symbols": [_asset_detail(asset) for asset in targets[:max_items]],
        "historical_decisions": [_asset_detail(asset) for asset in historical_assets],
        "related_issues": [
            _asset_detail(asset)
            for asset in historical_assets
            if asset.asset_type == "issue"
        ],
        "related_experiments": [
            _asset_detail(asset)
            for asset in historical_assets
            if asset.asset_type == "experiment"
        ],
        "related_harness_reports": [
            _asset_detail(asset)
            for asset in historical_assets
            if asset.asset_type == "harness_report"
        ],
        "callers": _dedupe_dicts(callers)[:max_items],
        "callees": _dedupe_dicts(callees)[:max_items],
        "edges": _dedupe_dicts(edges)[: max_items * 3],
    }


def search_historical_decisions(
    target_function: str,
    project_id: str = "news-opinion-analysis",
    repo: AssetRepository | None = None,
    max_items: int = 8,
) -> dict:
    trace = trace_code_decision(target_function, project_id, repo, max_items)
    return {
        "target_function": target_function,
        "decisions": trace["historical_decisions"],
        "related_issues": trace["related_issues"],
        "related_experiments": trace["related_experiments"],
        "related_harness_reports": trace["related_harness_reports"],
        "edges": trace["edges"],
    }


def get_experiment_logs_for_module(
    module_name: str,
    project_id: str = "news-opinion-analysis",
    repo: AssetRepository | None = None,
    max_items: int = 8,
) -> dict:
    repository = repo or AssetRepository()
    experiments = repository.list_assets(project_id=project_id, asset_types=["experiment"])
    module_key = module_name.replace("\\", "/").lower()
    matched: list[KnowledgeAsset] = []
    for asset in experiments:
        text = "\n".join([asset.title, asset.content, asset.source_path]).replace("\\", "/").lower()
        related_files = [item.lower() for item in asset.related_files]
        if module_key in text or module_key in related_files:
            matched.append(asset)
            continue
        for linked in asset.extra.get("linked_code_assets", []):
            if module_key in (linked.get("file_path") or "").lower():
                matched.append(asset)
                break
    return {
        "module_name": module_name,
        "experiments": [_asset_detail(asset) for asset in _dedupe_assets(matched)[:max_items]],
    }


def _find_target_symbols(
    repository: AssetRepository,
    project_id: str,
    target: str,
) -> list[KnowledgeAsset]:
    target_norm = target.replace("\\", "/").lower()
    symbols = repository.list_assets(project_id=project_id, asset_types=["code_symbol"])
    exact = [
        symbol
        for symbol in symbols
        if target == symbol.asset_id
        or target == (symbol.symbol_name or "")
        or target == (symbol.file_path or "")
        or target == symbol.title
    ]
    if exact:
        return exact
    return [
        symbol
        for symbol in symbols
        if target_norm in (symbol.title or "").lower()
        or target_norm in (symbol.symbol_name or "").lower()
        or target_norm in (symbol.file_path or "").replace("\\", "/").lower()
    ]


def _asset_brief(asset: KnowledgeAsset, evidence_source: str | None = None) -> dict:
    return {
        "asset_id": asset.asset_id,
        "title": asset.title,
        "asset_type": asset.asset_type,
        "source_path": asset.source_path,
        "file_path": asset.file_path,
        "symbol_name": asset.symbol_name,
        "symbol_type": asset.symbol_type,
        "evidence_source": evidence_source,
    }


def _asset_detail(asset: KnowledgeAsset) -> dict:
    data = _asset_brief(asset)
    data["content"] = asset.content
    data["metadata"] = asset.metadata()
    return data


def _dedupe_assets(assets: list[KnowledgeAsset]) -> list[KnowledgeAsset]:
    seen: set[str] = set()
    result: list[KnowledgeAsset] = []
    for asset in assets:
        if asset.asset_id in seen:
            continue
        seen.add(asset.asset_id)
        result.append(asset)
    return result


def _sort_historical_assets(assets: list[KnowledgeAsset]) -> list[KnowledgeAsset]:
    priority = {
        "issue": 0,
        "experiment": 1,
        "paper_note": 2,
        "meeting_note": 3,
        "runbook": 4,
        "harness_report": 5,
    }
    return sorted(assets, key=lambda asset: (priority.get(asset.asset_type, 9), asset.title))


def _dedupe_dicts(items: list[dict]) -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []
    for item in items:
        key = repr(sorted(item.items()))
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result
