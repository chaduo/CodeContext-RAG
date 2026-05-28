from __future__ import annotations

import json
import logging
from pathlib import Path

from app.ingest.common import iter_included_files, sha256_text, stable_asset_id
from app.models.asset import KnowledgeAsset
from app.models.relation import Relation
from app.models.source import PipelineConfig, SourceConfig, load_sources_config
from app.storage.repository import AssetRepository


def ingest_harness_reports(config_path: Path, repo: AssetRepository | None = None) -> dict:
    config = load_sources_config(config_path)
    repository = repo or AssetRepository()
    summary = {"seen": 0, "changed": 0, "archived": 0, "errors": 0, "relations": 0}
    for source in config.sources:
        if source.source_type != "harness_report":
            continue
        result = ingest_source(config, source, repository, config_path.parent)
        for key, value in result.items():
            summary[key] += value
    return summary


def ingest_source(
    config: PipelineConfig,
    source: SourceConfig,
    repo: AssetRepository,
    base_dir: Path,
) -> dict:
    root = (base_dir / source.path).resolve()
    seen_asset_ids: set[str] = set()
    summary = {"seen": 0, "changed": 0, "archived": 0, "errors": 0, "relations": 0}
    if not root.exists():
        logging.warning("harness report source does not exist: %s", root)
        return summary

    for path in iter_included_files(root, source.include, source.exclude):
        if path.suffix.lower() != ".json":
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
            reports = _extract_reports(payload)
            if not reports:
                reports = [_normalize_report(path.stem, payload)]
            for index, report in enumerate(reports):
                content = _render_report(report)
                rel = path.relative_to(root).as_posix()
                asset_id = stable_asset_id(source.source_id, rel, str(index))
                asset = KnowledgeAsset(
                    asset_id=asset_id,
                    project_id=config.project_id,
                    kb_id=config.kb_id,
                    asset_type="harness_report",
                    title=f"Harness Report: {report.get('case_id') or path.stem}",
                    content=content,
                    source_path=rel,
                    source_type=source.source_id,
                    doc_version="v1",
                    content_hash=sha256_text(content),
                    related_files=list(report.get("related_files", [])),
                    related_symbols=list(report.get("related_symbols", [])),
                    related_tests=list(report.get("tests", [])),
                    tags=["harness", str(report.get("mode", ""))],
                    extra=report,
                )
                seen_asset_ids.add(asset_id)
                summary["seen"] += 1
                if repo.upsert_asset(asset):
                    summary["changed"] += 1
                for symbol in asset.related_symbols:
                    repo.insert_relation(Relation(asset_id, "related_to", symbol, rel))
                    summary["relations"] += 1
        except Exception:
            logging.exception("failed to ingest harness report: %s", path)
            summary["errors"] += 1

    summary["archived"] += repo.archive_missing_assets(source.source_id, seen_asset_ids)
    repo.update_source_state(source.source_id, source.source_type, str(root), status="active")
    return summary


def _extract_reports(payload: dict) -> list[dict]:
    rows = payload.get("results")
    if isinstance(rows, list):
        return [_normalize_report(str(i), row) for i, row in enumerate(rows) if isinstance(row, dict)]
    return []


def _normalize_report(case_id: str, payload: dict) -> dict:
    context = payload.get("context") or []
    related_files = sorted({item.get("file_path") for item in context if isinstance(item, dict) and item.get("file_path")})
    related_symbols = sorted({item.get("symbol_name") for item in context if isinstance(item, dict) and item.get("symbol_name")})
    return {
        "case_id": payload.get("case") or payload.get("case_id") or case_id,
        "task": payload.get("task") or payload.get("question") or "",
        "mode": payload.get("mode", ""),
        "patch_apply": payload.get("patch_generated"),
        "ast_guard": payload.get("guard_reason") or payload.get("ast_guard"),
        "pytest": "passed" if payload.get("tests_ok") else "failed",
        "failure_reason": payload.get("failure_reason") or payload.get("test_output", "")[:500],
        "related_files": related_files or payload.get("related_files", []),
        "related_symbols": related_symbols or payload.get("related_symbols", []),
        "tests": payload.get("tests", []),
    }


def _render_report(report: dict) -> str:
    lines = [
        f"# Harness Report: {report.get('case_id', '')}",
        "",
        "## Task",
        str(report.get("task") or "(not recorded)"),
        "",
        "## Result",
        f"- Mode: {report.get('mode', '')}",
        f"- Patch Apply: {report.get('patch_apply')}",
        f"- AST Guard: {report.get('ast_guard')}",
        f"- Pytest: {report.get('pytest')}",
        "",
        "## Failure Reason",
        str(report.get("failure_reason") or ""),
        "",
        "## Related Files",
        *[f"- {item}" for item in report.get("related_files", [])],
        "",
        "## Related Symbols",
        *[f"- {item}" for item in report.get("related_symbols", [])],
        "",
        "## Related Tests",
        *[f"- {item}" for item in report.get("tests", [])],
    ]
    return "\n".join(lines).strip() + "\n"
