from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import asdict
from pathlib import Path
from typing import Any

import yaml

from app.cache.redis_cache import cache_get_or_compute
from app.config import RAGFLOW_CONFIG
from app.models.retrieve import RetrieveResult


def retrieve_ragflow_results(
    query: str,
    top_k: int = 5,
    config_path: Path = RAGFLOW_CONFIG,
) -> list[RetrieveResult]:
    config = load_ragflow_config(config_path)
    if not config.get("enabled"):
        return []
    endpoint, payload = _build_search_request(config, query, top_k)

    def compute() -> list[dict]:
        body = _post_json(endpoint, payload, config["api_key"], int(config.get("timeout", 30)))
        if int(body.get("code", 0)) != 0:
            raise RuntimeError(body.get("message") or body.get("msg") or f"RAGFlow search failed: {body}")
        data = body.get("data") or {}
        chunks = data.get("chunks") or data.get("reference") or data.get("records") or []
        return [asdict(_chunk_to_result(chunk, rank)) for rank, chunk in enumerate(chunks[:top_k], start=1)]

    rows, _cache_hit = cache_get_or_compute(
        "ragflow_search",
        {
            "base_url": config.get("base_url"),
            "dataset_ids": config.get("dataset_ids"),
            "query": query,
            "top_k": top_k,
            "search_payload": payload,
        },
        compute,
        ttl_seconds=int(os.getenv("RAGFLOW_CACHE_TTL_SECONDS", os.getenv("CONTEXT_CACHE_TTL_SECONDS", "300"))),
    )
    return [RetrieveResult(**row) for row in rows]


def load_ragflow_config(config_path: Path = RAGFLOW_CONFIG) -> dict:
    _load_local_env_files(config_path)
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    raw = raw or {}
    expanded: dict[str, Any] = {}
    for key, value in raw.items():
        if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
            expanded[key] = os.getenv(value[2:-1], "")
        else:
            expanded[key] = value
    dataset_ids = _split_csv(
        os.getenv("RAGFLOW_DATASET_IDS")
        or expanded.get("dataset_ids")
        or expanded.get("dataset_id")
        or os.getenv("RAGFLOW_DATASET_ID")
        or os.getenv("RAGFLOW_KB_IDS")
        or os.getenv("RAGFLOW_KB_ID")
    )
    expanded["base_url"] = (
        expanded.get("base_url")
        or os.getenv("RAGFLOW_BASE_URL")
        or os.getenv("RAGFLOW_API_BASE")
        or ""
    ).rstrip("/")
    expanded["api_key"] = expanded.get("api_key") or os.getenv("RAGFLOW_API_KEY", "")
    expanded["dataset_ids"] = dataset_ids
    expanded["top_k"] = int(os.getenv("RAGFLOW_TOP_K", str(expanded.get("top_k", 8))))
    expanded["similarity_threshold"] = float(
        os.getenv("RAGFLOW_SIMILARITY_THRESHOLD", str(expanded.get("similarity_threshold", 0.0)))
    )
    expanded["vector_similarity_weight"] = float(
        os.getenv("RAGFLOW_VECTOR_WEIGHT", str(expanded.get("vector_similarity_weight", 0.3)))
    )
    expanded["keyword"] = _truthy(os.getenv("RAGFLOW_KEYWORD", str(expanded.get("keyword", "0"))))
    expanded["use_kg"] = _truthy(os.getenv("RAGFLOW_USE_KG", str(expanded.get("use_kg", "0"))))
    expanded["timeout"] = int(os.getenv("RAGFLOW_TIMEOUT", str(expanded.get("timeout", 30))))
    expanded["enabled"] = bool(expanded["base_url"] and expanded["api_key"] and expanded["dataset_ids"])
    return expanded


