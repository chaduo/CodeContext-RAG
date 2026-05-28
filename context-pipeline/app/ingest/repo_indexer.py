from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from app.ingest.common import iter_included_files, sha256_text, stable_asset_id
from app.models.asset import KnowledgeAsset
from app.models.relation import Relation
from app.models.source import PipelineConfig, SourceConfig, load_sources_config
from app.parsing.ast_symbol_parser import parse_python_symbols
from app.storage.repository import AssetRepository


def ingest_repo_symbols(config_path: Path, repo: AssetRepository | None = None) -> dict:
    config = load_sources_config(config_path)
    repository = repo or AssetRepository()
    summary = {"seen": 0, "changed": 0, "archived": 0, "errors": 0, "relations": 0}
    for source in config.sources:
        if source.source_type != "local_git_repo":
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
    commit_hash = _git_commit(root)
    seen_asset_ids: set[str] = set()
    summary = {"seen": 0, "changed": 0, "archived": 0, "errors": 0, "relations": 0}
    if not root.exists():
        logging.warning("repo source does not exist: %s", root)
        return summary

    for path in iter_included_files(root, source.include, source.exclude):
        if path.suffix.lower() != ".py":
            continue
        try:
            code = path.read_text(encoding="utf-8", errors="ignore")
            rel = path.relative_to(root).as_posix()
            for symbol in parse_python_symbols(rel, code):
                asset_id = stable_asset_id(source.source_id, rel, symbol.symbol_name)
                content_hash = sha256_text(symbol.content)
                asset = KnowledgeAsset(
                    asset_id=asset_id,
                    project_id=config.project_id,
                    kb_id=config.kb_id,
                    asset_type="code_symbol",
                    title=f"{rel}::{symbol.symbol_name}",
                    content=symbol.content,
                    source_path=rel,
                    source_type=source.source_id,
                    doc_version=commit_hash or "working-tree",
                    content_hash=content_hash,
                    file_path=rel,
                    symbol_name=symbol.symbol_name,
                    symbol_type=symbol.symbol_type,
                    start_line=symbol.start_line,
                    end_line=symbol.end_line,
                    commit_hash=commit_hash,
                    related_files=[rel],
                    tags=["code", symbol.symbol_type],
                    extra={"calls": symbol.calls, "imports": symbol.imports},
                )
                seen_asset_ids.add(asset_id)
                summary["seen"] += 1
                if repo.upsert_asset(asset):
                    summary["changed"] += 1
                for call in symbol.calls:
                    repo.insert_relation(Relation(asset_id, "calls", call, rel))
                    summary["relations"] += 1
                for imp in symbol.imports:
                    repo.insert_relation(Relation(asset_id, "imports", imp, rel))
                    summary["relations"] += 1
        except Exception:
            logging.exception("failed to index repo file: %s", path)
            summary["errors"] += 1

    summary["archived"] += repo.archive_missing_assets(source.source_id, seen_asset_ids)
    repo.update_source_state(source.source_id, source.source_type, str(root), last_commit_hash=commit_hash)
    return summary


def _git_commit(root: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
            capture_output=True,
            timeout=5,
        )
    except Exception:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()

