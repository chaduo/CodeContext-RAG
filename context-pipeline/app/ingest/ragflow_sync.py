from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import yaml

from app.models.asset import KnowledgeAsset
from app.storage.repository import AssetRepository


ROOT = Path(__file__).resolve().parents[2]
STAGING_DIR = ROOT / "data" / "staging"


def sync_to_ragflow(
    ragflow_config_path: Path,
    repo: AssetRepository | None = None,
    dry_run: bool = False,
    limit: int | None = None,
    asset_types: list[str] | None = None,
    skip_unchanged: bool = True,
    parse: bool = True,
) -> dict:
    config = _load_ragflow_config(ragflow_config_path)
    repository = repo or AssetRepository()
    dataset_id = config["dataset_id"]
    assets = repository.list_assets(status="active", asset_types=asset_types)
    if limit is not None:
        assets = assets[: max(limit, 0)]
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "dataset_id": dataset_id,
        "selected": len(assets),
        "staged": 0,
        "uploaded": 0,
        "parsed": 0,
        "skipped": 0,
        "failed": 0,
        "dry_run": dry_run,
        "errors": [],
        "uploaded_assets": [],
    }

    upload_plan: list[tuple[KnowledgeAsset, Path]] = []
    for asset in assets:
        state = repository.get_ragflow_sync_state(asset.asset_id, dataset_id)
        if (
            skip_unchanged
            and state
            and state.get("content_hash") == asset.content_hash
            and state.get("status") in {"uploaded", "parsed"}
        ):
            summary["skipped"] += 1
            continue
        path = render_asset_markdown(asset, STAGING_DIR)
        summary["staged"] += 1
        upload_plan.append((asset, path))

    if dry_run:
        return summary

    for asset, path in upload_plan:
        try:
            upload_response = upload_to_ragflow(path, config)
            document_ids = extract_document_ids(upload_response)
            status = "uploaded"
            parse_response = None
            if parse and document_ids:
                try:
                    parse_response = parse_ragflow_documents(document_ids, config)
                    status = "parsed"
                    summary["parsed"] += 1
                except Exception as error:
                    status = "uploaded"
                    upload_response = {
                        "upload": upload_response,
                        "parse_error": str(error),
                    }
                    logging.warning("RAGFlow parse trigger failed for %s: %s", asset.asset_id, error)
            response = {"upload": upload_response}
            if parse_response:
                response["parse"] = parse_response
            repository.upsert_ragflow_sync_state(
                asset_id=asset.asset_id,
                dataset_id=dataset_id,
                content_hash=asset.content_hash,
                status=status,
                document_ids=document_ids,
                response=response,
                mark_parsed=status == "parsed",
            )
            summary["uploaded"] += 1
            summary["uploaded_assets"].append(
                {
                    "asset_id": asset.asset_id,
                    "path": str(path),
                    "document_ids": document_ids,
                    "status": status,
                }
            )
        except Exception as error:
            repository.upsert_ragflow_sync_state(
                asset_id=asset.asset_id,
                dataset_id=dataset_id,
                content_hash=asset.content_hash,
                status="failed",
                document_ids=[],
                response={},
                error=str(error),
            )
            summary["failed"] += 1
            summary["errors"].append({"asset_id": asset.asset_id, "error": str(error)})
    return summary


def render_asset_markdown(asset: KnowledgeAsset, staging_dir: Path) -> Path:
    frontmatter = {
        "asset_id": asset.asset_id,
        "project_id": asset.project_id,
        "kb_id": asset.kb_id,
        "asset_type": asset.asset_type,
        "source_path": asset.source_path,
        "doc_version": asset.doc_version,
        "content_hash": asset.content_hash,
        "status": asset.status,
        "file_path": asset.file_path,
        "symbol_name": asset.symbol_name,
        "related_files": asset.related_files,
        "related_symbols": asset.related_symbols,
        "related_tests": asset.related_tests,
        "tags": asset.tags,
    }
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", asset.asset_id) + ".md"
    path = staging_dir / name
    text = "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=True) + "---\n\n"
    text += f"# {asset.title}\n\n{asset.content.strip()}\n"
    path.write_text(text, encoding="utf-8")
    return path


def upload_to_ragflow(path: Path, config: dict) -> dict:
    last_error: Exception | None = None
    for field_name in ("file", "files"):
        try:
            return _upload_to_ragflow(path, config, field_name)
        except Exception as error:
            last_error = error
    raise RuntimeError(str(last_error)) from last_error


def _upload_to_ragflow(path: Path, config: dict, field_name: str) -> dict:
    base_url = config["base_url"].rstrip("/")
    dataset_id = config["dataset_id"]
    api_key = config["api_key"]
    boundary = "----agenticragboundary"
    content = path.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{path.name}"\r\n'
        "Content-Type: text/markdown\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/api/v1/datasets/{dataset_id}/documents",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=int(config.get("timeout", 60))) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            if int(body.get("code", 0)) != 0:
                raise RuntimeError(body.get("message") or body.get("msg") or f"RAGFlow upload failed: {body}")
            return body
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"RAGFlow upload failed HTTP {error.code} with field {field_name}: {detail}") from error


def parse_ragflow_documents(document_ids: list[str], config: dict) -> dict:
    if not document_ids:
        return {"skipped": True, "reason": "no document ids returned"}
    base_url = config["base_url"].rstrip("/")
    dataset_id = config["dataset_id"]
    payload = {"document_ids": document_ids}
    request = urllib.request.Request(
        f"{base_url}/api/v1/datasets/{dataset_id}/chunks",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config['api_key']}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=int(config.get("timeout", 60))) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"RAGFlow parse failed HTTP {error.code}: {detail}") from error
    if int(body.get("code", 0)) != 0:
        raise RuntimeError(body.get("message") or body.get("msg") or f"RAGFlow parse failed: {body}")
    return body


def extract_document_ids(response: dict) -> list[str]:
    data = response.get("data", response)
    ids: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key in ("id", "document_id", "doc_id"):
                item = value.get(key)
                if isinstance(item, str) and item not in ids:
                    ids.append(item)
            for nested in value.values():
                walk(nested)
        elif isinstance(value, list):
            for nested in value:
                walk(nested)

    walk(data)
    return ids


def _load_ragflow_config(path: Path) -> dict:
    _load_local_env_files(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    expanded = {}
    for key, value in raw.items():
        if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
            expanded[key] = os.getenv(value[2:-1], "")
        else:
            expanded[key] = value
    if not expanded.get("api_key"):
        expanded["api_key"] = os.getenv("RAGFLOW_API_KEY", "")
    if not expanded.get("dataset_id"):
        expanded["dataset_id"] = os.getenv("RAGFLOW_DATASET_ID") or os.getenv("RAGFLOW_DATASET_IDS", "").split(",")[0]
    if not expanded.get("base_url"):
        expanded["base_url"] = os.getenv("RAGFLOW_BASE_URL", "http://localhost")
    expanded["base_url"] = str(expanded["base_url"]).rstrip("/")
    if not expanded.get("api_key"):
        raise RuntimeError("RAGFLOW_API_KEY is not configured")
    if not expanded.get("dataset_id"):
        raise RuntimeError("RAGFLOW_DATASET_ID or RAGFLOW_DATASET_IDS is not configured")
    return expanded


def _load_local_env_files(config_path: Path) -> None:
    roots = [
        config_path.resolve().parent.parent,
        config_path.resolve().parent.parent.parent,
    ]
    for root in roots:
        for name in (".env.local", ".env"):
            env_path = root / name
            if not env_path.exists():
                continue
            for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