def _build_search_request(config: dict, query: str, top_k: int) -> tuple[str, dict]:
    size = max(top_k, min(int(config.get("top_k", top_k)), 30))
    payload = {
        "question": query,
        "page": 1,
        "size": size,
        "top_k": max(size, int(config.get("top_k", size))),
        "similarity_threshold": float(config.get("similarity_threshold", 0.0)),
        "vector_similarity_weight": float(config.get("vector_similarity_weight", 0.3)),
        "keyword": bool(config.get("keyword", False)),
        "use_kg": bool(config.get("use_kg", False)),
    }
    dataset_ids = config["dataset_ids"]
    if len(dataset_ids) == 1:
        endpoint = f"{config['base_url']}/api/v1/datasets/{dataset_ids[0]}/search"
    else:
        endpoint = f"{config['base_url']}/api/v1/datasets/search"
        payload["dataset_ids"] = dataset_ids
    return endpoint, payload


def _post_json(endpoint: str, payload: dict, api_key: str, timeout: int) -> dict:
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"RAGFlow HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"RAGFlow connection failed: {error}") from error


def _chunk_to_result(chunk: dict, rank: int) -> RetrieveResult:
    metadata = chunk.get("metadata") or chunk.get("meta_fields") or {}
    doc_name = (
        chunk.get("docnm_kwd")
        or chunk.get("document_name")
        or chunk.get("doc_name")
        or chunk.get("source")
        or chunk.get("doc_id")
        or f"ragflow_chunk_{rank}"
    )
    raw_content = str(chunk.get("content_with_weight") or chunk.get("content") or chunk.get("text") or "")
    frontmatter, content = _strip_frontmatter(raw_content)
    merged_metadata = {**metadata, **frontmatter}
    score = chunk.get("similarity") or chunk.get("score") or chunk.get("rank_score") or chunk.get("_score") or 0.0
    doc_id = chunk.get("doc_id") or chunk.get("document_id") or merged_metadata.get("document_id")
    chunk_id = chunk.get("id") or chunk.get("chunk_id") or f"rank_{rank}"
    return RetrieveResult(
        asset_id=f"ragflow:{doc_id or 'doc'}:{chunk_id}",
        title=str(doc_name),
        asset_type="ragflow_chunk",
        content=content,
        score=float(score) if _is_number(score) else 0.0,
        source_path=str(doc_name),
        metadata={
            "retrieval": {
                "strategy": "ragflow_vector_search",
                "rank": rank,
                "score": score,
            },
            "doc_id": doc_id,
            "chunk_id": chunk_id,
            "dataset_id": chunk.get("kb_id") or chunk.get("dataset_id"),
            "asset_id": merged_metadata.get("asset_id"),
            "asset_type": merged_metadata.get("asset_type"),
            "project_id": merged_metadata.get("project_id"),
            "content_hash": merged_metadata.get("content_hash"),
            "related_symbols": _ensure_list(merged_metadata.get("related_symbols") or merged_metadata.get("symbols")),
            "related_files": _ensure_list(merged_metadata.get("related_files") or merged_metadata.get("files")),
            "tags": _ensure_list(merged_metadata.get("tags") or chunk.get("tag_kwd")),
            "raw": {
                "positions": chunk.get("position_int") or chunk.get("positions"),
            },
        },
    )


def _strip_frontmatter(content: str) -> tuple[dict, str]:
    normalized = content.lstrip("\ufeff")
    if not normalized.startswith("---"):
        return {}, content
    lines = normalized.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, content
    end_index = None
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_index = index
            break
    if end_index is None:
        return {}, content
    raw_meta = "\n".join(lines[1:end_index])
    try:
        frontmatter = yaml.safe_load(raw_meta) or {}
    except yaml.YAMLError:
        frontmatter = {}
    body = "\n".join(lines[end_index + 1 :]).lstrip()
    return frontmatter if isinstance(frontmatter, dict) else {}, body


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


def _split_csv(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [item.strip() for item in str(value).split(",") if item.strip()]


def _ensure_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return [str(value)]


def _truthy(value: Any) -> bool:
    return str(value).lower() in {"1", "true", "yes", "on"}


def _is_number(value: Any) -> bool:
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True
