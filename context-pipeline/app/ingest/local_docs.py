from __future__ import annotations

import logging
from pathlib import Path

from app.ingest.common import iter_included_files, sha256_text, stable_asset_id
from app.models.asset import KnowledgeAsset
from app.models.source import PipelineConfig, SourceConfig, load_sources_config
from app.parsing.markdown_parser import infer_asset_type, tags_from_path, title_from_markdown
from app.parsing.pdf_parser import parse_pdf_to_text
from app.storage.repository import AssetRepository


SUPPORTED_SUFFIXES = {".md", ".txt", ".pdf"}


def ingest_local_docs(
    config_path: Path,
    repo: AssetRepository | None = None,
) -> dict:
    config = load_sources_config(config_path)
    repository = repo or AssetRepository()
    summary = {"seen": 0, "changed": 0, "archived": 0, "errors": 0}
    for source in config.sources:
        if source.source_type != "local_folder":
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
    summary = {"seen": 0, "changed": 0, "archived": 0, "errors": 0}
    if not root.exists():
        logging.warning("local docs source does not exist: %s", root)
        return summary

    for path in iter_included_files(root, source.include, source.exclude):
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        try:
            text = _read_text(path)
            rel = path.relative_to(root).as_posix()
            asset = KnowledgeAsset(
                asset_id=stable_asset_id(source.source_id, rel),
                project_id=config.project_id,
                kb_id=config.kb_id,
                asset_type=infer_asset_type(rel),
                title=title_from_markdown(text, path.stem),
                content=text,
                source_path=rel,
                source_type=source.source_id,
                doc_version="v1",
                content_hash=sha256_text(text),
                tags=tags_from_path(rel),
                extra={"source_root": str(root)},
            )
            seen_asset_ids.add(asset.asset_id)
            summary["seen"] += 1
            if repo.upsert_asset(asset):
                summary["changed"] += 1
        except Exception:
            logging.exception("failed to ingest local doc: %s", path)
            summary["errors"] += 1

    summary["archived"] += repo.archive_missing_assets(source.source_id, seen_asset_ids)
    repo.update_source_state(source.source_id, source.source_type, str(root), status="active")
    return summary


def _read_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        return parse_pdf_to_text(path)
    return path.read_text(encoding="utf-8", errors="ignore")

