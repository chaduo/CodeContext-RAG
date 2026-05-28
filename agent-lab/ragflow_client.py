from __future__ import annotations

import json
import os
import argparse
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class RAGFlowConfig:
    base_url: str
    api_key: str
    dataset_ids: list[str]
    top_k: int = 8
    similarity_threshold: float = 0.0
    vector_similarity_weight: float = 0.3
    timeout: int = 30
    keyword: bool = False
    use_kg: bool = False

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.api_key and self.dataset_ids)


def config_from_env() -> RAGFlowConfig:
    _load_local_env_files()
    dataset_ids = _split_csv(
        os.getenv("RAGFLOW_DATASET_IDS")
        or os.getenv("RAGFLOW_DATASET_ID")
        or os.getenv("RAGFLOW_KB_IDS")
        or os.getenv("RAGFLOW_KB_ID")
    )
    return RAGFlowConfig(
        base_url=(os.getenv("RAGFLOW_BASE_URL") or os.getenv("RAGFLOW_API_BASE") or "").rstrip("/"),
        api_key=os.getenv("RAGFLOW_API_KEY", ""),
        dataset_ids=dataset_ids,
        top_k=int(os.getenv("RAGFLOW_TOP_K", "8")),
        similarity_threshold=float(os.getenv("RAGFLOW_SIMILARITY_THRESHOLD", "0.0")),
        vector_similarity_weight=float(os.getenv("RAGFLOW_VECTOR_WEIGHT", "0.3")),
        timeout=int(os.getenv("RAGFLOW_TIMEOUT", "30")),
        keyword=os.getenv("RAGFLOW_KEYWORD", "0") in {"1", "true", "True"},
        use_kg=os.getenv("RAGFLOW_USE_KG", "0") in {"1", "true", "True"},
    )


def retrieve_from_ragflow(query: str, top_k: int = 3, config: RAGFlowConfig | None = None) -> list[dict]:
    cfg = config or config_from_env()
    if not cfg.enabled:
        return []

    endpoint, payload = _build_search_request(cfg, query, top_k)
    body = _post_json(endpoint, payload, cfg.api_key, cfg.timeout)
    if int(body.get("code", 0)) != 0:
        raise RuntimeError(body.get("message") or body.get("msg") or f"RAGFlow search failed: {body}")

    data = body.get("data") or {}
    chunks = data.get("chunks") or data.get("reference") or []
    return [_normalize_chunk(chunk, rank) for rank, chunk in enumerate(chunks, start=1)]


def _build_search_request(cfg: RAGFlowConfig, query: str, top_k: int) -> tuple[str, dict]:
    size = max(top_k, min(cfg.top_k, 30))
    payload = {
        "question": query,
        "page": 1,
        "size": size,
        "top_k": max(size, cfg.top_k),
        "similarity_threshold": cfg.similarity_threshold,
        "vector_similarity_weight": cfg.vector_similarity_weight,
        "keyword": cfg.keyword,
        "use_kg": cfg.use_kg,
    }
    if len(cfg.dataset_ids) == 1:
        endpoint = f"{cfg.base_url}/api/v1/datasets/{cfg.dataset_ids[0]}/search"
    else:
        endpoint = f"{cfg.base_url}/api/v1/datasets/search"
        payload["dataset_ids"] = cfg.dataset_ids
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


def _normalize_chunk(chunk: dict, rank: int) -> dict:
    file_path = (
        chunk.get("docnm_kwd")
        or chunk.get("document_name")
        or chunk.get("doc_name")
        or chunk.get("source")
        or chunk.get("doc_id")
        or f"ragflow_chunk_{rank}"
    )
    content = (
        chunk.get("content_with_weight")
        or chunk.get("content")
        or chunk.get("text")
        or ""
    )
    score = (
        chunk.get("similarity")
        or chunk.get("score")
        or chunk.get("rank_score")
        or chunk.get("_score")
        or 0.0
    )
    metadata = chunk.get("metadata") or chunk.get("meta_fields") or {}
    return {
        "file_path": str(file_path),
        "chunk_id": chunk.get("id") or chunk.get("chunk_id") or rank,
        "content": str(content),
        "score": float(score) if _is_number(score) else 0.0,
        "source_type": "knowledge_doc",
        "retrieval_backend": "ragflow",
        "doc_id": chunk.get("doc_id") or chunk.get("document_id"),
        "knowledge_source_type": metadata.get("source_type") or metadata.get("doc_type"),
        "tags": _ensure_list(metadata.get("tags") or chunk.get("tag_kwd")),
        "linked_symbols": _ensure_list(metadata.get("linked_symbols") or metadata.get("symbols")),
        "constraints": _ensure_list(metadata.get("constraints")),
        "content_hash": metadata.get("content_hash"),
        "status": metadata.get("status"),
        "raw": {
            "dataset_id": chunk.get("kb_id") or chunk.get("dataset_id"),
            "positions": chunk.get("position_int") or chunk.get("positions"),
        },
    }


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _load_local_env_files() -> None:
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    for name in [".env.local", ".env"]:
        path = os.path.join(root, name)
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8") as file:
            for raw_line in file:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                os.environ.setdefault(key, value)


def _ensure_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return [str(value)]


def _is_number(value) -> bool:
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--top-k", type=int, default=3)
    args = parser.parse_args()

    cfg = config_from_env()
    if not cfg.enabled:
        print(
            "RAGFlow is not configured. Set RAGFLOW_BASE_URL, RAGFLOW_API_KEY, "
            "and RAGFLOW_DATASET_IDS.",
            file=sys.stderr,
        )
        raise SystemExit(2)

    rows = retrieve_from_ragflow(args.question, top_k=args.top_k, config=cfg)
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
