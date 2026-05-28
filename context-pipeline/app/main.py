from __future__ import annotations

from dataclasses import asdict

from app.cache.redis_cache import cache_get_or_compute, cache_status as redis_cache_status, clear_cache
from app.graph.codegraph_adapter import CodeGraphAdapter
from app.graph.codegraph import (
    get_experiment_logs_for_module,
    search_historical_decisions,
    trace_code_decision,
)
from app.models.retrieve import RetrieveRequest
from app.observability.metrics import metrics_text
from app.retrieval.context_builder import build_context
from app.retrieval.evidence_gate import evaluate_evidence_gate, extract_claims, flatten_context_items, verify_claims
from app.retrieval.hybrid_retriever import retrieve_assets
from app.retrieval.query_planner import build_query_plan
from app.retrieval.ragflow_retriever import retrieve_ragflow_results
from app.storage.repository import AssetRepository


try:
    from fastapi import FastAPI, Response
except Exception:  # pragma: no cover - optional runtime dependency
    FastAPI = None
    Response = None


if FastAPI:
    app = FastAPI(title="Project Context Asset API")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/retrieve")
    def retrieve(req: dict):
        project_id = req.get("project_id", "news-opinion-analysis")

        def compute() -> dict:
            response = retrieve_assets(
                RetrieveRequest(
                    query=req["query"],
                    project_id=project_id,
                    top_k=int(req.get("top_k", 5)),
                    asset_types=req.get("asset_types"),
                )
            )
            results = list(response.results)
            errors = []
            if req.get("use_ragflow", False):
                try:
                    results.extend(retrieve_ragflow_results(req["query"], top_k=int(req.get("ragflow_top_k", 5))))
                except Exception as error:
                    errors.append({"backend": "ragflow", "error": str(error)})
            return {"results": [asdict(item) for item in results], "errors": errors}

        result, cache_hit = cache_get_or_compute(
            "retrieve",
            {
                "request": req,
                "index_fingerprint": AssetRepository().index_fingerprint(project_id),
            },
            compute,
        )
        result = dict(result)
        result["cache"] = {"backend": "redis", "hit": cache_hit, "namespace": "retrieve"}
        return result

    @app.post("/context")
    def context(req: dict):
        return build_context(req)

    @app.post("/query/plan")
    def query_plan(req: dict):
        return build_query_plan(
            req.get("task") or req.get("query") or "",
            project_id=req.get("project_id", "news-opinion-analysis"),
        ).to_dict()

    @app.post("/evidence/gate")
    def evidence_gate(req: dict):
        task = req.get("task") or req.get("query") or ""
        plan = build_query_plan(task, project_id=req.get("project_id", "news-opinion-analysis"))
        context_payload = req.get("context")
        if not isinstance(context_payload, dict):
            context_payload = build_context(
                {
                    "task": task,
                    "project_id": req.get("project_id", "news-opinion-analysis"),
                    "budget_tokens": int(req.get("budget_tokens", 4000)),
                    "use_ragflow": bool(req.get("use_ragflow", True)),
                    "use_codegraph": bool(req.get("use_codegraph", True)),
                }
            )
        claims = req.get("claims")
        if not isinstance(claims, list):
            claims = extract_claims(str(req.get("answer") or req.get("draft_answer") or ""))
        return evaluate_evidence_gate(plan, context_payload, claims=[str(item) for item in claims]).to_dict()

    @app.post("/evidence/verify_claims")
    def evidence_verify_claims(req: dict):
        context_payload = req.get("context") or {}
        claims = req.get("claims")
        if not isinstance(claims, list):
            claims = extract_claims(str(req.get("answer") or req.get("draft_answer") or ""))
        items = flatten_context_items(context_payload) if isinstance(context_payload, dict) else []
        return {
            "claims": [asdict(item) for item in verify_claims([str(item) for item in claims], items)],
        }

    @app.post("/graph/trace")
    def graph_trace(req: dict):
        return trace_code_decision(
            req.get("target")
            or req.get("target_function")
            or req.get("symbol_name")
            or req.get("function_name")
            or "",
            project_id=req.get("project_id", "news-opinion-analysis"),
            max_items=int(req.get("max_items", 8)),
        )

    @app.get("/codegraph/status")
    def codegraph_status():
        return CodeGraphAdapter.from_sources_config().status().to_dict()

    @app.post("/codegraph/index")
    def codegraph_index(req: dict):
        return CodeGraphAdapter.from_sources_config(
            command=req.get("command") or None,
            timeout_seconds=int(req.get("timeout_seconds", 120)),
        ).index(
            force=bool(req.get("force", False)),
            quiet=bool(req.get("quiet", True)),
        ).to_dict()

    @app.post("/codegraph/query")
    def codegraph_query(req: dict):
        return CodeGraphAdapter.from_sources_config(
            command=req.get("command") or None,
            timeout_seconds=int(req.get("timeout_seconds", 30)),
        ).query(
            req.get("query") or req.get("search") or "",
            kind=req.get("kind"),
            limit=int(req.get("limit", 10)),
        ).to_dict()

    @app.post("/codegraph/context")
    def codegraph_context(req: dict):
        return CodeGraphAdapter.from_sources_config(
            command=req.get("command") or None,
            timeout_seconds=int(req.get("timeout_seconds", 30)),
        ).context(
            req.get("task") or req.get("query") or "",
            max_nodes=int(req.get("max_nodes", 8)),
            output_format=req.get("format", "json"),
        ).to_dict()

    @app.post("/codegraph/callers")
    def codegraph_callers(req: dict):
        return CodeGraphAdapter.from_sources_config(
            command=req.get("command") or None,
            timeout_seconds=int(req.get("timeout_seconds", 30)),
        ).callers(
            req.get("symbol") or req.get("target") or "",
            limit=int(req.get("limit", 10)),
        ).to_dict()

    @app.post("/codegraph/callees")
    def codegraph_callees(req: dict):
        return CodeGraphAdapter.from_sources_config(
            command=req.get("command") or None,
            timeout_seconds=int(req.get("timeout_seconds", 30)),
        ).callees(
            req.get("symbol") or req.get("target") or "",
            limit=int(req.get("limit", 10)),
        ).to_dict()

    @app.post("/codegraph/impact")
    def codegraph_impact(req: dict):
        return CodeGraphAdapter.from_sources_config(
            command=req.get("command") or None,
            timeout_seconds=int(req.get("timeout_seconds", 30)),
        ).impact(
            req.get("symbol") or req.get("target") or "",
            depth=int(req.get("depth", 2)),
        ).to_dict()

    @app.post("/codegraph/trace")
    def codegraph_trace(req: dict):
        return CodeGraphAdapter.from_sources_config(
            command=req.get("command") or None,
            timeout_seconds=int(req.get("timeout_seconds", 30)),
        ).trace(
            req.get("target") or req.get("symbol") or "",
            limit=int(req.get("limit", 10)),
            depth=int(req.get("depth", 2)),
        )

    @app.post("/tools/search_historical_decisions")
    def tool_search_historical_decisions(req: dict):
        return search_historical_decisions(
            req.get("target_function")
            or req.get("symbol_name")
            or req.get("target")
            or "",
            project_id=req.get("project_id", "news-opinion-analysis"),
            max_items=int(req.get("max_items", 8)),
        )

    @app.post("/tools/get_experiment_logs_for_module")
    def tool_get_experiment_logs_for_module(req: dict):
        return get_experiment_logs_for_module(
            req.get("module_name") or req.get("file_path") or "",
            project_id=req.get("project_id", "news-opinion-analysis"),
            max_items=int(req.get("max_items", 8)),
        )

    @app.get("/metrics")
    def metrics():
        return Response(metrics_text(), media_type="text/plain")

    @app.get("/cache/status")
    def cache_status():
        return redis_cache_status()

    @app.delete("/cache")
    def cache_clear(namespace: str | None = None):
        return {"deleted": clear_cache(namespace), "namespace": namespace or "*"}
else:
    app = None

    def health():
        return {"status": "ok", "api": "fastapi_not_installed"}
